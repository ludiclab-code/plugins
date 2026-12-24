"""Docket 보드 시험: index.html의 함수를 Node.js로 그대로 돌린다. test_hooks.py가 함께 돌린다."""
import json
import os
import re
import shutil
import subprocess
import unittest

from base import HERE, MOCKUPS, docket_format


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
        code = cut("const asked1 =", "function form(v)")
        code += "\nconsole.log(JSON.stringify(%s.map(t => picks(t, '').map(x => x[1]))));" % json.dumps([c[0] for c in self.CASES])
        for (text, want), got in zip(self.CASES, run_node(code)):
            with self.subTest(text[-40:]):
                self.assertEqual(got, want)


class BoardNext(unittest.TestCase):
    """보드의 '다음 작업'. 지금 하는 작업은 끝난 것으로 보고 고른다."""
    CASES = [  # (STATUS의 다음 작업, [(ID, 상태, 선행 작업)], 기대)
        ("T-001 가", [("T-001", "진행", "없음"), ("T-002", "대기", "T-001"), ("T-003", "대기", "T-002"), ("T-004", "대기", "없음")], "T-002"),
        ("T-001 가", [("T-001", "진행", "없음"), ("T-003", "대기", "T-002"), ("T-004", "대기", "없음"), ("T-002", "대기", "T-001")], "T-004"),
        ("없음", [("T-001", "막힘", "없음"), ("T-002", "대기", "T-001"), ("T-004", "대기", "없음")], "T-004"),
        ("T-004 나", [("T-001", "완료", "없음"), ("T-002", "대기", "T-001"), ("T-004", "대기", "없음")], "T-004"),
    ]

    def test_next(self):
        code = "let P;\n" + cut("const field =", "const kind =") + cut("const live =", "\n")
        code += cut("function nextOf(p)", "\n")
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
        (".*", "/docket:next P001; rm x", []),  # 느슨한 정규식이 답의 글을 명령에 붙이지 못하게
    ]

    def test_ids(self):
        code = "let P;\n" + cut("const field =", "const kind =") + cut("const live =", "\n") + cut("function nextOf(p)", "\n")
        code += cut("function redo(p)", "const locks =") + cut("const ADV =", "const RUNS =")
        code += """const locked = ([id, tid, line]) => { const cards = [{id: tid, state: "대기", fields: []}];
              const r = redo({status: {next: tid + " 가", plain: {"고칠 문서": ["- " + line]}}, L: {id}, cur: {cards}, phases: [{cards}]}); return [r.must(tid).length > 0, r.at?.id === tid]; };
            console.log(JSON.stringify([%s.map(locked), %s.map(([id, text]) => advised(text, id).map(x => x[1]))]));""" % (
            json.dumps([c[:3] for c in self.LOCKS]), json.dumps([c[:2] for c in self.ADVISED]))
        locks, advised = run_node(code)
        self.assertEqual(locks, [[c[3], c[3]] for c in self.LOCKS])
        self.assertEqual(advised, [c[2] for c in self.ADVISED])


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardReads(unittest.TestCase):
    """보드가 단계 파일, 카드, STATUS를 docket.sh card와 같은 기준으로 읽는다 (docket_format.py, docket_card.py의 open_tasks)."""

    def read(self, phase, cards, fix=""):
        """단계 파일의 줄과 {ID: 카드의 필드 줄}을 읽혀 카드, 기다리는 작업, 다음 작업, 막는 문서 수를 얻는다."""
        files = {"docs/plan/phase-1.md": "# 단계 1\n\n" + phase}
        files.update({f"docs/plan/phase-1/{i}.md": f"# {i} 이름\n\n{t}\n" for i, t in cards.items()})
        code = "let P;\n" + cut("const STATES =", ", SC =") + ";\n" + cut("const slash =", "\n") + cut("async function each(", "/* 카드가 생기기 전")
        code += cut("const field =", "const kind =") + cut("const live =", "\n") + cut("function nextOf(p)", "\n")
        code += cut("function redo(p)", "const locks =") + cut("function sections(", "\n")
        code += """const files = %s, fix = %s, d = {read: async p => { if (!(p in files)) throw new Error("ENOENT"); return files[p]; },
              list: async p => { const l = Object.keys(files).filter(f => dirOf(f) === p); if (!l.length) throw new Error("ENOENT"); return l.map(f => ({name: f.slice(p.length + 1), dir: false})); }};
            (async () => { const L = layout({}), ph = await readPhase(d, L, "docs/plan/phase-1.md", false), status = {next: "없음", plain: sections(uncoded(fix))};
              const p = {L, status, cur: ph, phases: [ph]}, r = redo(p);
              console.log(JSON.stringify({cards: ph.cards.map(c => [c.id, c.name, c.listed]), waits: Object.fromEntries(ph.cards.map(c => [c.id, waits(c, p)])),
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

    def test_no_card_folder(self):
        self.assertEqual(self.read(self.line("T-001"), {})["cards"], [["T-001", "이름", "대기"]])

    def test_must_revise_in_code(self):
        must = "- a.md §1: 빈 값 — D-001, T-001 전에: 틀어짐\n"
        for fix, want in (("## 고칠 문서\n\n" + must, 1), ("## 고칠 문서\n\n```\n" + must + "```\n", 0), ("```\n## 고칠 문서\n```\n" + must, 0)):
            with self.subTest(fix):
                self.assertEqual(self.read(self.line("T-001"), {"T-001": "- 상태: 대기"}, fix)["locks"], {"T-001": want})


@unittest.skipUnless(shutil.which("node"), "node가 없음")
class BoardMockups(unittest.TestCase):
    """확정되지 않은 시안이 있으면 시작 버튼 대신 시안 버튼과 이유를 보인다. 막는 기준은 card 명령과 같다."""

    def test_same_reading(self):
        """화면, 링크, 상태를 docket_format.py와 똑같이 읽는다."""
        texts = ["# T-001 이름\n\n- 상태: 대기\n" + lines for _, lines, _ in MOCKUPS]
        code = cut("function coded(", "function fields(") + cut("function mockups(", "function layout(")
        code += "console.log(JSON.stringify(%s.map(t => mockups(t).map(m => [m.name, m.file, m.state]))));"
        want = [[list(m) for m in docket_format.mockups(t)] for t in texts]
        self.assertEqual(run_node(code % json.dumps(texts)), want)
        self.assertEqual(run_node(code % json.dumps([t.replace("\n", "\r\n") for t in texts])), want)

    def test_same_as_card(self):
        code = "let P;\n" + cut("const STATES =", ", SC =") + ";\n" + cut("const slash =", "\n") + cut("const word =", "function fields(") + cut("function mockups(", "function layout(")
        code += cut("const undrawn =", "\n") + cut("function orders(c)", "/* ---------- 카드 자세히")
        code += """const locks = c => c.must || [], waits = () => [], redo = () => ({l: P.must}), all = () => [], PACE = {};
            const see = ([state, text, must]) => { P = {must}; const c = {id: "T-001", state, must, mocks: mockups(text), phase: {cards: [], batches: []}}, o = orders(c);
              return [o.list.map(x => x[1]), o.why || ""]; };
            console.log(JSON.stringify(%s.map(see)));"""
        card = "# T-001 이름\n\n- 상태: 대기\n"
        cases = [(st, card + lines, []) for st in ("대기", "진행", "막힘") for _, lines, _ in MOCKUPS]
        got = run_node(code % json.dumps(cases))
        want = [locked for _ in range(3) for _, _, locked in MOCKUPS]
        for (st, text, _), locked, (cmds, why) in zip(cases, want, got):
            with self.subTest(st + text[-60:]):
                self.assertEqual("/docket:next T-001" not in cmds, locked)
                self.assertEqual("/docket:ui T-001" in cmds, locked)
                self.assertEqual("시안을 확정해야" in why, locked)
        (cmds, why), = run_node(code % json.dumps([("대기", card + "- 시안: 필요\n", ["a.md: x"])]))
        self.assertIn("/docket:next T-001", cmds, "고칠 문서가 있으면 문서부터")
        self.assertIn("커밋한 뒤 시안을 확정하고", why)
        (cmds, _), = run_node(code % json.dumps([("완료", card + "- 시안: 필요\n", [])]))
        self.assertEqual(cmds, [])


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


if __name__ == "__main__":
    unittest.main()
