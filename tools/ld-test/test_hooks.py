"""LD 훅·실행기·사전 점검 시험. 훅 JSON을 표준 입력으로 넣고 sh ld.sh를 직접 돌린다.

사용법: python tools/ld-test/test_hooks.py   (sh가 PATH에 있어야 함: Git Bash, macOS, Linux)
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LD_SH = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "ld", "scripts", "ld.sh"))
SH = os.environ.get("LD_TEST_SH") or shutil.which("sh")  # 예: LD_TEST_SH=dash


def run(args, data=None, env=None, cwd=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PLUGIN_", "CLAUDE_PROJECT"))}
    e.update(env or {})
    r = subprocess.run([SH, LD_SH, *args], input=json.dumps(data or {}).encode("utf-8"),
                       capture_output=True, env=e, cwd=cwd, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ld = os.path.join(self.tmp, "proj")
        self.plain = os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(self.ld, "docs", "log"))
        os.makedirs(self.plain)
        with open(os.path.join(self.ld, "docs", ".ld.json"), "w", encoding="utf-8") as f:
            json.dump({"ld": "1", "paths": {}, "taskPrefix": "T-", "limits": {"docLines": 300}}, f)
        with open(os.path.join(self.ld, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 단계: 개발 단계 1\n- 다음 작업: T-002 할 일 추가\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hook(self, name, data, root, **env):
        return run(["hook", name], data, {"CLAUDE_PROJECT_DIR": root, **env})


class NotLD(Base):
    def test_all_hooks_silent(self):
        for name, data in [("session-start", {}),
                           ("guard-secrets", {"tool_input": {"file_path": os.path.join(self.plain, ".env")}}),
                           ("doc-missing", {"tool_input": {"command": "git commit -m 'T-001 x'"}})]:
            code, out, err = self.hook(name, data, self.plain)
            self.assertEqual((code, out, err), (0, "", ""), name)


class SessionStart(Base):
    def test_status_in_context(self):
        code, out, _ = self.hook("session-start", {"source": "startup"}, self.ld)
        self.assertEqual(code, 0)
        self.assertIn("다음 작업: T-002 할 일 추가", out)
        self.assertIn("/ld:next", out)

    def test_windows_style_project_dir(self):
        code, out, _ = self.hook("session-start", {}, self.ld.replace("/", "\\"))
        self.assertIn("T-002", out)


class GuardSecrets(Base):
    def check(self, path):
        return self.hook("guard-secrets", {"tool_name": "Write", "tool_input": {"file_path": path}}, self.ld)

    def test_blocks(self):
        for p in [".env", ".env.local", "certs/server.pem", "deploy/key.p12", "id_ed25519", "home\\.ssh\\config"]:
            code, _, err = self.check(os.path.join(self.ld, p))
            self.assertEqual(code, 2, p)
            self.assertIn("비밀 정보", err)

    def test_allows(self):
        for p in [".env.example", "src/app.py", "docs/prd.md", "keyboard.py", "id_ed25519.pub"]:
            code, _, err = self.check(os.path.join(self.ld, p))
            self.assertEqual((code, err), (0, ""), p)


class DocMissing(Base):
    def setUp(self):
        super().setUp()
        git(self.ld, "init", "-q")
        git(self.ld, "config", "user.email", "t@example.com")
        git(self.ld, "config", "user.name", "t")
        git(self.ld, "add", "-A")
        git(self.ld, "commit", "-q", "-m", "init")

    def write(self, rel, text="x\n"):
        p = os.path.join(self.ld, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def commit_hook(self, cmd, **env):
        return self.hook("doc-missing", {"tool_name": "Bash", "tool_input": {"command": cmd}}, self.ld, **env)

    def test_code_only_warns(self):
        self.write("src/app.py")
        git(self.ld, "add", "-A")
        code, out, _ = self.commit_hook('git commit -m "T-002: 할 일 추가"')
        self.assertEqual(code, 0)
        msg = json.loads(out)
        self.assertIn("T-002", msg["systemMessage"])
        self.assertIn("문서와 일지", msg["hookSpecificOutput"]["additionalContext"])

    def test_docs_without_log_warns(self):
        self.write("src/app.py")
        self.write("docs/STATUS.md", "바뀜\n")
        git(self.ld, "add", "-A")
        _, out, _ = self.commit_hook("git commit -m 'T-002 추가'")
        self.assertIn("일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])

    def test_with_log_quiet(self):
        self.write("src/app.py")
        self.write("docs/log/2026-12.md")
        git(self.ld, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'T-002 추가'"), (0, "", ""))

    def test_doc_commit_quiet(self):
        self.write("docs/prd.md")
        git(self.ld, "add", "-A")
        self.assertEqual(self.commit_hook("git commit -m 'DOC: 기획'"), (0, "", ""))

    def test_add_in_same_command(self):
        self.write("src/app.py")
        _, out, _ = self.commit_hook("git add -A && git commit -F - <<'EOF'\nT-003: 목록\nEOF")
        self.assertIn("T-003", json.loads(out)["systemMessage"])

    def test_not_a_commit(self):
        self.write("src/app.py")
        git(self.ld, "add", "-A")
        self.assertEqual(self.commit_hook("git log --grep T-002"), (0, "", ""))

    def test_option_off(self):
        self.write("src/app.py")
        git(self.ld, "add", "-A")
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
        env = {"CLAUDE_PROJECT_DIR": self.ld, "PATH": empty}
        code, out, _ = run(["hook", "session-start"], {}, env)
        self.assertEqual(code, 0)
        self.assertIn("Python 3을 찾지 못해", out)
        code, out, err = run(["hook", "guard-secrets"], {"tool_input": {"file_path": ".env"}}, env)
        self.assertEqual((code, out), (0, ""))
        code, _, err = run(["precheck", self.ld], {}, env)
        self.assertEqual(code, 3)

    def test_cache_skips_store_stub(self):
        data = os.path.join(self.tmp, "data")
        code, out, _ = run(["hook", "session-start"], {}, {"CLAUDE_PROJECT_DIR": self.ld, "CLAUDE_PLUGIN_DATA": data})
        self.assertIn("T-002", out)
        with open(os.path.join(data, "python"), encoding="utf-8") as f:
            chosen = f.read().strip()
        r = subprocess.run(chosen.split() + ["-c", "import sys; print(sys.version_info[0])"], capture_output=True)
        self.assertEqual(r.stdout.strip(), b"3")


class Precheck(Base):
    def test_clean_and_broken(self):
        with open(os.path.join(self.ld, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 단계: 착수\n")
        code, out, _ = run(["precheck", self.ld])
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.ld, "docs", "prd.md"), "w", encoding="utf-8") as f:
            f.write("# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\n[없음](nothing.md) REQ-001\n")
        code, out, _ = run(["precheck", self.ld])
        self.assertEqual(code, 1)
        self.assertIn("깨진 링크 nothing.md", out)
        self.assertIn("REQ-001", out)

    def test_not_ld(self):
        self.assertEqual(run(["precheck", self.plain])[0], 2)


class Adopted(Base):
    """adopt로 연결한 저장소: 문서 위치와 작업 ID가 기본과 다르다 (conventions §2)."""

    MARKER = {
        "ld": "1",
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
        with open(os.path.join(self.ld, "docs", ".ld.json"), "w", encoding="utf-8") as f:
            json.dump(self.MARKER, f)
        self.files = {
            "docs/STATUS.md": "# 현황\n\n- 다음 작업: P2-07a\n",
            "docs/prd/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정 (적용 전부터 씀)\n\n| REQ-001 | 켜기 |\n",
            "docs/adr/0001-board.md": "# ADR-0001: 보드\n\n- 상태: 채택 (2026-12-01 사용자 결정)\n",
            "docs/tasks/phase2.md": (
                "# 단계 2\n\n- 리비전: 1.0   - 상태: 확정\n\n"
                "- [x] **P2-06 끝난 일** (2026-12-01)\n- [ ] **P2-07a 열린 일**\n  - 완료 조건: 된다\n\n"
                "### P2-08 새 카드\n- 상태: 대기\n- 목표: 한다\n- 완료 기준: 된다\n- 바뀔 파일: `a.c`\n\n"
                "다음: P2-07a, TRK-01, REQ-001, ADR-0001\n"
            ),
            "docs/tasks/phase-track.md": "# 현장\n\n- 리비전: 1.0   - 상태: 초안\n\n- [ ] **TRK-01 현장 확인**\n",
            "docs/tasks/phase2-done.md": "끝난 일 기록 (머리말 없음)\n" + "줄\n" * 400 + "P2-01 옛 작업\n",
            "docs/research/notes.md": "머리말 없는 조사 노트 P9-99\n",
        }
        for rel, text in self.files.items():
            p = os.path.join(self.ld, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    def test_precheck_clean(self):
        code, out, _ = run(["precheck", self.ld])
        self.assertEqual(code, 0, out)

    def test_precheck_finds_undefined_and_duplicate(self):
        with open(os.path.join(self.ld, "docs", "tasks", "phase2.md"), "a", encoding="utf-8") as f:
            f.write("\n- [ ] **P2-06 같은 번호**\n그리고 P2-09\n")
        code, out, _ = run(["precheck", self.ld])
        self.assertEqual(code, 1)
        self.assertIn("[중복 ID] P2-06", out)
        self.assertIn("[정의 없는 ID] P2-09", out)
        self.assertNotIn("P9-99", out)  # 기록 전용 문서의 참조는 보지 않음
        self.assertNotIn("phase2-done", out)

    def test_doc_missing_with_pattern(self):
        git(self.ld, "init", "-q")
        git(self.ld, "config", "user.email", "t@example.com")
        git(self.ld, "config", "user.name", "t")
        git(self.ld, "add", "-A")
        git(self.ld, "commit", "-q", "-m", "init")
        with open(os.path.join(self.ld, "main.c"), "w", encoding="utf-8") as f:
            f.write("int x;\n")
        with open(os.path.join(self.ld, "docs", "tasks", "phase2.md"), "a", encoding="utf-8") as f:
            f.write("바뀜\n")
        git(self.ld, "add", "-A")
        data = {"tool_name": "Bash", "tool_input": {"command": "git commit -m 'P2-07a: 열린 일'"}}
        _, out, _ = self.hook("doc-missing", data, self.ld)
        msg = json.loads(out)["systemMessage"]
        self.assertIn("P2-07a", msg)
        self.assertIn("일지(docs/log/)가 없습니다", msg)  # docs/tasks/는 문서로 봄
        os.makedirs(os.path.join(self.ld, "docs", "log"), exist_ok=True)
        with open(os.path.join(self.ld, "docs", "log", "2026-12.md"), "w", encoding="utf-8") as f:
            f.write("일지\n")
        git(self.ld, "add", "-A")
        self.assertEqual(self.hook("doc-missing", data, self.ld), (0, "", ""))
        data["tool_input"]["command"] = "git commit -m 'DOC: P2 정리'"
        self.assertEqual(self.hook("doc-missing", data, self.ld), (0, "", ""))


class DefaultPattern(Base):
    def test_split_task_id(self):
        os.makedirs(os.path.join(self.ld, "docs", "plan"))
        with open(os.path.join(self.ld, "docs", "plan", "phase-1.md"), "w", encoding="utf-8") as f:
            f.write("# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n### T-012a 앞 절반\n- 상태: 대기\n- 목표: a\n"
                    "- 완료 기준: b\n- 바뀔 파일: c\n\n### T-012b 뒤 절반\n- 상태: 크다\n- 목표: a\n- 완료 기준: b\n- 바뀔 파일: c\n")
        with open(os.path.join(self.ld, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 다음 작업: T-012a\n")
        code, out, _ = run(["precheck", self.ld])
        self.assertEqual(code, 1)
        self.assertIn("T-012b — 상태 값 '크다'", out)
        self.assertNotIn("T-012a —", out)


if __name__ == "__main__":
    unittest.main()
