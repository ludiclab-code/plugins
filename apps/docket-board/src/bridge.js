// 보드의 연결 층이 찾는 window.docketHost를 만든다. 이름, 받는 값, 답의 모양은 보드(index.html)의 연결 층 주석과 같다.
// 명령의 글은 보내지 않고 경로와 값만 보낸다. 여기에는 검사가 없다. 허용 여부는 Rust(policy.rs)가 정한다.
(() => {
  if (location.origin !== "http://docket.localhost" || window.top !== window) return;
  const core = () => window.__TAURI__.core;
  const call = (name, args) => core().invoke(name, args).catch(e => { throw e instanceof Error ? e : new Error(String(e)); });
  const base64 = b => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1] || ""); r.onerror = () => no(r.error); r.readAsDataURL(new Blob([b])); });

  function terminal(root, id, again, cols, rows) {
    const on = {data: [], exit: [], error: []}, emit = (n, v) => { for (const f of on[n]) f(v); }, utf8 = new TextDecoder(), out = new (core().Channel)();
    out.onmessage = m => {
      if (m instanceof ArrayBuffer || ArrayBuffer.isView(m)) { const s = utf8.decode(m, {stream: true}); if (s) emit("data", s); }
      else emit("exit", typeof m === "string" ? JSON.parse(m) : m);
    };
    const pty = call("claude_open", {root, id, again, cols, rows, out});
    pty.catch(e => emit("error", e));
    // 글자 순서가 바뀌지 않게 앞의 요청이 끝난 뒤에 보낸다
    let last = pty; const next = f => last = last.then(f, f);
    return {
      onData: f => { on.data.push(f); }, onExit: f => { on.exit.push(f); }, onError: f => { on.error.push(f); },
      write: data => next(async () => call("pty_write", {id: await pty, data})),
      resize: (cols, rows) => next(async () => call("pty_resize", {id: await pty, cols, rows})),
      kill: async () => call("pty_kill", {id: await pty}),
    };
  }

  const host = Object.freeze({
    api: 1, asks: false, files: true, runs: true, install: null,
    read: async path => new TextDecoder().decode(await call("fs_read", {path})),
    image: async path => base64(await call("fs_read", {path})),
    list: path => call("fs_readdir", {path}),
    has: path => call("fs_exists", {path}),
    stat: path => call("fs_stat", {path}),
    real: path => call("fs_realpath", {path}),
    mkdir: path => call("fs_mkdir", {path}),
    diff: (root, dirs) => call("git_diff", {root, dirs}),
    changes: root => call("git_changes", {root}),
    head: root => call("git_head", {root}),
    tail: async (path, size) => new Uint8Array(await call("log_tail", {path, size})),
    kit: () => call("kit"),
    plugin: async root => { const on = await call("plugin", {root}); return on === null ? false : on || "off"; },
    claude: async () => terminal,
    open: path => call("open_path", {path}),
    notify: body => call("notify", {body}),
    icon: png => call("set_icon", {png}),
    allowed: async () => "granted", allow: async () => "granted", manage: async () => {}, // 허용은 Windows 확인 창으로 프로젝트마다 받는다
  });
  Object.defineProperty(window, "docketHost", {value: host});

  // 새로 고침은 돌던 Claude Code를 끝내므로 실수로 누르지 않게 막는다. 문서는 "새로 읽기"로 다시 읽는다
  addEventListener("keydown", e => { if (e.key === "F5" || e.ctrlKey && !e.altKey && e.key.toLowerCase() === "r") e.preventDefault(); });
})();
