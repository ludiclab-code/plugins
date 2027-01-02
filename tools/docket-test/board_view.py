"""보드 화면을 설치한 앱 없이 찍고, 보드를 고치기 전후의 화면이 같은지 비교한다.

사용법: python tools/docket-test/board_view.py shot <저장소> <출력.png> [--tab 목록] [--card T-001] [--press <버튼 글자>]… [--scroll 600]
                                                    [--size 1400x900] [--board <index.html>]
        python tools/docket-test/board_view.py compare <저장소> <이전 index.html> <이후 index.html> [--out <폴더>]

- 보드 파일은 고치지 않는다. 임시 사본 앞에 가짜 앱 창(파일, git, 터미널)을, 뒤에 버튼을 누르는 코드를 붙여 브라우저로 연다.
- shot: 탭을 열고, 카드를 열고, --press의 버튼을 차례로 누른 뒤의 화면을 찍는다. 버튼이 Claude Code에 보내려던 명령은
  적기만 하고 실행하지 않는다. --scroll을 주면 그만큼(픽셀) 내린 모습을 찍는다. 끝보다 크면 맨 아래다.
- compare: 전체 화면, 탭, 단계, 카드, 완료 열의 기록마다 HTML을 비교한다. 스타일은 화면 하나로 세어 글자를 비교한다.
  --out을 주면 다른 화면의 HTML을 전후로 나누어 그 폴더에 쓴다. 다른 때에는 아무 파일도 남기지 않는다.
- 보지 못하는 것: 대화가 진행 중일 때의 화면, 설치한 앱의 창과 권한, 실제 터미널, 문서 탭에서 처음 열리는 것 말고 다른 문서,
  찾기와 묶음 고르기. 그림과 JSON은 저장소의 docs/ 안에 있는 것만 읽는다.
종료 코드 0 = 찍음, 또는 모두 같음. 1 = 다른 화면이 있거나 화면에서 JavaScript 오류가 남.
          2 = 확인하지 못함 (브라우저 없음, 잘못된 사용, 없는 탭·카드·버튼, 결과 없음).
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(HERE, "..", "..", "plugins", "docket")
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
from docket_shot import find_browser, parse_size, remove_profile, wait_png  # noqa: E402

BOARD = os.path.join(PLUGIN, "board", "index.html")
TEXTS, PICTURES = (".md", ".json"), (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
MAX_FILE = 10 * 1024 * 1024  # 보드가 읽는 그림의 한도와 같다

# 보드보다 먼저 도는 코드. 보드가 쓰는 window.claude와 xterm.js 자리에 파일을 바꾸지 않는 가짜를 둔다
FAKE = r"""
const {files: F, git: GIT, now: NOW, roots: ROOTS, name: NAME} = VIEW, HOME = {"~/.claude/settings.json": '{"enabledPlugins":{"docket@ludiclab":true}}'};
const RealDate = Date; window.Date = class extends RealDate { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
VIEW.errors = []; VIEW.sent = []; VIEW.ticks = [];
window.setInterval = f => VIEW.ticks.push(f); // 정한 때에만 부른다. 그래야 두 번 돌려도 화면이 같다
addEventListener("error", e => VIEW.errors.push(e.error?.stack || e.message));
addEventListener("unhandledrejection", e => VIEW.errors.push(String(e.reason?.stack || e.reason)));
const gone = p => { throw new Error("ENOENT: " + p); }, inside = p => { const r = ROOTS.find(r => p === r || p.startsWith(r + "/")); return r === undefined ? null : p.slice(r.length + 1); };
const dirs = new Map([["", new Map()]]);
for (const f in F) { const s = f.split("/"); s.forEach((n, i) => { const d = s.slice(0, i).join("/"); if (!dirs.has(d)) dirs.set(d, new Map()); dirs.get(d).set(n, i < s.length - 1); }); }
const fs = {
  readFile: async (p, how) => { if (p in HOME) return HOME[p]; const f = F[inside(p)]; if (!f || f.text === undefined && how !== "base64") gone(p); return how === "base64" ? f.data ?? gone(p) : f.text; },
  readdir: async p => [...(dirs.get(inside(p)) || gone(p))].map(([name, d]) => ({name, isFile: !d, isDirectory: d, isSymbolicLink: false})),
  exists: async p => { const r = inside(p); return p in HOME || p === "~/.local/bin/claude.exe" || r !== null && (r in F || dirs.has(r)); },
  stat: async p => { const r = inside(p); if (!(r in F) && !dirs.has(r)) gone(p); return {mtimeMs: F[r]?.time ?? NOW - 6e5, size: F[r]?.size ?? 0, isFile: r in F, isDirectory: dirs.has(r)}; },
  realpath: async p => p, mkdir: async p => { VIEW.sent.push("폴더 만들기: " + p); }};
const child = (out, code) => { const say = {}; setTimeout(() => { if (out) say.data?.(out); say.close?.(code); }); return {stdout: {on: (e, f) => say[e] = f}, stderr: {on() {}}, on: (e, f) => say[e] = f, kill: async () => {}}; };
const childProcess = {
  spawn: (cmd, a = []) => { const k = cmd === "git" && Object.keys(GIT).find(k => a.includes(k)); // 모르는 명령에 아무 답이나 주면 보드가 조용히 틀린 화면을 그린다
    if (!k) (cmd === "git" ? VIEW.errors : VIEW.sent).push((cmd === "git" ? "도구가 답을 모르는 git 명령: " : "실행: ") + [cmd, ...a].join(" ")); return child(k && GIT[k], k && GIT[k] !== null ? 0 : 1); },
  exec: async () => ({stdout: "has:claude\nhas:git\nhas:python3\nhas:end", stderr: "", code: 0})};
const pty = {spawn: () => ({write: async k => { if (k === "\r" && VIEW.typed) { VIEW.sent.push(VIEW.typed); VIEW.typed = ""; } }, resize: async () => {}, kill: async () => {}, onData() {}, onExit() {}, onError() {}})};
const none = () => new Proxy(function () {}, {get: (o, k) => k === "then" ? undefined : none(), apply: () => Promise.resolve("")});
const desktop = {fs, childProcess, pty, os: {platform: async () => "win32", homedir: async () => "~"}, permissions: {state: async () => "granted", request: async () => ({"full-access": "granted"})},
  shell: {openPath: async p => { VIEW.sent.push("파일 열기: " + p); }}};
window.claude = {use: async () => new Proxy(desktop, {get: (o, k) => k === "then" ? undefined : o[k] ?? none()})};
VIEW.typed = "";
const LINE = "─".repeat(40), row = t => ({translateToString: (trim, a = 0, b) => t.slice(a, b), getCell: c => ({getChars: () => t[c] || "", isDim: () => 0, isInverse: () => 0})});
window.Terminal = class { cols = 100; rows = 4; buffer = {active: {baseY: 0, getLine: i => row([LINE, "> " + VIEW.typed, LINE, ""][i] ?? "")}};
  paste(t) { VIEW.typed += t; } open() {} loadAddon() {} write() {} focus() {} resize() {} dispose() {} hasSelection() { return false; } onTitleChange() {} onData() {} onBinary() {} onResize() {} attachCustomKeyEventHandler() {} };
window.FitAddon = {FitAddon: class { fit() {} }};
const add = document.head.append; document.head.append = function (...l) { for (const e of l) if (/cdn\.jsdelivr\.net/.test(e.src || e.href || "")) setTimeout(() => e.onload?.()); else add.call(document.head, e); };
const kept = {"docket.projects": JSON.stringify(ROOTS.map((root, i) => ({root, name: NAME + (i ? " " + (i + 1) : "")}))), "docket.sel": JSON.stringify(ROOTS[0])};
Object.defineProperty(window, "localStorage", {value: {getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = String(v); }}});
"""

# 보드 뒤에서 도는 코드. 사람처럼 버튼을 눌러 화면을 넘긴다. 보드 안의 함수는 부르지 않는다
DRIVE = r"""
(async () => {
  const out = {screens: {}, errors: VIEW.errors, sent: VIEW.sent, bad: ""}, $ = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const wait = ms => new Promise(r => setTimeout(r, ms)); let moved = 0; new MutationObserver(() => { moved++; }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  const still = async () => { for (let i = 0, calm = 0; i < 400 && calm < 3; i++) { const was = moved; await wait(20); calm = moved === was ? calm + 1 : 0; } };
  const tick = () => VIEW.ticks.forEach(f => f()), rest = async () => { await still(); tick(); await still(); tick(); await still(); }; // 두 번째에 앞에서 읽은 것이 그려진다
  const drawn = async () => { await still(); dispatchEvent(new Event("scroll")); await still(); }; // scroll 이벤트는 화면을 그릴 때 나오는데, 시간을 앞당겨 돌리면 그리지 않는 때가 있다
  const press = async b => { b.click(); await still(); };
  const NATIVE = /is not (a function|defined|iterable|a constructor)|Cannot (read|set|access|destructure)|before initialization|Assignment to constant/;
  const alarm = () => { for (const e of all("[role=alert],#st")) if (NATIVE.test(e.textContent) && !VIEW.errors.includes(e.textContent.trim())) VIEW.errors.push(e.textContent.trim()); }; // 보드가 잡아서 글로 보인 오류
  const keep = (name, el) => { alarm(); const c = (el || document.body).cloneNode(true); c.querySelectorAll("script" + (el ? "" : ",dialog:not([open])")).forEach(x => x.remove()); out.screens[name] = c.innerHTML; };
  const shut = () => { all("dialog[open]").forEach(d => d.close()); return still(); };
  const sheet = async (name, sel) => { const b = $(sel); if (!b) return void VIEW.errors.push(name + ": 버튼이 사라짐"); await press(b); if (!$("#dlg").open) VIEW.errors.push(name + ": 눌러도 열리지 않음"); else keep(name, $("#sheet")); await shut(); };
  const q = v => CSS.escape(v);
  try {
    for (let i = 0; i < 20 && !$("#tabs [data-tab]") && !VIEW.errors.length; i++) await still(); await rest();
    if (!$("#tabs [data-tab]")) { alarm(); out.bad = "보드가 저장소를 열지 못했습니다: " + $("#view").innerText.trim().slice(0, 300); }
    else if (VIEW.job.kind === "compare") {
      out.screens["스타일"] = all("style").map(s => s.textContent).join("\n");
      await press($('#projs [data-proj="*"]') || document.body); keep("전체"); await press($(`#projs [data-proj="${q(VIEW.roots[0])}"]`));
      for (const t of all("#tabs [data-tab]").map(b => b.dataset.tab)) { await press($("#tab-" + t)); await rest(); keep("탭/" + t); }
      await press($("#tab-board"));
      for (const p of all("#rail [data-ph]").map(b => b.dataset.ph).filter(p => p !== "*")) { await press($(`#rail [data-ph="${q(p)}"]`)); keep("단계/" + p); }
      if ($('#rail [data-ph="*"]')) await press($('#rail [data-ph="*"]')); if ($("#arc")) { $("#arc").checked = true; $("#arc").dispatchEvent(new Event("change")); await still(); }
      while ($("#more")) await press($("#more")); keep("끝난 단계까지"); await press($("#tab-list")); keep("끝난 단계까지/목록"); await press($("#tab-board"));
      for (const [id, ph] of all("#view [data-card]").map(b => [b.dataset.card, b.dataset.phase || ""])) await sheet(`카드/${ph}/${id}`, `#view [data-card="${q(id)}"]` + (ph ? `[data-phase="${q(ph)}"]` : ""));
      for (const i of all("#view [data-rec]").map(b => b.dataset.rec)) await sheet("기록/" + i, `#view [data-rec="${i}"]`);
    } else {
      const {tab, card, presses} = VIEW.job, named = l => l.map(b => b.textContent.trim()).join(", ");
      if (tab) { const b = all("#tabs [data-tab]").find(b => b.textContent.trim() === tab || b.dataset.tab === tab); if (b) await press(b); else out.bad = `탭 ${tab}이(가) 없습니다. 있는 탭: ${named(all("#tabs [data-tab]"))}`; }
      if (card && !out.bad) { const at = `#view [data-card="${q(card)}"]`; if (!$(at) && $('#rail [data-ph="*"]')) await press($('#rail [data-ph="*"]')); if (!$(at) && $("#arc")) { $("#arc").checked = true; $("#arc").dispatchEvent(new Event("change")); await still(); }
        while (!$(at) && $("#more")) await press($("#more")); if ($(at)) await press($(at)); else out.bad = `이 탭에 카드 ${card}이(가) 없습니다.`; }
      for (const p of presses) { if (out.bad) break; const l = [...($("dialog[open]") || document).querySelectorAll("button")].filter(b => b.offsetParent && !b.disabled), b = l.find(b => b.textContent.trim() === p) || l.find(b => b.textContent.includes(p));
        if (!b) { out.bad = `누를 수 있는 버튼 "${p}"이(가) 없습니다. 있는 버튼: ${named(l)}`; break; }
        const n = VIEW.sent.length; await press(b); for (let i = 0; i < 30 && VIEW.sent.length === n; i++) { tick(); await wait(200); } await still();
        if (VIEW.sent.length === n && (b.dataset.run || b.dataset.commit || b.dataset.say)) out.bad = `버튼 "${p}"을(를) 눌렀지만 명령이 나가지 않았습니다. 상태 줄: ${$("#st").innerText.trim()}`; }
      await rest();
      if (VIEW.job.scroll) { scrollTo(0, VIEW.job.scroll); await drawn(); }
      if (VIEW.job.probe) out.probe = await (0, eval)("async (press, still, resize) => {" + VIEW.job.probe + "}")(press, drawn, async (...size) => { parent.postMessage({size}, "*"); for (let i = 0; i < 100 && (innerWidth !== size[0] || innerHeight !== size[1]); i++) await wait(20); dispatchEvent(new Event("resize")); await drawn(); }); // 시험이 화면의 자리를 재는 코드
      alarm();
    }
  } catch (e) { VIEW.errors.push(String(e.stack || e)); }
  parent.postMessage(JSON.stringify(out), "*");
})();
"""

# 창에서 바로 찍으면 창 테두리만큼 작게 배치되므로 docket_shot처럼 틀 안에 넣는다
FRAME = """<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"><pre id="out" hidden></pre>
<iframe style="display:block;border:0;width:%dpx;height:%dpx"></iframe><script>
addEventListener("message", e => { if (e.data.size) { [f.style.width, f.style.height] = e.data.size.map(n => n + "px"); return; }
  const u = new TextEncoder().encode(e.data), s = []; for (let i = 0; i < u.length; i += 8192) s.push(String.fromCharCode(...u.subarray(i, i + 8192)));
  document.getElementById("out").textContent = "@@" + btoa(s.join("")) + "@@"; });
const f = document.querySelector("iframe"); f.getBoundingClientRect(); f.src = "board.html";</script></body></html>"""


class CannotSee(Exception):
    """화면을 확인하지 못했다. 같음이나 다름으로 알리지 않는다 (종료 코드 2)."""


def git(root, *args):
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise CannotSee(f"git이 30초 안에 답하지 않았습니다: git {' '.join(args)}")
    except OSError:
        return None  # git이 없는 PC. 보드도 이때는 저장소가 아닌 것처럼 보인다
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def read_repo(root):
    """보드가 읽을 수 있는 파일과 git의 답. 점으로 시작하는 폴더와 node_modules는 보지 않는다.

    읽지 못한 문서를 빼고 비교하면 보지 않은 화면을 같다고 알리게 되므로 멈춘다."""
    def stop(e):
        raise CannotSee(f"저장소를 읽지 못했습니다: {e}")
    if not os.path.isdir(root):
        raise CannotSee(f"저장소 폴더가 없습니다: {root}")
    files = {}
    for folder, dirs, names in os.walk(root, onerror=stop):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "node_modules")
        for name in sorted(names):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            kind = os.path.splitext(name)[1].lower()
            wanted = kind == ".md" or kind in TEXTS + PICTURES and rel.startswith("docs/")
            try:
                st = os.stat(path)
                f = {"time": st.st_mtime * 1000, "size": st.st_size}
                if wanted and kind in TEXTS and st.st_size > MAX_FILE:
                    raise CannotSee(f"문서가 10MB보다 큽니다: {rel}")
                if wanted and st.st_size <= MAX_FILE:
                    data = Path(path).read_bytes()
                    f.update({"text": data.decode("utf-8", "replace")} if kind in TEXTS else {"data": base64.b64encode(data).decode()})
            except OSError as e:
                if wanted:
                    stop(e)
                continue
            files[rel] = f
    diff = ("diff", "HEAD", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative")
    answers = {  # 보드가 부르는 git 명령마다, 그 명령에만 있는 인자를 이름으로 쓴다
        "--numstat": git(root, *diff, "--numstat"),
        "-U0": git(root, *diff, "--no-color", "--src-prefix=a/", "--dst-prefix=b/", "-U0", "--", "*.md"),
        "ls-files": git(root, "ls-files", "--others", "--exclude-standard"),
        "rev-parse": git(root, "rev-parse", "HEAD")}
    return {"files": files, "git": answers,
            "name": os.path.basename(os.path.abspath(root)), "now": time.time() * 1000 + 60000}


def script(code):
    return "<script>{\n" + code.replace("</", "<\\/") + "\n}</script>\n"


def show(browser, board, repo, job, size=(1400, 900), png=None):
    """보드를 열어 job대로 하고 화면, 오류, 보내려던 명령을 돌려준다. png를 주면 마지막 화면을 찍는다."""
    try:
        page = Path(board).read_text(encoding="utf-8")
        first, last = page.index("<script"), page.rindex("</body>")
    except (OSError, ValueError) as e:
        raise CannotSee(f"보드 파일을 읽지 못했습니다: {board} ({e})")
    view = {**repo, "job": job, "roots": ["C:/board-view/a", "C:/board-view/b"] if job["kind"] == "compare" else ["C:/board-view/a"]}
    given = "<script>var VIEW = " + json.dumps(view).replace("<", "\\u003c") + ";</script>\n"
    page = page[:first] + given + script(FAKE) + page[first:last] + script(DRIVE) + page[last:]
    prof = tempfile.mkdtemp(prefix="docket-view-")
    try:
        Path(prof, "board.html").write_text(page, encoding="utf-8")
        Path(prof, "frame.html").write_text(FRAME % size, encoding="utf-8")
        args = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                f"--user-data-dir={os.path.join(prof, 'user')}", "--force-device-scale-factor=1", f"--window-size={size[0]},{size[1]}",
                "--virtual-time-budget=600000", "--dump-dom"]
        args += [f"--screenshot={os.path.abspath(png)}"] if png else ["--host-resolver-rules=MAP * ~NOTFOUND"]  # 비교는 인터넷 없이
        try:
            r = subprocess.run(args + [Path(prof, "frame.html").as_uri()], capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise CannotSee(f"브라우저를 실행하지 못했습니다: {e}")
        m = re.search(rb"@@([A-Za-z0-9+/=]+)@@", r.stdout)
        if not m:
            raise CannotSee(f"브라우저가 화면의 결과를 돌려주지 않았습니다 ({browser}). {r.stderr[-300:].decode('utf-8', 'replace')}")
        if png and not wait_png(png):
            raise CannotSee(f"이미지가 만들어지지 않았습니다 ({browser}).")
        return json.loads(base64.b64decode(m[1]))
    finally:
        remove_profile(prof)
        if os.path.exists(prof):
            print(f"임시 폴더를 지우지 못했습니다. 저장소의 문서가 들어 있으니 직접 지워 주세요: {prof}", file=sys.stderr)


def errors(seen, where=""):
    for e, n in Counter(re.sub(r"file:///\S*/", "", x).split("\n    at Array.")[0] for x in seen["errors"]).items():
        print(f"JavaScript 오류{where}: {e}" + (f" ({n}번)" if n > 1 else ""))
    return bool(seen["errors"])


def shot(browser, a):
    if os.path.splitext(a.png)[1].lower() != ".png":
        raise CannotSee("출력은 .png 파일이어야 합니다.")
    os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
    if os.path.exists(a.png):
        os.remove(a.png)
    try:
        seen = show(browser, a.board, read_repo(a.repo), {"kind": "shot", "tab": a.tab, "card": a.card, "presses": a.press, "scroll": a.scroll}, a.size, a.png)
    except CannotSee:
        if os.path.exists(a.png):
            os.remove(a.png)
        raise
    for s in seen["sent"]:
        print(f"보내려던 것 (실행하지 않음): {s}")
    broken = errors(seen)
    if seen["bad"] and not broken:
        os.remove(a.png)
        raise CannotSee(seen["bad"])
    print(f"찍음: {a.png}")
    return 1 if broken else 0


def compare(browser, a):
    repo = read_repo(a.repo)
    with ThreadPoolExecutor(2) as pool:
        old, new = pool.map(lambda b: show(browser, b, repo, {"kind": "compare"}), (a.old, a.new))
    broken = [errors(old, " (이전)"), errors(new, " (이후)")]
    for seen in (old, new):
        if seen["bad"] and not any(broken):
            raise CannotSee(seen["bad"])
    x, y = old["screens"], new["screens"]
    names = list(dict.fromkeys([*x, *y]))
    changed = [n for n in names if x.get(n) != y.get(n)]
    for f in os.listdir(a.out) if a.out and os.path.isdir(a.out) else ():
        if re.fullmatch(r"\d{3}-.*\.(old|new)\.html", f):  # 지난 실행이 쓴 것
            os.remove(os.path.join(a.out, f))
    for i, n in enumerate(changed, 1):
        p, q = x.get(n), y.get(n)
        print(f"다름: {n}" + (" (이전에만 있음)" if q is None else " (이후에만 있음)" if p is None else ""))
        if p is not None and q is not None:
            at = next((k for k, (c, d) in enumerate(zip(p, q)) if c != d), min(len(p), len(q)))
            for word, text in (("이전", p), ("이후", q)):
                print(f"  {word}: …{' '.join(text[max(0, at - 60):at + 60].split())}…")
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            for word, text in (("old", p), ("new", q)):
                if text is not None:
                    Path(a.out, f"{i:03}-{re.sub(r'[^0-9A-Za-z가-힣.-]+', '_', n)}.{word}.html").write_text(text, encoding="utf-8")
    kinds = {}
    for n in names:
        kinds[n.split("/")[0]] = kinds.get(n.split("/")[0], 0) + 1
    print(f"비교한 화면 {len(names)}개 ({', '.join(f'{k} {v}' for k, v in kinds.items())}), 다름 {len(changed)}개")
    return 1 if changed or any(broken) else 0


def main(argv):
    p = argparse.ArgumentParser(prog="board_view.py", description="보드 화면을 찍거나 고치기 전후를 비교한다")
    sub = p.add_subparsers(dest="what", required=True)
    s = sub.add_parser("shot")
    s.add_argument("repo")
    s.add_argument("png")
    s.add_argument("--tab", default="")
    s.add_argument("--card", default="")
    s.add_argument("--press", action="append", default=[])
    s.add_argument("--scroll", type=int, default=0)
    s.add_argument("--size", default="1400x900")
    s.add_argument("--board", default=BOARD)
    c = sub.add_parser("compare")
    for name in ("repo", "old", "new"):
        c.add_argument(name)
    c.add_argument("--out", default="")
    a = p.parse_args(argv)
    try:
        if a.what == "shot":
            a.size = parse_size(a.size)
            if not a.size:
                raise CannotSee("--size는 1400x900처럼 씁니다.")
        browser = find_browser()
        if not browser:
            raise CannotSee("Edge, Chrome, Chromium을 찾지 못했습니다. 환경 변수 DOCKET_BROWSER에 브라우저 경로를 적을 수 있습니다.")
        return (shot if a.what == "shot" else compare)(browser, a)
    except CannotSee as e:
        print(f"확인하지 못함: {e}", file=sys.stderr)
        return 2
    except OSError as e:  # 1은 다름이나 화면의 오류라는 뜻이라 쓰지 않는다
        print(f"확인하지 못함: 파일을 읽거나 쓰지 못했습니다. {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
