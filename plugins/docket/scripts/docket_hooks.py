"""Docket 훅 세 개. docket.sh가 docs/.docket.json이 있는 저장소에서만 부른다.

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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_paths import Layout, load_marker, marker_path, marker_problems, NotUtf8, read_text  # noqa: E402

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


def out(text):
    sys.stdout.buffer.write(text.encode("utf-8"))


# ---------------------------------------------------------------- session-start

def session_start(data):
    root = project_root(data)
    status = Layout(load_marker(root)).paths["status"]
    stops, notes = marker_problems(root)
    bad = (f"표시 파일(docs/{os.path.basename(marker_path(root) or '.docket.json')})의 잘못된 값을 기본값으로 읽었다"
           + (" (고치기 전에는 docket.sh 명령이 멈춘다)" if stops else "") + ": " + "; ".join(stops + notes) + "\n") if stops or notes else ""
    try:
        lines = read_text(root, status).splitlines()
    except NotUtf8:
        out(f"Docket 프로젝트입니다 (docs/.docket.json). {status} 파일이 UTF-8이 아니어서 읽지 못했습니다. "
            f"사용자에게 알리고, UTF-8로 다시 저장할 때까지 이 파일을 고치지 마세요.\n{bad}")
        return 0
    except OSError:
        out(f"Docket 프로젝트입니다 (docs/.docket.json). {status}가 없습니다. `/docket:status`로 확인하세요.\n{bad}")
        return 0
    cut = len(lines) > STATUS_MAX_LINES
    old = os.path.basename(marker_path(root) or "") == ".ld.json"
    legacy = ("이 저장소는 플러그인의 옛 이름(LD)으로 만들어졌다. 문서의 `/ld:…`는 `/docket:…`, `.ld.json`은 `.docket.json`으로 읽는다. "
              "이름을 옮기려면 `/docket:adopt` (작업 사이에).\n") if old else ""
    body = "\n".join(lines[:STATUS_MAX_LINES])
    note = f"\n(… {len(lines) - STATUS_MAX_LINES}줄 생략, 전체는 {status})" if cut else ""
    out(
        f"Docket 프로젝트입니다 (docs/.docket.json). 지금 상태({status}, 1층 읽기):\n\n"
        f"{body}{note}\n\n"
        "작업은 `/docket:next`, 현황 점검은 `/docket:status`. 문서 규칙은 Docket 플러그인의 reference/conventions.md.\n"
        f"{legacy}{bad}"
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
            f"Docket: 비밀 정보 파일({what})은 편집하지 않습니다. "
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


def doc_missing(data):
    if not option_on("docMissingWarning"):
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not COMMIT_RE.search(cmd) or "--amend" in cmd:
        return 0
    root = project_root(data)
    lay = Layout(load_marker(root))
    m = lay.task_re.search(cmd)
    if not m:
        return 0  # 작업 커밋이 아님 (DOC: 등)
    tid = m.group(0)
    files = changed_files(root, cmd)
    if not files:
        return 0
    log_dir = lay.dir_of("log")
    docs = {f for f in files if lay.is_doc(f)}
    code = files - docs
    if not code:
        return 0
    logs = {f for f in docs if f.startswith(log_dir)}
    if not docs:
        what = f"문서와 일지({log_dir})가 없습니다"
    elif not logs:
        what = f"일지({log_dir})가 없습니다"
    else:
        return 0
    msg = (
        f"Docket 경고: {tid} 커밋에 코드만 있고 {what}. 작업 하나 = 커밋 하나 = 일지 항목 하나입니다. "
        f"일지, 작업 카드 상태, {lay.paths['status']}를 함께 넣었는지 확인하세요. (경고만 하며 커밋은 막지 않습니다)"
    )
    out(json.dumps({
        "systemMessage": msg,
        "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg},
    }, ensure_ascii=False))
    return 0


def main(argv):
    hooks = {"session-start": session_start, "guard-secrets": guard_secrets, "doc-missing": doc_missing}
    if len(argv) < 2 or argv[1] not in hooks:
        sys.stderr.write("usage: docket_hooks.py <" + "|".join(hooks) + ">\n")
        return 0  # 훅 설정 실수로 작업을 막지 않는다
    return hooks[argv[1]](read_input())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
