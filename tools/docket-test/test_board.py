"""Docket 보드 시험: index.html의 함수를 Node.js로 그대로 돌린다. test_hooks.py가 함께 돌린다."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import board_view
from base import BATCH_LINES, DOC_STATES, FIELDS, HERE, LIST_LINES, MARKERS, MOCKUPS, NEXT_PHASES, PHASE_FILES, STATE_WORDS, WITH_RECORD, docket_format, git_init, next_cases, next_phase_files
from docket_paths import Layout
from docket_shot import find_browser


def board_page():
    with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
        return f.read()


def cut(a, b):
    """보드 파일에서 a부터 b 앞까지."""
    page = board_page()
    i = page.index(a)
    return page[i:page.index(b, i)] + "\n"


def run_node(code):
    """코드를 Node.js로 돌려 console.log로 낸 JSON을 돌려준다."""
    r = subprocess.run(["node", "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr.decode("utf-8", "replace"))
    return json.loads(r.stdout.decode("utf-8"))


class BoardVersion(unittest.TestCase):
    def test_same_as_plugin(self):
        root = os.path.join(HERE, "..", "..", "plugins", "docket")
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        shown = re.findall(r'^const VERSION = "([^"]+)"', board_page(), re.M)
        self.assertEqual(shown, [version], "보드에 표시하는 버전도 plugin.json과 함께 올려야 함")
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            shown = re.findall(r"^> \*\*(Status|상태): ([^,]+),", f.read(), re.M)
        self.assertEqual(shown, [("Status", version), ("상태", version)], "README의 영어와 한국어 상태 줄도 함께 올려야 함")
        toml, lock, conf = ((APP / f).read_text(encoding="utf-8") for f in ("Cargo.toml", "Cargo.lock", "tauri.conf.json"))
        self.assertEqual({
            "Cargo.toml": re.findall(r'^version = "([^"]+)"', toml, re.M),
            "Cargo.lock": re.findall(r'^name = "docket-board"\nversion = "([^"]+)"', lock, re.M),
            "tauri.conf.json": [json.loads(conf)["version"]],
        }, dict.fromkeys(("Cargo.toml", "Cargo.lock", "tauri.conf.json"), [version]), "로컬 보드 앱의 버전도 plugin.json과 함께 올려야 함")


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardPicks(unittest.TestCase):
    """글로 묻는 질문에서 보드가 만드는 답 버튼. index.html의 함수를 그대로 돌린다."""
    TABLE = ("## 흐름\n\n1. 만든다\n2. 저장한다\n3. 보낸다\n\n## 정해 주세요\n\n| 안 | 방식 | 영향 |\n| --- | --- | --- |\n"
             "| **가 (권장)** | **앱에서** 받음 | 하나라 쉬움 |\n| **나** | 통째로 받음 | 덜 만듦 |\n\n")
    CASES = [
        (TABLE + "백업은 어느 안으로 할까요?", ["가안으로 해 주세요.", "나안으로 해 주세요."]),
        (TABLE + "가안으로 할까요? 고칠 곳이 있으면 알려 주세요.", ["가안으로 해 주세요.", "나안으로 해 주세요."]),
        ("- **A. 크게**: 쉬움\n- **B. 작게** (추천): 빠름\n\n어느 쪽으로 할까요?", ["A안으로 해 주세요.", "B안으로 해 주세요."]),
        ("1. 지금 고침\n2. 나중에\n\n어느 쪽으로 할까요?", ["1번으로 해 주세요.", "2번으로 해 주세요."]),
        ("## 흐름\n\n1. 만든다\n2. 저장한다\n\n## 질문\n\n어디에 둘까요?", []),
        ("| # | 정도 |\n| --- | --- |\n| 1 | 높음 |\n| 2 | 낮음 |\n\n어떤 항목을 고칠까요?", []),
        ("고칠 곳이 있나요, 아니면 이대로 할까요?", []),
        ("이대로 커밋할까요?", ["네, 그렇게 해 주세요.", "아니요, 하지 마세요."]),
    ]

    def test_answers(self):
        code = cut("const JOBS =", "const live =") + cut("const plain =", "\n") + cut("const asked1 =", "function form(v)")
        code += "\nconsole.log(JSON.stringify(%s.map(t => picks(t, '').map(x => x[1]))));" % json.dumps([c[0] for c in self.CASES])
        for (text, want), got in zip(self.CASES, run_node(code)):
            with self.subTest(text[-40:]):
                self.assertEqual(got, want)


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardNext(unittest.TestCase):
    """보드의 '다음 작업'. 지금 하는 작업은 끝난 것으로 보고 고른다."""
    CASES = [  # (STATUS의 다음 작업, [(ID, 상태, 선행 작업)], 기대)
        ("T-001 가", [("T-001", "진행", "없음"), ("T-002", "대기", "T-001"), ("T-003", "대기", "T-002"), ("T-004", "대기", "없음")], "T-002"),
        ("T-001 가", [("T-001", "진행", "없음"), ("T-003", "대기", "T-002"), ("T-004", "대기", "없음"), ("T-002", "대기", "T-001")], "T-004"),
        ("없음", [("T-001", "막힘", "없음"), ("T-002", "대기", "T-001"), ("T-004", "대기", "없음")], "T-004"),
        ("T-004 나", [("T-001", "완료", "없음"), ("T-002", "대기", "T-001"), ("T-004", "대기", "없음")], "T-004"),
    ]

    def test_next(self):
        code = "let P;\n" + cut("const idsRe =", "\n") + cut("const field =", "const kind =") + cut("const live =", "\n")
        code += """\nconsole.log(JSON.stringify(%s.map(([next, l]) => { const cards = l.map(([id, state, pre]) => ({id, state, fields: [["선행 작업", pre]]}));
            return nextOf({status: {next}, L: {id: "T-[0-9]+"}, cur: {cards}, phases: [{cards}]}).id; })));""" % json.dumps([c[:2] for c in self.CASES])
        self.assertEqual(run_node(code), [c[2] for c in self.CASES])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardRevise(unittest.TestCase):
    """보드가 작업 전에 고칠 문서와 권한 명령에서 모든 형식의 작업 ID를 알아본다."""
    P, T = "P[0-9]{3,}[a-z]?", "T-[0-9]{3,}[a-z]?"
    LOCKS = [  # (작업 ID 정규식, 카드 ID, 고칠 문서 줄, 막는지)
        (P, "P001", "a.md §2: 빈 값 — D-001, P001 전에: 틀어짐", True),
        (P, "P001", "a.md §2: 빈 값 — D-001, P0012 전에: 틀어짐", False),
        (P, "P001", "a.md §2: 빈 값 — D-001, XP001 전에: 틀어짐", False),
        (P, "P001", "a.md §2: 빈 값 — D-001, 다음 개정 때 (P001에서 내림: 무관)", False),
        (T, "T-014", "a.md §2: 빈 값 — D-001, T-014 전에: 틀어짐", True),
        (T, "T-014", "a.md §2: 빈 값 — D-001, T-0141 전에: 틀어짐", False),
        (T, "T-014", "a.md §2: 빈 값 — D-001, T-014a 전에: 틀어짐", False),
    ]
    ADVISED = [  # (작업 ID 정규식, 답, 추천 명령)
        (P, "다음은 `/docket:next P001`입니다.", ["/docket:next P001"]),
        (P, "`/docket:verify B1` 뒤에 `/docket:revise 고칠 문서`", ["/docket:verify B1", "/docket:revise 고칠 문서"]),
        (T, "`/docket:next T-014`로 이어 가세요.", ["/docket:next T-014"]),
        ("", "`/docket:next T-014`로 이어 가세요.", ["/docket:next T-014"]),
        (T, "`/docket:next`로 시작하세요.", ["/docket:next"]),
        (T, "`/docket:ui 단계 3`으로 시안을 만드세요.", ["/docket:ui 단계 3"]),
        (T, "**/docket:ui 단계 3 확정**", ["/docket:ui 단계 3 확정"]),
        (T, "`/docket:ui T-001`을 하거나 `/docket:ui T-001 확정`으로 확정하세요.", ["/docket:ui T-001", "/docket:ui T-001 확정"]),
        (P, "/docket:ui P001 확정", ["/docket:ui P001 확정"]),
        ("(T|U)-[0-9]+", "`/docket:ui T-001`", ["/docket:ui T-001"]),  # 번호 묶음이 있는 정규식
        (T, "`/docket:ui`로 시작하세요.", ["/docket:ui"]),
        (T, "`/docket:ui T-001 고칠 곳: 제목을 크게`", []),  # 더 쓸 말이 있는 명령. 잘라서 보내면 다른 뜻이 된다
        (T, "/docket:ui T-001 고칠 곳: 제목을 크게", []),
        (T, "`/docket:ui <ID> 확정`", []),
        (T, "/docket:ui T-001 확정하면 됩니다", []),
        (T, "/docket:ui <ID> 확정", []),
        (T, "/docket:ui 단계 3-1", []),
        (T, "/docket:ui 단계 3.5", []),
        (T, "다음은 /docket:ui 단계 3.", ["/docket:ui 단계 3"]),
        (T, "`/docket:plan 단계 4`", ["/docket:plan"]),  # 시안이 아닌 명령은 전과 같다
        (".*", "/docket:ui P001; rm x", []),
        (".*", "/docket:next P001; rm x", []),  # 느슨한 정규식이 답의 글을 명령에 붙이지 못하게
    ]

    def test_ids(self):
        code = "let P;\n" + cut("const idsRe =", "\n") + cut("const field =", "const kind =") + cut("const JOBS =", "const live =") + cut("const live =", "\n")
        code += cut("function redo(p)", "const locks =") + cut("const ADV =", "const RUNS =")
        code += """const locked = ([id, tid, line]) => { const cards = [{id: tid, state: "대기", fields: []}];
              const r = redo({status: {next: tid + " 가", plain: {"고칠 문서": ["- " + line]}}, L: {id}, cur: {cards}, phases: [{cards}]}); return [r.must(tid).length > 0, r.at?.id === tid]; };
            console.log(JSON.stringify([%s.map(locked), %s.map(([id, text]) => advised(text, id).map(x => x[1]))]));""" % (
            json.dumps([c[:3] for c in self.LOCKS]), json.dumps([c[:2] for c in self.ADVISED]))
        locks, advised = run_node(code)
        self.assertEqual(locks, [[c[3], c[3]] for c in self.LOCKS])
        self.assertEqual(advised, [c[2] for c in self.ADVISED])

    SPOTS = [  # (마지막 명령, 진행 표시가 붙는 카드, 명령 뒤에 T-002에서 바뀐 것). T-002가 진행 중이다
        ("/docket:ui T-001", "T-001"),
        ("/docket:ui T-001 확정", "T-001"),
        ("/docket:ui T-001 고칠 곳: T-000처럼\n제목을 크게", "T-001"),
        ("/docket:ui 단계 3", None),
        ("/docket:ui", None),
        ("/docket:next T-001", "T-001"),
        ("/docket:next", "T-002"),
        ("/docket:plan T-001", "T-001"),
        ("/docket:plan", None),
        ("/docket:status", None),
        ("", "T-002"),
        ("/docket:next\nT-001은 빼고", "T-002"),  # 둘째 줄은 대상이 아니다
        ("/docket:ui 단계 3", None, "파일"),  # 시안 줄만 고친 것은 작업을 시작한 것이 아니다
        ("/docket:ui T-001 확정", "T-001", "파일"),
        ("/docket:ui T-001 확정", "T-002", "시작"),
        ("/docket:next T-001", "T-002", "파일"),
    ]

    def test_spot(self):
        """진행 표시: 시안을 만드는 동안에는 그 카드에 붙는다."""
        code = cut("const field =", "const kind =") + cut("const began =", "\n") + cut("const told =", "\n") + cut("const live =", "\n") + cut("function spot(o)", "function going()") + """
            const cards = ["T-000", "T-001", "T-002"].map(id => ({id, file: id, state: id === "T-002" ? "진행" : "대기", fields: []})), P = {when: new Map(), phases: [{cards}]};
            const $ = () => ({querySelector: () => null, querySelectorAll: s => s === "[data-card]" ? cards.map(c => ({dataset: {card: c.id}})) : []}), all = () => cards, running = () => null;
            console.log(JSON.stringify(%s.map(([cmd, , late]) => { P.when.set("T-002", late ? 9 : 0); cards[2].fields = late === "시작" ? [["시작", "2026-12-24 12:00"]] : [];
              return spot({t: {cmd, cmdAt: 1}})?.dataset.card || null; })));""" % json.dumps(self.SPOTS)
        self.assertEqual(run_node(code), [c[1] for c in self.SPOTS])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardStatus(unittest.TestCase):
    """현황 탭."""

    def test_bar_in_cell(self):
        """최근 작업 표의 칸에 든 `\\|`는 칸을 나누지 않고 `|`로 보인다. 표를 읽는 다른 곳과 같다."""
        page = board_page()
        i = page.index("  status() {")
        code = cut("const esc =", "\n") + cut("const dirOf =", "\n") + cut("const splitRow =", "\n") + "const md = s => esc(s), items = l => l.join(), tag = () => '';\nconst VIEW = {" + page[i:page.index("  feedback() {", i)] + "};\n"
        rows = ["| 작업 | 요약 | 일지 |", "| --- | --- | --- |", "| T-001 가 | a \\| b | [x](x.md) |", "| T-002 나 | 다 | - |"]
        code += "const P = {L: {status: 'docs/STATUS.md'}, status: {stage: '', sec: {'최근 작업': %s}}};\nconsole.log(JSON.stringify(VIEW.status()));" % json.dumps(rows)
        self.assertEqual(re.findall("<li>(.*?)</li>", run_node(code)), ["<b>T-001 가</b> a | b", "<b>T-002 나</b> 다"])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardReads(unittest.TestCase):
    """보드가 단계 파일, 카드, STATUS를 docket.sh card와 같은 기준으로 읽는다 (docket_format.py, docket_card.py의 open_tasks)."""

    def read(self, phase, cards, fix=""):
        """단계 파일의 줄과 {ID: 카드의 필드 줄}을 읽혀 카드, 기다리는 작업, 다음 작업, 막는 문서 수를 얻는다."""
        files = {"docs/plan/phase-1.md": "# 단계 1\n\n" + phase}
        files.update({f"docs/plan/phase-1/{i}.md": f"# {i} 이름\n\n{t}\n" for i, t in cards.items()})
        return self.read_files(files, fix)

    def read_files(self, files, fix=""):
        code = "let P;\n" + cut("const STATES =", ", SC =") + ";\n" + cut("const slash =", "\n") + cut("async function each(", "/* 카드가 생기기 전")
        code += cut("const field =", "const kind =") + cut("const live =", "\n")
        code += cut("function redo(p)", "const locks =") + cut("function sections(", "\n") + cut("function mockups(", "const undrawn")
        code += """const files = %s, fix = %s, d = {read: async p => { if (!(p in files)) throw new Error("ENOENT"); return files[p]; },
              list: async p => { const l = Object.keys(files).filter(f => dirOf(f) === p); if (!l.length) throw new Error("ENOENT"); return l.map(f => ({name: f.slice(p.length + 1), dir: false})); }};
            (async () => { const L = layout({}), phases = await each(Object.keys(files).filter(f => /^docs\\/plan\\/phase-[0-9]+\\.md$/.test(f)).sort(), f => readPhase(d, L, f, false)), ph = phases[0], status = {next: "없음", plain: sections(uncoded(fix))};
              const p = {L, status, cur: ph, phases}, r = redo(p);
              console.log(JSON.stringify({cards: ph.cards.map(c => [c.id, c.name, c.listed]), waits: Object.fromEntries(ph.cards.map(c => [c.id, waits(c, p)])), odd: ph.cards.map(c => [c.id, c.state, c.warn || "", c.reason || ""]),
                next: nextOf(p)?.id, locks: Object.fromEntries(ph.cards.map(c => [c.id, r ? r.must(c.id).length : 0]))})); })();""" % (json.dumps(files), json.dumps(fix))
        return run_node(code)

    @staticmethod
    def line(tid, tail="이름 — 대기"):
        return f"- [{tid}](phase-1/{tid}.md) {tail}\n"

    def test_list_lines(self):
        wait = "- 상태: 대기"
        for before, seen in (("```x```\n", True), ("```\n예시\n```\n", True), ("```\n", False), ("```\n```py\n", False), ("````\n```\n", False)):
            with self.subTest(before):
                got = self.read(before + self.line("T-001"), {"T-001": wait})
                self.assertEqual([c[0] for c in got["cards"]], ["T-001"] if seen else [])
        for tail, want in (("이름— 대기", ["이름", "대기"]), ("가 — 나 — 대기 (메모)", ["가 — 나", "대기"]), ("가 — 완료 — 대기", ["가 — 완료", "대기"]),
                           ("찾기—지우기", ["찾기—지우기", ""])):
            with self.subTest(tail):
                self.assertEqual(self.read(self.line("T-001", tail), {"T-001": wait})["cards"], [["T-001", *want]])

    def test_prerequisites(self):
        """T-001이 T-009를 기다리는지. 기다리면 다음 작업은 T-002다."""
        merged = "- 상태: %s\n- 합친 작업: T-009"
        cases = [  # (이름, 단계 파일에 더할 줄, 더할 카드, 선행 작업 값, 기다리는 작업)
            ("모르는 ID는 끝난 것", "", {}, "T-009", []),
            ("### 절", "### T-009 옛 작업\n\n- 상태: 대기\n", {}, "T-009", ["T-009"]),
            ("### 절 완료", "### T-009 옛 작업\n\n- 상태: 완료\n", {}, "T-009", []),
            ("체크박스", "- [ ] T-009 옛 작업\n", {}, "T-009", ["T-009"]),
            ("체크한 체크박스", "- [x] T-009 옛 작업\n", {}, "T-009", []),
            ("합친 작업", self.line("T-005", "남은 — 막힘"), {"T-005": merged % "막힘(이유)"}, "T-009", ["T-005"]),
            ("합친 작업 완료", self.line("T-005", "남은 — 완료"), {"T-005": merged % "완료"}, "T-009", []),
            ("목록에 없는 카드", "", {"T-009": "- 상태: 대기"}, "T-009", ["T-009"]),
            ("목록에 없는 카드에 합친 작업", "", {"T-005": merged % "검증대기"}, "T-009", []),
            ("여러 줄", "### T-009 옛 작업\n", {}, "\n  - T-008\n  - T-009", ["T-009"]),
            ("값 아래의 설명", "### T-009 옛 작업\n", {}, "없음\n  T-009는 관계없음", []),
        ]
        for name, more, cards, pre, want in cases:
            with self.subTest(name):
                got = self.read(self.line("T-001") + self.line("T-002") + more,
                                {"T-001": "- 상태: 대기\n- 선행 작업: " + pre, "T-002": "- 상태: 대기", **cards})
                self.assertEqual(got["waits"]["T-001"], want)
                self.assertEqual(got["next"], "T-002" if want else "T-001")
        got = self.read(self.line("T-001") + "### T-009 옛 작업\n", {"T-001": "- 상태: 대기\n- 선행 작업: T-009"})
        self.assertIsNone(got.get("next"), "대기 카드가 모두 기다리면 다음 작업이 없다")

    def test_same_next_as_card(self):
        """어긋난 문서에서도 기다리는 작업과 다음 작업이 card와 같다 (test_cards.py의 SharedTables.test_next와 같은 표)."""
        for name, files, wait in next_cases():
            with self.subTest(name):
                got = self.read_files(files)
                self.assertEqual(got["waits"]["T-001"], wait)
                self.assertEqual(got["next"], "T-002" if wait else "T-001")
                self.assertLessEqual(sum(c[0] == "T-009" for c in got["cards"]), 1)  # 체크박스와 카드가 두 장으로 보이지 않는다

    def test_unknown_state_shows(self):
        """card가 모르는 상태는 보드에 이유를 보인다. 완료로 시작하면 card도 끝난 것으로 보므로 완료 열에 둔다."""
        cards = {"T-001": "- 상태: 완료, 확인함", "T-002": "- 상태: 대기, 곧", "T-003": "- 크기: S", "T-004": "- 상태: 막힘(이유)"}
        got = self.read("".join(self.line(t) for t in cards), cards)["odd"]
        self.assertEqual(got, [["T-001", "완료", "알 수 없는 상태 '완료,'", ""], ["T-002", "대기", "알 수 없는 상태 '대기,'", ""], ["T-003", "대기", "상태 없음", ""], ["T-004", "막힘", "목록에는 대기", "이유"]])

        got = self.read("- [T-001](phase-1/T-001.md) 이름 - 대기\n- [x] **T-009 옛 작업**\n", {"T-001": "- 상태: 대기", "T-009": "- 상태: 막힘(이유)"})["odd"]
        self.assertEqual(got, [["T-001", "대기", "목록 줄에 상태 없음", ""], ["T-009", "막힘", "", "이유"]])

    def test_uncommitted_state(self):
        """커밋하지 않은 완료를 가리는 옛 상태도 같은 기준으로 읽고, 모르는 상태의 경고는 남긴다."""
        code = cut("const STATES =", ", SC =") + ";\n" + cut("const soft =", "\n") + cut("const dirOf =", "\n") + cut("const word =", "function coded(") + cut("async function uncommitted(", "async function each(")
        cases = [("- 상태: 진행", False, ["진행", ""]), ("- 상태: 검증대기 (B1)", False, ["검증대기", ""]), ("- 상태: 진행", True, ["진행", "모름"]),
                 ("- 상태： 진행", False, ["완료", "모름"]), ("- 상태: 진행, 곧", False, ["완료", "모름"])]
        code += """(async () => { const out = []; for (const [old, odd] of %s) { const c = {file: "p/T-001.md", state: "완료", warn: "모름", odd};
            await uncommitted({diff: async () => "diff --git a/p/T-001.md b/p/T-001.md\\n+++ b/p/T-001.md\\n@@ -3 +3 @@\\n-" + old + "\\n+- 상태: 완료\\n"}, [c]); out.push([c.state, c.warn]); }
            console.log(JSON.stringify(out)); })();""" % json.dumps([c[:2] for c in cases])
        self.assertEqual(run_node(code), [c[2] for c in cases])

    def test_old_task_can_be_next(self):
        """카드 파일이 없는 체크박스 작업은 card와 달리 보드에서 다음 작업이 될 수 있다. 보드는 그 작업을 카드로 바꾸는 단추를 보이기 때문이다."""
        self.assertEqual(self.read("- [ ] **T-009 옛 작업**\n", {})["next"], "T-009")

    def test_no_card_folder(self):
        self.assertEqual(self.read(self.line("T-001"), {})["cards"], [["T-001", "이름", "대기"]])

    def test_must_revise_in_code(self):
        must = "- a.md §1: 빈 값 — D-001, T-001 전에: 틀어짐\n"
        for fix, want in (("## 고칠 문서\n\n" + must, 1), ("## 고칠 문서\n\n```\n" + must + "```\n", 0), ("```\n## 고칠 문서\n```\n" + must, 0)):
            with self.subTest(fix):
                self.assertEqual(self.read(self.line("T-001"), {"T-001": "- 상태: 대기"}, fix)["locks"], {"T-001": want})


def read_project(files, archived, show, more=""):
    """보드의 readProject를 그대로 돌려 p를 얻고, show(p의 식)의 값을 돌려준다. files는 {경로: 글}, archived는 화면에서 연 보관 단계, more는 show가 쓸 JS."""
    code = "let P;\n" + cut("const STATES =", ", SC =") + ";\n" + cut("const slash =", "\n") + cut("const plain =", "\n")
    code += cut("async function uncommitted(", "const stamp =") + cut("const field =", "const kind =")
    code += cut("const bare =", "\n") + cut("const GROUPS =", "const chosen =") + cut("function mockups(", "const undrawn")
    code += """const files = %s, under = p => Object.keys(files).filter(f => f.startsWith(p + "/")), d = {root: "C:/x/proj", has: async p => p in files,
          read: async p => { if (!(p in files)) throw new Error("ENOENT"); return files[p]; },
          list: async p => { const l = [...new Set(under(p).map(f => f.slice(p.length + 1).split("/")[0]))]; if (!l.length) throw new Error("ENOENT"); return l.map(name => ({name, dir: !(p + "/" + name in files)})); }};
        readProject(d, %s).then(p => { P = p; console.log(JSON.stringify(%s)); });""" % (json.dumps(files), json.dumps(archived), show)
    return run_node(code + more)


def board_column(files, name, show, more, ui, chosen="*"):
    """보드 탭의 board()를 그대로 돌려 show(name 열의 HTML s와 탭 전체 h로 쓴 식)의 값을 돌려준다.

    more는 board()가 부르는 나머지(실제 코드나 대역)로, 시험마다 다르다. ui는 화면의 상태, chosen은 고른 단계."""
    page = board_page()
    i = page.index("  board() {")
    js = """const cur = {ui: %s}, chosen = () => %s, shown = () => P.phases.filter(h => chosen() === "*" || h.path === chosen()).flatMap(h => h.cards), all = shown, roomy = () => true, revising = () => "",
          ico = () => "", SC = {}, esc = x => x, star = l => l[0], recBtn = i => `<i>${P.recs[i].t}</i>`, cardBtn = c => `<i>${c.id}</i>`;
        const column = () => { cur.p = P; const h = VIEW.board(), s = (h.split('data-col="%s"')[1] || "").split("</section>")[0]; return %s; };
        """ % (json.dumps(ui), json.dumps(chosen), name, show)
    return read_project(files, [], "column()", js + more + cut("const latest =", "const recBtn") + "const VIEW = {" + page[i:page.index("  list() {", i)] + "};")


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardPhases(unittest.TestCase):
    """단계 목록과 지금 단계."""
    SHOW = "[p.cur?.path || null, track(p).map(x => x.no + ' ' + x.g), nextOf(p)?.id || null]"

    @staticmethod
    def phase(n, state, folder="docs/plan"):
        return {f"{folder}/phase-{n}.md": f"# 단계 {n}: 이름{n}\n\n- [T-00{n}](phase-{n}/T-00{n}.md) 일 — {state}\n",
                f"{folder}/phase-{n}/T-00{n}.md": f"# T-00{n} 일\n\n- 상태: {state}\n"}

    @staticmethod
    def project(rows, status, *phases):
        """rows: [(단계, 계획 칸의 링크, 상태)]"""
        files = {"docs/.docket.json": "{}", "docs/STATUS.md": f"# 연습 현황\n\n- 단계: {status}\n- 진행 중: 없음\n- 다음 작업: /docket:plan\n",
                 "docs/plan/roadmap.md": "# 로드맵\n\n## 단계\n\n| 단계 | 목표 | 완료 기준 | 계획 | 상태 |\n| --- | --- | --- | --- | --- |\n"
                                         + "".join(f"| {n} | 이름{n} | 됨 | {f'[계획]({f})' if f else '-'} | {st} |\n" for n, f, st in rows)}
        for p in phases:
            files.update(p)
        return files

    def test_byte_order_mark(self):
        """BOM이 있는 .docket.json도 읽는다 (스크립트는 utf-8-sig로 읽음)."""
        files = {**WITH_RECORD, "docs/.docket.json": "\ufeff" + WITH_RECORD["docs/.docket.json"]}
        self.assertEqual(read_project(files, [], "P.phases.map(h => h.path)"), ["docs/plan/phase-2.md"])

    def test_marker_is_not_an_object(self):
        """스크립트가 멈추는 파일은 보드도 열지 않고 같은 이유를 말한다."""
        for text in ("[]", "null", "0", '"글"'):
            with self.subTest(text), self.assertRaisesRegex(AssertionError, "파일의 형식이 잘못되어"):
                read_project({**WITH_RECORD, "docs/.docket.json": text, "docs/.ld.json": "{}"}, [], "1")

    def test_records_are_not_open(self):
        self.assertEqual(read_project(WITH_RECORD, [], "[P.phases.map(h => h.path), nextOf(P)?.id]"), [["docs/plan/phase-2.md"], "T-003"])

    def test_opened_archived_phase(self):
        """단계 파일이 없는 때에 보관된 단계를 열어 봐도 진행 중으로 나오지 않는다."""
        arc = "docs/archive/plan"
        files = self.project([(n, f"../archive/plan/phase-{n}.md", "완료") for n in (1, 2, 3)] + [(4, "", "대기")], "단계 3 완료 → 다음은 단계 4 계획",
                             *[self.phase(n, "완료", arc) for n in (1, 2, 3)])
        for archived in (None, f"{arc}/phase-2.md", f"{arc}/phase-3.md", True):
            with self.subTest(archived):
                self.assertEqual(read_project(files, archived, self.SHOW), [None, ["4 대기", "3 완료", "2 완료", "1 완료"], None])

    def test_draft_phase(self):
        """확정하지 않은 단계는 저절로 지금 단계가 되지 않고, 그 카드를 다음 작업으로 보이지 않는다 (docket_card.py의 next_task와 같은 기준)."""
        p1, p2 = "docs/plan/phase-1.md", "docs/plan/phase-2.md"
        head = "# 단계 2: 이름2\n\n- 리비전: 0.1   - 상태: %s\n"
        for state, stage, st1, st2, want in (("초안", "개발 단계 1", "완료", "대기", [p1, None]), ("검토됨", "개발 단계 1", "완료", "대기", [p1, None]), ("확정", "개발 단계 1", "완료", "대기", [p2, "T-002"]),
                                             (None, "개발 단계 1", "완료", "대기", [p2, "T-002"]), ("초안", "개발 단계 1", "대기", "대기", [p1, "T-001"]),
                                             ("초안", "개발 단계 2 (phase-2.md)", "완료", "대기", [p2, None]), ("초안", "개발 단계 1", "완료", "진행", [p2, "T-003"])):
            with self.subTest(state, stage=stage, st1=st1, st2=st2):
                files = self.project([(1, "phase-1.md", "진행"), (2, "phase-2.md", "대기")], stage, self.phase(1, st1), self.phase(2, st2))
                files[p2] = files[p2].replace("# 단계 2: 이름2\n", head % state if state else "# 단계 2: 이름2\n") + "- [T-003](phase-2/T-003.md) 일 — 대기\n"
                files["docs/plan/phase-2/T-003.md"] = "# T-003 일\n\n- 상태: 대기\n- 선행 작업: T-002\n"
                self.assertEqual(read_project(files, [], "[p.cur.path, nextOf(p)?.id || null]"), want)

    def test_same_next_phase_as_card(self):
        """card가 STATUS에 적은 다음 작업을 그대로 보인다 (test_cards.py의 SharedTables.test_next_phases와 같은 표). `단계` 줄에는 파일 이름이 없다."""
        for name, one, two, at, want in NEXT_PHASES:
            with self.subTest(name):
                files = {**self.project([(1, "phase-1.md", "진행"), (2, "phase-2.md", "대기")], "개발 단계 1"), **next_phase_files(one, two)}
                files["docs/STATUS.md"] = files["docs/STATUS.md"].replace("/docket:plan", f"{want} 이름 (/docket:next)" if want else "phase-1 작업 끝 → /docket:phase-end")
                self.assertEqual(read_project(files, [], "nextOf(p)?.id || null"), want)

    def test_last_finished_phase(self):
        """끝난 단계가 여럿이고 다음 단계가 초안이면 마지막에 끝난 단계가 지금 단계다."""
        files = self.project([(n, f"phase-{n}.md", "진행") for n in (1, 2, 3)], "개발", self.phase(1, "완료"), self.phase(2, "완료"), self.phase(3, "대기"))
        files["docs/plan/phase-3.md"] = files["docs/plan/phase-3.md"].replace("\n\n", "\n\n- 리비전: 0.1   - 상태: 초안\n\n", 1)
        self.assertEqual(read_project(files, [], "p.cur.path"), "docs/plan/phase-2.md")

    def test_draft_phase_alone(self):
        """초안인 단계만 남았으면 지금 단계로 보이지만 다음 작업은 고르지 않는다. STATUS가 그 카드를 적었으면 그대로 보인다."""
        files = self.project([(2, "phase-2.md", "대기")], "단계 1 완료", self.phase(2, "대기"))
        files["docs/plan/phase-2.md"] = files["docs/plan/phase-2.md"].replace("\n\n", "\n\n- 리비전: 0.1   - 상태: 초안\n\n", 1)
        self.assertEqual(read_project(files, [], "[p.cur.path, nextOf(p)?.id || null]"), ["docs/plan/phase-2.md", None])
        files["docs/STATUS.md"] = files["docs/STATUS.md"].replace("/docket:plan", "T-002 일 (/docket:next)")
        self.assertEqual(read_project(files, [], "nextOf(p)?.id || null"), "T-002")

    def test_working_mark(self):
        """진행 중 표시는 지금 단계에만 붙는다. 지금 단계가 없을 때 단계 파일이 없는 `진행` 줄에 붙지 않는다."""
        code = cut("const esc =", "\n") + cut("const plain =", "\n") + cut("const STATES =", "\n") + cut("const GROUPS =", "\n") + cut("function rail()", "function planned()")
        code += """let html = "", tab = "board"; const DOTS = "", cur = {ui: {}}, h = {path: "a.md", cards: []}, able = () => false, chosen = () => "*", mood = () => ({k: "run"}), put = (id, x) => html = x;
            const $ = () => ({setAttribute() {}, classList: {remove() {}, toggle() {}}, contains: () => false}), document = {}; let P;
            console.log(JSON.stringify([undefined, h].map(now => { P = {cur: now, road: [1], track: [{g: "진행 중", key: "x", no: "4", name: "가", h: now}]}; rail(); return html.includes('<span class="su">진행 중'); })));"""
        self.assertEqual(run_node(code), [False, True])

    def test_current_phase(self):
        """계획 폴더에 단계 파일이 있으면: STATUS에 적힌 것, 남은 카드가 있는 것, 첫 단계 순서로 고른다."""
        p1, p2 = "docs/plan/phase-1.md", "docs/plan/phase-2.md"
        for status, st1, st2, want in (("개발 단계 2 (phase-2.md)", "대기", "대기", p2), ("개발", "완료", "대기", p2), ("개발", "완료", "완료", p1)):
            for archived in (None, True):
                with self.subTest(status, st1=st1, st2=st2, archived=archived):
                    files = self.project([(0, "../archive/plan/phase-0.md", "완료"), (1, "phase-1.md", "대기"), (2, "phase-2.md", "대기")], status,
                                         self.phase(0, "완료", "docs/archive/plan"), self.phase(1, st1), self.phase(2, st2))
                    self.assertEqual(read_project(files, archived, "p.cur.path"), want)


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardDone(unittest.TestCase):
    """완료 열과 검증대기 열의 순서, 기록의 자리."""

    def column(self, logs, n=3, done=30, waiting=(), q="", name="완료", second=99, chosen="*", word="검증대기"):
        """보드 탭의 name 열을 그대로 만들어 위에서부터 카드 ID와 기록 이름을 돌려준다. logs: {달: [(제목, 본문)]}, second: 이 번호부터 단계 2, word: waiting의 상태."""
        ids = [f"T-{i:03}" for i in range(1, n + 1)]
        state = {i: word if i in waiting else "완료" for i in ids}
        files = BoardPhases.project([(1, "phase-1.md", "진행")], "개발 단계 1 (phase-1.md)", {
            f"docs/plan/phase-{p}.md": f"# 단계 {p}: 이름\n\n" + "".join(f"- [{i}](phase-{p}/{i}.md) 일 — {state[i]}\n" for i in l) for p, l in ((1, ids[:second - 1]), (2, ids[second - 1:])) if l})
        files.update({f"docs/plan/phase-{p}/{i}.md": f"# {i} 일\n\n- 상태: {state[i]}\n" for p in (1, 2) for i in ids})
        files.update({f"docs/log/{m}.md": f"# 일지 {m}\n\n" + "".join(f"## {h} — {m}-10\n\n{b}\n\n" for h, b in l) for m, l in logs.items()})
        stubs = 'const running = () => null, review = () => "", sign = () => "", groups = () => [];'
        show = r"[...s.matchAll(/<i>(.*?)<\/i>|(\d+개 더 보기)/g)].map(x => x[1] || x[2])"
        return board_column(files, name, show, stubs, {"q": q, "bt": "", "done": done}, chosen)

    def test_latest_first(self):
        """단계 목록이 아니라 일지에 적힌 순서로, 최근 것이 위에 나온다. 달이 바뀌어도 같다."""
        self.assertEqual(self.column({"2026-01": [("T-003 일", ""), ("T-001 일", ""), ("T-002 일", "")]}), ["T-002", "T-001", "T-003"])
        self.assertEqual(self.column({"2026-02": [("T-001 일", "")], "2026-01": [("T-003 일", ""), ("T-002 일", "")]}), ["T-001", "T-002", "T-003"])

    def test_batch_is_the_end(self):
        """묶음 검증을 통과한 때가 완료된 때다. 통과하지 못한 작업과 `고침` 기록은 차례를 바꾸지 않는다."""
        logs = {"2026-01": [("T-001 일", ""), ("T-002 일", ""), ("T-003 일", ""),
                            ("묶음 검증 단계 1 B1", "- 대상: T-001, T-002\n- 결과: T-001 PASS (전에는 실패), T-002 미확인: 화면")]}
        self.assertEqual(self.column(logs), ["묶음 B1 검증", "T-001", "T-003", "T-002"])
        logs["2026-01"] += [("T-003 고침", ""), ("묶음 검증 단계 1 B1", "- 대상: T-002\n- 결과: T-002 PASS")]
        self.assertEqual(self.column(logs), ["묶음 B1 검증", "T-002", "묶음 B1 검증", "T-001", "T-003"])

    def test_batch_reasons(self):
        """`결과:`의 이유에 다시 나온 작업은 차례를 바꾸지 않고, 작업마다 처음 나온 판정을 본다. `고침:`도 고침 기록이다."""
        for target, result, top in (("T-002", "T-002 미확인: T-001의 화면이 없어 보지 못함", ["T-003", "T-002", "T-001"]),
                                    ("T-001, T-002", "T-001 PASS, T-002 미확인: T-001 실패 때와 같음", ["T-001", "T-003", "T-002"])):
            with self.subTest(result):
                logs = {"2026-01": [("T-001 일", ""), ("T-002 일", ""), ("T-003 일", ""), ("묶음 검증 단계 1 B1", f"- 대상: {target}\n- 결과: {result}"), ("T-002 고침: 요약", "")]}
                self.assertEqual(self.column(logs), ["묶음 B1 검증"] + top)

    def test_phases_and_other_columns(self):
        """단계가 섞여도 완료된 차례로 나오고, 단계 하나를 고르면 그 단계의 기록만 나온다. 대기 열은 목록의 순서다."""
        logs = {"2026-01": [("T-003 일", ""), ("문서 개정", ""), ("T-001 일", ""), ("구조 점검", ""), ("T-004 일", ""), ("T-002 일", "")]}
        self.assertEqual(self.column(logs, 4, second=3), ["T-002", "T-004", "구조 점검", "T-001", "문서 개정", "T-003"])
        self.assertEqual(self.column(logs, 4, second=3, chosen="docs/plan/phase-2.md"), ["T-004", "문서 개정", "T-003"])
        self.assertEqual(self.column(logs, 4, second=3, done=2), ["T-002", "T-004", "2개 더 보기"])
        self.assertEqual(self.column(logs, 4, waiting=["T-001", "T-003", "T-004"], word="대기", name="대기"), ["T-001", "T-003", "T-004"])

    def waiting(self, logs, batches="", ids=("T-001", "T-002", "T-003"), commit=(), run="없음", name="검증대기"):
        """실제 groups로 만든 name 열을 [상자 이름, 카드, …]로, 뒤에 보내는 명령들을 돌려준다. ids는 모두 검증대기, commit은 검증을 마치고 커밋만 남은 작업."""
        files = BoardPhases.project([(1, "phase-1.md", "진행")], "개발 단계 1 (phase-1.md)", {
            "docs/plan/phase-1.md": "# 단계 1: 이름\n\n" + "".join(f"- [{i}](phase-1/{i}.md) 일 — 검증대기\n" for i in ids) + batches})
        files["docs/STATUS.md"] = files["docs/STATUS.md"].replace("- 진행 중: 없음", "- 진행 중: " + run)
        files.update({f"docs/plan/phase-1/{i}.md": f"# {i} 일\n\n- 상태: 검증대기\n" for i in ids})
        files["docs/log/2026-01.md"] = "# 일지\n\n" + "".join(f"## {h} — 2026-01-10\n\n{b}\n\n" for h, b in logs)
        real = cut("const jico =", "/* 지금 해야 할") + cut("const holds =", "const PACE =") + cut("function redo(p)", "const locks =") + cut("function running(o)", "function spot(o)")
        real += 'const road = () => "", able = () => true, bigCard = c => c.id, DOTS = "", talk = null, hue = () => "";'
        show = r"""(() => { for (const c of P.phases[0].cards) if (%s.includes(c.id)) c.commit = "완료"; const h = VIEW.board(), s = (h.split('data-col="%s"')[1] || "").split("</section>")[0];
            return [[...s.matchAll(/<b>(.*?)<\/b>|<i>(T-.*?)<\/i>/g)].map(x => x[1] || x[2]), [...s.matchAll(/data-run="(.*?)"/g)].map(x => x[1])]; })()""" % (json.dumps(list(commit)), name)
        return board_column(files, name, show, real, {"done": 30})

    B12 = "- 묶음 B1 (T-001, T-002): 기기 — 대기\n- 묶음 B2 (T-003, T-004): 기기 — 대기\n"

    def test_waiting_latest_first(self):
        """검증대기 열은 상자 안의 카드도 상자도 최근에 구현을 마친 것이 위다. 보내는 명령은 목록의 순서 그대로다."""
        logs = [("T-003 일", ""), ("T-001 일", ""), ("T-002 일", "")]
        self.assertEqual(self.waiting(logs), [["묶음 없는 작업", "T-002", "T-001", "T-003"], ["/docket:verify T-001 T-002 T-003"]])
        one = "- 묶음 B1 (T-001, T-002, T-003): 기기 — 대기\n"
        self.assertEqual(self.waiting(logs, one), [["묶음 B1", "T-002", "T-001", "T-003"], ["/docket:verify B1"]])
        four = ("T-001", "T-002", "T-003", "T-004")
        logs = [("T-001 일", ""), ("T-004 일", ""), ("T-002 일", ""), ("T-003 일", "")]
        self.assertEqual(self.waiting(logs, self.B12, four)[0], ["묶음 B2", "T-003", "T-004", "묶음 B1", "T-002", "T-001"])
        self.assertEqual(self.waiting(logs[:3], self.B12, four)[0], ["묶음 B1", "T-002", "T-001", "묶음 B2", "T-004", "T-003"])

    def test_waiting_order_holds(self):
        """통과하지 못한 묶음 검증과 `고침`은 차례를 바꾸지 않고, 일지에 없는 작업은 아래에 목록의 뒤부터 온다."""
        logs = [("T-001 일", ""), ("T-002 일", ""), ("T-003 일", ""), ("묶음 검증 단계 1 B1", "- 대상: T-001\n- 결과: T-001 FAIL: 화면"), ("T-001 고침", "")]
        self.assertEqual(self.waiting(logs)[0], ["묶음 없는 작업", "T-003", "T-002", "T-001"])
        self.assertEqual(self.waiting(logs[1:2])[0], ["묶음 없는 작업", "T-002", "T-003", "T-001"])

    def test_waiting_moved(self):
        """검증 중이거나 커밋만 남아 진행 열로 옮겨진 상자도 같은 차례다."""
        four, logs = ("T-001", "T-002", "T-003", "T-004"), [("T-002 일", ""), ("T-001 일", ""), ("T-003 일", ""), ("T-004 일", "")]
        cards = [x for x in self.waiting(logs, self.B12, four, run="묶음 검증 (B1)", name="진행")[0] if x.startswith("T-")]
        self.assertEqual(cards, ["T-001", "T-002"])
        logs.append(("묶음 검증 단계 1 T-001 T-002 T-003 T-004", "- 대상: T-001, T-002, T-003, T-004\n- 결과: T-001 PASS, T-002 PASS, T-003 PASS, T-004 PASS"))  # 커밋을 묻기 전에 이미 적혀 있다
        self.assertEqual(self.waiting(logs, self.B12, four, commit=four, name="진행")[0], ["묶음 B2 결과", "T-004", "T-003", "묶음 B1 결과", "T-001", "T-002"])

    def test_not_in_log(self):
        """일지에 없는 작업은 있는 작업 아래에 목록의 뒤부터 나오고, 더 보기는 최근 것부터 센다."""
        logs = {"2026-01": [("T-004 일", ""), ("T-001 일", "")]}
        self.assertEqual(self.column(logs, 5), ["T-001", "T-004", "T-005", "T-003", "T-002"])
        self.assertEqual(self.column(logs, 5, done=2), ["T-001", "T-004", "3개 더 보기"])

    def test_records_in_time(self):
        """점검과 개정 기록은 바로 앞에 끝난 작업 위에 나온다. 검증대기 작업은 완료 열에 없다."""
        logs = {"2026-01": [("T-003 일", ""), ("구조 점검", ""), ("T-001 일", ""), ("T-002 일", ""), ("문서 개정", "")]}
        self.assertEqual(self.column(logs), ["문서 개정", "T-002", "T-001", "구조 점검", "T-003"])
        self.assertEqual(self.column(logs, waiting=["T-002"]), ["문서 개정", "T-001", "구조 점검", "T-003"])
        self.assertEqual(self.column(logs, q="일"), ["T-002", "T-001", "T-003"])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardJobs(unittest.TestCase):
    """STATUS의 특수 작업을 보드가 진행 열에 보인다."""

    def test_same_names(self):
        """보드와 docket_format.py가 같은 이름을 쓴다."""
        self.assertEqual(run_node(cut("const JOBS =", "const live =") + "console.log(JSON.stringify(Object.values(JOBS).map(j => j.t)));"), list(docket_format.JOBS))

    def column(self, line, state="완료", talk="null"):
        """진행 열을 그대로 만들어 [진행 열, 카드가 없을 때의 안내인가, 개수]를 얻는다. talk: [t, ans]"""
        files = BoardPhases.project([(1, "phase-1.md", "진행")], "개발 단계 1 (phase-1.md)", BoardPhases.phase(1, state) if state else {})
        files["docs/STATUS.md"] = files["docs/STATUS.md"].replace("- 진행 중: 없음", "- 진행 중: " + line)
        real = cut("const jico =", "/* 지금 해야 할") + cut("const holds =", "const PACE =") + cut("function redo(p)", "const locks =") + cut("function running(o)", "function spot(o)")
        real += f'const road = () => "", able = () => true, bigCard = c => c.id, DOTS = "", talk = {talk};'
        show = r"""[s.replace(/<svg.*?<\/svg>/g, ""), h.includes("작업 카드를 만들기까지"), (s.match(/<span>(\d+)</) || [])[1] || ""]"""
        return board_column(files, "진행", show, real + "[cur.t, cur.ans] = talk || [];", {"done": 30})

    def test_phase_end(self):
        """단계 정리가 STATUS에 있으면 진행 열에 보이고, 지워지면 없어진다. 개수에는 넣지 않는다."""
        line = "단계 정리 (단계 1)"
        html, _, n = self.column(line, talk='[{live: true, work: true, cmd: "/docket:phase-end", cmdAt: 1}]')
        self.assertIn('data-job="phase-end"', html)
        self.assertIn("<b>단계 1</b>", html)
        self.assertNotIn("이어서 하기", html)
        self.assertEqual(n, "0")
        self.assertNotIn("data-job", self.column("없음")[0])

    def test_phase_end_stopped(self):
        """움직이는 대화가 없으면 멈춤으로 보이고 이어서 할 수 있다. 다른 특수 작업과 같다."""
        for line, name, cmd in (("단계 정리 (단계 1)", "단계 1 — 멈춤", "/docket:phase-end 단계 1"), ("구조 점검", "멈춤", "/docket:restructure")):
            with self.subTest(line):
                html = self.column(line)[0]
                self.assertIn(f"<b>{name}</b>", html)
                self.assertIn(f'data-run="{cmd}"', html)
                late = '[{live: false, work: true, busy: true, cmd: "/docket:next", cmdAt: 1}]'  # 다음 작업을 시키는 것은 이 일을 이어서 하는 것이 아니다
                self.assertIn(f"<b>{name}</b>", self.column(line, talk=late)[0])
                self.assertNotIn("멈춤", self.column("문서 개정 (고칠 문서)", talk=late)[0])

    def test_phase_end_after_archive(self):
        """단계 파일을 보관 폴더로 옮겨 카드가 없어도 커밋할 때까지 보인다. 단계 정리가 아니면 전처럼 안내가 나온다."""
        self.assertIn('data-job="phase-end"', self.column("단계 정리 (단계 1)", state="")[0])
        self.assertEqual(self.column("없음", state="")[1], True)
        code = cut("const esc =", "\n") + cut("const JOBS =", "const live =") + cut("const named =", "\n") + cut("function before(p)", "const cells =") + """const projs = new Map(), l = [{name: "개발 계획", now: true}];
            console.log(JSON.stringify([{k: "phase-end", of: "단계 1"}, null].map(job => before({stages: l, job})[1][1])));"""
        self.assertEqual(run_node(code), ["<p>단계 정리 (단계 1)</p>", "<p>없음</p>"])  # 위쪽 요약


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardReply(unittest.TestCase):
    """대화 기록에서 답을 읽는 reply를 그대로 돌린다. 앱의 파일과 명령은 대역이다."""

    def run_steps(self, steps, win=True):
        """steps: 기록(lines 식의 목록)과 앱의 상태를 바꾸는 JS. 단계마다 reply를 한 번 부르고 o.ans를 모은다."""
        code = "let host, desktop, cur, P;\n" + cut("const korean =", "\n") + cut("const soft =", "\n") + cut("const API =", "const connect =")
        code += cut("const JOBS =", "const live =") + cut("const plain =", "\n") + cut("const asked1 =", "function form(v)") + cut("function trail(", "setInterval(() => { for (const o of projs")
        code += """let now = "~/.claude/projects/C--x/abc-1.jsonl", during = () => {}, log = "", limit = 1e9, tailFails = "", m = 0, reads = [], shown = 0;
            const F = "~/.claude/projects/C--x/abc-1.jsonl", N = F.replace("abc", "new"), logNames = () => [now], logFile = async () => now, strip = () => {}, ring = () => {}, bar = () => {};
            let serial = 1; const at = n => new Date(1e12 + n * 1000).toISOString(), row = (type, n, content, more) => JSON.stringify({type, uuid: "" + serial++, timestamp: at(n), message: {content}, ...more}) + "\\n";
            const say = (n, t) => row("assistant", n, [{type: "text", text: t}]), ask = (n, t) => row("user", n, t), cmd = (n, c, a) => row("user", n, `<command-name>${c}</command-name><command-args>${a}</command-args>`);
            const review = (n, id) => row("assistant", n, [{type: "tool_use", id: "u" + id, name: "Agent", input: {subagent_type: "docket:code-reviewer", description: "리뷰"}}]) + job(n, id);
            const job = (n, id) => row("user", n, [{type: "tool_result", tool_use_id: "u" + id}], {toolUseResult: {status: "async_launched", agentId: id, description: "리뷰"}}), done = (n, id) => row("user", n, `<task-id>${id}</task-id>`, {origin: {kind: "task-notification"}});
            const pad = (n, bytes) => { const l = row("user", n, [{type: "tool_result", content: "가나다".repeat(300)}]); return l.repeat(Math.ceil(bytes / Buffer.byteLength(l))); };
            desktop = {os: {platform: async () => WIN ? "win32" : "darwin"}, fs: {stat: async f => { if (f !== F) throw new Error("ENOENT: no file"); return ({mtimeMs: m, size: Buffer.byteLength(log)}); },
                readFile: async () => { if (limit < 0) throw new Error("EIO: read"); if (Buffer.byteLength(log) > limit) throw new Error("EFBIG: file too large"); reads.push("all"); return log; }},
              childProcess: {spawn: (c, args) => { const on = {}, n = +(args.at(-1).match(/s.Length,(\\d+)/) || args.at(-1).match(/tail -c (\\d+)/))[1], b = Buffer.from(log); reads.push(n); during();
                let out = b.subarray(Math.max(0, b.length - n)).toString("base64") + "."; if (tailFails === "cut") out = out.slice(0, out.length / 2);
                setTimeout(() => { if (tailFails === "error") return on.error(new Error("ENOENT: powershell")); for (let i = 0; i < out.length; i += 65521) on.data(out.slice(i, i + 65521)); on.close(0); });
                return {stdout: {on: (e, f) => on.data = f}, on: (e, f) => on[e] = f, kill: async () => {}}; }}};
            host = artifactHost(desktop); const o = {d: {live: true}, t: {born: 1e12}}, out = [];
            (async () => { for (const step of [STEPS]) { step(); m++; o.rest = 0; reads = []; await reply(o); const a = o.ans; out.push(a && {text: a.text, wait: a.wait, cmd: a.cmd, said: a.said && (a.said - 1e12) / 1000, back: a.back?.id || null, act: a.act, fail: !!a.fail, reads, rest: Math.round((o.rest - Date.now()) / 1000), rev: (o.tr?.rev || []).map(x => !!x.done), l: (o.tr?.l || []).map(x => x.t), show: !!o.show}); }
              console.log(JSON.stringify(out)); })();""".replace("WIN ?", ("true" if win else "false") + " ?").replace("STEPS", ",\n".join("() => { %s }" % x for x in steps))
        return run_node(code)

    def test_small_log(self):
        """한도보다 작으면 통째로 읽고 명령을 부르지 않는다."""
        got = self.run_steps(['log = cmd(1, "/docket:next", "T-001") + say(2, "첫 답입니다.")', 'log += ask(3, "계속") + say(4, "이대로 커밋할까요?")'])
        self.assertEqual([(g["text"], g["wait"], g["cmd"], g["said"], g["reads"]) for g in got],
                         [("첫 답입니다.", False, "/docket:next T-001", 1, ["all"]), ("이대로 커밋할까요?", True, "/docket:next T-001", 3, ["all"])])
        self.assertEqual(got[1]["l"], ["첫 답입니다.", "이대로 커밋할까요?"])

    def test_what_user_said(self):
        """사용자의 말만 센다. 앱의 명령이 남긴 줄과 도구의 결과는 말이 아니고, 글과 그림을 함께 보낸 줄은 말이다."""
        got = self.run_steps(['log = ask(1, "시작") + say(2, "첫 답입니다.")', 'log += ask(3, "<local-command-stdout>끝</local-command-stdout>")',
                              'log += row("user", 4, [{type: "tool_result", content: "값"}])', 'log += row("user", 5, [{type: "image"}, {type: "text", text: "이 화면이요"}])'])
        self.assertEqual([(g["text"], g["said"]) for g in got], [("첫 답입니다.", 1)] * 3 + [("아직 답이 없습니다.", 5)])

    def test_big_log(self):
        """한도를 넘은 뒤에도 답, 질문, 한 일이 바뀌고, 끝부분에 없는 명령과 뒤에서 도는 일은 알던 값을 지킨다."""
        for win in (True, False):
            with self.subTest(win=win):
                got = self.run_steps(['log = cmd(1, "/docket:next", "T-001") + job(2, "r1") + say(3, "첫 답입니다.")',
                                      'limit = 1e6; log += pad(4, 2.5e6) + say(5, "둘째 답입니다.")', 'log += say(6, "이대로 커밋할까요?")', 'log += done(7, "r1") + say(8, "마쳤습니다.")'], win)
                self.assertEqual([g["text"] for g in got], ["첫 답입니다.", "둘째 답입니다.", "이대로 커밋할까요?", "마쳤습니다."])
                self.assertEqual([g["wait"] for g in got], [False, False, True, False])
                self.assertEqual({g["cmd"] for g in got}, {"/docket:next T-001"})
                self.assertEqual([g["back"] for g in got], ["r1", "r1", "r1", None])
                self.assertEqual([g["reads"] for g in got[1:]], [[2000000, 16000000], [2000000], [2000000]])  # 사이가 2MB를 넘으면 전에 본 줄까지 읽는다
                self.assertEqual(got[3]["l"], [g["text"] for g in got])  # 같은 일을 두 번 적지 않는다

    def test_cut_lines(self):
        """어느 바이트에서 잘려도 온전한 줄만 쓴다. 끝의 쓰는 중인 줄도 답으로 읽지 않는다."""
        steps = ['limit = 10; log = pad(1, 2.2e6) + say(2, "가온 답입니다.")'] + ['log += "{\\"type\\":\\"assistant\\", 가"'] + ['log = "x" + log'] * 4
        for g in self.run_steps(steps):
            self.assertEqual((g["text"], g["fail"]), ("가온 답입니다.", False))

    def test_far_answer(self):
        """끝 2MB에 답이 없으면 더 앞까지 읽는다. 거기에도 없으면 알던 답을 지키고, 알던 답도 없으면 읽지 못한 것으로 알린다."""
        got = self.run_steps(['limit = 1e6; log = cmd(1, "/docket:plan", "") + say(2, "먼 답입니다.") + pad(3, 5e6)', 'log += pad(4, 14e6)'])
        self.assertEqual([(g["text"], g["cmd"], g["reads"]) for g in got], [("먼 답입니다.", "/docket:plan", [2000000, 16000000])] * 2)
        got = self.run_steps(['limit = 1e6; log = say(2, "먼 답입니다.") + pad(3, 17e6)', ""])
        self.assertEqual([g and g["fail"] for g in got], [None, True])

    def test_repeated_lines(self):
        """모드나 제목을 적은 줄은 똑같이 되풀이된다. 그 사이의 일을 빠뜨리지 않는다."""
        got = self.run_steps(['const mode = \'{"type":"mode","mode":"normal"}\\n\'; limit = 10; log = say(1, "첫 답입니다.") + mode',
                              'const mode = \'{"type":"mode","mode":"normal"}\\n\'; log += say(2, "둘째 답입니다.") + mode'])
        self.assertEqual(got[1]["l"], ["첫 답입니다.", "둘째 답입니다."])

    def test_far_growth(self):
        """읽는 사이에 2MB 넘게 늘면 전에 본 줄까지 더 읽는다. 거기까지도 없으면 뒤에서 돌던 일은 끝난 것으로 본다."""
        first = 'limit = 1e6; log = cmd(1, "/docket:next", "T-001") + review(2, "r1") + say(3, "첫 답입니다.")'
        got = self.run_steps([first, 'log += done(4, "r1") + cmd(5, "/docket:status", "") + pad(6, 2.5e6) + say(7, "둘째 답입니다.")'])
        self.assertEqual([(g["back"], g["cmd"], g["rev"]) for g in got], [("r1", "/docket:next T-001", [False]), (None, "/docket:status", [True])])
        self.assertEqual(got[1]["reads"], [2000000, 16000000])
        got = self.run_steps([first, 'log += pad(4, 17e6) + say(5, "둘째 답입니다.")'])
        self.assertEqual([(g["back"], g["rev"]) for g in got], [("r1", [False]), (None, [True])])

    def test_new_talk(self):
        """읽는 동안 새 대화를 열면 옛 대화의 답이나 안내를 새 대화에 붙이지 않는다."""
        for bad in ("", 'tailFails = "error"; o.miss = 1;'):
            with self.subTest(bad):
                got = self.run_steps(['limit = 10; log = say(1, "이대로 커밋할까요?"); %s during = () => { now = N; o.t = {born: 1e12}; o.ans = null; }' % bad, "during = () => {}"])
                self.assertEqual(got, [None, None])

    def test_keep_known(self):
        """끝부분에 답이 없어도 새로 하는 일은 보인다. 잠깐 읽지 못했다가 다시 읽히면 알던 값이 돌아온다."""
        got = self.run_steps(['log = cmd(1, "/docket:next", "") + job(2, "r1") + say(3, "첫 답입니다.")',
                              'limit = 1e6; log += pad(4, 10e6)', 'log += pad(4, 10e6) + row("assistant", 5, [{type: "tool_use", id: "u9", name: "Bash", input: {description: "빌드"}}])',
                              'tailFails = "cut"', "", 'tailFails = ""'])
        self.assertEqual([g["act"] for g in got], ["첫 답입니다.", "첫 답입니다.", "빌드", "빌드", "", "빌드"])
        self.assertEqual([(g["text"], g["back"]) for g in got if not g["fail"]], [("첫 답입니다.", "r1")] * 5)
        self.assertEqual([g["fail"] for g in got], [False, False, False, False, True, False])
        self.assertEqual([g["rest"] for g in got[3:5]], [5, 5])  # 오래 걸린 실패 뒤에도 곧 다시 읽는다

    def test_cannot_read(self):
        """읽지 못하면 옛 답을 두지 않고 알린다. 다시 읽히면 답으로 돌아온다."""
        first = 'log = cmd(1, "/docket:next", "") + say(2, "이대로 커밋할까요?")'
        for bad, good in (('limit = 10; tailFails = "cut"', 'tailFails = ""'), ('limit = 10; tailFails = "error"', 'tailFails = ""'), ("limit = -1", "limit = 1e9")):
            with self.subTest(bad):
                got = self.run_steps([first, bad, "o.show = true", "o.show = false", good])
                if "error" in bad:  # 명령을 찾지 못한 것도 알린다
                    self.assertTrue(got[2]["fail"])
                self.assertEqual([g["fail"] for g in got], [False, False, True, True, False])
                self.assertEqual([g["wait"] for g in got], [True, True, False, False, True])
                self.assertIn("대화 기록을 읽지 못해", got[2]["text"])
                self.assertIn("**새 대화**", got[2]["text"])
                self.assertFalse(got[3]["show"], "접어 둔 안내를 다시 펴지 않는다")
                self.assertEqual({g["cmd"] for g in got}, {"/docket:next"})
        self.assertEqual(self.run_steps(['desktop.fs.stat = async () => { throw new Error("ENOENT: no file"); }', "", ""]), [None] * 3)  # 아직 기록이 없는 새 대화


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardTables(unittest.TestCase):
    """스크립트와 함께 쓰는 표 (base.py). 스크립트 쪽은 test_cards.py의 SharedTables가 본다."""
    CODE = cut("const slash =", "\n") + cut("const globRe =", "function table(") + cut("const field =", "function known(")

    def test_lines(self):
        got = run_node(self.CODE + """const id = layout({}).id, F = %s, S = %s, L = %s, B = %s;
            console.log(JSON.stringify([F.map(([t, k]) => { const c = {fields: fields("# T-001 이름\\n\\n" + t)}; return c.fields.some(f => f[0] === k) ? one(c, k) : null; }),
              F.map(([t, k]) => one({fields: fields(("# T-001 이름\\n\\n" + t).replace(/\\n/g, "\\r\\n"))}, k)), S.map(stateWord), L.map(l => listItem(id, l)), B.map(l => batchItem(id, l))]));""" % tuple(
            json.dumps(x) for x in ([f[1:3] for f in FIELDS], [s[0] for s in STATE_WORDS], [x[0] for x in LIST_LINES], [x[0] for x in BATCH_LINES])))
        self.assertEqual(got[0], [f[3] for f in FIELDS])
        self.assertEqual(got[1], [f[3] or "" for f in FIELDS])
        self.assertEqual(got[2], [s[1] for s in STATE_WORDS])
        self.assertEqual(got[3], [x[1] and list(x[1]) for x in LIST_LINES])
        self.assertEqual(got[4], [x[1] and list(x[1]) for x in BATCH_LINES])

    def test_markers(self):
        got = run_node(self.CODE + """console.log(JSON.stringify(%s.map(([m, r, o, a, b]) => { const L = layout(m), re = new RegExp("^(?:" + L.id + ")$");
            return [[...r, ...o].filter(p => isRecord(L, p)), re.test(a), re.test(b), L.pending, L.bad]; })));""" % json.dumps(MARKERS))
        for m, g in zip(MARKERS, got):
            with self.subTest(m[0]):
                self.assertEqual(g, [m[1], True, False, m[5], m[6]])

    def test_folders(self):
        """문서 위치가 스크립트의 Layout과 모두 같다. 보드는 폴더 끝의 /를 떼고 쓴다."""
        names = {"tech": "techStack", "adr": "decisions", "talk": "interview", "check": "checklist", "guide": "reviewGuide"}
        got = run_node(self.CODE + "console.log(JSON.stringify(%s.map(m => layout(m))));" % json.dumps([m[0] for m in MARKERS]))
        for m, g in zip(MARKERS, got):
            with self.subTest(m[0]):
                lay = Layout(m[0])
                mine = {k: v for k, v in g.items() if names.get(k, k) in lay.paths}
                self.assertEqual(mine, {k: lay.paths[names.get(k, k)].rstrip("/") for k in mine})
                self.assertEqual((len(mine), g["phases"]), (len(lay.paths), lay.phases))

    def test_phase_files(self):
        """단계로 읽는 문서가 스크립트와 같다. 저장소를 통째로 읽혀 본다."""
        for paths, phases, old, others in PHASE_FILES:
            with self.subTest(paths):
                files = {"docs/.docket.json": json.dumps({"paths": paths}), **{p: "# 글\n" for p in phases + old + others}}
                self.assertEqual(read_project(files, [], "[P.phases.map(h => h.path), P.old]"), [phases, old])

    def test_doc_states(self):
        got = run_node(cut("const docState =", "\n}") + "}\nconsole.log(JSON.stringify(%s.map(docState)));" % json.dumps([t for t, _ in DOC_STATES]))
        self.assertEqual(got, [w for _, w in DOC_STATES])

    def test_wrong_value_shows(self):
        self.assertRegex(cut("function draw(own", "\n}"), r"P\.L\.bad\.length \? `docs/\.docket\.json의")


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardMockups(unittest.TestCase):
    """확정되지 않은 시안이 있으면 시작 버튼 대신 시안 버튼과 이유를 보인다. 막는 기준은 card 명령과 같다."""

    def test_same_reading(self):
        """화면, 링크, 상태를 docket_format.py와 똑같이 읽는다."""
        texts = ["# T-001 이름\n\n- 상태: 대기\n" + lines for _, lines, _ in MOCKUPS]
        code = cut("function coded(", "function fields(") + cut("function mockups(", "const undrawn")
        code += "console.log(JSON.stringify(%s.map(t => mockups(t).map(m => [m.name, m.file, m.state]))));"
        want = [[list(m) for m in docket_format.mockups(t)] for t in texts]
        self.assertEqual(run_node(code % json.dumps(texts)), want)
        self.assertEqual(run_node(code % json.dumps([t.replace("\n", "\r\n") for t in texts])), want)

    def test_same_as_card(self):
        code = "let P;\n" + cut("const STATES =", ", SC =") + ";\n" + cut("const slash =", "\n") + cut("const word =", "function fields(") + cut("function mockups(", "const undrawn")
        code += cut("const JOBS =", "const live =") + cut("const live =", "\n") + cut("const undrawn =", "\n") + cut("const pens =", "\n") + cut("function orders(c)", "/* ---------- 카드 자세히")
        code += """const locks = c => c.must || [], waits = () => [], redo = () => ({l: P.must}), all = () => [], PACE = {};
            const see = ([state, text, must]) => { P = {must}; const c = {id: "T-001", state, must, mocks: mockups(text), phase: {cards: [], batches: []}}, o = orders(c);
              return [o.list.map(x => x[1]), o.why || "", o.list.filter(x => x[2]).map(x => x[0] + " " + x[2])]; };
            console.log(JSON.stringify(%s.map(see)));"""
        card = "# T-001 이름\n\n- 상태: 대기\n"
        cases = [(st, card + lines, []) for st in ("대기", "진행", "막힘") for _, lines, _ in MOCKUPS]
        got = run_node(code % json.dumps(cases))
        want = [locked for _ in range(3) for _, _, locked in MOCKUPS]
        for (st, text, _), locked, (cmds, why, how) in zip(cases, want, got):
            with self.subTest(st + text[-60:]):
                self.assertEqual("/docket:next T-001" not in cmds, locked)
                self.assertEqual(any(x.startswith("/docket:ui T-001") for x in cmds), locked)
                self.assertEqual("/docket:ui T-001" in cmds, locked and "필요" in text)
                self.assertEqual("/docket:ui T-001 확정" in cmds, locked and "필요" not in text)
                self.assertEqual(how, ["시안 고치기 fill"] if locked and "필요" not in text else [])  # 고칠 곳을 적기 전에 보내지 않는다
                self.assertEqual("시안을 확정해야" in why, locked)
        (cmds, why, _), = run_node(code % json.dumps([("대기", card + "- 시안: 필요\n", ["a.md: x"])]))
        self.assertIn("/docket:next T-001", cmds, "고칠 문서가 있으면 문서부터")
        self.assertIn("커밋한 뒤 시안을 확정하고", why)
        # 다른 작업이 진행 중이어도 시안은 만들고 확정할 수 있다
        busy = code.replace("all = () => []", 'all = () => [{id: "T-009", state: "진행", phase: {}}]')
        for lines, cmd in (("- 시안: 필요\n", "/docket:ui T-001"), ("- 시안: [home](a.png) — 초안\n", "/docket:ui T-001 확정")):
            (cmds, _, _), = run_node(busy % json.dumps([("대기", card + lines, [])]))
            self.assertEqual(cmds[0], cmd)
            self.assertNotIn("/docket:next T-001", cmds)
        (cmds, _, _), = run_node(code % json.dumps([("완료", card + "- 시안: 필요\n", [])]))
        self.assertEqual(cmds, [])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardLinks(unittest.TestCase):
    """본문의 링크: 프로젝트 폴더 안의 문서와 그림, HTML만 여는 버튼이 된다. 그림과 HTML은 설치한 앱에서만 연다."""
    KEPT = [  # (링크, 앱에서 여는 경로, 웹에서 여는 경로). 없으면 글로만 보인다
        ("x.md", "docs/plan/x.md", "docs/plan/x.md"),
        ("../spec/a.md#절-1", "docs/spec/a.md", "docs/spec/a.md"),
        ("../ui/home.png", "docs/ui/home.png", None),
        ("../ui/home.webp", "docs/ui/home.webp", None),
        ("../ui/home.html", "docs/ui/home.html", None),
        ("../../../x.md", None, None),
        ("x.txt", None, None),
        ("mailto:a@b.c", None, None),
    ]

    NEW = [  # 시안 자리의 링크와 같은 규칙
        ("../ui/home.jpeg", "docs/ui/home.jpeg", None),
        ("../ui/home.gif", "docs/ui/home.gif", None),
        ("../ui/home.htm", "docs/ui/home.htm", None),
        ("../ui/my%20home.png", "docs/ui/my home.png", None),
        ("a%20b.md", "docs/plan/a b.md", "docs/plan/a b.md"),
        ("a&b.md", "docs/plan/a&#38;b.md", "docs/plan/a&#38;b.md"),
        ("a%22%3E%3Cb.md", "docs/plan/a&#34;&#62;&#60;b.md", "docs/plan/a&#34;&#62;&#60;b.md"),
        ("%010%02.md", None, None),  # 글 표시가 쓰는 자리표시 글자
        ("/x.md", None, None),
        ("..%2F..%2F..%2Fx.md", None, None),
        ("C:/x.md", None, None),
    ]

    def opened(self, links):
        code = "let P;\n" + cut("const esc =", "\n") + cut("function join(", "\n") + cut("function md(", "const items =") + cut("const PIC =", "const beside =")
        got = run_node(code + """console.log(JSON.stringify([true, false].map(live => { P = {d: {live}}; return %s.map(l => md("[가](" + l + ")", "docs/plan")); })));""" % json.dumps(links))
        for l in got:
            for h in l:
                self.assertRegex(h, r'^(가|<button class="lnk" data-open="[^"<>]+">가</button>)$')
        return [[(re.search('data-open="([^"]+)"', h) or [None, None])[1] for h in l] for l in got]

    def test_kept(self):
        app, web = self.opened([c[0] for c in self.KEPT])
        self.assertEqual(list(zip(app, web)), [c[1:] for c in self.KEPT])

    def test_same_as_mockups(self):
        app, web = self.opened([c[0] for c in self.NEW])
        self.assertEqual(list(zip(app, web)), [c[1:] for c in self.NEW])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardPictures(unittest.TestCase):
    """시안 그림: 프로젝트 폴더 안의 것만 한도 안에서 읽고, 비교 이미지는 conventions §16의 이름으로 찾는다."""
    CARD = "docs/plan/phase-1"

    def setUp(self):
        self.code = cut("const slash =", "\n") + cut("function join(", "\n") + cut("const soft =", "\n") + "let host;\n" + cut("const API =", "const connect =")
        self.code += cut("const MAX_PIC =", "/* Docket은 카드를") + cut("const PIC =", "const openBtn =") + cut("async function picture(", "const SHOTS =")

    def test_paths(self):
        links = ["../../ui/phase-1/home.png", "../../ui/phase-1/my%20home.png#x", "../../../../밖.png", "../../..%2F..%2F..%2Fa.png",
                 "C:/a.png", "/a.png", "..\\..\\..\\..\\a.png", "https://example.com/a.png", "%E0%A4%A.png", ""]
        got = run_node(self.code + "console.log(JSON.stringify(%s.map(l => inside(%s, l))));" % (json.dumps(links), json.dumps(self.CARD)))
        self.assertEqual(got, ["docs/ui/phase-1/home.png", "docs/ui/phase-1/my home.png"] + [None] * 8)
        got = run_node(self.code + 'console.log(JSON.stringify([beside("docs/ui/phase-1/home.png", "T-003"), beside("docs/ui/v1.2/a.b.html", "T-1a")]));')
        self.assertEqual(got, ["docs/ui/phase-1/home-compare-T-003.png", "docs/ui/v1.2/a.b-compare-T-1a.png"])

    def test_read(self):
        """폴더 밖을 가리키는 링크, 10MB를 넘는 파일, 없는 파일은 읽지 않고 이유를 알린다."""
        got = run_node(self.code + """
            const size = {"C:/p/ok.png": 10, "C:/p/max.png": MAX_PIC, "C:/p/big.png": MAX_PIC + 1, "C:/pq/out.png": 10}, read = [];
            host = artifactHost({fs: {realpath: async f => { f = f.replace("C:/p/link.png", "C:/pq/out.png"); if (f !== "C:/p" && !(f in size)) throw new Error("ENOENT: " + f); return f.replace(/\\//g, "\\\\"); },
              stat: async f => ({size: size[f], mtimeMs: 1}), readFile: async (f, how) => { read.push(f + " " + how); return "AAAA"; }}});
            (async () => { const d = deskDisk("C:/p"), out = {}; for (const f of ["ok.png", "max.png", "big.png", "link.png", "none.png"]) { const x = await picture(d, f); out[f] = x.src || x.no; }
              console.log(JSON.stringify([out, read])); })();""")
        self.assertEqual(got[0], {"ok.png": "data:image/png;base64,AAAA", "max.png": "data:image/png;base64,AAAA", "big.png": "그림이 10MB보다 커서 보이지 않습니다.",
                                  "link.png": "프로젝트 폴더 밖의 파일이라 보이지 않습니다.", "none.png": "그림 파일이 없습니다."})
        self.assertEqual(got[1], ["C:/p/ok.png base64", "C:/p/max.png base64"])

    def test_picked_folder(self):
        """웹에서 고른 폴더: 같은 한도로 읽고, 다시 고르면 바뀐 시각을 알려 새 그림을 읽게 한다."""
        code = cut("const MAX_PIC =", "\n") + cut("function pickedDisk(", "async function each(") + cut("const PIC =", "const openBtn =")
        code += cut("async function picture(", "const SHOTS =") + """
            globalThis.FileReader = class { readAsDataURL() { this.result = "data:x;base64,QQ=="; this.onload(); } };
            const d = pickedDisk([["a.png", 10], ["b.png", MAX_PIC + 1]].map(([n, size]) => ({webkitRelativePath: "p/" + n, size, lastModified: 7})));
            (async () => console.log(JSON.stringify([await picture(d, "a.png"), await picture(d, "b.png"), await picture(d, "c.png"), await d.time("a.png")])))();"""
        self.assertEqual(run_node(code), [{"src": "data:image/png;base64,QQ=="}, {"no": "그림이 10MB보다 커서 보이지 않습니다."}, {"no": "그림 파일이 없습니다."}, 7])

    def test_sketched(self):
        """시안이 있는 것으로 볼 카드. `필요 없음`이나 끝난 카드에 남은 `필요`만으로는 시안 탭이 나오지 않는다."""
        code = cut("const live =", "\n") + cut("const undrawn =", "\n") + cut("const sketched =", "\n") + "console.log(JSON.stringify(%s.map(([state, ...mocks]) => sketched({state, mocks}))));"
        need, none, made = {"file": "", "state": "필요"}, {"file": "", "state": "필요 없음"}, {"file": "a.png", "state": ""}
        self.assertEqual(run_node(code % json.dumps([["대기"], ["대기", none], ["완료", need], ["대기", need], ["완료", made]])), [False, False, False, True, True])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardBrowse(unittest.TestCase):
    """폴더 고르기(browse)가 Docket을 쓰는 폴더를 새 표시 파일과 옛 이름으로 알아본다. 화면 비교 도구는 이 창을 열지 않는다."""

    def test_markers(self):
        page = board_page()
        code = page[page.index("const slash ="):page.index("/* ---------- Docket 문서 읽기")] + cut("const esc =", "\n") + cut("const STEPS =", "async function stages(")
        code += cut("const tagOf =", "async function chooser(") + """const HAS = ["C:/w/new/docs/.docket.json", "C:/w/old/docs/.ld.json", "C:/w/half/docs/.ld.json"], projs = new Map([["C:/w/old", {}]]), store = {set() {}}, el = {}, $ = id => el[id] ||= {};
            const host = {real: async p => p === "~" ? "C:/home" : p, list: async p => p === "C:/w" ? ["none", "old", "half", "new", ".git"].map(name => ({name, dir: true})) : [],
              has: async p => { if (p === "C:/w/half/docs/.docket.json") throw new Error("EACCES"); return HAS.includes(p); }};
            const rows = () => [...$("dirs").innerHTML.matchAll(/data-(use|go)="([^"]*)"(.*?)<\\/li>/g)].map(m => [m[1], m[2].replace(/&#(\\d+);/g, (_, n) => String.fromCharCode(n)), m[3].match(/class="tag[^>]*>([^<]*)/)?.[1] || ""]);
            (async () => { const out = []; for (const p of ["C:/w", "C:/w/new", "C:/w/old", "C:/w/none"]) { await browse(p); out.push(rows()); } console.log(JSON.stringify(out)); })();"""
        top, new, old, none = run_node(code)
        docket, opened = "Docket 프로젝트", "이미 열려 있음"
        self.assertEqual(top, [["use", "C:/w", ""], ["go", "C:/", ""], ["use", "C:/w/half", docket], ["use", "C:/w/new", docket], ["use", "C:/w/old", opened], ["go", "C:/w/none", ""]])
        self.assertEqual((new[0], old[0], none[0]), (["use", "C:/w/new", docket], ["use", "C:/w/old", opened], ["use", "C:/w/none", ""]))


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardSteps(unittest.TestCase):
    """작업 현황 카드의 단계와 최근 한 일. 대화 기록의 확실한 신호로만 넘어간다."""

    def test_steps(self):
        code = cut("const field =", "const kind =") + cut("const plain =", "\n") + cut("const korean =", "/* Claude의 마지막 답")
        code += cut("const STEP =", "const span =") + """
            const T = Date.parse("2026-12-24T10:00:00"), at = m => new Date(T + m * 60000).toISOString(), l = [], o = {}, out = [];
            const say = (m, b) => l.push(JSON.stringify({type: "assistant", timestamp: at(m), message: {content: [b]}}));
            const back = (m, content, toolUseResult) => l.push(JSON.stringify({type: "user", timestamp: at(m), message: {content}, toolUseResult}));
            const agent = (m, id) => say(m, {type: "tool_use", id, name: "Agent", input: {subagent_type: "docket:code-reviewer"}});
            const c = {id: "T-001", fields: [["시작", "2026-12-24 10:00"]]}, see = () => { trail(o, "f", [...l, ""]); const s = stepOf(o, c); out.push(STEP[s.n] + (s.seen ? "+" : "")); };
            agent(-30, "old"); back(-29, [{type: "tool_result", tool_use_id: "old"}], {status: "completed"}); see();  // 앞 작업의 리뷰는 세지 않는다
            o.diff = {id: "T-001", work: false}; see(); o.diff.work = true; see();
            say(1, {type: "tool_use", id: "t1", name: "Bash", input: {description: "Run tests"}}); say(5, {type: "text", text: "[시험](a.md)이 통과했습니다. 다음은 리뷰입니다."});
            agent(6, "rv"); back(6, [{type: "tool_result", tool_use_id: "rv"}], {status: "async_launched", agentId: "ag"}); see();
            back(9, "<task-notification><task-id>ag</task-id>"); see(); c.commit = "완료"; see();
            console.log(JSON.stringify([out, lately(o.tr.l, T).map(x => x.t), lately(o.tr.l, T, "시험이 통과했습니다. 다음은 리뷰입니다.").map(x => x.t)]));"""
        self.assertEqual(run_node(code), [
            ["읽기", "읽기", "구현", "리뷰+", "마무리+", "커밋+"], ["시험이 통과했습니다.", "Run tests"], ["Run tests"]])


class BoardFiles(unittest.TestCase):
    """실제 화면을 띄우는 시험이 함께 쓰는 연습 저장소."""
    BOARD = os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html")

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="docket-view-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        cards = {1: [("T-001", "완료")], 2: [(f"T-{n:03}", "완료") for n in range(2, 19)] + [("T-019", "진행"), ("T-020", "대기")]}
        docs = {"docs/.docket.json": "{}",
                "docs/STATUS.md": "# 현황\n\n- 단계: 단계 2\n- 진행 중: T-019 (진행)\n- 다음 작업: T-020 이름\n\n## 위험\n\n- 하나\n",
                "docs/plan/roadmap.md": "# 로드맵\n\n## 단계\n\n| 단계 | 목표 | 완료 기준 | 계획 | 상태 |\n| --- | --- | --- | --- | --- |\n"
                                        "| 1 | 처음: 돈다 | 보인다 | [phase-1.md](../archive/plan/phase-1.md) | 완료 |\n"
                                        "| 2 | 지금: 잇는다 | 보인다 | [phase-2.md](phase-2.md) | 진행 |\n| 3 | 다음: 늘린다 | 보인다 | 없음 | 대기 |\n",
                "docs/log/2026-12.md": "# 일지\n\n## T-001 이름 — 2026-12-01\n\n- 한 일: 만듦\n\n## 문서 개정 — 2026-12-02\n\n- 고친 것: 하나\n",
                "src/a.py": "x = 1\n"}
        for n, l in cards.items():
            at = f"docs/{'archive/' if n == 1 else ''}plan/phase-{n}"
            docs[at + ".md"] = f"# 단계 {n}\n\n- 상태: 확정\n\n## 작업\n\n" + "".join(f"- [{i}](phase-{n}/{i}.md) 이름 {i} — {s}\n" for i, s in l)
            for i, s in l:
                docs[f"{at}/{i}.md"] = (f"# {i} 이름 {i}\n\n- 상태: {s}\n- 종류: 기능\n- 목표: 목표 {i}\n- 선행 작업: 없음\n- 완료 기준: 보인다\n"
                                        + ("- 시안: [home](../../ui/phase-2/home.png) — 확정\n" if i == "T-020" else ""))
        self.repo = self.files("repo", docs)
        picture = Path(self.repo, "docs/ui/phase-2/home.png")
        picture.parent.mkdir(parents=True)
        picture.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
        git_init(self.repo)
        self.files("repo", {"src/a.py": "x = 1\ny = 2\n", "src/b.py": "z = 3\n"})  # 진행 카드에 보일 바뀐 파일 2개

    def files(self, name, files):
        for path, text in files.items():
            p = Path(self.tmp, name, path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return os.path.join(self.tmp, name)


# 보드가 환경에 시킨 일을 모두 적는 가짜 앱 창. board_view.py의 가짜 뒤에 붙인다
FAKE_CALLS = r"""
const CALLS = VIEW.calls = [], PLAT = VIEW.job.plat, note = (name, args) => CALLS.push(name + " " + JSON.stringify(args));
const HOMEDIR = "C:/home", LOG = JSON.stringify({type: "assistant", uuid: "u1", timestamp: new RealDate(NOW + 1000).toISOString(), message: {content: [{type: "text", text: "이대로 할까요?"}]}}) + "\n";
const wrap = (o, path) => new Proxy(o, {get: (t, k) => { const v = t[k]; if (k === "then" || typeof k === "symbol") return undefined;
  return typeof v === "function" ? (...a) => { note(path + k, a); return v.apply(t, a); } : v && typeof v === "object" ? wrap(v, path + k + ".") : v; }});
const isLog = p => p.endsWith(".jsonl"), was = {...fs};
const calls = {
  fs: {...fs, exists: async p => isLog(p) || (p === "~/.local/bin/claude.exe" || p === "~/.local/bin/claude" ? !!VIEW.job.has : was.exists(p)), stat: async p => isLog(p) ? {mtimeMs: ++VIEW.tick, size: 3e6} : was.stat(p),
    readFile: async (p, how) => { if (isLog(p)) throw new Error("EFBIG: too large"); return was.readFile(p, how); },
    realpath: async p => p === "~" ? HOMEDIR : p, readdir: async p => p === HOMEDIR ? [{name: "sub", isDirectory: true, isFile: false}, {name: "a.txt", isDirectory: false, isFile: true}] : was.readdir(p), mkdir: async () => {}},
  childProcess: {exec: async (c, o) => ({stdout: VIEW.job.has ? "has:claude\nhas:git\nhas:end" : "has:end", stderr: "", code: 0}),
    spawn: (c, a, o) => c === "git" ? childProcess.spawn(c, a) : child(btoa(unescape(encodeURIComponent(LOG))) + ".", 0)},
  pty: {spawn: () => wrap({write: async () => {}, resize: async () => {}, kill: async () => {}, onData() {}, onExit() {}, onError() {}}, "터미널.")},
  os: {platform: async () => PLAT}, shell: {openPath: async () => {}}, notification: {show: async () => {}}, app: {dock: {setIcon: async () => {}}},
  permissions: {state: async () => VIEW.job.deny ? "denied" : "granted", request: async () => ({"full-access": VIEW.job.deny ? "denied" : "granted"}), manage: async () => {}},
  install: {state: async () => "available", request: async () => "installed", open: async () => "opened"}};
VIEW.tick = 1; if (VIEW.job.web) for (const k of ["fs", "pty", "childProcess"]) delete calls[k];
const SID = "00000000-0000-4000-8000-000000000001"; kept["docket.sids"] = JSON.stringify({[ROOTS[0]]: SID}); document.hasFocus = () => false;
window.claude = {use: async () => wrap(calls, "")};
"""
DRIVE_CALLS = r"""
(async () => {
  const out = {screens: {}, errors: VIEW.errors, sent: [], bad: ""}, $ = s => document.querySelector(s), wait = ms => new Promise(r => setTimeout(r, ms));
  const turn = async (n = 4) => { for (let i = 0; i < n; i++) { VIEW.ticks.forEach(f => f()); await wait(150); } }, until = async s => { for (let i = 0; i < 60 && !$(s); i++) await turn(1); if (!$(s)) throw new Error("나오지 않음: " + s + " / " + document.body.innerText.slice(0, 200)); return $(s); };
  const press = async s => { (await until(s)).click(); await turn(); }, submit = async (form, box, v) => { $(box).value = v; $(form).requestSubmit(); await turn(); };
  try {
    if (VIEW.job.web) { await press("#inst:not([hidden])"); }
    else if (VIEW.job.deny) { await press("#perm"); await press("#pick"); if (!document.body.innerText.includes("파일 읽기를 허용하지 않아")) throw new Error("거절했다는 글이 없음"); }
    else {
      await until("#tabs [data-tab]"); await turn();
      await press('#rail [data-ph="*"]'); await press('#view [data-card="T-020"]'); await press("#sheet [data-open]"); await press("#shut");
      await press("[data-run]"); await turn(10); if ($("#need [data-need=anyway]")) await press("#need [data-need=anyway]"); await turn(10); await press("#tab-term"); await press("#stop"); await press("#stop"); await press("#tab-board"); await press("#lackb, #pick");
      if (!$("#mk")) await press("#pick"); await submit("#mk", "#mkn", "새것"); await turn();
    }
  } catch (e) { VIEW.errors.push(String(e.stack || e)); }
  out.sent = VIEW.calls; parent.postMessage(JSON.stringify(out), "*");
})();
"""
GIT = ["--no-optional-locks", "--literal-pathspecs", "-c", "core.quotepath=false"]
SCAN = """command -v claude >/dev/null 2>&1 && echo has:claude
for c in git python3; do p=$(command -v $c) || continue
case $p in /usr/bin/*) [ "$(uname)" != Darwin ] || xcode-select -p >/dev/null 2>&1 || continue;; esac
echo has:$c; done
echo has:end
"""
SCAN_WIN = ('where claude >nul 2>nul && echo has:claude& where git >nul 2>nul && echo has:git& '
            '(python3 -c "" || python -c "" || py -3 -c "") >nul 2>nul && echo has:python3& echo has:end')
TAIL_WIN = ("$s=[IO.File]::Open((Join-Path $env:USERPROFILE '%s'),'Open','Read','ReadWrite,Delete');$n=[Math]::Min($s.Length,%d);[void]$s.Seek(-$n,'End');"
            "$b=New-Object byte[] $n;$r=0;while($r -lt $n){$k=$s.Read($b,$r,$n-$r);if(!$k){break};$r+=$k};[Console]::Out.Write([Convert]::ToBase64String($b,0,$r)+'.')")


class BoardHost(BoardFiles):
    """연결 층 (ADR-0002). 보드가 환경을 쓰는 곳은 이 절 하나이고, 아티팩트에서 실행하는 명령은 여기 적은 것뿐이다."""
    START, END = "/* ---------- 연결 층", "/* ---------- 파일 읽기"

    def test_only_here(self):
        """절 밖에서는 desktop을 쓰지 않고 실행할 명령의 글도 만들지 않는다. 복사하라고 보이는 안내 글은 아니다."""
        page, layer = board_page(), cut(self.START, self.END).rstrip("\n")
        rest = page.replace(layer, "")
        self.assertEqual(len(rest), len(page) - len(layer))
        words = r"\bdesktop\b|childProcess|\bpty\b|powershell|cmd\.exe|/bin/sh|--no-optional-locks|\brev-parse\b|\bls-files\b|--numstat|--session-id|--resume|-lic\b|xcode-select -p|command -v|where claude|tail -c|window\.claude\b"
        self.assertEqual(re.findall(words, rest), [])
        self.assertGreater(len(set(re.findall(words, layer))), 10)

    @unittest.skipUnless(shutil.which("node"), "node가 없음")
    def test_listed(self):
        """절의 주석에 적은 이름과 실제로 주는 이름이 같다."""
        layer = cut(self.START, self.END)
        names = [n.split("(")[0] for l in re.findall(r"^     (\w.*?)  ", layer[layer.index("   이 절 밖"):].split("*/")[0], re.M) for n in l.split(", ") if re.match(r"[a-z]+($|\()", n)]
        got = run_node("const soft = (p, d) => p.catch(() => d);" + layer + "console.log(JSON.stringify(Object.keys(artifactHost({install: {}}))));")
        self.assertEqual(sorted(names), sorted(got))

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_commands(self):
        """카드와 문서 열기, 기록 끝 읽기, Claude Code 열고 멈추기, 프로그램 확인, 새 폴더에서 부른 명령과 인자."""
        card = Path(self.repo, "docs/plan/phase-2/T-019.md")
        card.write_text(card.read_text(encoding="utf-8").replace("상태: 진행", "상태: 완료"), encoding="utf-8")  # 커밋하지 않은 완료
        repo, root, sid = board_view.read_repo(self.repo), "C:/board-view/a", "00000000-0000-4000-8000-000000000001"
        jobs = [{"kind": "shot", "plat": plat, "has": has} for plat in ("win32", "darwin") for has in (True, False)]
        with mock.patch.multiple(board_view, FAKE=board_view.FAKE + FAKE_CALLS, DRIVE=DRIVE_CALLS), ThreadPoolExecutor(4) as pool:
            got = list(pool.map(lambda job: board_view.show(find_browser(), self.BOARD, repo, job), jobs))
        log, plain = f".claude/projects/C--board-view-a/{sid}.jsonl", ["--no-ext-diff", "--no-textconv", "--no-renames", "--relative"]
        want = [("git", [*GIT, "diff", "HEAD", "--no-color", *plain, "--src-prefix=a/", "--dst-prefix=b/", "-U0", "--", "docs/plan/phase-2"], {"cwd": root}),
                ("git", [*GIT, "diff", "HEAD", "--numstat", *plain], {"cwd": root}), ("git", [*GIT, "ls-files", "--others", "--exclude-standard"], {"cwd": root}), ("git", [*GIT, "rev-parse", "HEAD"], {"cwd": root})]
        for job, seen in zip(jobs, got):
            with self.subTest(job):
                win, has, calls = job["plat"] == "win32", job["has"], {}
                self.assertEqual(seen["errors"], [])
                for name, args in (x.split(" ", 1) for x in seen["sent"]):
                    calls.setdefault(name, []).append(args)
                said = lambda *l: sorted({json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in l})
                self.assertEqual(sorted(set(calls["childProcess.spawn"])), said(*want, *(
                    ("powershell", ["-NoProfile", "-NonInteractive", "-Command", TAIL_WIN % (log, n)]) if win else ("/bin/sh", ["-c", f"tail -c {n} \"$HOME/{log}\" | base64 | tr -d '\\n'; printf ."]) for n in (2000000, 16000000))))
                self.assertEqual(sorted(set(calls["childProcess.exec"])), said((SCAN_WIN, {"timeout": 15000})) if win else said(('"${SHELL:-/bin/sh}" -lic "/bin/sh -s"', {"input": SCAN, "timeout": 15000}), ("xcode-select -p", {"timeout": 5000})))
                file, args = (("~/.local/bin/claude.exe", []) if has else ("cmd.exe", ["/d", "/c", "claude"])) if win else (None, ["-lic", ("exec '~/.local/bin/claude'" if has else "claude") + f" --resume {sid}"])
                self.assertEqual(calls["pty.spawn"], said((file, args + ["--resume", sid] if win else args, {"cwd": root, "cols": 100, "rows": 4})))
                self.assertEqual((calls["shell.openPath"], calls["fs.mkdir"], calls["permissions.request"]), ([f'["{root}/docs/plan/phase-2/T-020.md"]'], ['["C:/home/새것"]'], ['[["full-access","notifications"]]']))
                self.assertTrue(calls["터미널.kill"])
                self.assertEqual((len(calls["app.dock.setIcon"]), calls["permissions.state"]), (1, ['["full-access"]']))
                self.assertIn(json.dumps([{"body": "현황: 답이 필요합니다. 이대로 할까요?"}], ensure_ascii=False, separators=(",", ":")), calls["notification.show"])

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_no_permission(self):
        """권한을 거절했을 때와 앱이 아닌 웹 페이지일 때 부르는 것."""
        repo = board_view.read_repo(self.repo)
        with mock.patch.multiple(board_view, FAKE=board_view.FAKE + FAKE_CALLS, DRIVE=DRIVE_CALLS):
            for job, want in (({"deny": True}, {"permissions.state": ["full-access"], "permissions.manage": [], "permissions.request": [["full-access", "notifications"]]}),
                              ({"web": True}, {"install.state": [], "install.request": []})):
                with self.subTest(job):
                    seen = board_view.show(find_browser(), self.BOARD, repo, {"kind": "shot", "plat": "win32", **job})
                    self.assertEqual(seen["errors"], [])
                    self.assertEqual({n: json.loads(a) for n, a in (x.split(" ", 1) for x in seen["sent"]) if n != "app.dock.setIcon"}, want)


APP = Path(HERE, "..", "..", "apps", "docket-board")


def app_file(name):
    return (APP / name).read_text(encoding="utf-8")


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardApp(unittest.TestCase):
    """로컬 보드 앱(apps/docket-board)의 연결 층이 보드의 것과 같은가. 앱의 답은 Rust의 반환 타입대로 만들어 bridge.js에 준다."""
    P = "C:/p"
    CALLS = {"read": [P + "/docs/a.md"], "image": [P + "/a.png"], "list": [P + "/docs"], "has": [P + "/a.md"], "stat": [P + "/a.md"], "real": ["~"], "mkdir": [P + "/새것"],
             "diff": [P, ["docs/plan"]], "changes": [P], "head": [P], "tail": ["~/.claude/projects/a/b.jsonl", 3], "kit": [], "plugin": [P], "claude": [],
             "open": [P + "/a.md"], "notify": ["글"], "icon": ["data:image/png;base64,AA=="], "allowed": [], "allow": [], "manage": []}
    SILENT = {"mkdir", "open", "notify", "icon", "manage"}  # 답을 쓰지 않는 기능
    FIELDS = {"api", "asks", "files", "runs", "install"}

    def rust(self):
        """앱의 명령: {이름: ({인자: 타입}, 답의 타입)}, 답에 쓰는 구조체: {이름: {필드: 타입}}"""
        code = app_file("src/main.rs")
        cmds = {}
        for name, args, back in re.findall(r"#\[tauri::command\(async\)\]\nfn (\w+)\((.*?)\) -> (.+?) \{\n", code, re.S):
            args = dict(a.split(": ", 1) for a in re.split(r", (?=\w+: )", args))
            cmds[name] = ({k: v for k, v in args.items() if v not in ("Shared", "WebviewWindow")}, back)
        self.assertEqual(len(cmds), code.count("#[tauri::command"), "명령을 다 읽지 못함")
        structs = {}
        for rename, name, body in re.findall(r"#\[derive\((?:serde::)?Serialize\)\]\n(#\[serde.*?\]\n)?(?:pub )?struct (\w+) \{\n(.*?)\n\}", code + app_file("src/run.rs"), re.S):
            self.assertEqual(rename, "", "필드 이름을 바꾸는 설정은 이 시험이 읽지 못함")
            structs[name] = dict(re.findall(r"^    (?:pub )?(\w+): (.+),$", body, re.M))
        return cmds, structs

    def sample(self, kind, structs, some):
        """Rust 타입의 값 하나. some이 거짓이면 Option은 빈 값이다."""
        kind = kind.strip()
        m = re.fullmatch(r"(\w+)<(.+)>", kind)
        if m:
            of = lambda: self.sample(m[2], structs, some)
            return {"Res": of, "Vec": lambda: [of()], "Option": lambda: of() if some else None}[m[1]]()
        if kind == "()":
            return None
        if kind.startswith("("):
            return [self.sample(k, structs, some) for k in re.split(r", (?![^<]*>)", kind[1:-1])]
        plain = {"bool": True, "String": "글", "u32": 1, "u64": 1, "f64": 1.5, "tauri::ipc::Response": {"바이트": "글"}}
        return plain[kind] if kind in plain else {k: self.sample(v, structs, some) for k, v in structs[kind.split("::")[-1]].items()}

    def test_commands_registered(self):
        """앱의 명령은 코드, 등록, 빌드 설정, 권한 네 곳에 같은 이름으로 있다."""
        names = sorted(self.rust()[0])
        self.assertEqual(sorted(re.findall(r"\w+", re.search(r"generate_handler!\[(.*?)\]", app_file("src/main.rs"), re.S)[1])), names)
        self.assertEqual(sorted(re.findall(r'"(\w+)"', app_file("build.rs"))), names)
        self.assertEqual(sorted(p[6:].replace("-", "_") for p in json.loads(app_file("capabilities/main.json"))["permissions"]), names)

    def hosts(self, some):
        """두 구현을 같은 값으로 부른 답의 모양과, 앱의 구현이 Rust에 보낸 것."""
        cmds, structs = self.rust()
        answers = {name: self.sample(back, structs, some) for name, (_, back) in cmds.items()}
        exits = re.search(r'format!\("(\{\{.*?\}\})"\)\)\);', app_file("src/run.rs"))[1].replace("{{", "{").replace("}}", "}").replace('\\"', '"').replace("{code}", "3")
        bridge, guard = app_file("src/bridge.js"), 'if (location.origin !== "http://docket.localhost" || window.top !== window) return;'
        self.assertEqual(bridge.count(guard), 1)
        code = "const soft = (p, d) => p.catch(() => d), answers = %s, calls = %s, exits = %s, some = %s;" % tuple(json.dumps(x) for x in (answers, self.CALLS, exits, some)) + r"""
            globalThis.window = globalThis; globalThis.addEventListener = () => {};
            globalThis.FileReader = class { readAsDataURL(b) { b.arrayBuffer().then(x => { this.result = "data:x;base64," + Buffer.from(x).toString("base64"); this.onload(); }); } };
            const sent = [], gits = [], bytes = s => new TextEncoder().encode(s).buffer; let channel;
            window.__TAURI__ = {core: {Channel: class { constructor() { channel = this; } },
              invoke: async (name, args = {}) => { sent.push([name, Object.fromEntries(Object.entries(args).map(([k, v]) => [k, v === channel ? "Channel" : v]))]); if (!(name in answers)) throw new Error("없는 명령: " + name); const v = answers[name]; return v?.바이트 ? bytes(v.바이트) : v; }}};
            const shape = v => v === null ? "null" : v instanceof Uint8Array ? "Uint8Array" : Array.isArray(v) ? v.map(shape) : v instanceof Error ? "오류" : typeof v === "object" ? Object.fromEntries(Object.entries(v).sort().map(([k, x]) => [k, shape(x)])) : typeof v;
            const child = (text, code) => ({stdout: {on: (n, f) => setTimeout(() => f(text), 1)}, on: (n, f) => { if (n === "close") setTimeout(() => f(code), 5); }, kill: async () => {}}), ears = {};
            const desktop = {os: {platform: async () => "win32"}, shell: {openPath: async () => {}}, notification: {show: async () => {}}, app: {dock: {setIcon: async () => {}}}, permissions: {state: async () => "granted", request: async () => ({"full-access": "granted"}), manage: async () => {}},
              fs: {readFile: async f => /settings/.test(f) ? some ? '{"enabledPlugins": {"docket@x": true}}' : "{}" : "글", readdir: async () => [{name: "글", isDirectory: true, isFile: false}], exists: async () => true, stat: async () => ({mtimeMs: 1.5, size: 1}), realpath: async p => p, mkdir: async () => {}},
              childProcess: {exec: async () => ({stdout: "has:end", code: 0}), spawn: (c, a) => c === "git" ? (gits.push(a), 0) || child("글", some ? 0 : 128) : child("QQ==.", 0)},
              pty: {spawn: () => ({write: async () => {}, resize: async () => {}, kill: async () => {}, onData: f => { ears.data = f; }, onExit: f => { ears.exit = f; }, onError: f => { ears.error = f; }})}};
        """ + cut("const API =", "const connect =") + bridge.replace(guard, "") + r"""
            const see = async (host, end) => { const out = {이름: Object.keys(host).sort(), 답: {}, api: host.api, files: host.files, runs: host.runs}, heard = {};
              for (const [n, a] of Object.entries(calls)) out.답[n] = await Promise.resolve(host[n](...a)).then(shape, e => "실패: " + e.message);
              out.plugin = await host.plugin("C:/p"); out.allowed = [await host.allowed(), await host.allow()];
              const t = (await host.claude())("C:/p", "id", true, 80, 24); out.터미널 = shape(t);
              t.onData(x => heard.data = shape(x)); t.onExit(x => heard.exit = shape(x)); t.onError(x => heard.error = shape(x));
              const said = [t.write("글"), t.resize(80, 24), t.kill()]; out.약속 = said.map(p => p instanceof Promise); await Promise.all(said); await end(); out.들은것 = heard; return out; };
            (async () => { const a = await see(artifactHost(desktop), () => { ears.data("글"); ears.exit({exitCode: 3}); ears.error(new Error("x")); });
              const b = await see(window.docketHost, async () => { channel.onmessage(bytes("글")); channel.onmessage(exits); });
              window.__TAURI__.core.invoke = async () => { throw "EPERM: x"; }; b.들은것.error = await new Promise(async ok => (await window.docketHost.claude())("C:/p", "id", false, 80, 24).onError(e => ok(shape(e))));
              console.log(JSON.stringify([a, b, sent, gits])); })();"""
        return cmds, run_node(code)

    def test_same_answers(self):
        """기능의 이름, 답의 필드 이름과 종류, 터미널이 알리는 것이 두 구현에서 같다. git이나 플러그인이 없을 때도 같다."""
        for some in (True, False):
            with self.subTest(있음=some):
                _, (page, app, *_) = self.hosts(some)
                for host in (page, app):
                    for name in self.SILENT:
                        self.assertNotIn("실패", str(host["답"].pop(name)), name)
                self.assertEqual(app, page)
                self.assertEqual(set(page["이름"]), set(self.CALLS) | self.FIELDS)
                self.assertNotIn("실패", str(page["답"]))
                self.assertEqual((page["plugin"], page["답"]["head"], page["들은것"]), (some, "string" if some else "null", {"data": "string", "exit": {"exitCode": "number"}, "error": "오류"}))

    def test_same_arguments(self):
        """앱의 구현이 Rust에 보내는 인자의 이름, 종류, 값이 맞고, 쓰지 않는 명령이 없다."""
        kinds = {"String": str, "bool": bool, "u16": int, "u32": int, "u64": int, "Vec<String>": list, "Channel<InvokeResponseBody>": str}
        cmds, (_, _, sent, _) = self.hosts(True)
        self.assertEqual({name for name, _ in sent}, set(cmds))
        for name, args in sent:
            self.assertEqual({k: type(v) for k, v in args.items()}, {k: kinds[v] for k, v in cmds[name][0].items()}, name)
        got = dict(sent)
        self.assertEqual(got["claude_open"], {"root": self.P, "id": "id", "again": True, "cols": 80, "rows": 24, "out": "Channel"})
        self.assertEqual(got["log_tail"], dict(zip(("path", "size"), self.CALLS["tail"])))
        self.assertEqual(got["git_diff"], dict(zip(("root", "dirs"), self.CALLS["diff"])))
        self.assertEqual([got[c]["root"] for c in ("git_changes", "git_head", "plugin")], [self.P] * 3)

    def test_same_values(self):
        """종류가 같아 위에서 보이지 않는 것: git 인자와 순서, 끝부분을 읽는 상한, 그림의 한도와 여는 확장자, 보드가 이름으로 가르는 오류."""
        main, policy, run, page = app_file("src/main.rs"), app_file("src/policy.rs"), app_file("src/run.rs"), board_page()
        words = lambda text: re.findall(r'"([^"]*)"', text)
        git = {name: words(body) for name, body in re.findall(r"const GIT_(\w+): \[&str; \d+\] = \[(.*?)\];", policy, re.S)}
        head = words(re.search(r"new\(exe\)\n\s+\.args\(\[(.*?)\]\)", run)[1])
        order = re.findall(r"policy::GIT_(\w+)", re.search(r"fn git_changes\(.*?\n}", main, re.S)[0])
        self.assertIn("policy::GIT_LAST", re.search(r"fn git_head\(.*?\n}", main, re.S)[0])
        _, (_, _, _, gits) = self.hosts(True)
        self.assertEqual(gits, [head + a for a in (git["DIFF"] + self.CALLS["diff"][1], *(git[n] for n in order), git["LAST"])])
        steps = re.search(r"\[2e6, 16e6\]", page)
        self.assertTrue(steps, "보드가 끝부분을 읽는 크기를 바꾸면 이 시험과 앱의 상한도 고친다")
        self.assertEqual(int(re.search(r"MOST_TAIL: u64 = ([\d_]+)", policy)[1]), 16_000_000)
        pic, big = re.search(r"const MAX_PIC = (\d+) \* (\d+) \* (\d+);", page), re.search(r"const BIGGEST: u64 = (\d+) << (\d+);", main)
        self.assertEqual(int(pic[1]) * int(pic[2]) * int(pic[3]), int(big[1]) << int(big[2]))
        rows = {name: words(body) for name, body in re.findall(r"const (PICTURES|PAGES): \[&str; \d+\] = \[(.*?)\];", policy, re.S)}
        kinds = [x.split(":")[0].strip().strip("\"'") for x in re.search(r"const PIC = \{(.*?)\}", page)[1].split(",")]
        self.assertEqual(sorted(rows["PICTURES"]), sorted(kinds))
        opens = re.search(r'const opens = p => \[\.\.\.Object\.keys\(PIC\), ((?:"\w+"(?:, )?)+)\]\.includes\(ext\(p\)\);', page)
        self.assertTrue(opens, "보드가 여는 파일을 정하는 모양을 바꾸면 이 시험도 고친다")
        self.assertEqual(sorted(rows["PAGES"]), sorted(words(opens[1]) + ["md"]))  # 앱은 문서도 연다
        rust = main + policy
        for code in ("EFBIG", "EPERM", "ENOENT", "EACCES"):
            self.assertRegex(page, r"/\^?%s/" % code)
            self.assertIn(f'"{code}"', rust)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_notices(self):
        """앱이 보드보다 오래되면 업데이트하라고만 알린다. 앱에서는 전체 접근 권한을 말하지 않는다."""
        for api, want, no in (("API - 1", "앱을 업데이트해 주세요", "폴더 고르기"), ("API", "이 앱이 Windows 창으로 한 번 묻습니다", "전체 접근")):
            with self.subTest(api):
                fake = "\nwindow.docketHost = {api: %s, asks: false, files: true, runs: true, icon: async () => {}, allowed: async () => 'granted'}; kept['docket.projects'] = '[]';\n" % api.replace("API", re.search(r"^const API = (\d+);", board_page(), re.M)[1])
                drive = "setTimeout(() => parent.postMessage(JSON.stringify({screens: {}, errors: VIEW.errors, sent: [document.body.innerText], bad: ''}), '*'), 800);"
                with mock.patch.multiple(board_view, FAKE=board_view.FAKE + fake, DRIVE=drive):
                    seen = board_view.show(find_browser(), BoardFiles.BOARD, {"files": {}, "git": {}, "now": 1.7e12, "name": "a"}, {"kind": "shot"})
                self.assertEqual(seen["errors"], [])
                self.assertIn(want, seen["sent"][0])
                self.assertNotIn(no, seen["sent"][0])


class BoardView(BoardFiles):
    """board_view.py: 보드의 실제 화면을 브라우저에 그려 찍고 비교한다. 화면을 그리는 시험은 브라우저가 없으면 건너뛴다."""
    TOOL = os.path.join(HERE, "board_view.py")

    def board(self, name, old, new):
        """글자를 바꾼 보드 사본. 바꿀 글자는 보드에 한 번만 있어야 한다."""
        page = board_page()
        self.assertEqual(page.count(old), 1, old)
        return os.path.join(self.files("boards", {name: page.replace(old, new)}), name)

    def view(self, *args, **env):
        r = subprocess.run([sys.executable, self.TOOL, *args], capture_output=True, timeout=300, cwd=self.tmp, env={**os.environ, **env})
        return (r.returncode, *(x.decode("utf-8").replace("\r\n", "\n") for x in (r.stdout, r.stderr)))

    def tree(self):
        return {str(p.relative_to(self.tmp)): (p.read_bytes(), p.stat().st_mtime_ns) for p in Path(self.tmp).rglob("*") if p.is_file()}

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_same(self):
        """같은 보드면 다름이 없고, 탭·카드·기록을 실제로 열어 보며, 파일을 남기거나 바꾸지 않는다."""
        before = self.tree()
        code, out, err = self.view("compare", self.repo, self.BOARD, self.BOARD, "--out", "diff")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("(스타일 1, 전체 1, 탭 7, 단계 3, 끝난 단계까지 2, 카드 20, 기록 1), 다름 0개", out)
        self.assertEqual(self.tree(), before)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_one_letter(self):
        """현황 탭의 본문에만 쓰는 글자를 바꾸면 그 화면만 다르다고 나온다. 지난번에 쓴 파일은 섞이지 않는다."""
        self.files("diff", {"001-old.old.html": "x", "mine.html": "x"})
        code, out, _ = self.view("compare", self.repo, self.BOARD, self.board("new.html", '["위험", "h1"]', '["위험", "h2"]'), "--out", "diff")
        self.assertEqual(code, 1, out)
        self.assertEqual(re.findall("^다름: (.*)$", out, re.M), ["탭/status"])
        self.assertNotIn("JavaScript 오류", out)
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, "diff"))), ["001-탭_status.new.html", "001-탭_status.old.html", "mine.html"])

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_running_card(self):
        """진행 카드에 바뀐 파일의 수가 나온다. 보드가 git에 묻는 것이 달라지면 틀린 화면 대신 오류를 알린다."""
        new = self.board("new.html", "<b>바뀐 파일</b> ${d.n}개", "<b>바뀐 파일</b> 모두 ${d.n}개")
        code, out, _ = self.view("compare", self.repo, self.BOARD, new)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, "이후: .*바뀐 파일&lt;/b&gt; 모두 2개")
        self.assertNotIn("JavaScript 오류", out)
        code, out, _ = self.view("shot", self.repo, "a.png", "--board", self.board("git.html", '"ls-files", "--others"', '"status", "--short"'))
        self.assertEqual(code, 1, out)
        self.assertIn("도구가 답을 모르는 git 명령: git", out)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_hidden_name(self):
        """지역 이름이 공용 함수를 가리는 오류를 잡는다. 함수를 잘라 돌리는 시험은 놓쳤던 것이다 (T-047)."""
        new = self.board("new.html", "function planned() {", "function planned() { const esc = 0;")
        code, out, _ = self.view("compare", self.repo, self.BOARD, new)
        self.assertEqual(code, 1, out)
        self.assertIn("JavaScript 오류 (이후): TypeError: esc is not a function", out)
        self.assertNotIn("(이전):", out)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_shot(self):
        """카드를 열어 찍고, 버튼이 보내려던 명령을 적는다. 그림 말고는 아무것도 바뀌지 않는다."""
        before = self.tree()
        code, out, err = self.view("shot", self.repo, "out/card.png", "--card", "T-020", "--press", "카드 고치기", "--size", "900x700")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("보내려던 것 (실행하지 않음): /docket:plan T-020\n", out)
        after = self.tree()
        png = after.pop(os.path.join("out", "card.png"))[0]
        self.assertEqual(after, before)
        self.assertEqual((png[:8], int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")), (b"\x89PNG\r\n\x1a\n", 900, 700))

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_shot_problems(self):
        """화면의 오류는 1, 찾지 못한 카드나 버튼은 2로 끝난다. 확인하지 못했을 때는 그림을 남기지 않는다."""
        bad = self.board("bad.html", "function openRec(", "nowhere(); function openRec(")
        code, out, _ = self.view("shot", self.repo, "bad.png", "--board", bad)
        self.assertEqual(code, 1, out)
        self.assertIn("JavaScript 오류: ReferenceError: nowhere is not defined", out)
        code, out, err = self.view("shot", self.repo, "none.png", "--card", "T-099")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("확인하지 못함: 이 탭에 카드 T-099이(가) 없습니다.", err)
        stuck = self.board("stuck.html", "make = await claudeBin()", "make = await claudeBon()")  # 보드가 잡아 버리는 오류
        code, out, err = self.view("shot", self.repo, "none.png", "--board", stuck, "--card", "T-020", "--press", "카드 고치기")
        self.assertEqual((code, out), (2, ""))
        self.assertIn('확인하지 못함: 버튼 "카드 고치기"을(를) 눌렀지만 명령이 나가지 않았습니다.', err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "none.png")))

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_answer_keys(self):
        """Claude Code가 물을 때 나오는 버튼이 터미널에 보내는 글자. HTML을 거치며 바뀌지 않아야 한다."""
        fake = r"""
        const ASKS = [["Pick a color", "  red", "  blue", "Esc to cancel"], ["Pick a size", " 1. small", " 2. large", "Esc to cancel"]];
        pty.spawn = () => ({write: async k => { VIEW.sent.push(k); }, resize: async () => {}, kill: async () => {}, onData() {}, onExit() {}, onError() {}});
        window.Terminal = class extends window.Terminal { buffer = {active: {baseY: 0, getLine: i => row(ASKS[VIEW.ask || 0][i] ?? "")}}; };
        """
        drive = r"""
        (async () => {
          const wait = () => new Promise(r => setTimeout(r, 100)), keys = () => [...document.querySelectorAll("#ask [data-key]")], out = {screens: {}, errors: VIEW.errors, sent: VIEW.sent, bad: ""};
          const until = async f => { for (let i = 0; i < 100 && !f(); i++) { VIEW.ticks.forEach(t => t()); await wait(); } if (!f()) throw new Error("나오지 않음: " + f); };
          try {
            await until(() => document.querySelector("[data-run]")); document.querySelector("[data-run]").click();
            for (const [n, first] of [[0, "↑"], [1, "1. small"]]) { VIEW.ask = n; await until(() => keys()[0]?.textContent === first);
              for (const name of keys().map(b => b.textContent)) { const was = VIEW.sent.length; keys().find(b => b.textContent === name).click(); await wait(); (out.screens[n] ||= {})[name] = VIEW.sent.slice(was); } }
          } catch (e) { VIEW.errors.push(String(e.stack || e)); }
          parent.postMessage(JSON.stringify(out), "*");
        })();
        """
        with mock.patch.multiple(board_view, FAKE=board_view.FAKE + fake, DRIVE=drive):
            seen = board_view.show(find_browser(), self.BOARD, board_view.read_repo(self.repo), {"kind": "shot"})
        self.assertEqual(seen["errors"], [])
        self.assertEqual(seen["screens"], {"0": {"↑": ["\x1b[A"], "↓": ["\x1b[B"], "선택(Enter)": ["\r"], "취소(Esc)": ["\x1b"]},
                                           "1": {"1. small": ["1"], "2. large": ["2"], "취소(Esc)": ["\x1b"]}})

    def test_no_browser(self):
        """브라우저가 없으면 같음이나 다름이 아니라 확인하지 못함(2)이다."""
        for args in (("compare", self.repo, self.BOARD, self.BOARD), ("shot", self.repo, "a.png")):
            code, out, err = self.view(*args, DOCKET_BROWSER=os.path.join(self.tmp, "none.exe"))
            self.assertEqual((code, out), (2, ""))
            self.assertIn("확인하지 못함: Edge, Chrome, Chromium을 찾지 못했습니다.", err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "a.png")))

    def test_cannot_write(self):
        """쓰지 못한 것은 다름(1)이 아니다. 브라우저를 열기 전에 멈추므로 없어도 돈다."""
        code, out, err = self.view("shot", self.repo, os.path.join(self.repo, "src", "a.py", "a.png"), DOCKET_BROWSER=sys.executable)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("확인하지 못함: 파일을 읽거나 쓰지 못했습니다.", err)


if __name__ == "__main__":
    unittest.main()
