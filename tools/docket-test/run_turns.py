"""Docket 스킬 무인 시험: 대본의 사용자 메시지를 한 턴씩 `claude -p --resume`으로 보낸다.

사용법:
  python tools/docket-test/run_turns.py <대본.txt> <연습 저장소> <결과.txt> [--claude <claude 경로>] [--resume <세션 ID>] [--artifacts none|empty|board]

  --artifacts: 계정의 진짜 아티팩트 대신 가짜를 쓴다(fake_artifacts.py). none은 아티팩트 도구가 없는 세션, empty는 만든 것이 없는 계정, board는 옛 Docket 보드가 있는 계정이다.
  받은 요청은 결과 파일 옆의 <결과.txt>.calls에 적힌다.

대본 형식: 사용자 메시지 하나가 한 줄. 빈 줄과 '#'로 시작하는 줄은 건너뛴다.
  `@until <문구> @send <메시지>`: 직전 답에 <문구>가 나올 때까지 <메시지>를 되풀이해 보낸다 (최대 15턴).
  질문 수가 정해지지 않은 인터뷰를 "추천대로" 답하며 승인 질문까지 넘길 때 쓴다.
턴마다 Claude의 답과 `git status --short`를 결과 파일에 적는다. 마지막 세션 ID를 출력한다.
"""
import re
import argparse, json, os, shutil, subprocess, sys

PLUGIN_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "plugins", "docket"))
TOOLS = "Read,Write,Edit,Glob,Grep,Bash(git *),Bash(sh *),Bash(ls *),Bash(mkdir *),PowerShell(git *)"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script"); ap.add_argument("sandbox"); ap.add_argument("out")
    ap.add_argument("--claude", default=shutil.which("claude") or os.path.expanduser("~/.local/bin/claude.exe"))
    ap.add_argument("--resume", default=None)
    ap.add_argument("--tools", default=TOOLS, help="허용 도구 목록 (기본: 문서 작업용)")
    ap.add_argument("--artifacts", choices=["none", "empty", "board"])
    a = ap.parse_args()
    with open(a.script, encoding="utf-8") as f:
        msgs = [l.rstrip("\n") for l in f if l.strip() and not l.startswith("#")]
    extra, tools = [], a.tools
    if a.artifacts:
        calls = os.path.abspath(a.out) + ".calls"
        if not a.resume and os.path.exists(calls):
            os.remove(calls)
        fake = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_artifacts.py")
        servers = {} if a.artifacts == "none" else {"claude-artifacts": {"command": sys.executable, "args": [fake, a.artifacts, calls]}}
        extra = ["--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": servers})]
        tools += ",mcp__claude-artifacts"
    sid = a.resume
    last = ""
    i = 0
    def send(m, log):
        nonlocal sid, last, i
        cmd = [a.claude, "-p", m, "--plugin-dir", PLUGIN_DIR, "--output-format", "json",
               "--permission-mode", "acceptEdits", "--allowedTools", tools] + extra
        if sid:
            cmd += ["--resume", sid]
        r = subprocess.run(cmd, cwd=a.sandbox, capture_output=True, text=True, encoding="utf-8")
        try:
            d = json.loads(r.stdout)
        except ValueError:
            log.write(f"[{i}] 출력 해석 실패 rc={r.returncode}\n{r.stdout[:500]}\n{r.stderr[:500]}\n")
            return False
        sid = d.get("session_id", sid)
        last = d.get("result") or ""
        log.write(f"\n===== [{i}] USER: {m}\n--- ASSISTANT (turns={d.get('num_turns')}, err={d.get('is_error')}):\n{last}\n")
        st = subprocess.run(["git", "status", "--short"], cwd=a.sandbox, capture_output=True, text=True).stdout.strip()
        log.write(f"--- files: {st or '(none)'}\n")
        log.flush()
        i += 1
        return True
    def norm(t):
        # "커밋을 할까요"·"커밋을 만들까요"도 "커밋할까요"와 같게 본다: 공백, 조사, 동사 차이를 무시한다.
        t = re.sub(r"\s+", "", t)
        t = re.sub(r"커밋[^.?!]{0,8}?까요", "커밋할까요", t)  # "커밋을 만들까요", "커밋을 해도 될까요"
        return re.sub(r"[을를]할까요", "할까요", t)

    with open(a.out, "w", encoding="utf-8") as log:
        for m in msgs:
            if m.startswith("@until "):
                trigger, _, reply = m[len("@until "):].partition(" @send ")
                for _ in range(15):
                    if norm(trigger) in norm(last):
                        break
                    if not send(reply.strip(), log):
                        return 1
                else:
                    log.write(f"[{i}] '{trigger.strip()}'가 15턴 안에 나오지 않음\n")
                    return 1
            elif not send(m, log):
                return 1
    print(sid)
    return 0

if __name__ == "__main__":
    sys.exit(main())
