"""저장소의 파일 다루기: 글을 읽고, 안전하게 쓰고, 옮기고 되돌리고, git을 부르고, 명령이 저장소를 여는 절차 (ADR-0003).

여러 스크립트가 함께 쓴다. docket_paths.py를 쓰며, docket_paths.py와 docket_format.py는 이 모듈을 쓰지 않는다. 표준 라이브러리만 쓴다.
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_paths import Layout, load_marker, marker_path, marker_problems, MARKERS  # noqa: E402


class NotUtf8(Exception):
    """UTF-8로 읽을 수 없는 문서. str()은 저장소 기준 경로."""


def read_text(root, rel, newline=None):
    """저장소의 글. UTF-8이 아니면 NotUtf8. 줄 끝을 그대로 두려면 newline=""."""
    try:
        with open(os.path.join(root, rel), encoding="utf-8", newline=newline) as f:
            return f.read()
    except UnicodeDecodeError:
        raise NotUtf8(rel) from None


def stop_not_utf8(error, name):
    """고치는 명령이 UTF-8이 아닌 문서를 만났을 때 이유를 알리고 돌려줄 종료 코드. 쓰기 전에 모두 읽는 명령만 쓴다."""
    print(f"{name}: {error} 파일이 UTF-8이 아니어서 멈췄습니다. 아무것도 바꾸지 않았습니다. 편집기에서 UTF-8로 다시 저장한 뒤 다시 하세요.", file=sys.stderr)
    return 1


class CannotWrite(Exception):
    """쓸 수 없는 문서. str()은 사용자에게 보일 이유, left는 되돌리지 못한 문서."""

    def __init__(self, reason, left=()):
        super().__init__(reason)
        self.left = list(left)


TEMP = ".docket-tmp"  # write_files가 쓰는 임시 파일의 끝 이름


def write_files(root, new):
    """{저장소 기준 경로: 새 바이트}를 모두 쓰거나 아무것도 바꾸지 않는다. 있는 파일만 고친다.

    새 글을 옆의 임시 파일에 다 쓴 뒤 하나씩 바꿔 끼우고, 실패하면 되돌린 뒤 CannotWrite."""
    todo = []  # (문서, 실제 파일, 옛 바이트, 새 바이트)
    # 링크로 둔 문서는 링크를 남기고 원본을 고친다. 두 이름이 한 파일이면 뒤의 글을 한 번만 쓴다
    for path, (rel, data) in {os.path.realpath(os.path.join(root, rel)): (rel, data) for rel, data in new.items()}.items():
        with open(path, "rb") as f:
            old = f.read()
        if data != old:
            todo.append((rel, path, old, data))
    for rel, path, _, _ in todo:
        # 바꿔 끼우기는 읽기 전용 파일도 덮을 수 있는 OS가 있어 먼저 본다
        if not os.stat(path).st_mode & 0o222 or not os.access(path, os.W_OK):
            raise CannotWrite(f"{rel} 파일에 쓸 수 없어 멈췄습니다 (읽기 전용). 아무것도 바꾸지 않았습니다.")
    done = []
    try:
        for rel, path, _, data in todo:
            put_temp(path, data)
        for rel, path, old, _ in todo:
            os.replace(path + TEMP, path)
            done.append((rel, path, old))
    except OSError as e:
        left = [r for r, p, old in done if not put_back(p, old)]
        raise CannotWrite(f"{rel} 파일에 쓸 수 없어 멈췄습니다 ({e.strerror or e}). " + (
            f"되돌리지 못한 파일: {', '.join(left)}. git diff로 확인하세요." if left else "아무것도 바꾸지 않았습니다."), left) from None
    finally:
        for _, path, _, _ in todo:
            try:
                os.remove(path + TEMP)
            except OSError:
                pass  # 바꿔 끼운 것은 이미 없다


def put_temp(path, data):
    with open(path + TEMP, "wb") as f:
        f.write(data)
    shutil.copymode(path, path + TEMP)


def put_back(path, data):
    """바꿔 끼운 파일을 옛 글로 되돌린다. 되돌렸으면 True."""
    try:
        put_temp(path, data)
        os.replace(path + TEMP, path)
        return True
    except OSError:
        try:
            os.remove(path + TEMP)
        except OSError:
            pass
        return False


def move_files(root, moves, new):
    """있는 글 new({경로: 새 바이트})를 쓰고 파일을 moves({옛 경로: 새 경로})대로 옮긴다. 실패하면 모두 되돌린 뒤 CannotWrite. git이 무시하는 파일도 옮기므로 git에 맡기지 않는다."""
    old = {}
    for f in new:
        with open(os.path.join(root, f), "rb") as h:
            old[f] = h.read()
    write_files(root, new)
    moved, made = [], []  # 옮긴 것, 새로 만든 폴더
    try:
        for a, b in moves.items():
            d = os.path.dirname(os.path.join(root, b))
            while not os.path.isdir(d):
                made.append(d)
                d = os.path.dirname(d)
            os.makedirs(os.path.dirname(os.path.join(root, b)), exist_ok=True)
            src, dst = os.path.join(root, a), os.path.join(root, b)
            if os.path.lexists(dst) and not os.path.samefile(src, dst):  # 이름의 대소문자만 바꾸는 것은 된다
                raise FileExistsError(17, f"{b}에 다른 파일이 있음")
            os.rename(src, dst)
            moved.append((a, b))
    except OSError as e:
        left = []
        for x, y in reversed(moved):
            try:
                os.rename(os.path.join(root, y), os.path.join(root, x))
            except OSError:
                left.append(y)
        for d in sorted(made, key=len, reverse=True):
            try:
                os.rmdir(d)
            except OSError:
                pass
        for f, data in old.items():  # 옮긴 자리에 남은 파일은 새 글이 그 자리와 맞으므로 둔다
            path = os.path.realpath(os.path.join(root, f))
            if data != new[f] and os.path.exists(path) and not put_back(path, data):
                left.append(f)
        raise CannotWrite(f"{a} 파일을 옮길 수 없어 멈췄습니다 ({e.strerror or e}). " + (
            f"되돌리지 못한 파일: {', '.join(left)}. git status로 확인하세요." if left else "아무것도 바꾸지 않았습니다."), left) from None


def doc_files(root, lay):
    """문서 폴더의 모든 파일 (저장소 기준 경로)."""
    out = set()
    for d in lay.doc_dirs():
        for dp, _, names in os.walk(os.path.join(root, d)):
            out.update(os.path.relpath(os.path.join(dp, n), root).replace("\\", "/") for n in names)
    return sorted(out)


def remove_empty(root, moves):
    """파일을 옮긴 뒤 비게 된 폴더를 지운다. 무엇이든 남아 있는 폴더는 지워지지 않는다."""
    dirs = set()
    for f in moves:
        while os.path.dirname(f):
            f = os.path.dirname(f)
            dirs.add(f)
    for d in sorted(dirs, key=len, reverse=True):
        try:
            os.rmdir(os.path.join(root, d))
        except OSError:
            pass


def top_docs(root, docs):
    """링크를 함께 고칠 루트의 CLAUDE.md와 README.md. docs에 든 문서의 링크(symlink)이면 한 번만 고치도록 뺀다."""
    real = {os.path.realpath(os.path.join(root, f)) for f in docs}
    return [f for f in ("CLAUDE.md", "README.md") if os.path.isfile(os.path.join(root, f)) and os.path.realpath(os.path.join(root, f)) not in real]


def git(root, *args):
    """(종료 코드, 출력, 오류 글). git을 실행하지 못하면 예외를 내지 않고 127로 답한다."""
    try:
        r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        return 127, "", f"git을 실행하지 못함: {e.strerror}"
    return r.returncode, r.stdout, r.stderr


def no_repo(root):
    """git으로 다룰 수 없는 까닭. 다룰 수 있으면 빈 글."""
    if not git(root, "rev-parse", "--git-dir")[0]:
        return ""
    if git(root, "--version")[0]:  # 개발자 도구가 없는 맥처럼, 실행은 되지만 늘 실패하는 git도 있다
        return "git을 실행하지 못함 (설치했는지, PATH에 있는지 확인할 것)"
    return "git 저장소가 아님"


def default_root():
    """명령에 폴더를 주지 않았을 때 볼 저장소."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or "."


def take_root(args):
    """인자 목록에서 `--root <폴더>`를 빼고 그 폴더를 준다. 없으면 default_root(), 폴더를 빠뜨렸으면 None (사용법을 알릴 것)."""
    if "--root" not in args:
        return default_root()
    i = args.index("--root")
    if i + 1 >= len(args):
        return None
    root = args[i + 1]
    del args[i:i + 2]
    return root


def open_repo(root, name, to_stdout=False):
    """명령이 저장소를 여는 절차: (절대 경로, Layout, 종료 코드). 종료 코드가 0이 아니면 이유를 알렸으니 그대로 끝낸다.

    저장소가 아니면 2, 문서 위치나 작업 ID를 알 수 없는 설정값이 있으면 1. to_stdout은 저장소가 아니라는 말을 결과로 내는 명령(precheck, relocate)이 쓴다.
    """
    root = os.path.abspath(root)
    if not marker_path(root):
        if to_stdout:
            print(f"Docket 저장소가 아닙니다 (docs/.docket.json 없음): {root}")
        else:
            print(f"{name}: Docket 저장소가 아닙니다 (docs/.docket.json 없음).", file=sys.stderr)
        return root, None, 2
    if report_problems(root, name):
        return root, None, 1
    return root, Layout(load_marker(root)), 0


def report_problems(root, name):
    """잘못된 값을 stderr에 알린다. 문서 위치나 작업 ID를 알 수 없으면 True: 명령은 엉뚱한 곳에 쓰지 않도록 멈춘다."""
    probs, notes = marker_problems(root)
    rel = "docs/" + os.path.basename(marker_path(root) or MARKERS[0])
    for title, items in ((f"{rel}에 잘못된 값이 있어 멈췄습니다. 아무것도 바꾸지 않았습니다.", probs),
                         (f"{rel}의 잘못된 값은 기본값으로 읽었습니다.", notes)):
        if items:
            print(f"{name}: {title}", file=sys.stderr)
            for x in items:
                print("- " + x, file=sys.stderr)
    return bool(probs)
