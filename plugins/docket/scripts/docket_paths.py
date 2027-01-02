"""Docket 문서 위치와 작업 ID 규칙: docs/.docket.json을 읽어 기본값과 합친다.

경로는 모두 저장소 기준 상대 경로이며 `/`로 쓴다. 저장소의 글을 읽고 쓰고 옮기는 일은 docket_files.py가, 문서 안의 형식은
docket_format.py가 맡는다 (ADR-0003, ADR-0001). 표준 라이브러리만 쓴다.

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


EVERYTHING = re.compile(r"[*/]*\*[*/]*")  # 모든 파일이 맞는 glob: *, **, **/*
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
        records = [_norm(r) for r in _as_list(paths.get("records"))]
        self.records = [r for r in records if not EVERYTHING.fullmatch(r)]
        if len(self.records) < len(records):
            self.notes.append(f"paths.records: 모든 파일이 맞는 값은 쓰지 않음 ({', '.join(r for r in records if EVERYTHING.fullmatch(r))})")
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
        re.compile(pattern)  # 혼자서도 맞아야 한다. 닫지 않은 `[`는 뒤에 붙이는 식의 `]`가 닫아 버린다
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

    def is_open_phase(self, path):
        """열린 단계 파일. 보관한 것과, 보관한 것처럼 읽는 기록 전용(records) 문서는 아니다 (conventions §2)."""
        return self.is_phase(path) and not self.is_record(path) and not path.startswith(self.dir_of("archive"))

    def _plan_doc(self, path):
        """단계 파일 옆의 단계가 아닌 문서. `paths.phases`가 `docs/plan/*.md`처럼 넓으면 이름이 맞는다."""
        folder, _, name = path.rpartition("/")
        if name == "README.md":  # 폴더 설명. `paths.phases`가 이 이름을 바로 적었을 때만 단계다
            return not any(g.endswith("/README.md") and fnmatch.fnmatchcase(path, g) for g in self.phases)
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
            if path.startswith(r.rstrip("/") + "/") or not r.endswith("/") and fnmatch.fnmatchcase(path, r):  # 폴더 값은 끝의 `/`가 없어도 폴더다
                return True
        return False

    def is_frozen(self, path):
        """지난 일의 기록이라 링크만 고치고 본문은 고치지 않는 문서: 보관, 일지, 결정, 기록 전용."""
        return path.startswith((self.dir_of("archive"), self.dir_of("log"), self.dir_of("decisions"))) or self.is_record(path)

    def is_archived_phase(self, path):
        """보관한 단계 파일. 단계 파일의 이름으로 알아보고, `*.md`나 `README.md`처럼 이름으로 가릴 수 없으면 든 폴더의 이름(plan이나 원래 폴더)도 본다."""
        if not path.startswith(self.dir_of("archive")) or self.is_record(path):
            return False
        folder, name = os.path.split(path)
        if name in PLAN_DOCS:
            return False
        for g in self.phases:
            home, n = os.path.split(g)
            if name == "README.md" and n != name:  # 폴더 설명
                continue
            if fnmatch.fnmatchcase(name, n) and (n not in ("*.md", "README.md") or os.path.basename(folder) in ("plan", os.path.basename(home))):
                return True
        return False

    @staticmethod
    def find_phase(phases, archived, name):
        """이름에 맞는 (단계 파일들, 보관한 단계 파일들). 둘 중 하나만 찬다.

        파일 이름이나 `phase-<이름>`을 열린 것과 보관한 것에서 먼저 찾고, 번호로 끝나기만 하는 이름(step1, phase-ble-1)은 그다음에 본다."""
        key = re.sub(r"^단계\s*", "", name.strip()).replace("\\", "/").casefold()
        key = key[:-3] if key.endswith(".md") else key
        number = re.compile(r"(?:.*\D)?0*" + str(int(key))) if re.fullmatch(r"[0-9]+", key) else None

        def stem(p):
            return os.path.basename(p)[:-3].casefold()
        exact = (lambda p: p[:-3].casefold() == key, lambda p: stem(p) == key, lambda p: stem(p) == "phase-" + key)
        for tiers in (exact, (lambda p: number and number.fullmatch(stem(p)),)):
            for at, group in enumerate((phases, archived)):
                for fits in tiers:
                    hit = [p for p in group if fits(p)]
                    if hit:
                        return ([], hit) if at else (hit, [])
        return [], []

    def doc_dirs(self):
        """문서로 보는 폴더·파일 접두어 (코드와 문서를 가를 때 씀)."""
        out = {"docs/"}
        for v in list(self.paths.values()) + self.records:
            out.add(v)
        for g in self.phases:
            out.add(g.split("*")[0].rsplit("/", 1)[0] + "/")
        return {d for d in out if d and d != "/"}

    def is_doc(self, path):
        if path == "CLAUDE.md" or self.is_record(path):  # 기록 문서는 `docs/` 밖의 별표 값(`notes/*.md`)도 있다
            return True
        for d in self.doc_dirs():
            if path == d or path.startswith(d.rstrip("/") + "/"):  # 폴더 값은 끝의 `/`가 없어도 폴더다 (`design`). 파일을 가리키는 값에는 아래가 없다
                return True
        return False
