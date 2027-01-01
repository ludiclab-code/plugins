"""Docket 문서 위치와 작업 ID 규칙: docs/.docket.json을 읽어 기본값과 합친다. 저장소의 글을 읽고 안전하게 쓰는 함수도 여기에 있다.

docket_hooks.py, docket_precheck.py, docket_card.py, docket_job.py, docket_relocate.py, docket_rev.py가 함께 쓴다. 경로는 모두 저장소 기준 상대 경로이며
`/`로 쓴다. 문서 안의 형식은 docket_format.py가 읽는다. 표준 라이브러리만 쓴다.

.docket.json에서 읽는 값 (conventions §2):
  paths        문서 종류 → 위치. 없으면 기본 위치.
               phases  단계 파일 glob 목록 (기본 ["docs/plan/phase-*.md"]).
                       단계 파일 옆 같은 이름의 폴더에 카드 파일을 둔다
                       (docs/plan/phase-1.md → docs/plan/phase-1/T-001.md)
               records 기록 전용 문서·폴더 목록 (머리말·줄 수 검사 없음, 정의는 보관처럼 셈)
  taskPrefix   작업 ID 접두어 (기본 "T-")
  taskPattern  작업 ID 정규식 (선택. 없으면 접두어 + 숫자 3자리 이상 + 나눈 글자)
  limits       권하는 때와 크기의 기준 숫자 (이름과 기본값은 conventions §2). 숫자가 아니면 알리고 기본값을 쓴다
"""
import fnmatch
import json
import os
import re
import shutil
import sys

DEFAULTS = {
    "overview": "docs/overview.md",
    "prd": "docs/prd.md",
    "techStack": "docs/tech-stack.md",
    "spec": "docs/spec/",
    "decisions": "docs/decisions/",
    "interview": "docs/interview/",
    "plan": "docs/plan/",
    "log": "docs/log/",
    "checklist": "docs/checklist.md",
    "reviewGuide": "docs/review-guide.md",
    "status": "docs/STATUS.md",
    "archive": "docs/archive/",
    "feedback": "docs/feedback/",
    "ui": "docs/ui/",
}


# 표시 파일. 0.3.2까지의 이름(ld)으로 만든 저장소는 .ld.json을 그대로 읽는다. 둘 다 있으면 앞의 것.
MARKERS = (".docket.json", ".ld.json")


def marker_path(root):
    """표시 파일 경로. 없으면 None."""
    for name in MARKERS:
        p = os.path.join(root, "docs", name)
        if os.path.isfile(p):
            return p
    return None


def _read_marker(root):
    """(표시 파일의 값, 읽을 수 없는 이유 또는 None)."""
    path = marker_path(root)
    if not path:
        return {}, None
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return {}, f"파일 전체: JSON으로 읽을 수 없음 ({e})"
    if not isinstance(data, dict):
        return {}, "파일 전체: { }로 묶인 객체가 아님"
    return data, None


def load_marker(root):
    return _read_marker(root)[0]


def marker_problems(root):
    """표시 파일의 잘못된 값: (명령이 멈춰야 하는 것, 기본값으로 읽고 알리기만 할 것). 각각 ["taskPattern: 이유", ...]."""
    data, broken = _read_marker(root)
    lay = Layout(data)
    return ([broken] if broken else []) + lay.problems, lay.notes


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


def _norm(p):
    p = p.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def _as_list(v):
    if isinstance(v, str):
        return [v] if v.strip() else []
    if isinstance(v, list):
        return [x for x in v if isinstance(x, str) and x.strip()]
    return []

PLAN_DOCS = ("roadmap.md", "backlog.md", "debt.md")  # 계획 폴더에 단계 파일과 함께 있는 문서 (conventions §2)


class Layout:
    """표시 파일의 값과 기본값을 합친 것. 잘못된 값은 기본값으로 두고 problems(명령이 멈출 것)나 notes(알리기만 할 것)에 적는다."""

    def __init__(self, marker):
        self.problems, self.notes = [], []
        paths = marker.get("paths") or {}
        if not isinstance(paths, dict):
            self.problems.append("paths: { }로 묶인 객체가 아님")
            paths = {}
        for k, v in paths.items():
            if v is None or isinstance(v, str):
                continue
            if k in DEFAULTS:
                self.notes.append(f"paths.{k}: 글자가 아님")
            elif k in ("phases", "records") and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                self.notes.append(f"paths.{k}: 글자 목록이 아님")
        self.limits = marker.get("limits") or {}
        if not isinstance(self.limits, dict):
            self.notes.append("limits: { }로 묶인 객체가 아님")
            self.limits = {}
        self.doc_lines = self._limit("docLines", 300)
        self.pending_verify = self._limit("pendingVerify", 5)
        self.changelog_rows = self._limit("changelogRows", 5)
        self.paths = {}
        for k, d in DEFAULTS.items():
            v = paths.get(k)
            self.paths[k] = _norm(v) if isinstance(v, str) and v.strip() else d
        plan = self.paths["plan"]
        plan = plan if plan.endswith("/") else plan + "/"
        self.phases = [_norm(g) for g in _as_list(paths.get("phases"))] or [plan + "phase-*.md"]
        self.records = [_norm(r) for r in _as_list(paths.get("records"))]
        prefix = marker.get("taskPrefix") or "T-"
        if not isinstance(prefix, str):
            self.problems.append("taskPrefix: 글자가 아님")
            prefix = "T-"
        pattern = marker.get("taskPattern")
        default = re.escape(prefix) + r"\d{3,}[a-z]?"
        if pattern and not isinstance(pattern, str):
            self.problems.append("taskPattern: 글자가 아님")
        if not (isinstance(pattern, str) and pattern.strip()):
            pattern = default
        try:
            self.task_re = self._task_re(pattern)
        except (re.error, OverflowError) as e:
            self.problems.append(f"taskPattern: 쓸 수 없는 정규식 '{pattern}' ({e})")
            pattern = default
            self.task_re = self._task_re(pattern)
        self.task_pattern = pattern

    def _limit(self, key, default):
        """limits의 숫자. 숫자로 읽을 수 없으면 notes에 적고 기본값."""
        try:
            return int(self.limits.get(key, default))
        except (TypeError, ValueError, OverflowError):
            self.notes.append(f"limits.{key}: 숫자가 아님")
            return default

    @staticmethod
    def _task_re(pattern):
        # 다른 정규식 안에 끼워 쓰므로 앞의 플래그와 번호가 매겨지는 묶음은 쓸 수 없다
        if re.match(r"\(\?[a-zA-Z]+\)", pattern):
            raise re.error("(?i) 같은 플래그는 쓸 수 없음")
        rx = re.compile(r"(?<![A-Za-z0-9-])(?:" + pattern + r")(?![A-Za-z0-9])")
        if rx.groups:
            raise re.error("묶음은 ( ) 대신 (?: )로 적을 것")
        return rx

    def dir_of(self, key):
        p = self.paths[key]
        return p if p.endswith("/") else p + "/"

    def _phase_glob(self, path):
        return any(fnmatch.fnmatchcase(path, g) for g in self.phases)

    def is_card(self, path):
        """카드 파일: 단계 파일과 같은 이름의 폴더 바로 아래 .md (phase-1/T-001.md)."""
        if not path.endswith(".md") or "/" not in path:
            return False
        parent = path.rsplit("/", 1)[0]
        return self._phase_glob(parent + ".md")

    def is_phase(self, path):
        # fnmatch의 *는 /도 맞추므로 카드 파일(phase-1/T-001.md)을 먼저 뺀다
        return self._phase_glob(path) and not self.is_card(path) and not self._plan_doc(path)

    def _plan_doc(self, path):
        """계획 폴더의 단계가 아닌 문서. `paths.phases`가 `docs/plan/*.md`처럼 넓으면 이름이 맞는다."""
        folder, _, name = path.rpartition("/")
        return name in PLAN_DOCS and folder + "/" == self.dir_of("plan")

    @staticmethod
    def card_dir(phase_path):
        """단계 파일의 카드 폴더 (끝에 /)."""
        return phase_path[:-3] + "/"

    @staticmethod
    def phase_of(card_path):
        """카드 파일이 속한 단계 파일."""
        return card_path.rsplit("/", 1)[0] + ".md"

    def is_record(self, path):
        for r in self.records:
            if r.endswith("/"):
                if path.startswith(r):
                    return True
            elif fnmatch.fnmatchcase(path, r):
                return True
        return False

    def is_archived_phase(self, path):
        """보관한 단계 파일. 단계 파일의 이름으로 알아보고, `*.md`처럼 이름으로 가릴 수 없으면 든 폴더의 이름(plan이나 원래 폴더)도 본다."""
        if not path.startswith(self.dir_of("archive")) or self.is_record(path):
            return False
        folder, name = os.path.split(path)
        if name in PLAN_DOCS:
            return False
        for g in self.phases:
            home, n = os.path.split(g)
            if fnmatch.fnmatchcase(name, n) and (n != "*.md" or os.path.basename(folder) in ("plan", os.path.basename(home))):
                return True
        return False

    def doc_dirs(self):
        """문서로 보는 폴더·파일 접두어 (코드와 문서를 가를 때 씀)."""
        out = {"docs/"}
        for v in list(self.paths.values()) + self.records:
            out.add(v)
        for g in self.phases:
            out.add(g.split("*")[0].rsplit("/", 1)[0] + "/")
        return {d for d in out if d and d != "/"}

    def is_doc(self, path):
        if path == "CLAUDE.md":
            return True
        for d in self.doc_dirs():
            if path == d or path.startswith(d.rstrip("/") + "/"):  # 폴더 값은 끝의 `/`가 없어도 폴더다 (`design`). 파일을 가리키는 값에는 아래가 없다
                return True
        return False
