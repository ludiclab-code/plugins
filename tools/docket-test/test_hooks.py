"""Docket 훅·실행기 시험. 훅 JSON을 표준 입력으로 넣고 sh docket.sh를 직접 돌린다.

사용법: python tools/docket-test/test_hooks.py          전체 (test_docs.py, test_cards.py, test_board.py도 함께)
        python tools/docket-test/test_hooks.py Launcher  클래스 하나 (어느 파일에 있든)
sh가 PATH에 있어야 한다: Git Bash, macOS, Linux. 같은 폴더의 base.py를 쓰므로 `python -I`로는 돌지 않는다.
"""
import json
import os
import shutil
import subprocess
import unittest

from base import AdoptedBase, Base, PHASE_HEAD, card, git, run, write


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


class AdoptedDocMissing(AdoptedBase):
    """adopt로 연결한 저장소의 작업 커밋."""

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


if __name__ == "__main__":
    # 이 파일 하나로 모두 돌도록 다른 파일의 시험 클래스를 들여온다
    from test_board import *  # noqa: F401,F403
    from test_cards import *  # noqa: F401,F403
    from test_docs import *  # noqa: F401,F403
    unittest.main()
