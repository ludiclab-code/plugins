// 보드가 찾는 window.claude.use("desktop")을 만든다. 모양은 Claude 아티팩트 앱의 desktop API 중 보드가 쓰는 부분과 같다.
// 여기에는 검사가 없다. 허용 여부는 Rust(policy.rs)가 정한다.
(() => {
  if (location.origin !== "http://docket.localhost" || window.top !== window) return;
  const core = () => window.__TAURI__.core;
  const call = (name, args) => core().invoke(name, args).catch(e => { throw e instanceof Error ? e : new Error(String(e)); });
  const events = () => { const on = {}; return {on: (n, f) => { (on[n] ||= []).push(f); }, emit: (n, ...a) => { for (const f of on[n] || []) f(...a); }}; };

  const fs = {
    exists: path => call("fs_exists", {path}),
    readdir: path => call("fs_readdir", {path}),
    realpath: path => call("fs_realpath", {path}),
    stat: path => call("fs_stat", {path}),
    mkdir: path => call("fs_mkdir", {path}),
    readFile: async (path, encoding) => {
      if (![undefined, "utf8", "base64"].includes(encoding)) throw new Error("EINVAL: 모르는 형식입니다");
      const b = await call("fs_read", {path});
      if (encoding === "base64") return new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1] || ""); r.onerror = () => no(r.error); r.readAsDataURL(new Blob([b])); });
      return encoding ? new TextDecoder().decode(b) : new Uint8Array(b);
    },
  };

  const childProcess = {
    // 프로그램이 있는지 묻는 명령 하나만 받는다
    exec: async command => ({code: 0, stdout: await call("scan", {command}), stderr: ""}),
    spawn(command, args = [], {cwd} = {}) {
      const self = events(), out = events(), err = events();
      (command === "git" ? call("git", {args, cwd}) : command === "powershell" ? call("log_tail", {args}).then(x => [0, x]) : Promise.reject(new Error("EPERM: 정해진 명령만 실행합니다"))).then(([code, text]) => {
        if (text) out.emit("data", text);
        self.emit("exit", code, null); self.emit("close", code, null);
      }, e => self.emit("error", e));
      return {pid: Promise.resolve(null), stdout: {on: out.on}, stderr: {on: err.on}, on: self.on, kill: async () => {}};
    },
  };

  const pty = {
    spawn(file, args = [], {cwd, cols = 80, rows = 24} = {}) {
      const ev = events(), utf8 = new TextDecoder(), ch = new (core().Channel)();
      ch.onmessage = m => {
        if (m instanceof ArrayBuffer || ArrayBuffer.isView(m)) { const s = utf8.decode(m, {stream: true}); if (s) ev.emit("data", s); }
        else ev.emit("exit", typeof m === "string" ? JSON.parse(m) : m);
      };
      const id = call("pty_spawn", {file: file ?? "", args, cwd, cols, rows, out: ch});
      id.catch(e => ev.emit("error", e));
      // 글자 순서가 바뀌지 않게 앞의 요청이 끝난 뒤에 보낸다
      let last = id; const next = f => last = last.then(f, f);
      return {
        pid: id.catch(() => null), onData: f => ev.on("data", f), onExit: f => ev.on("exit", f), onError: f => ev.on("error", f),
        write: data => next(async () => call("pty_write", {id: await id, data})),
        resize: (cols, rows) => next(async () => call("pty_resize", {id: await id, cols, rows})),
        kill: async () => call("pty_kill", {id: await id}),
      };
    },
  };

  const granted = {"full-access": "granted", notifications: "granted", shortcuts: "unavailable", overlay: "unavailable", "menu-bar": "unavailable"};
  const desktop = Object.freeze({
    fs, childProcess, pty,
    os: {platform: async () => "win32"},
    shell: {openPath: path => call("open_path", {path})},
    notification: {show: ({body}) => call("notify", {body: String(body)})},
    app: {dock: {setIcon: png => call("set_icon", {png}).then(() => ({written: true}))}},
    permissions: {state: async n => n ? granted[n] ?? "unavailable" : {...granted}, request: async () => ({...granted}), manage: async () => {}},
    install: {state: async () => "unavailable"},
  });
  Object.defineProperty(window, "claude", {value: Object.freeze({use: async n => n === "desktop" ? desktop : null})});

  // 보드의 "선택(Enter)" 버튼은 값이 HTML을 거치며 \r에서 \n으로 바뀌어 Enter가 되지 않는다. 누를 때 되돌린다
  addEventListener("click", e => { const b = e.target.closest?.("[data-key]"); if (b?.dataset.key === "\n") b.dataset.key = "\r"; }, true);

  // 새로 고침은 돌던 Claude Code를 끝내므로 실수로 누르지 않게 막는다. 문서는 "새로 읽기"로 다시 읽는다
  addEventListener("keydown", e => { if (e.key === "F5" || e.ctrlKey && !e.altKey && e.key.toLowerCase() === "r") e.preventDefault(); });
})();
