"""Docket 문서 사전 점검: 기계적으로 잡을 수 있는 문제를 문서 리뷰 전에 찾는다.

사용법: sh <plugin>/scripts/docket.sh precheck [저장소 폴더]

점검: 머리말(리비전·상태), 남은 자리표시 {{ }}, 깨진 상대 링크, 줄 수 기준 초과,
중복 ID와 정의가 없는 ID 참조(REQ/NFR, 작업 카드, ADR 번호, FB 번호. Q/D/A는 쓰인
문서 안에 적는 형식이라 보지 않음), 작업 카드(카드 파일의 필드, 단계 파일 목록과
카드 파일이 한 장씩 맞는지, 한 번만 적을 필드가 두 번 있는지, 목록과 카드의 상태가 같은지, 단계 파일 안에 남은 옛 카드 본문,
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
from docket_format import (  # noqa: E402
    BATCH_STATES, CARD_STATES, DONE_STATES, MOCKUP_STATES, OPEN_MOCKUPS, archived_task, batch_item, card_fields, checkbox_task,
    LINK, field_items, heading_task, link_path, list_item, mockups, plain_lines, state_word, strip_code)
from docket_paths import default_root, NotUtf8, open_repo, read_text  # noqa: E402

DOC_STATES = {"초안", "검토됨", "확정"}
ADR_STATES = {"제안", "채택"}
FB_STATES = {"열림", "처리됨"}
CARD_FIELDS = ["상태", "종류", "목표", "근거", "선행 작업", "완료 기준", "검증 방법", "바뀔 파일", "읽을 것", "바뀔 것 같은 문서", "크기"]
ONCE_FIELDS = CARD_FIELDS + ["느린 검증", "합친 작업", "정할 것", "시작", "다시 시작", "끝", "걸린 시간"]  # `앞 작업 메모`, `다시 볼 것`, `시안`은 여러 줄이어도 됨
SHORT_CARD_FIELDS = ["상태", "목표", "완료 기준", "바뀔 파일"]
PHASE_STATES = {"대기", "진행", "보류", "완료"}


def rel(root, p):
    return os.path.relpath(p, root).replace("\\", "/")


class Check:
    def __init__(self, root, lay):
        self.root = root
        self.problems = defaultdict(list)
        self.lay = lay
        self.doc_lines = self.lay.doc_lines
        self.docs, self.unread = {}, set()
        for dp, _, fns in os.walk(os.path.join(root, "docs")):
            for fn in fns:
                if fn.endswith(".md"):
                    p = rel(root, os.path.join(dp, fn))
                    text = self.read(p)
                    if text is not None:
                        self.docs[p] = text
        self.claude = self.read("CLAUDE.md") if os.path.isfile(os.path.join(root, "CLAUDE.md")) else None
        self.links_checked = 0

    def read(self, path):
        """문서의 글. UTF-8이 아니면 알리고 None: 그 문서만 빼고 나머지를 점검한다."""
        try:
            return read_text(self.root, path)
        except NotUtf8:
            self.unread.add(path)
            self.add("읽기", path, "UTF-8이 아니어서 점검하지 못함. 여기에 적힌 ID는 정의가 없다고 나올 수 있음")
            return None

    def missing(self, path):
        """없는 문서인가. 읽지 못한 문서는 있는 것으로 본다."""
        return path not in self.docs and path not in self.unread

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
                t = link_path(target)
                if t is None:
                    continue
                self.links_checked += 1
                if not os.path.exists(os.path.normpath(os.path.join(base, t))):
                    self.add("링크", path, f"깨진 링크 {target}")

    def ids(self):
        defs = defaultdict(list)   # ID -> [정의 위치]
        rec_defs = defaultdict(list)  # 기록 전용 문서의 정의: 있으면 정의된 것으로 보지만 중복으로 세지 않음
        refs = defaultdict(set)    # ID -> {참조 문서}
        id_re = re.compile(r"(?<![A-Za-z0-9-])(REQ-\d+|NFR-\d+|ADR-\d{4}|FB-\d+|Q-\d+|D-\d+|A-\d+)(?![\d])")
        task_re = self.lay.task_re
        dec, fb, arc = self.lay.dir_of("decisions"), self.lay.dir_of("feedback"), self.lay.dir_of("archive")
        for path in [*self.docs, *self.unread]:  # 파일 이름이 정하는 ID는 읽지 못한 문서에서도 안다
            name = os.path.basename(path)
            if path.startswith(dec) or (path.startswith(arc) and "/decisions/" in path[len(arc) - 1:]):
                m = re.match(r"(\d{4})-", name)
                if m:
                    defs["ADR-" + m.group(1)].append(path)
            if path.startswith(fb) or (path.startswith(arc) and "/feedback/" in path[len(arc) - 1:]):
                m = re.match(r"(FB-\d+)-", name)
                if m:
                    defs[m.group(1)].append(path)
            if path in self.unread and self.lay.is_card(path):  # 읽은 카드는 제목 줄에서 센다
                defs[name[:-3]].append(path)
        for path, text in self.docs.items():
            kind = self.kind_of(path)
            target = rec_defs if self.lay.is_record(path) else defs
            body = strip_code(text)
            lines = [line for _, line in plain_lines(text)]
            # 합쳐서 없어진 카드: 남은 카드의 `- 합친 작업: T-013, T-014`가 정의를 대신한다.
            if kind in ("card", "archive"):
                for f, value in field_items("\n".join(lines)):
                    for i in task_re.findall(value) if f == "합친 작업" else []:
                        target[i].append(path)
            for line in lines:
                cell = re.match(r"^\|\s*((?:REQ|NFR)-\d+)\s*\|", line)
                # 보관한 단계 파일의 준비 점검 표(요구와 작업을 이음)는 열린 단계 파일의 표처럼 정의가 아니다.
                if cell and kind in ("doc", "archive") and not self.archived_phase(path):
                    target[cell.group(1)].append(path)
                # 카드 파일의 제목 줄 `# T-001 이름`. 단계 파일 안 옛 카드 본문(`### T-001`)도 정의로 세고
                # cards()가 옮기라고 알린다. 보관된 옛 단계 파일의 카드도 정의로 센다.
                card = heading_task(self.lay, line)
                if card and (kind == "archive" or (kind == "card" and line.startswith("# "))
                             or (kind == "phase" and card[0] > 1)):
                    target[card[1]].append(path)
                short = archived_task(self.lay, line)
                if short and kind == "archive":
                    target[short].append(path)
                # adopt 전부터 쓰던 체크박스 목록: `- [ ] **P2-07 제목**`
                box = checkbox_task(self.lay, line)
                if box and kind == "phase":
                    defs[box[0]].append(path)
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
        names = [f for f, _ in field_items("\n".join(line for _, line in plain_lines(text)))]
        probs += [f"'{f}' 줄이 {names.count(f)}번 있음 (첫 줄만 읽음)" for f in ONCE_FIELDS if names.count(f) > 1]
        st = fields.get("상태", "")
        if st and st not in CARD_STATES and not st.startswith("막힘"):
            probs.append(f"상태 값 '{st}'")
        choice = fields.get("정할 것", "").strip()
        if st in DONE_STATES and choice and not re.match(r"없음(?![가-힣])", choice):
            probs.append(f"{st}인데 '정할 것'이 남음 (답은 '정한 것'으로 바꿀 것)")
        for name, _, mock in mockups(text):
            if mock and mock not in MOCKUP_STATES and st != "완료":  # 완료 카드의 줄은 기록이라 고치지 않는다
                probs.append(f"시안 상태 '{mock}' ({'/'.join(MOCKUP_STATES)})")
            elif st in DONE_STATES and mock in OPEN_MOCKUPS:
                probs.append(f"{st}인데 시안 {name + ' ' if name else ''}'{mock}'이 남음")
        if not short:
            if fields.get("종류") and fields["종류"] not in ("기능", "정리"):
                probs.append(f"종류 값 '{fields['종류']}'")
            if fields.get("크기") and fields["크기"] not in ("S", "M", "L"):
                probs.append(f"크기 값 '{fields['크기']}'")
        if probs:
            self.add("작업 카드", where, "; ".join(probs))
        return st

    def archived_phase(self, path):
        """보관한 단계 파일. 단계 파일의 이름으로 알아보고, `*.md`처럼 이름으로 가릴 수 없으면 든 폴더의 이름(plan이나 원래 폴더)도 본다."""
        if not path.startswith(self.lay.dir_of("archive")) or self.lay.is_record(path):
            return False
        folder, name = os.path.split(path)
        for g in self.lay.phases:
            home, n = os.path.split(g)
            if fnmatch.fnmatchcase(name, n) and (n != "*.md" or os.path.basename(folder) in ("plan", os.path.basename(home))):
                return True
        return False

    def phase_list(self):
        """단계 목록 (conventions §6): 계획 폴더의 roadmap.md 표 하나에 모든 단계를 적는다."""
        plan = self.lay.dir_of("plan")
        road = plan + "roadmap.md"
        phases = [p for p in self.docs if self.kind_of(p) == "phase" or self.archived_phase(p)]
        if road not in self.docs:
            if phases and self.missing(road):
                self.add("단계 목록", road, "단계 목록이 없음 (/docket:adopt로 만들 것)")
            return
        linked = set()
        for path in (road, plan + "backlog.md"):  # 시작을 정하지 않은 단계 파일은 백로그에서 연결한다
            for t in LINK.findall(strip_code(self.docs.get(path, ""))):
                linked.add(os.path.normpath(os.path.join(os.path.dirname(path), link_path(t) or "")).replace("\\", "/"))
        for p in sorted(phases):
            if p not in linked and plan + "backlog.md" not in self.unread:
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
        card_states = self.card_files()
        for path, text in self.docs.items():
            if self.kind_of(path) != "phase":
                continue
            lines = [line for _, line in plain_lines(text)]
            self.pace(path, lines)
            order, listed, batches = self.card_list(path, lines, card_states)
            self.batches(path, order, batches, card_states)
            for cp in sorted(card_states):
                if cp.startswith(self.lay.card_dir(path)) and cp not in listed:
                    self.add("작업 카드", f"{path} {card_states[cp][0]}", f"카드 파일 {cp}이 목록에 없음")

    def card_files(self):
        """카드 파일마다 제목과 필드. {카드 파일 경로: (ID, 상태 낱말)}을 돌려준다."""
        card_states = {}
        for path, text in self.docs.items():
            if self.kind_of(path) != "card":
                continue
            stem = os.path.basename(path)[:-3]
            lines = text.splitlines()
            head = lines[0] if lines else ""
            m = heading_task(self.lay, head)
            if not m or not head.startswith("# " + m[1]):
                self.add("작업 카드", path, "첫 줄이 '# <작업 ID> <이름>'이 아님")
                continue
            if m[1] != stem:
                self.add("작업 카드", path, f"파일 이름과 카드 ID({m[1]})가 다름")
            st = self.check_fields(f"{path} {m[1]}", text)
            card_states[path] = (m[1], state_word(st))
            if self.missing(self.lay.phase_of(path)):
                self.add("작업 카드", path, f"단계 파일 {self.lay.phase_of(path)}이 없음")
        return card_states

    def pace(self, path, lines):
        """단계 파일의 진행 방식 줄."""
        pace = [l for l in lines if l.startswith("- 진행 방식:")]
        if len(pace) > 1:
            self.add("작업 카드", path, "진행 방식 줄이 두 번 있음")
        for l in pace:
            if not re.match(r"^- 진행 방식:\s*(카드마다|단계 이어서)\s*(\(|$)", l):
                self.add("작업 카드", path, f"진행 방식 값 '{l[8:].strip()[:40]}' (카드마다/단계 이어서)")
            elif "단계 이어서" in l and not re.search(r"\(\d{4}-\d\d-\d\d 사용자\)", l):
                self.add("작업 카드", path, "단계 이어서에 정한 날짜와 사용자가 없음 (YYYY-MM-DD 사용자)")

    def card_list(self, path, lines, card_states):
        """단계 파일의 목록 줄과 카드 파일이 한 장씩 맞는지. ([작업 ID], {카드 파일 경로}, [(묶음 ID, [작업 ID], 상태, 절차, 앞에 나온 작업 수)])를 돌려준다."""
        folder, base = self.lay.card_dir(path), os.path.dirname(path)
        listed, order, batches = set(), [], []
        for line in lines:
            if line.startswith("- 묶음 "):
                bm = batch_item(self.lay, line)
                if not bm:
                    self.add("작업 카드", path, f"묶음 줄 형식: '{line[:60]}' (- 묶음 B1 (T-001, T-002): <느린 검증> — 대기)")
                else:
                    bid, ids, proc, bst, _ = bm
                    batches.append((bid, ids, bst, proc, len(order)))
                continue
            old = heading_task(self.lay, line)
            if old and old[0] > 1:
                self.add("작업 카드", f"{path} {old[1]}",
                         f"단계 파일 안 카드 본문: {folder}{old[1]}.md로 옮길 것")
                continue
            m = list_item(self.lay, line)
            if not m:
                continue
            tid, link, _, lst, _ = m
            expect = folder + tid + ".md"
            target = os.path.normpath(os.path.join(base, link_path(link) or "")).replace("\\", "/")
            if target != expect:
                self.add("작업 카드", f"{path} {tid}", f"목록 링크 {link}가 카드 파일 {expect}가 아님")
                continue
            listed.add(expect)
            order.append(tid)
            if lst not in CARD_STATES:
                self.add("작업 카드", f"{path} {tid}", f"목록 상태 값 '{lst}' (대기/진행/검증대기/완료/막힘)")
            if self.missing(expect):
                self.add("작업 카드", f"{path} {tid}", f"카드 파일 {expect}이 없음")
            elif lst in CARD_STATES and card_states.get(expect, (None, lst))[1] != lst:
                self.add("작업 카드", f"{path} {tid}",
                         f"목록 상태 '{lst}'와 카드 상태 '{card_states[expect][1]}'가 다름 (원본은 카드 파일)")
        return order, listed, batches

    def batches(self, path, order, batches, card_states):
        """단계 파일의 묶음 줄: 카드, 위치, 상태."""
        folder = self.lay.card_dir(path)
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
                open_ids = [i for i in ids if folder + i + ".md" not in self.unread and card_states.get(folder + i + ".md", (None, ""))[1] != "완료"]
                if open_ids:
                    self.add("작업 카드", where, f"묶음은 완료인데 완료가 아닌 카드: {', '.join(open_ids)}")

    def run(self):
        self.headers()
        self.lines()
        self.links()
        self.ids()
        self.phase_list()
        self.cards()
        total = sum(len(v) for v in self.problems.values())
        print(f"Docket 문서 사전 점검: 문서 {len(self.docs)}개, 링크 {self.links_checked}개 검사, 문제 {total}개")
        order = ["읽기", "머리말", "자리표시", "링크", "길이", "중복 ID", "정의 없는 ID", "단계 목록", "작업 카드"]
        for k in order:
            for line in self.problems.get(k, []):
                print(f"- [{k}] {line}")
        return 1 if total else 0


def main(argv):
    root, lay, code = open_repo(argv[1] if len(argv) > 1 else default_root(), "Docket precheck", to_stdout=True)
    return code or Check(root, lay).run()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
