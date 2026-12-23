"""Docket 훅·실행기·사전 점검 시험. 훅 JSON을 표준 입력으로 넣고 sh docket.sh를 직접 돌린다.

사용법: python tools/docket-test/test_hooks.py   (sh가 PATH에 있어야 함: Git Bash, macOS, Linux)
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DOCKET_SH = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "docket", "scripts", "docket.sh"))
SH = os.environ.get("DOCKET_TEST_SH") or shutil.which("sh")  # 예: DOCKET_TEST_SH=dash


def run(args, data=None, env=None, cwd=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PLUGIN_", "CLAUDE_PROJECT"))}
    e.update(env or {})
    r = subprocess.run([SH, DOCKET_SH, *args], input=json.dumps(data or {}).encode("utf-8"),
                       capture_output=True, env=e, cwd=cwd, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.proj = os.path.join(self.tmp, "proj")
        self.plain = os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(self.proj, "docs", "log"))
        os.makedirs(self.plain)
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump({"docket": "1", "paths": {}, "taskPrefix": "T-", "limits": {"docLines": 300}}, f)
        with open(os.path.join(self.proj, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 단계: 개발 단계 1\n- 다음 작업: T-002 할 일 추가\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hook(self, name, data, root, **env):
        return run(["hook", name], data, {"CLAUDE_PROJECT_DIR": root, **env})


class BoardVersion(unittest.TestCase):
    def test_same_as_plugin(self):
        root = os.path.join(HERE, "..", "..", "plugins", "docket")
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
        with open(os.path.join(root, "board", "index.html"), encoding="utf-8") as f:
            shown = re.findall(r'^const VERSION = "([^"]+)"', f.read(), re.M)
        self.assertEqual(shown, [version], "보드에 표시하는 버전도 plugin.json과 함께 올려야 함")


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
        with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
            page = f.read()
        code = page[page.index("const asked1 ="):page.index("function form(v)")]
        code += "\nconsole.log(JSON.stringify(%s.map(t => picks(t, '').map(x => x[1]))));" % json.dumps([c[0] for c in self.CASES])
        r = subprocess.run(["node", "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        for (text, want), got in zip(self.CASES, json.loads(r.stdout.decode("utf-8"))):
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
        with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
            page = f.read()
        code = "let P;\n" + page[page.index("const field ="):page.index("const kind =")]
        code += page[page.index("function nextOf(p)"):].split("\n", 1)[0]
        code += """\nconsole.log(JSON.stringify(%s.map(([next, l]) => { const cards = l.map(([id, state, pre]) => ({id, state, fields: [["선행 작업", pre]]}));
            return nextOf({status: {next}, L: {id: "T-[0-9]+"}, cur: {cards}, phases: [{cards}]}).id; })));""" % json.dumps([c[:2] for c in self.CASES])
        r = subprocess.run(["node", "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(json.loads(r.stdout.decode("utf-8")), [c[2] for c in self.CASES])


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
        with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
            page = f.read()

        def cut(a, b):
            i = page.index(a)
            return page[i:page.index(b, i)] + "\n"
        code = "let P;\n" + cut("const field =", "const kind =") + cut("const live =", "\n") + cut("function nextOf(p)", "\n")
        code += cut("function redo(p)", "const locks =") + cut("const ADV =", "const RUNS =")
        code += """const locked = ([id, tid, line]) => { const cards = [{id: tid, state: "대기", fields: []}];
              const r = redo({status: {next: tid + " 가", sec: {"고칠 문서": ["- " + line]}}, L: {id}, cur: {cards}, phases: [{cards}]}); return [r.must(tid).length > 0, r.at?.id === tid]; };
            console.log(JSON.stringify([%s.map(locked), %s.map(([id, text]) => advised(text, id).map(x => x[1]))]));""" % (
            json.dumps([c[:3] for c in self.LOCKS]), json.dumps([c[:2] for c in self.ADVISED]))
        r = subprocess.run(["node", "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        locks, advised = json.loads(r.stdout.decode("utf-8"))
        self.assertEqual(locks, [[c[3], c[3]] for c in self.LOCKS])
        self.assertEqual(advised, [c[2] for c in self.ADVISED])


class BoardSteps(unittest.TestCase):
    """작업 현황 카드의 단계와 최근 한 일. 대화 기록의 확실한 신호로만 넘어간다."""

    def test_steps(self):
        with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
            page = f.read()

        def cut(a, b):
            i = page.index(a)
            return page[i:page.index(b, i)] + "\n"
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
        r = subprocess.run(["node", "-"], input=code.encode("utf-8"), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        self.assertEqual(json.loads(r.stdout.decode("utf-8")), [
            ["읽기", "읽기", "구현", "리뷰+", "마무리+", "커밋+"], ["시험이 통과했습니다.", "Run tests"], ["Run tests"]])


class NotDocket(Base):
    def test_all_hooks_silent(self):
        for name, data in [("session-start", {}),
                           ("guard-secrets", {"tool_input": {"file_path": os.path.join(self.plain, ".env")}}),
                           ("doc-missing", {"tool_input": {"command": "git commit -m 'T-001 x'"}})]:
            code, out, err = self.hook(name, data, self.plain)
            self.assertEqual((code, out, err), (0, "", ""), name)


class OldMarker(Base):
    """옛 이름(ld)의 표시 파일 docs/.ld.json만 있는 저장소도 그대로 동작한다 (conventions §2)."""

    def setUp(self):
        super().setUp()
        os.remove(os.path.join(self.proj, "docs", ".docket.json"))
        with open(os.path.join(self.proj, "docs", ".ld.json"), "w", encoding="utf-8") as f:
            json.dump({"ld": "1", "paths": {}, "taskPattern": r"P\d-\d+"}, f)

    def test_hooks_and_commands(self):
        code, out, _ = self.hook("session-start", {}, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("T-002 할 일 추가", out)
        self.assertIn("옛 이름(LD)", out)
        code, _, _ = self.hook("guard-secrets", {"tool_input": {"file_path": os.path.join(self.proj, ".env")}}, self.proj)
        self.assertEqual(code, 2)
        write(self.proj, {
            "docs/plan/phase-1.md": PHASE_HEAD + "- [P1-01](phase-1/P1-01.md) 표시 — 대기\n",
            "docs/plan/phase-1/P1-01.md": card("P1-01", "표시"),
        })
        code, out, err = run(["card", "P1-01", "진행", "--root", self.proj])  # 옛 파일의 taskPattern을 읽는다
        self.assertEqual(code, 0, err)
        _, out, _ = run(["precheck", self.proj])
        self.assertNotIn("저장소가 아닙니다", out)

    def test_new_marker_first(self):
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump({"docket": "1", "paths": {}}, f)
        _, out, _ = self.hook("session-start", {}, self.proj)
        self.assertNotIn("옛 이름", out)


class SessionStart(Base):
    def test_status_in_context(self):
        code, out, _ = self.hook("session-start", {"source": "startup"}, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("다음 작업: T-002 할 일 추가", out)
        self.assertIn("/docket:next", out)

    def test_windows_style_project_dir(self):
        code, out, _ = self.hook("session-start", {}, self.proj.replace("/", "\\"))
        self.assertIn("T-002", out)


class BadMarker(Base):
    """.docket.json의 값이 잘못되어도 훅은 기본값으로 동작하고, 명령은 어느 값인지 알리고 멈춘다."""
    STOP = (({"taskPattern": "T-(\\d+"}, "taskPattern"), ({"taskPattern": "(?i)T-\\d+"}, "taskPattern"),
            ({"taskPattern": "(T|P)-\\d+"}, "taskPattern"), ({"paths": ["docs/STATUS.md"]}, "paths"),
            ({"taskPrefix": 7}, "taskPrefix"), ("{ 깨짐", "JSON"))
    NOTE = {"paths": {"ui": 3, "phases": {}}, "limits": {"docLines": "많이"}}, ("paths.ui", "paths.phases", "limits.docLines")

    def put(self, value):
        self.path = os.path.join(self.proj, "docs", ".docket.json")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))

    def test_hooks_keep_working(self):
        for value, names in [(v, (n,)) for v, n in self.STOP] + [self.NOTE]:
            with self.subTest(names=names):
                self.put(value)
                code, out, err = self.hook("session-start", {}, self.proj)
                self.assertEqual((code, err), (0, ""))
                for text in ("T-002 할 일 추가", *names):
                    self.assertIn(text, out)
        self.put(self.STOP[1][0])
        code, _, err = self.hook("doc-missing", {"tool_input": {"command": "git commit -m 'T-002: x'"}}, self.proj)
        self.assertEqual((code, err), (0, ""))

    def test_commands_name_the_value(self):
        # 네 명령이 같은 검사(report_problems)를 쓰므로 값은 card로 모두 보고, 나머지는 값 하나로 본다
        card_args = ["card", "T-002", "진행", "--root", self.proj]
        others = (["precheck", self.proj], ["job", "구조점검", "시작", "--root", self.proj], ["relocate", self.proj, "--apply"])
        for value, name, args in [(v, n, card_args) for v, n in self.STOP] + [(*self.STOP[-1], a) for a in others]:
            with self.subTest(value=value, command=args[0]):
                self.put(value)
                with open(self.path, encoding="utf-8") as f:
                    before = f.read()
                code, _, err = run(args)
                self.assertEqual(code, 1, err)
                self.assertIn(name, err)
                self.assertNotIn("Traceback", err)
                with open(self.path, encoding="utf-8") as f:
                    self.assertEqual(before, f.read())

    def test_harmless_values_do_not_stop(self):
        """전부터 기본값으로 읽던 값은 알리기만 한다."""
        value, names = self.NOTE
        self.put(value)
        write(self.proj, {"docs/STATUS.md": "# 현황\n\n- 진행 중: 없음\n"})
        code, _, err = run(["job", "구조점검", "시작", "--root", self.proj])
        self.assertEqual(code, 0, err)
        for n in names:
            self.assertIn(n, err)
        out, err = run(["precheck", self.proj])[1:]
        self.assertIn("문서 사전 점검", out)
        self.assertNotIn("Traceback", err)

    def test_bom_is_fine(self):
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8-sig") as f:
            json.dump({"paths": {"status": "docs/now.md"}}, f)
        write(self.proj, {"docs/now.md": "# 현황\n\n- 진행 중: 없음\n"})
        self.assertIn("docs/now.md, 1층 읽기", self.hook("session-start", {}, self.proj)[1])
        self.assertEqual(run(["job", "구조점검", "시작", "--root", self.proj])[0], 0)


class GuardSecrets(Base):
    def check(self, path):
        return self.hook("guard-secrets", {"tool_name": "Write", "tool_input": {"file_path": path}}, self.proj)

    def test_blocks(self):
        for p in [".env", ".env.local", "certs/server.pem", "deploy/key.p12", "id_ed25519", "home\\.ssh\\config"]:
            code, _, err = self.check(os.path.join(self.proj, p))
            self.assertEqual(code, 2, p)
            self.assertIn("비밀 정보", err)

    def test_allows(self):
        for p in [".env.example", "src/app.py", "docs/prd.md", "keyboard.py", "id_ed25519.pub"]:
            code, _, err = self.check(os.path.join(self.proj, p))
            self.assertEqual((code, err), (0, ""), p)


class DocMissing(Base):
    def setUp(self):
        super().setUp()
        git(self.proj, "init", "-q")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "init")

    def write(self, rel, text="x\n"):
        p = os.path.join(self.proj, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def commit_hook(self, cmd, **env):
        return self.hook("doc-missing", {"tool_name": "Bash", "tool_input": {"command": cmd}}, self.proj, **env)

    def test_code_only_warns(self):
        self.write("src/app.py")
        git(self.proj, "add", "-A")
        code, out, _ = self.commit_hook('git commit -m "T-002: 할 일 추가"')
        self.assertEqual(code, 0)
        msg = json.loads(out)
        self.assertIn("T-002", msg["systemMessage"])
        self.assertIn("문서와 일지", msg["hookSpecificOutput"]["additionalContext"])

    def test_docs_without_log_warns(self):
        self.write("src/app.py")
        self.write("docs/STATUS.md", "바뀜\n")
        git(self.proj, "add", "-A")
        _, out, _ = self.commit_hook("git commit -m 'T-002 추가'")
        self.assertIn("일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])

    def test_with_log_quiet(self):
        self.write("src/app.py")
        self.write("docs/log/2026-12.md")
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'T-002 추가'"), (0, "", ""))

    def test_doc_commit_quiet(self):
        self.write("docs/prd.md")
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'DOC: 기획'"), (0, "", ""))

    def test_add_in_same_command(self):
        self.write("src/app.py")
        _, out, _ = self.commit_hook("git add -A && git commit -F - <<'EOF'\nT-003: 목록\nEOF")
        self.assertIn("T-003", json.loads(out)["systemMessage"])

    def test_not_a_commit(self):
        self.write("src/app.py")
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git log --grep T-002"), (0, "", ""))

    def test_option_off(self):
        self.write("src/app.py")
        git(self.proj, "add", "-A")
        out = self.commit_hook("git commit -m 'T-002 추가'", CLAUDE_PLUGIN_OPTION_DOCMISSINGWARNING="false")
        self.assertEqual(out, (0, "", ""))


class Launcher(Base):
    def test_no_python(self):
        empty = os.path.join(self.tmp, "bin")
        os.makedirs(empty)
        for tool in ("dirname", "cat"):
            src = shutil.which(tool)
            if src:
                shutil.copy(src, empty)
        env = {"CLAUDE_PROJECT_DIR": self.proj, "PATH": empty}
        code, out, _ = run(["hook", "session-start"], {}, env)
        self.assertEqual(code, 0)
        self.assertIn("Python 3을 찾지 못해", out)
        self.assertIn("paths.status", out)
        code, out, err = run(["hook", "guard-secrets"], {"tool_input": {"file_path": ".env"}}, env)
        self.assertEqual((code, out), (0, ""))
        # 3은 card·job이 "시작하면 안 됨"으로 쓰므로 실행하지 못한 것과 나눈다
        for args in (["precheck", self.proj], ["card", "T-002", "진행"], ["job", "구조점검", "시작"], ["relocate"], ["shot"]):
            code, _, err = run(args, {}, env)
            self.assertEqual(code, 127, args)
            self.assertIn("Python 3을 찾지 못했습니다", err)

    def test_cache_skips_store_stub(self):
        data = os.path.join(self.tmp, "data")
        code, out, _ = run(["hook", "session-start"], {}, {"CLAUDE_PROJECT_DIR": self.proj, "CLAUDE_PLUGIN_DATA": data})
        self.assertIn("T-002", out)
        with open(os.path.join(data, "python"), encoding="utf-8") as f:
            chosen = f.read().strip()
        r = subprocess.run(chosen.split() + ["-c", "import sys; print(sys.version_info[0])"], capture_output=True)
        self.assertEqual(r.stdout.strip(), b"3")


def roadmap(*rows):
    """단계 목록 (conventions §6). rows: (단계, 파일 링크 또는 '없음', 상태)"""
    return ("# 로드맵\n\n- 리비전: 1.0   - 상태: 확정\n\n## 단계\n\n| 단계 | 목표 | 완료 기준 | 계획 | 상태 |\n| --- | --- | --- | --- | --- |\n"
            + "".join(f"| {n} | 이름 {n}: 목표 | 된다 | {link if link == '없음' else f'[{link}]({link})'} | {st} |\n" for n, link, st in rows)
            + "\n## 변경 이력 (최근 5줄)\n")


class Precheck(Base):
    def test_clean_and_broken(self):
        with open(os.path.join(self.proj, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 단계: 착수\n")
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.proj, "docs", "prd.md"), "w", encoding="utf-8") as f:
            f.write("# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\n[없음](nothing.md) REQ-001\n"
                    "예시: `- [T-012](phase-2/T-012.md) 이름 — 대기`\n")
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("깨진 링크 nothing.md", out)
        self.assertNotIn("phase-2/T-012.md", out)  # 인라인 코드 안 예시는 링크가 아님
        self.assertIn("REQ-001", out)

    def test_not_docket(self):
        self.assertEqual(run(["precheck", self.plain])[0], 2)

    def test_pace_line(self):
        """진행 방식 (conventions §18): 값은 둘 중 하나, 단계 이어서에는 정한 날짜와 사용자가 있어야 한다."""
        plan = os.path.join(self.proj, "docs", "plan")
        os.makedirs(plan, exist_ok=True)
        with open(os.path.join(self.proj, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n")
        with open(os.path.join(plan, "roadmap.md"), "w", encoding="utf-8") as f:
            f.write(roadmap(("1", "phase-1.md", "진행")))
        def check(line):
            with open(os.path.join(plan, "phase-1.md"), "w", encoding="utf-8") as f:
                f.write(f"# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n{line}\n")
            return run(["precheck", self.proj])
        for ok in ("", "- 진행 방식: 카드마다", "- 진행 방식: 카드마다 (2026-12-23 사용자)",
                   "- 진행 방식: 단계 이어서 (2026-12-23 사용자)\n- 멈출 곳: 기기에 올리기 전"):
            code, out, _ = check(ok)
            self.assertEqual(code, 0, ok + out)
        self.assertIn("진행 방식 값 '알아서'", check("- 진행 방식: 알아서")[1])
        self.assertIn("정한 날짜와 사용자가 없음", check("- 진행 방식: 단계 이어서")[1])
        self.assertIn("두 번 있음", check("- 진행 방식: 카드마다\n- 진행 방식: 카드마다")[1])


class Adopted(Base):
    """adopt로 연결한 저장소: 문서 위치와 작업 ID가 기본과 다르다 (conventions §2)."""

    MARKER = {
        "docket": "1",
        "paths": {
            "prd": "docs/prd/prd.md", "decisions": "docs/adr/", "plan": "docs/tasks/",
            "phases": ["docs/tasks/phase*.md"],
            "records": ["docs/tasks/phase*-done.md", "docs/research/"],
        },
        "taskPrefix": "P",
        "taskPattern": r"(?:P\d+|TRK)-[A-Z]?\d+[a-z0-9]*",
        "limits": {"docLines": 300},
    }

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump(self.MARKER, f)
        self.files = {
            "docs/STATUS.md": "# 현황\n\n- 다음 작업: P2-07a\n",
            "docs/prd/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정 (적용 전부터 씀)\n\n| REQ-001 | 켜기 |\n",
            "docs/adr/0001-board.md": "# ADR-0001: 보드\n\n- 상태: 채택 (2026-12-01 사용자 결정)\n",
            "docs/tasks/phase2.md": (
                "# 단계 2\n\n- 리비전: 1.0   - 상태: 확정\n\n"
                "- [x] **P2-06 끝난 일** (2026-12-01)\n- [ ] **P2-07a 열린 일**\n  - 완료 조건: 된다\n\n"
                "- [P2-08](phase2/P2-08.md) 새 카드 — 대기\n\n"
                "다음: P2-07a, TRK-01, REQ-001, ADR-0001\n"
            ),
            "docs/tasks/roadmap.md": roadmap(("2", "phase2.md", "진행"), ("현장", "phase-track.md", "보류 (차가 있을 때)")),
            "docs/tasks/phase2/P2-08.md": "# P2-08 새 카드\n\n- 상태: 대기\n- 목표: 한다\n- 완료 기준: 된다\n- 바뀔 파일: `a.c`\n",
            "docs/tasks/phase-track.md": "# 현장\n\n- 리비전: 1.0   - 상태: 초안\n\n- [ ] **TRK-01 현장 확인**\n",
            "docs/tasks/phase2-done.md": "끝난 일 기록 (머리말 없음)\n" + "줄\n" * 400 + "P2-01 옛 작업\n",
            "docs/research/notes.md": "머리말 없는 조사 노트 P9-99\n",
        }
        for rel, text in self.files.items():
            p = os.path.join(self.proj, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    def test_precheck_clean(self):
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)

    def test_precheck_finds_undefined_and_duplicate(self):
        with open(os.path.join(self.proj, "docs", "tasks", "phase2.md"), "a", encoding="utf-8") as f:
            f.write("\n- [ ] **P2-06 같은 번호**\n그리고 P2-09\n")
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("[중복 ID] P2-06", out)
        self.assertIn("[정의 없는 ID] P2-09", out)
        self.assertNotIn("P9-99", out)  # 기록 전용 문서의 참조는 보지 않음
        self.assertNotIn("phase2-done", out)

    def test_doc_missing_with_pattern(self):
        git(self.proj, "init", "-q")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "init")
        with open(os.path.join(self.proj, "main.c"), "w", encoding="utf-8") as f:
            f.write("int x;\n")
        with open(os.path.join(self.proj, "docs", "tasks", "phase2.md"), "a", encoding="utf-8") as f:
            f.write("바뀜\n")
        git(self.proj, "add", "-A")
        data = {"tool_name": "Bash", "tool_input": {"command": "git commit -m 'P2-07a: 열린 일'"}}
        _, out, _ = self.hook("doc-missing", data, self.proj)
        msg = json.loads(out)["systemMessage"]
        self.assertIn("P2-07a", msg)
        self.assertIn("일지(docs/log/)가 없습니다", msg)  # docs/tasks/는 문서로 봄
        os.makedirs(os.path.join(self.proj, "docs", "log"), exist_ok=True)
        with open(os.path.join(self.proj, "docs", "log", "2026-12.md"), "w", encoding="utf-8") as f:
            f.write("일지\n")
        git(self.proj, "add", "-A")
        self.assertEqual(self.hook("doc-missing", data, self.proj), (0, "", ""))
        data["tool_input"]["command"] = "git commit -m 'DOC: P2 정리'"
        self.assertEqual(self.hook("doc-missing", data, self.proj), (0, "", ""))


def write(root, files):
    for rel, text in files.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)


def card(tid, name, state="대기"):
    return f"# {tid} {name}\n\n- 상태: {state}\n- 목표: a\n- 완료 기준: b\n- 바뀔 파일: c\n"


PHASE_HEAD = "# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n## 작업\n\n"


class Relocate(Adopted):
    """단계 문서를 표준 위치(docs/plan/)로 옮기기 (conventions §2, adopt)."""

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/archive/tasks/phase1.md": PHASE_HEAD + "- [P1-01](phase1/P1-01.md) 준비 — 완료, [일지](../../log/2026-12.md)\n",
            "docs/archive/tasks/phase1/P1-01.md": card("P1-01", "준비", "완료") + "- 근거: [요구](../../../prd/prd.md)\n",
            "docs/tasks/debt.md": "# 구조 부채\n\n- 리비전: 1.0   - 상태: 확정\n\n[단계 2](phase2.md#작업)\n",
            "docs/tasks/checklist.md": "# 점검표\n\n- 리비전: 1.0   - 상태: 확정\n\n[부채](debt.md)\n",
            "docs/log/2026-12.md": "# 2026-12\n\n`docs/tasks/phase2.md` [단계](../tasks/phase2.md)\n",
            "docs/README.md": "# 문서 지도\n\n- 리비전: 1.1   - 상태: 확정\n\n[단계](tasks/) `tasks/phase2.md` `phase2/P2-08.md` 옛 `tasks/phase1.md` `src/phase2.md` `docs/tasks/checklist.md` `[x](tasks/phase2.md)`\n\n| 1.1 | 2026-12-02 | `phase2.md` 추가 |\n",
            "CLAUDE.md": "단계 `docs/tasks/phase2.md`, [카드](docs/tasks/phase2/P2-08.md)\n",
            "tool.sh": "cat docs/tasks/phase2.md\n",
        })
        git(self.proj, "init", "-q")
        git(self.proj, "add", "-A")
        git(self.proj, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")

    # 물려받은 시험은 Adopted에서 이미 돈다
    test_precheck_clean = test_precheck_finds_undefined_and_duplicate = test_doc_missing_with_pattern = None

    def text(self, rel):
        with open(os.path.join(self.proj, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_dry_run_changes_nothing(self):
        code, out, err = run(["relocate", self.proj])
        self.assertEqual(code, 0, out + err)
        self.assertIn("docs/tasks/phase2.md → docs/plan/phase-2.md", out)
        self.assertIn("docs/tasks/checklist.md", out)
        self.assertIn("tool.sh:1", out)
        st = subprocess.run(["git", "-C", self.proj, "status", "--porcelain"], capture_output=True).stdout
        self.assertEqual(st, b"")

    def test_apply(self):
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("[P2-08](phase-2/P2-08.md)", self.text("docs/plan/phase-2.md"))
        self.assertIn("(../../../prd/prd.md)", self.text("docs/archive/plan/phase-1/P1-01.md"))
        self.assertIn("(phase-2.md#작업)", self.text("docs/plan/debt.md"))
        self.assertIn("(../plan/debt.md)", self.text("docs/tasks/checklist.md"))
        self.assertIn("`docs/tasks/phase2.md` [단계](../plan/phase-2.md)", self.text("docs/log/2026-12.md"))  # 일지의 글은 그대로
        doc = self.text("docs/README.md")
        self.assertIn("[단계](plan/) `plan/phase-2.md` `phase-2/P2-08.md` 옛 `archive/plan/phase-1.md` `src/phase2.md` `docs/tasks/checklist.md`", doc)
        self.assertIn("| `phase2.md` 추가 |", doc)  # 변경 이력 줄은 그대로
        self.assertEqual(self.text("CLAUDE.md"), "단계 `docs/plan/phase-2.md`, [카드](docs/plan/phase-2/P2-08.md)\n")
        self.assertEqual(self.text("tool.sh"), "cat docs/tasks/phase2.md\n")
        paths = json.loads(self.text("docs/.docket.json"))["paths"]
        self.assertNotIn("plan", paths)
        self.assertNotIn("phases", paths)
        self.assertEqual(paths["records"], ["docs/archive/plan/phase-2-done.md", "docs/research/"])
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs", "archive", "plan", "phase-2-done.md")))
        self.assertNotIn("깨진 링크", run(["precheck", self.proj])[1])
        code, out, _ = run(["relocate", self.proj])
        self.assertEqual((code, "옮길 것이 없습니다" in out), (0, True), out)

    def test_blocked(self):
        write(self.proj, {"docs/tasks/phase2/P2-08.md": card("P2-08", "새 카드", "진행")})
        code, out, _ = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 1)
        self.assertIn("커밋하지 않은 변경 1개", out)
        self.assertIn("진행 중인 작업 P2-08", out)
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs", "tasks", "phase2.md")))


class DefaultPattern(Base):
    def test_split_task_id(self):
        write(self.proj, {
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-012a](phase-1/T-012a.md) 앞 절반 — 대기\n"
                                    "- [T-012b](phase-1/T-012b.md) 뒤 절반 — 대기\n",
            "docs/plan/phase-1/T-012a.md": card("T-012a", "앞 절반"),
            "docs/plan/phase-1/T-012b.md": card("T-012b", "뒤 절반", "크다"),
            "docs/STATUS.md": "# 현황\n\n- 다음 작업: T-012a\n",
        })
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("T-012b — 상태 값 '크다'", out)
        self.assertNotIn("T-012a —", out)


class CardFiles(Base):
    """카드 파일 배치 (conventions §6): 단계 파일에는 목록, 카드 본문은 phase-N/<ID>.md."""

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                                    "- [T-002](phase-1/T-002.md) 할 일 추가 — 진행\n"
                                    "- [T-003](phase-1/T-003.md) 지우기 — 막힘\n",
            "docs/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료"),
            "docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가", "진행") + "- 다시 볼 것: 스펙 바뀜 (DOC 2026-12-14)\n",
            "docs/plan/phase-1/T-003.md": card("T-003", "지우기", "막힘(스펙 미정)"),
            "docs/plan/roadmap.md": roadmap(("0", "../archive/plan/phase-0.md", "완료"), ("1", "phase-1.md", "진행"), ("2", "없음", "대기")),
            # 보관된 단계 0: 카드 파일 제목이 정의, 목록 줄은 참조
            "docs/archive/plan/phase-0.md": PHASE_HEAD + "- [T-000](phase-0/T-000.md) 준비 — 완료, [일지](../../log/2026-12.md)\n",
            "docs/archive/plan/phase-0/T-000.md": card("T-000", "준비", "완료"),
            "docs/log/2026-12.md": "# 2026-12\n\n## T-000 준비\n",
            "docs/STATUS.md": "# 현황\n\n- 진행 중: T-002 (진행)\n- 다음 작업: T-002, 앞서 T-000\n",
        })

    def test_clean(self):
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)

    def test_phase_list(self):
        def lines():
            return [x for x in run(["precheck", self.proj])[1].splitlines() if x.startswith("- [단계 목록]")]
        self.assertEqual(lines(), [])
        write(self.proj, {  # 줄이 없는 단계 두 개(보관한 것 하나)
            "docs/plan/phase-boot.md": PHASE_HEAD,
            "docs/plan/roadmap.md": roadmap(("1", "phase-1.md", "진행 중"), ("3", "없음", "보류 (결정 뒤)")),
        })
        out = "\n".join(lines())
        self.assertEqual(len(lines()), 2, out)
        self.assertIn("docs/archive/plan/phase-0.md의 줄이 없음", out)
        self.assertIn("docs/plan/phase-boot.md의 줄이 없음", out)
        write(self.proj, {  # 시작을 정하지 않은 단계 파일은 백로그에서 연결하면 된다
            "docs/plan/roadmap.md": roadmap(("0", "../archive/plan/phase-0.md", "완료"), ("1", "phase-1.md", "시작")),
            "docs/plan/backlog.md": "# 백로그\n\n- 리비전: 1.0   - 상태: 확정\n\n| [부팅](phase-boot.md) | 화면 |\n",
        })
        self.assertEqual(len(lines()), 1)
        self.assertIn("단계 1의 상태 값 '시작'", lines()[0])
        os.remove(os.path.join(self.proj, "docs", "plan", "roadmap.md"))
        self.assertEqual(len(lines()), 1)
        self.assertIn("/docket:adopt", lines()[0])

    def test_mismatches(self):
        write(self.proj, {
            # 목록 상태가 카드와 다름, 카드 파일 없는 줄, 목록에 없는 카드, 링크가 다른 폴더, 옛 카드 본문
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 대기\n"
                                    "- [T-002](phase-1/T-002.md) 할 일 추가 — 진행\n"
                                    "- [T-004](phase-1/T-004.md) 없는 카드 — 대기\n"
                                    "- [T-005](other/T-005.md) 엉뚱한 곳 — 대기\n\n"
                                    "### T-006 옛 카드\n- 상태: 대기\n- 목표: a\n- 완료 기준: b\n- 바뀔 파일: c\n",
            "docs/plan/phase-1/T-007.md": card("T-008", "이름 다름"),
        })
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("T-001 — 목록 상태 '대기'와 카드 상태 '완료'가 다름", out)
        self.assertIn("T-004 — 카드 파일 docs/plan/phase-1/T-004.md이 없음", out)
        self.assertIn("T-005 — 목록 링크 other/T-005.md가 카드 파일 docs/plan/phase-1/T-005.md가 아님", out)
        self.assertIn("T-006 — 단계 파일 안 카드 본문: docs/plan/phase-1/T-006.md로 옮길 것", out)
        self.assertIn("T-003 — 카드 파일 docs/plan/phase-1/T-003.md이 목록에 없음", out)
        self.assertIn("docs/plan/phase-1/T-007.md — 파일 이름과 카드 ID(T-008)가 다름", out)
        self.assertNotIn("T-002 —", out)
        self.assertNotIn("[머리말] docs/plan/phase-1/", out)  # 카드 파일에는 머리말이 없다

    def test_open_choice_and_backlog(self):
        """카드의 선택 필드 `정할 것`과 템플릿으로 만든 백로그는 문제로 보지 않는다."""
        template = os.path.join(HERE, "..", "..", "plugins", "docket", "templates", "docs", "plan", "backlog.md")
        with open(template, encoding="utf-8") as f:
            backlog = re.sub(r"\{\{[^}]*\}\}", "T-002", f.read())
        write(self.proj, {
            "docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가", "진행")
            + "- 정할 것: (1) 빈 제목 — 권장: 거절 (실수 방지), 다른 안: 허용\n",
            "docs/plan/backlog.md": backlog,
        })
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)

    def test_open_choice_left_on_finished_card(self):
        """완료·검증대기 카드에 답 없는 `정할 것`이 남으면 알리고, `없음`과 `정한 것`은 넘어간다."""
        for state, line, bad in (("완료", "- 정할 것: (1) 빈 제목 — 권장: 거절", True),
                                 ("검증대기", "- 정할 것:\n  (1) 빈 제목 — 권장: 거절", True),
                                 ("완료", "- 정할 것: 없음", False),
                                 ("완료", "- 정한 것: (1) 거절", False),
                                 ("대기", "- 정할 것: (1) 빈 제목 — 권장: 거절", False)):
            with self.subTest(state=state, line=line):
                write(self.proj, {"docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가", state) + line + "\n"})
                _, out, _ = run(["precheck", self.proj])
                self.assertEqual("'정할 것'이 남음" in out, bad, out)

    def test_merged_card(self):
        """합친 카드: 없앤 ID는 `합친 작업` 줄이 있으면 정의된 것으로 보고, 카드 파일이 남아 있으면 중복."""
        os.remove(os.path.join(self.proj, "docs/plan/phase-1/T-003.md"))
        phase = (PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                 "- [T-002](phase-1/T-002.md) 할 일 추가와 지우기 — 대기\n")
        files = {
            "docs/plan/phase-1.md": phase,
            "docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가와 지우기"),
            "docs/log/2026-12.md": "# 2026-12\n\n## T-000 준비\n\n- 다음 작업에 영향: T-003 메모\n",
        }
        write(self.proj, files)
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("T-003", out)
        files["docs/plan/phase-1/T-002.md"] += "- 합친 작업: T-003\n"
        write(self.proj, files)
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)
        write(self.proj, {"docs/plan/phase-1/T-003.md": card("T-003", "지우기")})
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("여러 곳에서 정의", out)

    def test_interview_record(self):
        """문답 기록: 머리말과 줄 수를 보지 않고, 없앤 ID를 적어도 되지만 링크와 자리표시는 본다."""
        d = os.path.join(self.proj, "docs", "interview")
        os.makedirs(d)
        p = os.path.join(d, "prd.md")
        body = "# 기획 문답\n\n" + "| 물은 것 | REQ-999 |\n" * 320
        with open(p, "w", encoding="utf-8") as f:
            f.write(body)
        out = run(["precheck", self.proj])[1]
        self.assertNotIn("interview/prd.md", out)
        self.assertNotIn("REQ-999", out)
        with open(p, "w", encoding="utf-8") as f:
            f.write(body + "[없음](../none.md) {{답}}\n")
        out = run(["precheck", self.proj])[1]
        self.assertIn("깨진 링크 ../none.md", out)
        self.assertIn("자리표시", out)

    def test_orphan_card_folder(self):
        write(self.proj, {"docs/plan/phase-2/T-009.md": card("T-009", "단계 파일 없음")})
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("단계 파일 docs/plan/phase-2.md이 없음", out)

    def test_card_file_counts_as_doc(self):
        git(self.proj, "init", "-q")
        git(self.proj, "config", "user.email", "t@example.com")
        git(self.proj, "config", "user.name", "t")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "init")
        write(self.proj, {"src/a.py": "x = 1\n", "docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가", "완료")})
        git(self.proj, "add", "-A")
        data = {"tool_name": "Bash", "tool_input": {"command": "git commit -m 'T-002: 할 일 추가'"}}
        _, out, _ = self.hook("doc-missing", data, self.proj)
        self.assertIn("일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])


class CardCommand(Base):
    """docket.sh card: 카드 파일, 목록 줄, STATUS를 함께 바꾼다."""

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/plan/roadmap.md": roadmap(("1", "phase-1.md", "진행")),
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                                    "- [T-002](phase-1/T-002.md) 할 일 — 추가 — 대기\n"
                                    "- [T-003](phase-1/T-003.md) 지우기 — 대기\n"
                                    "- [T-004](phase-1/T-004.md) 목록 — 대기\n",
            "docs/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료"),
            "docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가") + "- 선행 작업: T-001\n",
            "docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업: T-002\n",
            "docs/plan/phase-1/T-004.md": card("T-004", "목록") + "- 선행 작업: 없음\n",
            "docs/STATUS.md": "# 현황\n\n- 단계: 개발 단계 1\n- 진행 중: 없음\n- 다음 작업: T-002 할 일 — 추가 (/docket:next)\n\n"
                              "## 최근 작업\n\n| 작업 | 요약 | 일지 |\n| --- | --- | --- |\n\n## 막힌 것\n\n- 없음\n\n## 위험\n\n- 없음\n",
        })

    def read(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def card_cmd(self, *args):
        return run(["card", *args, "--root", self.proj])

    def test_start_block_finish(self):
        code, out, err = self.card_cmd("T-002", "진행")
        self.assertEqual(code, 0, err)
        self.assertIn("- 상태: 진행", self.read("docs/plan/phase-1/T-002.md"))
        self.assertIn("- [T-002](phase-1/T-002.md) 할 일 — 추가 — 진행", self.read("docs/plan/phase-1.md"))
        self.assertIn("- 진행 중: T-002 (진행)", self.read("docs/STATUS.md"))
        self.assertEqual(run(["precheck", self.proj])[0], 0, run(["precheck", self.proj])[1])

        code, _, err = self.card_cmd("T-002", "막힘", "스펙에", "없는", "경우")
        self.assertEqual(code, 0, err)
        self.assertIn("- 상태: 막힘(스펙에 없는 경우)", self.read("docs/plan/phase-1/T-002.md"))
        st = self.read("docs/STATUS.md")
        self.assertIn("- 진행 중: T-002 (막힘)", st)
        self.assertIn("## 막힌 것\n\n- T-002: 스펙에 없는 경우\n\n## 위험", st)
        self.assertNotIn("- 없음\n\n## 위험", st)

        code, out, err = self.card_cmd("T-002", "완료")
        self.assertEqual(code, 0, err)
        st = self.read("docs/STATUS.md")
        self.assertIn("- 진행 중: 없음", st)
        self.assertIn("## 막힌 것\n\n- 없음\n\n## 위험", st)
        # T-003은 선행 T-002가 이제 완료, 목록 순서상 T-004보다 앞
        self.assertIn("- 다음 작업: T-003 지우기 (/docket:next)", st)
        self.assertIn("- [T-002](phase-1/T-002.md) 할 일 — 추가 — 완료", self.read("docs/plan/phase-1.md"))
        self.assertEqual(run(["precheck", self.proj])[0], 0)

    def test_time_spent(self):
        """시작·끝을 적고, 대화 기록에서 답을 기다린 시간과 대화가 없던 시간을 뺀다."""
        rel = "docs/plan/phase-1/T-002.md"
        conf = os.path.join(self.tmp, "conf")
        slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(self.proj))
        now = datetime.now().astimezone()

        def talk(name, *rows):  # (몇 분 전, 종류, 내용, 나머지 값)
            os.makedirs(os.path.join(conf, "projects", slug), exist_ok=True)
            with open(os.path.join(conf, "projects", slug, name + ".jsonl"), "w", encoding="utf-8") as f:
                for ago, kind, content, *more in rows:
                    f.write(json.dumps({"type": kind, "timestamp": (now - timedelta(minutes=ago)).isoformat(),
                                        "message": {"content": content}, **(more[0] if more else {})}, ensure_ascii=False) + "\n")

        def go(state, *more):
            code, out, err = run(["card", "T-002", state, *more, "--root", self.proj], env={"CLAUDE_CONFIG_DIR": conf, "CLAUDE_CODE_SESSION_ID": ""})
            self.assertEqual(code, 0, err)
            return self.read(rel)

        def back(minutes, key):  # 시작한 때를 앞으로 옮긴다
            old = self.read(rel)
            at = (datetime.now() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")
            write(self.proj, {rel: re.sub(rf"^- {key}: .*$", f"- {key}: {at}", old, flags=re.M)})

        text = go("진행")
        self.assertRegex(text, r"- 상태: 진행\n- 시작: \d{4}-\d\d-\d\d \d\d:\d\d\n")
        self.assertEqual(go("진행"), text, "이미 진행이면 시작을 다시 쓰지 않음")
        back(60, "시작")
        ask = [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {}}]
        talk("a", (60, "user", "T-002 해줘"), (50, "assistant", "질문"), (40, "user", "답", {"origin": {"kind": "human"}}),
             (30, "assistant", ask), (20, "user", [{"type": "tool_result", "tool_use_id": "q1", "content": "x"}]),
             (15, "assistant", "뒤에서 빌드"), (5, "user", "<task-notification>", {"promptSource": "system", "origin": {"kind": "task-notification"}}),
             (0, "assistant", "끝"))
        talk("b", (60, "user", "다른 일"), (0, "assistant", "다른 작업을 계속함"))  # 이 작업을 다루지 않은 대화
        text = go("막힘", "이유")
        self.assertRegex(text, r"- 걸린 시간: (39|40|41)분 \(답 기다림 (19|20|21)분 제외\)")
        self.assertNotIn("- 끝:", text)
        self.assertIn("- 다시 시작:", go("진행"))
        back(30, "다시 시작")
        shutil.rmtree(conf)
        text = go("완료")
        self.assertRegex(text, r"- 끝: .*\n- 걸린 시간: 1시간 (9|10|11)분 \(답 기다림 포함\)")
        self.assertNotIn("다시 시작", text)
        self.assertEqual(run(["precheck", self.proj])[0], 0)

    def test_next_skips_unmet_and_phase_end(self):
        self.card_cmd("T-004", "완료")  # T-002는 대기, 선행 T-001 완료 → 다음
        self.assertIn("- 다음 작업: T-002 할 일 — 추가 (/docket:next)", self.read("docs/STATUS.md"))
        for t in ("T-002", "T-003"):
            self.card_cmd(t, "완료")
        self.assertIn("- 다음 작업: phase-1 작업 끝 → /docket:phase-end", self.read("docs/STATUS.md"))

    def test_next_after_archived_phase(self):
        """보관된 단계의 선행 작업은 끝난 것으로 보고, 열린 단계의 끝나지 않은 선행 작업은 막는다."""
        shutil.rmtree(os.path.join(self.proj, "docs", "plan"))
        write(self.proj, {
            "docs/archive/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n",
            "docs/archive/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료"),
            "docs/plan/phase-2.md": PHASE_HEAD + "- [T-002](phase-2/T-002.md) 추가 — 대기\n"
                                    "- [T-004](phase-2/T-004.md) 목록 — 대기\n"
                                    "- [T-003](phase-2/T-003.md) 지우기 — 대기\n"
                                    "- [T-005](phase-2/T-005.md) 찾기 — 대기\n",
            "docs/plan/phase-2/T-002.md": card("T-002", "추가") + "- 선행 작업: 없음\n",
            "docs/plan/phase-2/T-003.md": card("T-003", "지우기") + "- 선행 작업: T-001\n",
            "docs/plan/phase-2/T-004.md": card("T-004", "목록") + "- 선행 작업: T-001, T-005\n",
            "docs/plan/phase-2/T-005.md": card("T-005", "찾기") + "- 선행 작업: 없음\n",
        })
        self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
        # T-004는 목록에서 앞이지만 열린 단계의 T-005가 남아 막힌다
        self.assertIn("- 다음 작업: T-003 지우기 (/docket:next)", self.read("docs/STATUS.md"))

    def test_next_waits_for_unlisted_open_tasks(self):
        """card가 목록 줄로 읽지 못하는 열린 단계의 작업도 끝나지 않았으면 막는다."""
        phase, rel = self.read("docs/plan/phase-1.md"), "docs/plan/phase-1/T-003.md"
        spaceless = "- [T-020](phase-1/T-020.md) 정리— 대기\n"
        for extra, state, blocked in (("- [ ] **T-020 옛 작업**\n", None, True), ("- [x] **T-020 옛 작업**\n", None, False),
                                      ("### T-020 옛 작업\n", None, True), ("### T-020 옛 작업\n\n- 상태: 완료\n", None, False),
                                      (spaceless, None, True), (spaceless, "대기", True), (spaceless, "완료", False)):
            with self.subTest(extra=extra, state=state):
                files = {"docs/plan/phase-1.md": phase + extra, rel: card("T-003", "지우기") + "- 선행 작업: T-020\n"}
                if state:
                    files["docs/plan/phase-1/T-020.md"] = card("T-020", "정리", state)
                write(self.proj, files)
                self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
                want = "T-004 목록" if blocked else "T-003 지우기"
                self.assertIn(f"- 다음 작업: {want} (/docket:next)", self.read("docs/STATUS.md"))
        # 합쳐서 없어진 T-021은 남은 카드 T-004를 따른다
        write(self.proj, {rel: card("T-003", "지우기") + "- 선행 작업: T-021\n",
                          "docs/plan/phase-1/T-004.md": card("T-004", "목록") + "- 선행 작업: T-021\n- 합친 작업: T-021\n"})
        # 읽을 수 없는 카드가 있어도 멈추지 않는다
        with open(os.path.join(self.proj, "docs", "plan", "phase-1", "T-030.md"), "wb") as f:
            f.write(b"# T-030 \xb0\xa1\n")
        self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-004 목록 (/docket:next)", self.read("docs/STATUS.md"))

    def test_must_revise_locks_start(self):
        status = self.read("docs/STATUS.md")
        def put(title, *lines):
            write(self.proj, {"docs/STATUS.md": status + f"\n## {title}\n\n" + "".join(f"- {x}\n" for x in lines)})
        must = "spec/a.md §2: 빈 값 — D-001, T-002 전에: 빈 이름이 저장됨"
        for title in ("고칠 문서", "후속 작업 (`/docket:revise`, 단계 1)"):
            put(title, must, "spec/a.md §3: 예시 — R-2, 다음 개정 때")
            before = self.read("docs/plan/phase-1.md"), self.read("docs/STATUS.md")
            code, _, err = self.card_cmd("T-002", "진행")
            self.assertEqual(code, 3, title)
            self.assertIn(must, err)
            self.assertNotIn("다음 개정 때\n", err.split("개정하고")[0])
            self.assertEqual(before, (self.read("docs/plan/phase-1.md"), self.read("docs/STATUS.md")))
            self.assertIn("- 상태: 대기", self.read("docs/plan/phase-1/T-002.md"))
        # 다른 작업의 줄, 나중 줄, 내린 줄, 비슷한 번호는 막지 않는다
        put("고칠 문서", "a.md: x — R-1, T-003 전에: y", "b.md: x — R-2, 다음 개정 때 (T-002에서 내림: 무관)", "c.md: x — R-3, T-0021 전에: y")
        self.assertEqual(self.card_cmd("T-002", "진행")[0], 0)
        # 이미 진행 중인 카드는 다시 불러도 된다. 마치면 다음 작업에 걸린 줄을 알린다
        self.assertEqual(self.card_cmd("T-002", "진행")[0], 0)
        code, out, _ = self.card_cmd("T-002", "완료")
        self.assertEqual(code, 0)
        self.assertIn("T-003 전에 고칠 문서 1건", out)
        # 막힌 카드를 다시 시작할 때도 막는다
        self.card_cmd("T-003", "막힘", "스펙이", "틀림")
        self.assertEqual(self.card_cmd("T-003", "진행")[0], 3)

    def test_errors(self):
        self.assertEqual(self.card_cmd("T-009", "진행")[0], 1)       # 목록에 없음
        self.assertEqual(self.card_cmd("T-002", "막힘")[0], 2)       # 이유 없음
        self.assertEqual(self.card_cmd("T-002", "끝")[0], 2)         # 상태 값
        self.assertEqual(run(["card", "T-002", "진행", "--root", self.plain])[0], 2)
        self.assertIn("- 상태: 대기", self.read("docs/plan/phase-1/T-002.md"))  # 아무것도 안 바뀜


def has_browser():
    import sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(DOCKET_SH)))
    from docket_shot import find_browser
    return find_browser() is not None


class JobCommand(CardCommand):
    """docket.sh job: 특수 작업을 STATUS 진행 중 줄에 적고 지운다."""
    test_start_block_finish = test_time_spent = test_next_skips_unmet_and_phase_end = None
    test_next_after_archived_phase = test_next_waits_for_unlisted_open_tasks = None
    test_must_revise_locks_start = test_errors = None

    def job(self, *args):
        return run(["job", *args, "--root", self.proj])

    def running(self):
        return next(x for x in self.read("docs/STATUS.md").splitlines() if x.startswith("- 진행 중:"))

    def test_start_and_end(self):
        before = self.read("docs/STATUS.md")
        for kind, target, want in (("문서개정", "T-002 전", "문서 개정 (T-002 전)"), ("구조점검", "", "구조 점검"), ("묶음 검증", "B1 (급함)", "묶음 검증 (B1 급함)")):
            code, _, err = self.job(kind, "시작", *([target] if target else []))
            self.assertEqual(code, 0, err)
            self.assertEqual(self.running(), "- 진행 중: " + want)
            self.assertEqual(self.job(kind, "끝")[0], 0)
            self.assertEqual(self.read("docs/STATUS.md"), before)  # 커밋에 남지 않는다

    def test_resume_keeps_target_and_other_refused(self):
        self.job("묶음검증", "시작", "B1")
        self.assertEqual(self.job("묶음검증", "시작")[0], 0)
        self.assertEqual(self.running(), "- 진행 중: 묶음 검증 (B1)")
        code, _, err = self.job("구조점검", "시작")
        self.assertEqual(code, 3)
        self.assertIn("묶음 검증 (B1)", err)
        self.assertEqual(self.running(), "- 진행 중: 묶음 검증 (B1)")

    def test_beside_a_card(self):
        self.card_cmd("T-002", "막힘", "스펙")
        self.job("문서개정", "시작", "T-002 전")
        self.assertEqual(self.running(), "- 진행 중: T-002 (막힘) · 문서 개정 (T-002 전)")
        self.card_cmd("T-002", "진행")  # 작업이 시작되면 그 앞의 개정은 끝난 것
        self.assertEqual(self.running(), "- 진행 중: T-002 (진행)")
        self.card_cmd("T-002", "검증대기")
        self.job("묶음검증", "시작", "T-002")
        self.card_cmd("T-002", "완료")  # 검증 중에 카드를 끝내도 검증은 남는다
        self.assertEqual(self.running(), "- 진행 중: 묶음 검증 (T-002)")

    def test_bad_input(self):
        self.assertEqual(self.job("청소", "시작")[0], 2)
        self.assertEqual(self.job("문서개정")[0], 2)
        write(self.proj, {"docs/STATUS.md": "# 현황\n"})
        self.assertEqual(self.job("문서개정", "시작")[0], 1)


class Shot(Base):
    """docket.sh shot: HTML 시안 → PNG, 전후 비교 이미지. 브라우저가 없는 PC에서는 건너뜀."""

    def png_size(self, path):
        import struct
        with open(path, "rb") as f:
            head = f.read(24)
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
        return struct.unpack(">II", head[16:24])

    @unittest.skipUnless(has_browser(), "Edge·Chrome·Chromium 없음")
    def test_shot_and_compare(self):
        a = os.path.join(self.tmp, "ui", "SCR-001.html")
        os.makedirs(os.path.dirname(a))
        with open(a, "w", encoding="utf-8") as f:
            f.write('<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="docket-size" content="200x100">'
                    '</head><body style="margin:0;background:#036">시안</body></html>')
        code, out, err = run(["shot", a])
        self.assertEqual(code, 0, err)
        png = a[:-5] + ".png"
        self.assertEqual(self.png_size(png), (200, 100))
        b = os.path.join(self.tmp, "ui", "b.png")
        code, _, err = run(["shot", a, b, "--size", "120x80"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.png_size(b), (120, 80))
        c = os.path.join(self.tmp, "ui", "compare.png")
        code, out, err = run(["shot", "compare", png, b, c, "--labels", "T-003 전,T-003 후"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.png_size(c), (16 * 2 + 200 + 24 + 120, 16 * 2 + 40 + 100))

    def test_mockup_index_needs_no_header(self):
        write(self.proj, {"docs/ui/phase-1/README.md": "# 단계 1 시안\n\n| 화면 | 시안 |\n| --- | --- |\n",
                        "docs/ui/phase-1/SCR-001.html": "<html></html>"})
        out = run(["precheck", self.proj])[1]
        self.assertNotIn("docs/ui/", out)  # 시안 목록은 머리말 없는 색인

    def test_errors(self):
        self.assertEqual(run(["shot"])[0], 2)
        code, _, err = run(["shot", os.path.join(self.tmp, "x.html")], env={"DOCKET_BROWSER": os.path.join(self.tmp, "no-browser")})
        self.assertEqual(code, 1)
        self.assertIn("찾지 못했습니다", err)


class Batches(Base):
    """묶음 검증 (conventions §6): 검증대기 상태, 묶음 줄, STATUS 검증대기 줄, 사전 점검."""

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/plan/roadmap.md": roadmap(("1", "phase-1.md", "진행")),
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                                    "- [T-002](phase-1/T-002.md) 표시 — 대기\n"
                                    "- [T-003](phase-1/T-003.md) 단위 — 대기\n"
                                    "- 묶음 B1 (T-002, T-003): 전체 빌드 + 플래시 + 화면 확인 — 대기\n"
                                    "- [T-004](phase-1/T-004.md) 저장 — 대기\n",
            "docs/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료"),
            "docs/plan/phase-1/T-002.md": card("T-002", "표시") + "- 선행 작업: T-001\n",
            "docs/plan/phase-1/T-003.md": card("T-003", "단위") + "- 선행 작업: T-002\n",
            "docs/plan/phase-1/T-004.md": card("T-004", "저장") + "- 선행 작업: T-003\n",
            "docs/STATUS.md": "# 현황\n\n- 단계: 개발 단계 1\n- 진행 중: 없음\n- 다음 작업: T-002 표시 (/docket:next)\n\n## 막힌 것\n\n- 없음\n",
        })

    def read(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def card_cmd(self, *args):
        return run(["card", *args, "--root", self.proj])

    def test_flow(self):
        self.assertEqual(run(["precheck", self.proj])[0], 0, run(["precheck", self.proj])[1])
        code, out, err = self.card_cmd("T-002", "검증대기")
        self.assertEqual(code, 0, err)
        st = self.read("docs/STATUS.md")
        self.assertIn("- 다음 작업: T-003 단위 (/docket:next)", st)  # 선행 작업이 검증대기여도 시작 가능
        self.assertIn("- 검증대기: T-002 (묶음 B1)", st)
        self.assertIn("- [T-002](phase-1/T-002.md) 표시 — 검증대기", self.read("docs/plan/phase-1.md"))
        self.assertEqual(run(["precheck", self.proj])[0], 0)

        code, out, _ = self.card_cmd("T-003", "검증대기")
        self.assertIn("/docket:verify B1", out)
        self.assertIn("- 검증대기: T-002 (묶음 B1), T-003 (묶음 B1)", self.read("docs/STATUS.md"))

        self.card_cmd("T-002", "완료")
        self.assertIn("— 대기\n- [T-004]", self.read("docs/plan/phase-1.md"))  # 묶음은 아직 대기
        code, out, _ = self.card_cmd("T-003", "완료")
        self.assertIn("묶음 B1 — 완료", out)
        self.assertIn("화면 확인 — 완료", self.read("docs/plan/phase-1.md"))
        self.assertIn("- 검증대기: 없음", self.read("docs/STATUS.md"))
        self.assertEqual(run(["precheck", self.proj])[0], 0, run(["precheck", self.proj])[1])

    def test_limit_and_phase_end_hint(self):
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump({"docket": "1", "paths": {}, "taskPrefix": "T-", "limits": {"pendingVerify": 2}}, f)
        self.card_cmd("T-002", "검증대기")
        self.card_cmd("T-003", "검증대기")
        code, out, _ = self.card_cmd("T-004", "검증대기")
        self.assertIn("검증대기 카드가 3개 (기준 2)", out)
        self.assertIn("작업 끝 → /docket:verify (검증대기 3개) 뒤 /docket:phase-end", self.read("docs/STATUS.md"))

    def test_precheck_batch_problems(self):
        write(self.proj, {
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                                    "- 묶음 B1 (T-001, T-002): 빌드 — 대기\n"
                                    "- [T-002](phase-1/T-002.md) 표시 — 대기\n"
                                    "- [T-003](phase-1/T-003.md) 단위 — 대기\n"
                                    "- [T-004](phase-1/T-004.md) 저장 — 대기\n"
                                    "- 묶음 B2 (T-003, T-009): — 완료\n"
                                    "- 묶음 B3 (T-004) 빌드 — 대기\n",
        })
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("묶음 B1 — 묶음 줄이 T-002보다 앞에 있음", out)
        self.assertIn("묶음 B2 — 느린 검증 절차가 없음", out)
        self.assertIn("묶음 B2 — T-009이 이 단계 목록에 없음", out)
        self.assertIn("묶음 B2 — 묶음은 완료인데 완료가 아닌 카드: T-003", out)
        self.assertIn("묶음 줄 형식", out)


if __name__ == "__main__":
    unittest.main()
