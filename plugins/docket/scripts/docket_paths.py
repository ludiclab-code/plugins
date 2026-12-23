"""Docket 문서 위치와 작업 ID 규칙: docs/.docket.json을 읽어 기본값과 합친다.

docket_precheck.py와 docket_hooks.py가 함께 쓴다. 경로는 모두 저장소 기준 상대 경로이며
`/`로 쓴다. 표준 라이브러리만 쓴다.

.docket.json에서 읽는 값 (conventions §2):
  paths        문서 종류 → 위치. 없으면 기본 위치.
               phases  단계 파일 glob 목록 (기본 ["docs/plan/phase-*.md"]).
                       단계 파일 옆 같은 이름의 폴더에 카드 파일을 둔다
                       (docs/plan/phase-1.md → docs/plan/phase-1/T-001.md)
               records 기록 전용 문서·폴더 목록 (머리말·줄 수 검사 없음, 정의는 보관처럼 셈)
  taskPrefix   작업 ID 접두어 (기본 "T-")
  taskPattern  작업 ID 정규식 (선택. 없으면 접두어 + 숫자 3자리 이상 + 나눈 글자)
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


def load_marker(root):
    path = marker_path(root)
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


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


class Layout:
    def __init__(self, marker):
        paths = marker.get("paths") or {}
        self.paths = {}
        for k, d in DEFAULTS.items():
            v = paths.get(k)
            self.paths[k] = _norm(v) if isinstance(v, str) and v.strip() else d
        plan = self.paths["plan"]
        plan = plan if plan.endswith("/") else plan + "/"
        self.phases = [_norm(g) for g in _as_list(paths.get("phases"))] or [plan + "phase-*.md"]
        self.records = [_norm(r) for r in _as_list(paths.get("records"))]
        prefix = marker.get("taskPrefix") or "T-"
        pattern = marker.get("taskPattern")
        if not (isinstance(pattern, str) and pattern.strip()):
            pattern = re.escape(prefix) + r"\d{3,}[a-z]?"
        self.task_pattern = pattern
        self.task_re = re.compile(r"(?<![A-Za-z0-9-])(?:" + pattern + r")(?![A-Za-z0-9])")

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
        return self._phase_glob(path) and not self.is_card(path)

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

    def doc_dirs(self):
        """문서로 보는 폴더·파일 접두어 (코드와 문서를 가를 때 씀)."""
        out = {"docs/"}
        for v in list(self.paths.values()) + self.records:
            out.add(v if v.endswith("/") else v)
        for g in self.phases:
            out.add(g.split("*")[0].rsplit("/", 1)[0] + "/")
        return {d for d in out if d and d != "/"}

    def is_doc(self, path):
        if path == "CLAUDE.md":
            return True
        for d in self.doc_dirs():
            if path == d or (d.endswith("/") and path.startswith(d)):
                return True
        return False


def must_revise(status_text, task_id):
    """STATUS `## 고칠 문서`에서 `<작업 ID> 전에`인 줄 (conventions §9). 옛 STATUS는 제목에 /docket:revise가 있는 절."""
    secs, name, code = {}, None, False
    for line in status_text.splitlines():
        if line.lstrip().startswith("```"):
            code = not code
        if code:
            continue
        if line.startswith("## "):
            name = line[3:].strip()
            secs.setdefault(name, [])
        elif name and line.startswith("- "):
            secs[name].append(line[2:].strip())
    key = next((k for k in secs if k.startswith("고칠 문서")), None) or next((k for k in secs if "/docket:revise" in k), None)
    rx = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(task_id) + r"\s*전에")
    return [x for x in secs.get(key, []) if rx.search(x)]


def layout(root):
    return Layout(load_marker(root))
