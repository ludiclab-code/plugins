"""Docket 훅. docket.sh가 docs/.docket.json이 있는 저장소에서만 부른다.

  session-start  docs/STATUS.md를 AI 컨텍스트로 넘긴다 (1층 읽기).
  guard-secrets  .env, 키·인증서 파일 편집을 막는다 (종료 코드 2).
  commit-start   커밋하는 명령을 실행하기 전에 지금의 커밋을 적어 둔다.
  doc-missing    그 명령이 끝난 뒤, 새로 생긴 작업(T-) 커밋에 코드만 있고 문서나 일지가 없으면 경고만 한다.

입력은 표준 입력의 훅 JSON, 출력은 Claude Code 훅 형식. 표준 라이브러리만 쓴다.
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_files import NotUtf8, read_text  # noqa: E402
from docket_paths import Layout, load_marker, marker_path, marker_problems  # noqa: E402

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
MARK_SECONDS = 3 * 3600  # 권한을 묻는 동안 기다리는 시간까지 넉넉히
DOC_COMMIT_RE = re.compile(r"(?:[^\s:]+:\s*)*DOC\s*:")  # `DOC: 요약`, 저장소의 접두어가 붙은 `docket: DOC: 요약`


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


def commit_marks():
    """커밋하는 명령마다 표시를 두는 폴더 (이 PC의 플러그인 자료). docket.sh도 이 이름을 본다."""
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    return os.path.join(data, "commits") if data else None


def mark_path(data):
    name = re.sub(r"[^\w-]", "_", str(data.get("tool_use_id") or data.get("session_id") or "one"), flags=re.ASCII)
    return os.path.join(commit_marks(), name)


def clear_marks():
    """거절하거나 도중에 멈춘 명령이 남긴 표시를 지운다. 남아 있으면 명령이 끝날 때마다 Python이 뜬다."""
    try:
        old = [e.path for e in os.scandir(commit_marks()) if time.time() - e.stat().st_mtime > MARK_SECONDS]
    except OSError:
        return
    for path in old:
        try:
            os.remove(path)
        except OSError:
            pass


def head_log(root):
    """HEAD가 움직인 기록 파일(git reflog). 첫 커밋 전에는 아직 없는 경로이고, git이 답하지 않으면 None."""
    path = git_lines(root, "rev-parse", "--git-path", "logs/HEAD")
    return os.path.join(root, path[0]) if path else None


def commit_start(data):
    """커밋하는 명령이면 HEAD 기록이 지금 어디까지인지 적어 둔다. 명령이 끝나면 doc_missing이 그 뒤를 본다."""
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not option_on("docMissingWarning") or not commit_marks() or not COMMIT_RE.search(cmd) or "--amend" in cmd:
        return 0
    path = head_log(project_root(data))
    if not path:
        return 0
    try:
        size = os.path.getsize(path) if os.path.exists(path) else 0
        os.makedirs(commit_marks(), exist_ok=True)
        with open(mark_path(data), "w", encoding="utf-8") as f:
            f.write(str(size))
    except OSError:
        pass
    clear_marks()
    return 0


def new_commits(root, size):
    """HEAD 기록의 size 뒤에 적힌, 이 저장소에서 `git commit`으로 만든 커밋. 받아 오거나 합친 것과 되돌려 버린 것은 뺀다."""
    try:
        with open(head_log(root) or "", "rb") as f:
            f.seek(size)
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    made = [m.group(1) for m in (re.match(r"[0-9a-f]+ ([0-9a-f]+) [^\t]*\tcommit(?: \(initial\))?:", x) for x in lines) if m]
    return [c for c in made if git_lines(root, "branch", "-a", "--contains", c) != []]


def commit_problem(root, lay, commit):
    """작업 커밋에 코드만 있고 문서나 일지가 없으면 알릴 글."""
    message = git_lines(root, "log", "-1", "--no-show-signature", "--format=%B", commit) or [""]
    m = lay.task_re.search("\n".join(message))
    doc = DOC_COMMIT_RE.match(message[0])
    if not m or doc and not lay.task_re.search(doc.group(0)):  # `T-002: DOC: …`는 작업 커밋
        return None
    names = git_lines(root, "diff-tree", "--root", "-r", "-z", "--no-commit-id", "--name-only", commit) or [""]
    files = {f for f in "\n".join(names).split("\0") if f}
    log_dir = lay.dir_of("log")
    docs = {f for f in files if lay.is_doc(f)}
    if not files - docs or any(f.startswith(log_dir) for f in docs):
        return None
    what = f"일지({log_dir})가 없습니다" if docs else f"문서와 일지({log_dir})가 없습니다"
    return (
        f"Docket 경고: {m.group(0)} 커밋({commit[:7]})에 코드만 있고 {what}. 작업 하나 = 커밋 하나 = 일지 항목 하나입니다. "
        f"일지, 작업 카드 상태, {lay.paths['status']} 중 빠진 것을 새 커밋(`{m.group(0)}: 빠진 일지`)으로 더하세요. "
        "커밋 승인 규칙은 그대로이고, 이미 한 커밋은 고치지 않습니다."
    )


def doc_missing(data):
    """명령이 끝난 뒤, 그 명령이 만든 커밋을 본다. 명령이 실패로 끝났어도(예: 뒤의 푸시) 커밋이 생겼으면 본다."""
    if not commit_marks():
        return 0
    try:
        with open(mark_path(data), encoding="utf-8") as f:
            size = int(f.read())
        os.remove(mark_path(data))
    except (OSError, ValueError):
        clear_marks()
        return 0
    root = project_root(data)
    lay = Layout(load_marker(root))
    msg = "\n".join(filter(None, (commit_problem(root, lay, c) for c in new_commits(root, size))))
    if msg:
        out(json.dumps({
            "systemMessage": msg,
            "hookSpecificOutput": {"hookEventName": data.get("hook_event_name") or "PostToolUse", "additionalContext": msg},
        }, ensure_ascii=False))
    return 0


def main(argv):
    hooks = {"session-start": session_start, "guard-secrets": guard_secrets, "commit-start": commit_start, "doc-missing": doc_missing}
    if len(argv) < 2 or argv[1] not in hooks:
        sys.stderr.write("usage: docket_hooks.py <" + "|".join(hooks) + ">\n")
        return 0  # 훅 설정 실수로 작업을 막지 않는다
    return hooks[argv[1]](read_input())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
