"""Docket 훅·실행기 시험. 훅 JSON을 표준 입력으로 넣고 sh docket.sh를 직접 돌린다.

사용법: python tools/docket-test/test_hooks.py          전체 (아래 FILES의 시험 파일도 함께)
        python tools/docket-test/test_hooks.py Launcher  클래스 하나 (어느 파일에 있든)
        python tools/docket-test/test_hooks.py -j 4      시험을 하나씩 따로, 한 번에 네 개까지 돌린다. 뒤에 클래스 이름도 줄 수 있다
sh가 PATH에 있어야 한다: Git Bash, macOS, Linux. 같은 폴더의 base.py를 쓰므로 `python -I`로는 돌지 않는다.
"""
import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from base import DOCKET_SH, HERE, SH, AdoptedBase, Base, PHASE_HEAD, card, git, git_init, run, spoil, write


class NotDocket(Base):
    def test_all_hooks_silent(self):
        for name, data in [("session-start", {}),
                           ("guard-secrets", {"tool_input": {"file_path": os.path.join(self.plain, ".env")}}),
                           ("commit-start", {"tool_input": {"command": "git commit -m 'T-001 x'"}}),
                           ("doc-missing", {"tool_input": {"command": "git commit -m 'T-001 x'"}})]:
            code, out, err = self.hook(name, data, self.plain)
            self.assertEqual((code, out, err), (0, "", ""), name)


class OldMarker(Base):
    """옛 이름(ld)의 표시 파일 docs/.ld.json만 있는 저장소도 그대로 동작한다 (conventions §2)."""

    def setUp(self):
        super().setUp()
        os.remove(os.path.join(self.proj, "docs", ".docket.json"))
        write(self.proj, {"docs/.ld.json": json.dumps({"ld": "1", "paths": {}, "taskPattern": r"P\d-\d+"})})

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
        write(self.proj, {"docs/.docket.json": json.dumps({"docket": "1", "paths": {}})})
        _, out, _ = self.hook("session-start", {}, self.proj)
        self.assertNotIn("옛 이름", out)


class SessionStart(Base):
    def test_status_in_context(self):
        code, out, _ = self.hook("session-start", {"source": "startup"}, self.proj)
        self.assertEqual(code, 0)
        self.assertIn("다음 작업: T-002 할 일 추가", out)
        self.assertIn("/docket:next", out)

    def test_not_utf8(self):
        spoil(self.proj, "docs/STATUS.md")
        code, out, err = self.hook("session-start", {}, self.proj)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("docs/STATUS.md 파일이 UTF-8이 아니어서", out)

    def test_windows_style_project_dir(self):
        code, out, _ = self.hook("session-start", {}, self.proj.replace("/", "\\"))
        self.assertIn("T-002", out)


class BadMarker(Base):
    """.docket.json의 값이 잘못되어도 훅은 기본값으로 동작하고, 명령은 어느 값인지 알리고 멈춘다."""
    STOP = (({"taskPattern": "T-(\\d+"}, "taskPattern"), ({"taskPattern": "(?i)T-\\d+"}, "taskPattern"),
            ({"taskPattern": "(T|P)-\\d+"}, "taskPattern"), ({"taskPattern": "P-[0-9"}, "taskPattern"), ({"paths": ["docs/STATUS.md"]}, "paths"),
            ({"taskPrefix": 7}, "taskPrefix"), ("{ 깨짐", "JSON"))
    NOTE = {"paths": {"ui": 3, "phases": {}}, "limits": {"docLines": "많이", "pendingVerify": "많이"}}, (
        "paths.ui", "paths.phases", "limits.docLines", "limits.pendingVerify")

    def put(self, value):
        write(self.proj, {"docs/.docket.json": value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)})

    def test_hooks_keep_working(self):
        for value, names in [(v, (n,)) for v, n in self.STOP] + [self.NOTE]:
            with self.subTest(names=names):
                self.put(value)
                code, out, err = self.hook("session-start", {}, self.proj)
                self.assertEqual((code, err), (0, ""))
                for text in ("T-002 할 일 추가", *names):
                    self.assertIn(text, out)
        self.put(self.STOP[1][0])
        git_init(self.proj)
        write(self.proj, {"src/app.py": "x\n"})
        code, out, err = self.commit_hook("git add -A && git commit -m 'T-002: x'")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("T-002", out)

    def test_commands_name_the_value(self):
        # 네 명령이 같은 검사(report_problems)를 쓰므로 값은 card로 모두 보고, 나머지는 값 하나로 본다
        card_args = ["card", "T-002", "진행", "--root", self.proj]
        others = (["precheck", self.proj], ["job", "구조점검", "시작", "--root", self.proj], ["relocate", self.proj, "--apply"])
        for value, name, args in [(v, n, card_args) for v, n in self.STOP] + [(*self.STOP[-1], a) for a in others] + [({"taskPattern": "P-[0-9"}, "P-[0-9", others[1])]:
            with self.subTest(value=value, command=args[0]):
                self.put(value)
                before = self.read("docs/.docket.json")
                code, _, err = run(args)
                self.assertEqual(code, 1, err)
                self.assertIn(name, err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(before, self.read("docs/.docket.json"))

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

    def test_record_of_everything(self):
        """모든 파일이 맞는 기록 문서 값은 쓰지 않고 precheck가 알린다."""
        self.put({"paths": {"records": ["**", "old/"]}})
        out, err = run(["precheck", self.proj])[1:]
        self.assertIn("paths.records: 모든 파일이 맞는 값은 쓰지 않음 (**)", out + err)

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
        git_init(self.proj)

    def test_code_only_warns(self):
        write(self.proj, {"src/app.py": "x\n"})
        git(self.proj, "add", "-A")
        code, out, _ = self.commit_hook('git commit -m "T-002: 할 일 추가"')
        self.assertEqual(code, 0)
        msg = json.loads(out)
        self.assertIn("T-002", msg["systemMessage"])
        self.assertIn("문서와 일지", msg["hookSpecificOutput"]["additionalContext"])

    def test_docs_without_log_warns(self):
        write(self.proj, {"src/app.py": "x\n"})
        write(self.proj, {"docs/STATUS.md": "바뀜\n"})
        git(self.proj, "add", "-A")
        _, out, _ = self.commit_hook("git commit -m 'T-002 추가'")
        self.assertIn("일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])

    def test_with_log_quiet(self):
        write(self.proj, {"src/app.py": "x\n"})
        write(self.proj, {"docs/log/2026-12.md": "x\n"})
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'T-002 추가'"), (0, "", ""))

    def test_doc_commit_quiet(self):
        write(self.proj, {"docs/prd.md": "x\n"})
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'DOC: 기획'"), (0, "", ""))

    def test_add_in_same_command(self):
        write(self.proj, {"src/app.py": "x\n"})
        _, out, _ = self.commit_hook("git add -A && git commit -F - <<'EOF'\nT-003: 목록\nEOF")
        self.assertIn("T-003", json.loads(out)["systemMessage"])

    def test_not_a_commit(self):
        write(self.proj, {"src/app.py": "x\n"})
        git(self.proj, "add", "-A")
        self.assertEqual(self.commit_hook("git log --grep T-002"), (0, "", ""))

    def test_option_off(self):
        write(self.proj, {"src/app.py": "x\n"})
        git(self.proj, "add", "-A")
        out = self.commit_hook("git commit -m 'T-002 추가'", CLAUDE_PLUGIN_OPTION_DOCMISSINGWARNING="false")
        self.assertEqual((out, self.ran), ((0, "", ""), 0))

    def test_log_written_in_same_command(self):
        """일지를 쓰는 것부터 커밋까지 한 명령이면, 경고는 커밋에 일지가 들었는지로 정한다."""
        cmd = "mkdir -p src docs/log && echo x > src/app.py && printf '## T-002 추가\\n' > docs/log/2026-12.md && git add {} && git commit -m 'T-002: 추가'"
        self.assertEqual(self.commit_hook(cmd.format("src docs")), (0, "", ""))
        self.assertEqual(self.ran, 0)
        _, out, _ = self.commit_hook(cmd.format("src").replace("echo x", "echo y"))
        self.assertIn("문서와 일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])

    def test_id_from_message(self):
        """경고는 명령에 먼저 나온 작업 ID가 아니라 커밋 메시지의 것을 말한다."""
        _, out, _ = self.commit_hook("echo T-001 > app.py && git add -A && git commit -m 'docket: T-003 추가'")
        msg = json.loads(out)["systemMessage"]
        self.assertIn("T-003 커밋", msg)
        self.assertNotIn("T-001", msg)

    def test_doc_commit_with_code(self):
        for n, message in enumerate(("DOC: 정리", "docket: DOC: 정리 (T-002)", "DOC: 묶음 검증 단계 1 B1 (T-001)")):
            with self.subTest(message):
                self.assertEqual(self.commit_hook(f"echo T-001 {n} > app.py && git add -A && git commit -m '{message}'"), (0, "", ""))
                self.assertEqual(self.ran, 0)
        _, out, _ = self.commit_hook("echo z > app.py && git add -A && git commit -m 'T-002: DOC: 줄 읽기'")
        self.assertIn("T-002 커밋", out)

    def test_no_new_commit(self):
        """커밋이 생기지 않았거나 받아 온 것뿐이면, 앞서 있던 커밋을 두고 경고하지 않는다."""
        write(self.proj, {"app.py": "x\n"})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "T-001: 일지 없음")
        self.assertEqual(self.commit_hook("git commit -m 'T-002: 커밋할 것이 없음'"), (0, "", ""))
        self.assertNotEqual(self.ran, 0)
        git(self.proj, "checkout", "-q", "-b", "other")
        write(self.proj, {"other.py": "x\n"})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "T-004: 다른 가지")
        git(self.proj, "checkout", "-q", "-")
        self.assertEqual(self.commit_hook("git merge -q other && git commit -m 'T-002: 커밋할 것이 없음'"), (0, "", ""))
        self.assertIn("T-004", subprocess.run(["git", "-C", self.proj, "log", "-1", "--format=%s"], capture_output=True, text=True, encoding="utf-8").stdout)

    def test_push_fails(self):
        """커밋 뒤의 명령이 실패해도 경고하고, 실패를 받는 훅의 이름으로 답한다. 여러 커밋은 하나씩 본다."""
        _, out, _ = self.commit_hook("echo a > a.py && git add -A && git commit -m 'T-002: 가' && echo b > b.py && git add -A && git commit -m 'T-003: 나' && git push nowhere")
        self.assertNotEqual(self.ran, 0)
        msg = json.loads(out)
        self.assertEqual(msg["hookSpecificOutput"]["hookEventName"], "PostToolUseFailure")
        self.assertLess(msg["systemMessage"].index("T-002 커밋"), msg["systemMessage"].index("T-003 커밋"))

    def test_amend_quiet(self):
        write(self.proj, {"app.py": "x\n"})
        self.assertEqual(self.commit_hook("git add -A && git commit --amend -m 'T-002: 고침'"), (0, "", ""))
        self.assertEqual(self.ran, 0)

    def test_first_commit(self):
        shutil.rmtree(os.path.join(self.proj, ".git"), onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        git(self.proj, "init", "-q")
        write(self.proj, {"app.py": "x\n"})
        _, out, _ = self.commit_hook("git add app.py && git -c user.name=t -c user.email=t@example.com commit -m 'T-001: 처음'")
        self.assertIn("T-001 커밋", out)

    def test_marks_removed(self):
        """적어 둔 커밋은 쓰고 지운다. 도중에 멈춘 명령이 남긴 것은 세 시간이 지나면 지운다."""
        marks = os.path.join(self.tmp, "data", "commits")
        os.makedirs(marks)
        for name, age in (("old", 4 * 3600), ("new", 60)):
            write(marks, {name: "0"})
            os.utime(os.path.join(marks, name), (time.time() - age,) * 2)
        write(self.proj, {"app.py": "x\n"})
        _, out, _ = self.commit_hook("git add -A && git commit -m 'T-002: 추가'")
        self.assertIn("T-002 커밋", out)
        self.assertEqual(os.listdir(marks), ["new"])
        os.utime(os.path.join(marks, "new"), (time.time() - 4 * 3600,) * 2)
        data = {"tool_input": {"command": "ls"}, "tool_use_id": "toolu_2"}  # 커밋이 아닌 명령이 끝날 때도 지운다
        self.assertEqual(self.hook("doc-missing", data, self.proj, CLAUDE_PLUGIN_DATA=os.path.dirname(marks)), (0, "", ""))
        self.assertEqual(os.listdir(marks), [])

    def test_no_plugin_data(self):
        """표시를 둘 곳이 없으면 두 훅 모두 조용히 넘어간다."""
        write(self.proj, {"app.py": "x\n"})
        self.assertEqual(self.commit_hook("git add -A && git commit -m 'T-002: 추가'", CLAUDE_PLUGIN_DATA=""), (0, "", ""))
        self.assertEqual(self.ran, 0)

    def test_orphan_branch(self):
        """커밋이 있는 저장소에서 첫 커밋이 없는 가지를 만들어도 옛 커밋을 두고 경고하지 않는다."""
        write(self.proj, {"app.py": "x\n"})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "T-001: 일지 없음")
        git(self.proj, "checkout", "-q", "--orphan", "fresh")
        _, out, _ = self.commit_hook("git commit -m 'T-002: 새 가지'")
        self.assertIn("T-002 커밋", out)
        self.assertNotIn("T-001", out)

    def test_head_moves_back(self):
        """가지에 커밋하고 돌아와도 보고, 되돌려 버린 커밋은 보지 않는다."""
        _, out, _ = self.commit_hook("git switch -q -c x && echo x > app.py && git add -A && git commit -m 'T-002: 가지' && git switch -q -")
        self.assertEqual(self.ran, 0)
        self.assertIn("T-002 커밋", out)
        again = "echo z > b.py && git add -A && git commit -m 'T-003: 가' && git reset -q --soft HEAD~1 && mkdir -p docs/log && echo x > docs/log/a.md && git add -A && git commit -m 'T-003: 가'"
        self.assertEqual(self.commit_hook(again), (0, "", ""))
        self.assertEqual(self.ran, 0)


class AdoptedDocMissing(AdoptedBase):
    """adopt로 연결한 저장소의 작업 커밋."""

    def test_doc_missing_with_pattern(self):
        git_init(self.proj)
        write(self.proj, {"main.c": "int x;\n"})
        with open(os.path.join(self.proj, "docs", "tasks", "phase2.md"), "a", encoding="utf-8") as f:
            f.write("바뀜\n")
        git(self.proj, "add", "-A")
        _, out, _ = self.commit_hook("git commit -m 'P2-07a: 열린 일'")
        msg = json.loads(out)["systemMessage"]
        self.assertIn("P2-07a", msg)
        self.assertIn("일지(docs/log/)가 없습니다", msg)  # docs/tasks/는 문서로 봄
        for name, message in (("docs/log/2026-12.md", "P2-07a: 열린 일"), ("docs/a.md", "DOC: P2-07a 정리")):
            write(self.proj, {"main.c": f"int {name[-4]};\n", name: "글\n"})
            self.assertEqual(self.commit_hook(f"git add -A && git commit -m '{message}'"), (0, "", ""))
            self.assertEqual(self.ran, 0)


class OutsideDocs(Base):
    """문서를 docs/ 밖에 두고 폴더 끝의 /를 적지 않은 저장소의 작업 커밋."""

    def setUp(self):
        super().setUp()
        write(self.proj, {"docs/.docket.json": json.dumps({"paths": {"spec": "design", "prd": "product.md", "records": ["old-notes"]}})})
        git_init(self.proj)

    def warned(self, *names):
        write(self.proj, {n: "글\n" for n in names})
        git(self.proj, "add", "-A")
        code, out, err = self.commit_hook("git commit -m 'T-002 고침'")
        self.assertEqual((code, err), (0, ""))
        return "Docket 경고" in out

    def test_documents_only(self):
        self.assertFalse(self.warned("design/architecture.md", "old-notes/a.md"))
        self.assertFalse(self.warned("product.md"))

    def test_code_still_warns(self):
        """이름의 앞부분만 같은 파일과, 파일 하나를 가리키는 값의 옆 파일은 문서가 아니다."""
        for name in ("designer.py", "design.py", "old-notes.py", "product.md.py", "product/a.py"):
            with self.subTest(name):
                self.assertTrue(self.warned(name, "design/architecture.md"))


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

    def pythons(self, **codes):
        """PATH에 이름마다 실행되지 않는 가짜(종료 코드) 또는 진짜 Python(None)을 두고, python3을 저장해 둔 환경."""
        bins, data = os.path.join(self.tmp, "bin"), os.path.join(self.tmp, "data")
        os.makedirs(bins)
        for name, code in codes.items():
            body = f"exit {code}" if code is not None else 'exec "%s" "$@"' % sys.executable.replace("\\", "/")
            with open(os.path.join(bins, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(os.path.join(bins, name), 0o755)
        write(data, {"python": "python3\n"})
        self.saved = os.path.join(data, "python")
        return {"CLAUDE_PROJECT_DIR": self.proj, "CLAUDE_PLUGIN_DATA": data, "PATH": bins + os.pathsep + os.environ["PATH"]}

    def test_saved_python_stopped_working(self):
        env = self.pythons(python3=49, python=None)
        for args, data, want in ((["hook", "session-start"], {}, (0, "T-002")),
                                 (["hook", "guard-secrets"], {"tool_input": {"file_path": os.path.join(self.proj, ".env")}}, (2, "")),  # 표준 입력도 그대로 간다
                                 (["precheck", self.plain], {}, (2, "저장소가 아닙니다"))):
            with self.subTest(args):
                write(os.path.dirname(self.saved), {"python": "python3\n"})
                code, out, err = run(args, data, env)
                self.assertEqual(code, want[0], out + err)
                self.assertIn(want[1], out + err)
                with open(self.saved, encoding="utf-8") as f:
                    self.assertEqual(f.read().strip(), "python")

    def test_saved_python_and_no_other(self):
        env = self.pythons(python3=1, python=49, py=49)  # 1은 스크립트도 쓰는 코드다
        self.assertEqual(run(["hook", "guard-secrets"], {}, env)[0], 0)
        code, out, _ = run(["hook", "session-start"], {}, env)
        self.assertEqual(code, 0)
        self.assertIn("Python 3을 찾지 못해", out)
        code, _, err = run(["precheck", self.proj], {}, env)
        self.assertEqual(code, 127)
        self.assertIn("Python 3을 찾지 못했습니다", err)

    def test_exit_code_and_one_run(self):
        """스크립트의 종료 코드를 그대로 돌려주고, 실패해도 다시 실행하지 않는다."""
        env, here = {**os.environ, **self.pythons(python3=None)}, os.path.join(self.tmp, "scripts")
        os.makedirs(here)
        shutil.copy(DOCKET_SH, here)
        write(here, {"docket_card.py": "import sys\nopen(sys.argv[2], 'a').write('x')\nsys.exit(int(sys.argv[1]))\n"})
        for code in (0, 1, 2, 3):
            ran = os.path.join(self.tmp, f"ran {code}")
            r = subprocess.run([SH, os.path.join(here, "docket.sh"), "card", str(code), ran], env=env, capture_output=True, timeout=60)
            self.assertEqual(r.returncode, code, r.stderr)
            with open(ran, encoding="utf-8") as f:
                self.assertEqual(f.read(), "x")


class Parallel(unittest.TestCase):
    """`-j`로 돌려도 빠뜨리거나 실패를 숨기지 않는다."""

    def call(self, *args, **env):
        r = subprocess.run([sys.executable, os.path.join(HERE, "test_hooks.py"), "-j", "2", *args], capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "cp949", **env}, timeout=120)  # 출력은 PC의 코드 페이지와 관계없이 UTF-8이어야 한다
        return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")

    def test_counts(self):
        code, out, err = self.call("NotDocket", "BoardVersion", "OldMarker")
        self.assertEqual(code, 0, out + err)
        self.assertIn("시험 4개: 통과 4, 실패 0, 건너뜀 0", out)

    def test_failure_shows(self):
        code, out, _ = self.call("NotDocket", "BoardVersion", DOCKET_TEST_SH=sys.executable)  # sh가 아니어서 훅 시험만 실패한다
        self.assertEqual(code, 1)
        self.assertIn("시험 2개: 통과 1, 실패 1, 건너뜀 0", out)
        self.assertIn("실패: NotDocket.test_all_hooks_silent", out)
        self.assertIn("AssertionError", out)

    def test_skip_counts(self):
        code, out, err = self.call("BoardPicks", PATH="")  # Node.js를 찾지 못하면 건너뛴다
        self.assertEqual(code, 0, out + err)
        self.assertIn("시험 1개: 통과 0, 실패 0, 건너뜀 1", out)

    def test_nothing_ran(self):
        code, out, _ = self.call("Base")
        self.assertEqual(code, 1)
        self.assertIn("시험 0개", out)
        code, out, err = self.call("NotDocket", "NoSuchClass")
        self.assertEqual(code, 1)
        self.assertIn("NoSuchClass", out + err)


class AllFiles(unittest.TestLoader):
    """시험 파일을 모두 함께 싣는다. 이름을 주면 그 클래스가 있는 파일마다 찾는다 (이름이 겹쳐도 빠지지 않게)."""

    def __init__(self, modules):
        super().__init__()
        self.modules = modules

    def loadTestsFromModule(self, module, **kw):  # 이름 없이 부르면 이 파일(modules[0])이 온다. 다른 파일 이름을 주면 그 파일만
        each = self.modules if module is self.modules[0] else [module]
        return self.suiteClass([super(AllFiles, self).loadTestsFromModule(m) for m in each])

    def loadTestsFromName(self, name, module=None):
        if name.startswith("__main__."):  # 시험의 id()가 주는 이름. 이 파일의 시험이다
            return super().loadTestsFromName(name[len("__main__."):], self.modules[0])

        def has(at):
            for part in name.split("."):
                at = getattr(at, part, None)
            return at is not None
        found = [m for m in self.modules if has(m)] or [module]
        return self.suiteClass([super(AllFiles, self).loadTestsFromName(name, m) for m in found])


def each_test(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from each_test(t)
        else:
            yield t


def run_one(test):
    """시험 하나를 새 프로세스에서 돌린다. (결과, 오류 글, 걸린 시간)"""
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.abspath(__file__), test.id()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    ok = r.returncode == 0 and "Ran 1 test in" in out  # 이름을 못 찾아 아무것도 돌지 않은 것은 통과가 아니다
    return "실패" if not ok else "건너뜀" if "skipped=1" in out else "통과", out, time.time() - t0


def run_parallel(loader, argv):
    """-j N: 시험마다 프로세스를 하나씩 쓰고 한 번에 N개까지 돌린다. 모두 통과하면 0, 하나라도 실패하거나 돌린 시험이 없으면 1."""
    p = argparse.ArgumentParser(description="시험을 나눠 동시에 돌린다")
    p.add_argument("-j", type=int, required=True, metavar="N", help="한 번에 돌릴 시험 수")
    p.add_argument("names", nargs="*", help="클래스나 시험 이름. 없으면 전체")
    a = p.parse_args(argv)
    if a.j < 1:
        p.error("-j에는 1 이상의 수를 준다")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # 오류 글에는 코드 페이지에 없는 글자가 있다
    main = sys.modules["__main__"]
    tests = list(each_test(loader.loadTestsFromNames(a.names) if a.names else loader.loadTestsFromModule(main)))
    t0, count, slow = time.time(), {"통과": 0, "실패": 0, "건너뜀": 0}, []
    with ThreadPoolExecutor(a.j) as pool:
        for test, (state, out, took) in zip(tests, pool.map(run_one, tests)):
            name = test.id().replace("__main__.", "", 1)
            count[state] += 1
            slow.append((took, name))
            if state != "통과":
                print(f"{state}: {name}" + (f"\n{out}" if state == "실패" else ""), flush=True)
    print(f"시험 {len(tests)}개: " + ", ".join(f"{k} {n}" for k, n in count.items()) + f" ({time.time() - t0:.1f}초, 동시에 {a.j}개)")
    if slow:
        print("오래 걸린 시험: " + ", ".join(f"{name} {took:.1f}초" for took, name in sorted(slow, reverse=True)[:3]))
    return 1 if count["실패"] or not tests else 0


FILES = ("test_board", "test_board_view", "test_cards", "test_docs")


if __name__ == "__main__":
    asked = [a.split(".")[0] for a in sys.argv[1:]]
    only = asked if asked and set(asked) <= {"__main__", *FILES} else FILES  # 시험의 id()로 부르면(run_one) 그 파일만 싣는다
    loaded = {f: importlib.import_module(f) for f in FILES if f in only}
    globals().update(loaded)  # `test_board.클래스.시험`처럼 파일 이름으로 부를 수 있게
    every = AllFiles([sys.modules["__main__"], *loaded.values()])
    if any(a.startswith("-j") for a in sys.argv[1:]):
        sys.exit(run_parallel(every, sys.argv[1:]))
    unittest.main(testLoader=every)
