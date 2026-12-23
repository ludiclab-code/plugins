"""Docket 문서 사전 점검: 기계적으로 잡을 수 있는 문제를 문서 리뷰 전에 찾는다.

사용법: sh <plugin>/scripts/docket.sh precheck [저장소 폴더]
        python docket_precheck.py [저장소 폴더]

점검: 머리말(리비전·상태), 남은 자리표시 {{ }}, 깨진 상대 링크, 줄 수 기준 초과,
중복 ID와 정의가 없는 ID 참조(REQ/NFR, 작업 카드, ADR 번호, FB 번호. Q/D/A는 쓰인
문서 안에 적는 형식이라 보지 않음), 작업 카드(카드 파일의 필드, 단계 파일 목록과
카드 파일이 한 장씩 맞는지, 목록과 카드의 상태가 같은지, 단계 파일 안에 남은 옛 카드 본문,
단계 목록(roadmap.md가 있는지, 단계 파일마다 줄이 있는지, 상태 값),
묶음 검증 줄 `- 묶음 B1 (T-012, T-013): <느린 검증> — 대기`의 형식·카드·위치·상태).
종료 코드 0 = 문제 없음, 1 = 문제 있음(.docket.json의 잘못된 값 포함), 2 = Docket 저장소가 아님. 표준 라이브러리만 쓴다.
"""
import fnmatch
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_paths import load_marker, Layout, marker_path, report_problems  # noqa: E402

DOC_STATES = {"초안", "검토됨", "확정"}
ADR_STATES = {"제안", "채택"}
FB_STATES = {"열림", "처리됨"}
CARD_FIELDS = ["상태", "종류", "목표", "근거", "선행 작업", "완료 기준", "검증 방법", "바뀔 파일", "읽을 것", "바뀔 것 같은 문서", "크기"]
SHORT_CARD_FIELDS = ["상태", "목표", "완료 기준", "바뀔 파일"]
CARD_STATES = {"대기", "진행", "검증대기", "완료"}
LIST_STATES = {"대기", "진행", "검증대기", "완료", "막힘"}
BATCH_STATES = {"대기", "완료"}
PHASE_STATES = {"대기", "진행", "보류", "완료"}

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
        self.marker = load_marker(root)
        self.lay = Layout(self.marker)
        self.doc_lines = self.lay.doc_lines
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

    # 문서 종류 (위치는 .docket.json paths, 없으면 기본 위치)
    def kind_of(self, path):
        lay = self.lay
        if path.startswith(lay.dir_of("archive")) or lay.is_record(path):
            return "archive"
        if path.startswith(lay.dir_of("log")):
            return "log"
        if path.startswith(lay.dir_of("interview")):
            return "interview"  # 단계별 문답 요약 (conventions §15): 일지처럼 덧붙이는 기록
        if path == lay.paths["status"]:
            return "status"
        dec = lay.dir_of("decisions")
        if path == dec + "README.md":
            return "adr-index"
        if path.startswith(dec) and re.match(r"\d{4}-", path[len(dec):]):
            return "adr"
        fb = lay.dir_of("feedback")
        if path.startswith(fb):
            return "index" if path == fb + "README.md" else "feedback"
        ui = lay.dir_of("ui")
        if path.startswith(ui) and os.path.basename(path) == "README.md":
            return "index"  # 시안 목록 (/docket:ui): 머리말 없음
        if lay.is_card(path):
            return "card"
        if lay.is_phase(path):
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
            if self.kind_of(path) in ("log", "archive", "interview"):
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
            for target in LINK.findall(strip_code(text)):  # 코드 블록·인라인 코드 안은 링크가 아님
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
        rec_defs = defaultdict(list)  # 기록 전용 문서의 정의: 있으면 정의된 것으로 보지만 중복으로 세지 않음
        refs = defaultdict(set)    # ID -> {참조 문서}
        tp = self.lay.task_pattern
        id_re = re.compile(r"(?<![A-Za-z0-9-])(REQ-\d+|NFR-\d+|ADR-\d{4}|FB-\d+|Q-\d+|D-\d+|A-\d+)(?![\d])")
        task_re = self.lay.task_re
        dec, fb, arc = self.lay.dir_of("decisions"), self.lay.dir_of("feedback"), self.lay.dir_of("archive")
        for path, text in self.docs.items():
            kind = self.kind_of(path)
            name = os.path.basename(path)
            target = rec_defs if self.lay.is_record(path) else defs
            if path.startswith(dec) or (path.startswith(arc) and "/decisions/" in path[len(arc) - 1:]):
                m = re.match(r"(\d{4})-", name)
                if m:
                    defs["ADR-" + m.group(1)].append(path)
            if path.startswith(fb) or (path.startswith(arc) and "/feedback/" in path[len(arc) - 1:]):
                m = re.match(r"(FB-\d+)-", name)
                if m:
                    defs[m.group(1)].append(path)
            body = strip_code(text)
            for line in body.splitlines():
                cell = re.match(r"^\|\s*((?:REQ|NFR)-\d+)\s*\|", line)
                if cell and kind in ("doc", "archive"):
                    defs[cell.group(1)].append(path)
                # 카드 파일의 제목 줄 `# T-001 이름`. 단계 파일 안 옛 카드 본문(`### T-001`)도 정의로 세고
                # cards()가 옮기라고 알린다. 보관된 옛 단계 파일의 카드도 정의로 센다.
                card = re.match(r"^#{1,4}\s+(" + tp + r")(?![A-Za-z0-9])", line)
                if card and (kind == "archive" or (kind == "card" and line.startswith("# "))
                             or (kind == "phase" and line.startswith("##"))):
                    target[card.group(1)].append(path)
                # 합쳐서 없어진 카드: 남은 카드의 `- 합친 작업: T-013, T-014` 줄이 정의를 대신한다.
                if kind in ("card", "archive") and line.startswith("- 합친 작업:"):
                    for m in task_re.finditer(line):
                        target[m.group(0)].append(path)
                short = re.match(r"^- (" + tp + r")\s.*— 완료", line)
                if short and kind == "archive":
                    target[short.group(1)].append(path)
                # adopt 전부터 쓰던 체크박스 목록: `- [ ] **P2-07 제목**`
                box = re.match(r"^\s*- \[[ xX]\]\s+\**(" + tp + r")(?![A-Za-z0-9])", line)
                if box and kind == "phase":
                    defs[box.group(1)].append(path)
            if path == "docs/README.md" or self.lay.is_record(path) or kind == "interview":
                continue  # 문서 지도의 ID 예시 줄, 기록 전용 문서(검색만 함), 문답 기록(그 뒤 없앤 ID가 남을 수 있음)
            for i in id_re.findall(body):
                refs[i].add(path)
            for m in task_re.finditer(body):
                refs[m.group(0)].add(path)
        # 중복: 같은 ID를 두 군데에서 정의
        for i, where in defs.items():
            uniq = sorted(set(where))
            if len(where) > 1:
                self.add("중복 ID", i, "여러 곳에서 정의: " + ", ".join(uniq))
        # 정의 없는 참조 (Q/D/A는 쓰인 문서 안에서 정의되는 형식이 정해져 있지 않아 보지 않음)
        for i, where in sorted(refs.items()):
            if i.split("-")[0] in ("Q", "D", "A"):
                continue
            if i not in defs and i not in rec_defs:
                self.add("정의 없는 ID", i, "참조만 있음: " + ", ".join(sorted(where)[:4]) + (" …" if len(where) > 4 else ""))

    def check_fields(self, where, text):
        fields = card_fields(text)
        short = "종류" not in fields and "크기" not in fields
        need = SHORT_CARD_FIELDS if short else CARD_FIELDS
        probs = [f"'{f}' 없음" for f in need if not fields.get(f, "").strip()]
        st = fields.get("상태", "")
        if st and st not in CARD_STATES and not st.startswith("막힘"):
            probs.append(f"상태 값 '{st}'")
        choice = fields.get("정할 것", "").strip()
        if st in ("검증대기", "완료") and choice and not re.match(r"없음(?![가-힣])", choice):
            probs.append(f"{st}인데 '정할 것'이 남음 (답은 '정한 것'으로 바꿀 것)")
        if not short:
            if fields.get("종류") and fields["종류"] not in ("기능", "정리"):
                probs.append(f"종류 값 '{fields['종류']}'")
            if fields.get("크기") and fields["크기"] not in ("S", "M", "L"):
                probs.append(f"크기 값 '{fields['크기']}'")
        if probs:
            self.add("작업 카드", where, "; ".join(probs))
        return st

    def phase_list(self):
        """단계 목록 (conventions §6): 계획 폴더의 roadmap.md 표 하나에 모든 단계를 적는다."""
        plan, arc = self.lay.dir_of("plan"), self.lay.dir_of("archive")
        road = plan + "roadmap.md"
        names = [os.path.basename(g) for g in self.lay.phases]
        phases = [p for p in self.docs if self.kind_of(p) == "phase" or (
            p.startswith(arc) and not self.lay.is_record(p) and any(fnmatch.fnmatchcase(os.path.basename(p), n) for n in names))]
        if road not in self.docs:
            if phases:
                self.add("단계 목록", road, "단계 목록이 없음 (/docket:adopt로 만들 것)")
            return
        linked = set()
        for path in (road, plan + "backlog.md"):  # 시작을 정하지 않은 단계 파일은 백로그에서 연결한다
            for t in LINK.findall(strip_code(self.docs.get(path, ""))):
                linked.add(os.path.normpath(os.path.join(os.path.dirname(path), t.split("#")[0])).replace("\\", "/"))
        for p in sorted(phases):
            if p not in linked:
                self.add("단계 목록", road, f"{p}의 줄이 없음")
        part = re.search(r"^## 단계[ \t]*$(.*?)(?=^## |\Z)", strip_code(self.docs[road]), flags=re.S | re.M)
        rows = [r for r in (part.group(1).splitlines() if part else []) if r.startswith("|")]
        if len(rows) < 3:
            self.add("단계 목록", road, "'## 단계' 표가 없거나 비어 있음")
            return
        cells = [[c.strip() for c in re.split(r"(?<!\\)\|", r)[1:-1]] for r in rows]
        if "상태" not in cells[0]:
            self.add("단계 목록", road, "'상태' 칸이 없음")
            return
        at = cells[0].index("상태")
        for c in cells[2:]:
            st = re.split(r"[\s(]", c[at], maxsplit=1)[0] if len(c) > at else ""
            if st not in PHASE_STATES:
                self.add("단계 목록", road, f"단계 {c[0] if c else ''}의 상태 값 '{st}' (대기/진행/보류/완료)")

    def cards(self):
        """카드 파일 배치 (conventions §6): 단계 파일에는 목록만, 카드 본문은 phase-N/<ID>.md."""
        tp = self.lay.task_pattern
        list_re = re.compile(r"^- \[(" + tp + r")\]\(([^)\s]+)\)(.*)$")
        card_states = {}  # 카드 파일 경로 -> (ID, 상태 낱말)
        for path, text in self.docs.items():
            if self.kind_of(path) != "card":
                continue
            stem = os.path.basename(path)[:-3]
            lines = text.splitlines()
            head = lines[0] if lines else ""
            m = re.match(r"^# (" + tp + r")(?![A-Za-z0-9])", head)
            if not m:
                self.add("작업 카드", path, "첫 줄이 '# <작업 ID> <이름>'이 아님")
                continue
            if m.group(1) != stem:
                self.add("작업 카드", path, f"파일 이름과 카드 ID({m.group(1)})가 다름")
            st = self.check_fields(f"{path} {m.group(1)}", text)
            card_states[path] = (m.group(1), re.split(r"[\s(]", st, 1)[0] if st else "")
            if self.lay.phase_of(path) not in self.docs:
                self.add("작업 카드", path, f"단계 파일 {self.lay.phase_of(path)}이 없음")
        for path, text in self.docs.items():
            if self.kind_of(path) != "phase":
                continue
            folder = self.lay.card_dir(path)
            base = os.path.dirname(path)
            listed = set()
            order = []  # 목록 순서의 작업 ID
            batches = []  # (묶음 ID, [작업 ID], 상태, 절차, 앞에 나온 작업 수)
            batch_rx = re.compile(r"^- 묶음 (B\d+) \(([^)]*)\):\s*(.*?)\s*—\s*([^\s,(—]+)[^—]*$")
            pace = [l for l in strip_code(text).splitlines() if l.startswith("- 진행 방식:")]
            if len(pace) > 1:
                self.add("작업 카드", path, "진행 방식 줄이 두 번 있음")
            for l in pace:
                if not re.match(r"^- 진행 방식:\s*(카드마다|단계 이어서)\s*(\(|$)", l):
                    self.add("작업 카드", path, f"진행 방식 값 '{l[8:].strip()[:40]}' (카드마다/단계 이어서)")
                elif "단계 이어서" in l and not re.search(r"\(\d{4}-\d\d-\d\d 사용자\)", l):
                    self.add("작업 카드", path, "단계 이어서에 정한 날짜와 사용자가 없음 (YYYY-MM-DD 사용자)")
            for line in strip_code(text).splitlines():
                if line.startswith("- 묶음 "):
                    bm = batch_rx.match(line)
                    if not bm:
                        self.add("작업 카드", path, f"묶음 줄 형식: '{line[:60]}' (- 묶음 B1 (T-001, T-002): <느린 검증> — 대기)")
                    else:
                        ids = self.lay.task_re.findall(bm.group(2))
                        batches.append((bm.group(1), ids, bm.group(4), bm.group(3), len(order)))
                    continue
                old = re.match(r"^#{2,4}\s+(" + tp + r")(?![A-Za-z0-9])", line)
                if old:
                    self.add("작업 카드", f"{path} {old.group(1)}",
                             f"단계 파일 안 카드 본문: {folder}{old.group(1)}.md로 옮길 것")
                    continue
                m = list_re.match(line)
                if not m:
                    continue
                tid, link, rest = m.groups()
                expect = folder + tid + ".md"
                target = os.path.normpath(os.path.join(base, link.split("#")[0])).replace("\\", "/")
                if target != expect:
                    self.add("작업 카드", f"{path} {tid}", f"목록 링크 {link}가 카드 파일 {expect}가 아님")
                    continue
                listed.add(expect)
                order.append(tid)
                sm = re.search(r"—\s*([^\s,(—]+)[^—]*$", rest)  # 마지막 — 뒤 (이름에 —가 있어도 됨)
                lst = sm.group(1) if sm else ""
                if lst not in LIST_STATES:
                    self.add("작업 카드", f"{path} {tid}", f"목록 상태 값 '{lst}' (대기/진행/검증대기/완료/막힘)")
                if expect not in self.docs:
                    self.add("작업 카드", f"{path} {tid}", f"카드 파일 {expect}이 없음")
                elif lst in LIST_STATES and card_states.get(expect, (None, lst))[1] != lst:
                    self.add("작업 카드", f"{path} {tid}",
                             f"목록 상태 '{lst}'와 카드 상태 '{card_states[expect][1]}'가 다름 (원본은 카드 파일)")
            seen_b, in_batch = set(), {}
            for bid, ids, bst, proc, pos in batches:
                where = f"{path} 묶음 {bid}"
                if bid in seen_b:
                    self.add("작업 카드", where, "같은 묶음 ID가 두 번 있음")
                seen_b.add(bid)
                if bst not in BATCH_STATES:
                    self.add("작업 카드", where, f"묶음 상태 값 '{bst}' (대기/완료)")
                if not proc:
                    self.add("작업 카드", where, "느린 검증 절차가 없음")
                if not ids:
                    self.add("작업 카드", where, "카드가 없음")
                    continue
                for i in ids:
                    if i not in order:
                        self.add("작업 카드", where, f"{i}이 이 단계 목록에 없음")
                    elif order.index(i) >= pos:
                        self.add("작업 카드", where, f"묶음 줄이 {i}보다 앞에 있음 (묶음의 마지막 카드 다음 줄에 둘 것)")
                    if i in in_batch:
                        self.add("작업 카드", where, f"{i}이 묶음 {in_batch[i]}에도 있음")
                    in_batch[i] = bid
                if bst == "완료":
                    open_ids = [i for i in ids if card_states.get(folder + i + ".md", (None, ""))[1] != "완료"]
                    if open_ids:
                        self.add("작업 카드", where, f"묶음은 완료인데 완료가 아닌 카드: {', '.join(open_ids)}")
            for cp in sorted(card_states):
                if cp.startswith(folder) and cp not in listed:
                    self.add("작업 카드", f"{path} {card_states[cp][0]}", f"카드 파일 {cp}이 목록에 없음")

    def run(self):
        self.headers()
        self.lines()
        self.links()
        self.ids()
        self.phase_list()
        self.cards()
        total = sum(len(v) for v in self.problems.values())
        print(f"Docket 문서 사전 점검: 문서 {len(self.docs)}개, 링크 {self.links_checked}개 검사, 문제 {total}개")
        order = ["머리말", "자리표시", "링크", "길이", "중복 ID", "정의 없는 ID", "단계 목록", "작업 카드"]
        for k in order:
            for line in self.problems.get(k, []):
                print(f"- [{k}] {line}")
        return 1 if total else 0


def main(argv):
    root = os.path.abspath(argv[1] if len(argv) > 1 else os.environ.get("CLAUDE_PROJECT_DIR") or ".")
    if not marker_path(root):
        print(f"Docket 저장소가 아닙니다 (docs/.docket.json 없음): {root}")
        return 2
    if report_problems(root, "Docket precheck"):
        return 1
    return Check(root).run()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
