"""LD 훅 세 개. ld.sh가 docs/.ld.json이 있는 저장소에서만 부른다.

  session-start  docs/STATUS.md를 AI 컨텍스트로 넘긴다 (1층 읽기).
  guard-secrets  .env, 키·인증서 파일 편집을 막는다 (종료 코드 2).
  doc-missing    작업(T-) 커밋에 코드만 있고 문서나 일지가 없으면 경고만 한다.

입력은 표준 입력의 훅 JSON, 출력은 Claude Code 훅 형식. 표준 라이브러리만 쓴다.
"""
import json
import os
import re
import subprocess
import sys

STATUS_MAX_LINES = 120

SECRET_NAMES = {
    ".env", ".netrc", ".pgpass", "credentials.json",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
}
SECRET_EXTS = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".crt", ".cer"}
ENV_EXAMPLES = {"example", "sample", "template", "dist"}


def read_input():
    try:
        return json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def project_root(data):
    return os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()


def load_marker(root):
    try:
        with open(os.path.join(root, "docs", ".ld.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def out(text):
    sys.stdout.buffer.write(text.encode("utf-8"))


# ---------------------------------------------------------------- session-start

def session_start(data):
    root = project_root(data)
    path = os.path.join(root, "docs", "STATUS.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        out("LD 프로젝트입니다 (docs/.ld.json). docs/STATUS.md가 없습니다. `/ld:status`로 확인하세요.\n")
        return 0
    cut = len(lines) > STATUS_MAX_LINES
    body = "\n".join(lines[:STATUS_MAX_LINES])
    note = f"\n(… {len(lines) - STATUS_MAX_LINES}줄 생략, 전체는 docs/STATUS.md)" if cut else ""
    out(
        "LD 프로젝트입니다 (docs/.ld.json). 지금 상태(docs/STATUS.md, 1층 읽기):\n\n"
        f"{body}{note}\n\n"
        "작업은 `/ld:next`, 현황 점검은 `/ld:status`. 문서 규칙은 LD 플러그인의 reference/conventions.md.\n"
    )
    return 0


# ---------------------------------------------------------------- guard-secrets

def secret_reason(path):
    name = os.path.basename(path.replace("\\", "/")).lower()
    parts = [p.lower() for p in re.split(r"[\\/]+", path)]
    if name in SECRET_NAMES:
        return name
    if name.startswith(".env.") and name.split(".")[-1] not in ENV_EXAMPLES:
        return name
    if os.path.splitext(name)[1] in SECRET_EXTS:
        return name
    if ".ssh" in parts[:-1]:
        return ".ssh/" + name
    return None


def guard_secrets(data):
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    if not path:
        return 0
    what = secret_reason(path)
    if not what:
        return 0
    sys.stderr.buffer.write(
        (
            f"LD: 비밀 정보 파일({what})은 편집하지 않습니다. "
            "값은 사용자가 직접 넣게 하고, 필요한 항목은 예시 파일(예: .env.example)에 이름만 적으세요.\n"
        ).encode("utf-8")
    )
    return 2


# ---------------------------------------------------------------- doc-missing

COMMIT_RE = re.compile(r"\bgit\b(?:\s+-[cC]\s+\S+)*\s+commit\b")


def option_on(name, default=True):
    v = os.environ.get("CLAUDE_PLUGIN_OPTION_" + name.upper())
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() not in ("false", "0", "no", "off")


def git_lines(root, *args):
    try:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace").splitlines()


def changed_files(root, cmd):
    files = set(git_lines(root, "diff", "--cached", "--name-only") or [])
    # 같은 명령 안의 `git add …`나 `commit -a`는 아직 스테이징 전이라 작업 트리 변경까지 본다.
    if re.search(r"\bgit\b[^;&|\n]*\sadd\b", cmd) or re.search(r"\scommit\b[^;&|\n]*\s(-a\w*|--all)\b", cmd):
        for line in git_lines(root, "status", "--porcelain", "--untracked-files=all") or []:
            p = line[3:]
            if " -> " in p:
                p = p.split(" -> ", 1)[1]
            files.add(p.strip().strip('"'))
    return {f.replace("\\", "/") for f in files if f}


def doc_dirs(marker):
    dirs = {"docs/"}
    for v in (marker.get("paths") or {}).values():
        if isinstance(v, str) and v:
            v = v.replace("\\", "/")
            dirs.add(v if v.endswith("/") else os.path.dirname(v) + "/")
    return {d for d in dirs if d != "/"}


def doc_missing(data):
    if not option_on("docMissingWarning"):
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not COMMIT_RE.search(cmd) or "--amend" in cmd:
        return 0
    root = project_root(data)
    marker = load_marker(root)
    prefix = marker.get("taskPrefix") or "T-"
    m = re.search(r"(?<![A-Za-z0-9])" + re.escape(prefix) + r"\d{3,}", cmd)
    if not m:
        return 0  # 작업 커밋이 아님 (DOC: 등)
    tid = m.group(0)
    files = changed_files(root, cmd)
    if not files:
        return 0
    dirs = doc_dirs(marker)
    log_dir = ((marker.get("paths") or {}).get("log") or "docs/log/").replace("\\", "/")
    docs = {f for f in files if f == "CLAUDE.md" or any(f.startswith(d) for d in dirs)}
    code = files - docs
    if not code:
        return 0
    logs = {f for f in docs if f.startswith(log_dir)}
    if not docs:
        what = "문서와 일지(docs/log/)가 없습니다"
    elif not logs:
        what = "일지(docs/log/)가 없습니다"
    else:
        return 0
    msg = (
        f"LD 경고: {tid} 커밋에 코드만 있고 {what}. 작업 하나 = 커밋 하나 = 일지 항목 하나입니다. "
        "일지, 작업 카드 상태, docs/STATUS.md를 함께 넣었는지 확인하세요. (경고만 하며 커밋은 막지 않습니다)"
    )
    out(json.dumps({
        "systemMessage": msg,
        "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg},
    }, ensure_ascii=False))
    return 0


def main(argv):
    hooks = {"session-start": session_start, "guard-secrets": guard_secrets, "doc-missing": doc_missing}
    if len(argv) < 2 or argv[1] not in hooks:
        sys.stderr.write("usage: ld_hooks.py <" + "|".join(hooks) + ">\n")
        return 0  # 훅 설정 실수로 작업을 막지 않는다
    return hooks[argv[1]](read_input())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
