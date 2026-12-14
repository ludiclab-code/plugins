"""LD 문서 사전 점검: 기계적으로 잡을 수 있는 문제를 문서 리뷰 전에 찾는다.

사용법: sh <plugin>/scripts/ld.sh precheck [저장소 폴더]
        python ld_precheck.py [저장소 폴더]

점검: 머리말(리비전·상태), 남은 자리표시 {{ }}, 깨진 상대 링크, 줄 수 기준 초과,
중복 ID와 정의가 없는 ID 참조(REQ/NFR, 작업 카드, ADR 번호, FB 번호. Q/D/A는 쓰인
문서 안에 적는 형식이라 보지 않음), 작업 카드 필드.
종료 코드 0 = 문제 없음, 1 = 문제 있음, 2 = LD 저장소가 아님. 표준 라이브러리만 쓴다.
"""
import json
import os
import re
import sys
from collections import defaultdict

DOC_STATES = {"초안", "검토됨", "확정"}
ADR_STATES = {"제안", "채택"}
FB_STATES = {"열림", "처리됨"}
CARD_FIELDS = ["상태", "종류", "목표", "근거", "선행 작업", "완료 기준", "검증 방법", "바뀔 파일", "읽을 것", "바뀔 것 같은 문서", "크기"]
SHORT_CARD_FIELDS = ["상태", "목표", "완료 기준", "바뀔 파일"]
CARD_STATES = {"대기", "진행", "완료"}

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def rel(root, p):
    return os.path.relpath(p, root).replace("\\", "/")


def strip_code(text):
    text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def card_fields(card):
    """카드의 `- 필드: 값` 줄을 읽는다. 값이 비어 있고 아래에 들여 쓴 줄이 이어지면 그것을 값으로 본다."""
    fields = {}
    lines = card.splitlines()
    for n, line in enumerate(lines):
        m = re.match(r"^- ([^:\n]+):(.*)$", line)
        if not m:
            continue
        value = m.group(2).strip()
        if not value:
            more = []
            for nxt in lines[n + 1:]:
                if not nxt.strip() or not nxt.startswith((" ", "\t")):
                    break
                more.append(nxt.strip())
            value = " ".join(more)
        fields[m.group(1).strip()] = value
    return fields


class Check:
    def __init__(self, root):
        self.root = root
        self.problems = defaultdict(list)
        with open(os.path.join(root, "docs", ".ld.json"), encoding="utf-8") as f:
            self.marker = json.load(f)
        limits = self.marker.get("limits") or {}
        self.doc_lines = int(limits.get("docLines", 300))
        self.prefix = self.marker.get("taskPrefix") or "T-"
        self.docs = {}
        for dp, _, fns in os.walk(os.path.join(root, "docs")):
            for fn in fns:
                if fn.endswith(".md"):
                    p = os.path.join(dp, fn)
                    with open(p, encoding="utf-8") as f:
                        self.docs[rel(root, p)] = f.read()
        claude = os.path.join(root, "CLAUDE.md")
        self.claude = open(claude, encoding="utf-8").read() if os.path.isfile(claude) else None
        self.links_checked = 0

    def add(self, kind, where, msg):
        self.problems[kind].append(f"{where} — {msg}")

    # 문서 종류
    @staticmethod
    def kind_of(path):
        p = path[len("docs/"):]
        if p.startswith("archive/"):
            return "archive"
        if p.startswith("log/"):
            return "log"
        if p == "STATUS.md":
            return "status"
        if p == "decisions/README.md":
            return "adr-index"
        if re.match(r"decisions/\d{4}-", p):
            return "adr"
        if p.startswith("feedback/"):
            return "feedback"
        if p.startswith("plan/phase-"):
            return "phase"
        return "doc"

    def headers(self):
        for path, text in self.docs.items():
            kind = self.kind_of(path)
            head = "\n".join(text.splitlines()[:8])
            state = re.search(r"- 상태: ([^\s]+(?: → \S+)?)", head)
            if kind in ("doc", "phase"):
                if not re.search(r"- 리비전: \d+\.\d+", head):
                    self.add("머리말", path, "리비전 줄이 없음")
                if not state:
                    self.add("머리말", path, "상태 줄이 없음")
                elif state.group(1) not in DOC_STATES:
                    self.add("머리말", path, f"상태 값 '{state.group(1)}' (초안/검토됨/확정)")
            elif kind == "adr":
                if not state:
                    self.add("머리말", path, "상태 줄이 없음")
                elif state.group(1) not in ADR_STATES and not state.group(1).startswith("대체됨"):
                    self.add("머리말", path, f"상태 값 '{state.group(1)}' (제안/채택/대체됨 → ADR-NNNN)")
            elif kind == "feedback":
                if not state:
                    self.add("머리말", path, "상태 줄이 없음")
                elif state.group(1) not in FB_STATES:
                    self.add("머리말", path, f"상태 값 '{state.group(1)}' (열림/처리됨)")
            if "{{" in strip_code(text):
                self.add("자리표시", path, "{{ }} 자리표시가 남아 있음")

    def lines(self):
        for path, text in self.docs.items():
            if self.kind_of(path) in ("log", "archive"):
                continue
            n = len(text.splitlines())
            if n > self.doc_lines:
                self.add("길이", path, f"{n}줄 (기준 {self.doc_lines}줄, 나눌 것)")

    def links(self):
        items = list(self.docs.items())
        if self.claude is not None:
            items.append(("CLAUDE.md", self.claude))
        for path, text in items:
            base = os.path.dirname(os.path.join(self.root, path))
            for target in LINK.findall(re.sub(r"```.*?```", "", text, flags=re.S)):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                    continue
                t = target.split("#")[0]
                if not t:
                    continue
                self.links_checked += 1
                if not os.path.exists(os.path.normpath(os.path.join(base, t))):
                    self.add("링크", path, f"깨진 링크 {target}")

    def ids(self):
        defs = defaultdict(list)   # ID -> [정의 위치]
        refs = defaultdict(set)    # ID -> {참조 문서}
        tp = re.escape(self.prefix)
        id_re = re.compile(r"(?<![A-Za-z0-9-])(REQ-\d+|NFR-\d+|ADR-\d{4}|FB-\d+|" + tp + r"\d+|Q-\d+|D-\d+|A-\d+)(?![\d])")
        for path, text in self.docs.items():
            kind = self.kind_of(path)
            m = re.match(r"docs/(?:archive/)?decisions/(\d{4})-", path)
            if m:
                defs["ADR-" + m.group(1)].append(path)
            m = re.match(r"docs/(?:archive/)?feedback/(FB-\d+)-", path)
            if m:
                defs[m.group(1)].append(path)
            body = strip_code(text)
            for line in body.splitlines():
                cell = re.match(r"^\|\s*((?:REQ|NFR)-\d+)\s*\|", line)
                if cell and kind in ("doc", "archive"):
                    defs[cell.group(1)].append(path)
                card = re.match(r"^#{2,4}\s+(" + tp + r"\d+)\b", line)
                if card and kind in ("phase", "archive"):
                    defs[card.group(1)].append(path)
                short = re.match(r"^- (" + tp + r"\d+)\s.*— 완료", line)
                if short and kind == "archive":
                    defs[short.group(1)].append(path)
            if path == "docs/README.md":
                continue  # 문서 지도의 ID 예시 줄
            for i in id_re.findall(body):
                refs[i].add(path)
        # 중복: 같은 ID를 두 군데에서 정의
        for i, where in defs.items():
            uniq = sorted(set(where))
            if len(where) > 1:
                self.add("중복 ID", i, "여러 곳에서 정의: " + ", ".join(uniq))
        # 정의 없는 참조 (Q/D/A는 쓰인 문서 안에서 정의되는 형식이 정해져 있지 않아 보지 않음)
        for i, where in sorted(refs.items()):
            if i.split("-")[0] in ("Q", "D", "A"):
                continue
            if i not in defs:
                self.add("정의 없는 ID", i, "참조만 있음: " + ", ".join(sorted(where)[:4]) + (" …" if len(where) > 4 else ""))

    def cards(self):
        tp = re.escape(self.prefix)
        for path, text in self.docs.items():
            if self.kind_of(path) != "phase":
                continue
            for c in re.split(r"^### ", text, flags=re.M)[1:]:
                head = c.splitlines()[0].strip()
                if not re.match(tp + r"\d+", head):
                    continue
                fields = card_fields(c)
                short = "종류" not in fields and "크기" not in fields
                need = SHORT_CARD_FIELDS if short else CARD_FIELDS
                probs = [f"'{f}' 없음" for f in need if not fields.get(f, "").strip()]
                st = fields.get("상태", "")
                if st and st not in CARD_STATES and not st.startswith("막힘"):
                    probs.append(f"상태 값 '{st}'")
                if not short:
                    if fields.get("종류") and fields["종류"] not in ("기능", "정리"):
                        probs.append(f"종류 값 '{fields['종류']}'")
                    if fields.get("크기") and fields["크기"] not in ("S", "M", "L"):
                        probs.append(f"크기 값 '{fields['크기']}'")
                if probs:
                    self.add("작업 카드", f"{path} {head.split()[0]}", "; ".join(probs))

    def run(self):
        self.headers()
        self.lines()
        self.links()
        self.ids()
        self.cards()
        total = sum(len(v) for v in self.problems.values())
        print(f"LD 문서 사전 점검: 문서 {len(self.docs)}개, 링크 {self.links_checked}개 검사, 문제 {total}개")
        order = ["머리말", "자리표시", "링크", "길이", "중복 ID", "정의 없는 ID", "작업 카드"]
        for k in order:
            for line in self.problems.get(k, []):
                print(f"- [{k}] {line}")
        return 1 if total else 0


def main(argv):
    root = os.path.abspath(argv[1] if len(argv) > 1 else os.environ.get("CLAUDE_PROJECT_DIR") or ".")
    if not os.path.isfile(os.path.join(root, "docs", ".ld.json")):
        print(f"LD 저장소가 아닙니다 (docs/.ld.json 없음): {root}")
        return 2
    return Check(root).run()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
