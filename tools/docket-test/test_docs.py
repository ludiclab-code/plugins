"""Docket 문서 시험: 사전 점검(precheck), 문서 개정(rev), 단계 보관(archive), 표준 위치로 옮기기(relocate), 시안 이미지(shot). test_hooks.py가 함께 돌린다."""
import contextlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import unittest
from datetime import date
from unittest import mock

from base import AdoptedBase, Base, CardBase, DOCKET_SH, HERE, PHASE_FILES, PHASE_HEAD, card, docket_format, git, git_init, roadmap, run, run_without_git, spoil, tree, write
import docket_archive
import docket_files
import docket_paths
import docket_relocate
import docket_rev


class Precheck(Base):
    def test_clean_and_broken(self):
        write(self.proj, {"docs/STATUS.md": "# 현황\n\n- 단계: 착수\n"})
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)
        write(self.proj, {"docs/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\n[없음](nothing.md) REQ-001\n"
                                         "예시: `- [T-012](phase-2/T-012.md) 이름 — 대기`\n"})
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("깨진 링크 nothing.md", out)
        self.assertNotIn("phase-2/T-012.md", out)  # 인라인 코드 안 예시는 링크가 아님
        self.assertIn("REQ-001", out)

    def test_not_docket(self):
        self.assertEqual(run(["precheck", self.plain])[0], 2)

    def test_pace_line(self):
        """진행 방식 (conventions §18): 값은 둘 중 하나, 단계 이어서에는 정한 날짜와 사용자가 있어야 한다."""
        write(self.proj, {"docs/STATUS.md": "# 현황\n", "docs/plan/roadmap.md": roadmap(("1", "phase-1.md", "진행"))})
        def check(line):
            write(self.proj, {"docs/plan/phase-1.md": f"# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n{line}\n"})
            return run(["precheck", self.proj])
        for ok in ("", "- 진행 방식: 카드마다", "- 진행 방식: 카드마다 (2026-12-23 사용자)",
                   "- 진행 방식: 단계 이어서 (2026-12-23 사용자)\n- 멈출 곳: 기기에 올리기 전"):
            code, out, _ = check(ok)
            self.assertEqual(code, 0, ok + out)
        self.assertIn("진행 방식 값 '알아서'", check("- 진행 방식: 알아서")[1])
        self.assertIn("정한 날짜와 사용자가 없음", check("- 진행 방식: 단계 이어서")[1])
        self.assertIn("두 번 있음", check("- 진행 방식: 카드마다\n- 진행 방식: 카드마다")[1])


class Rev(Base):
    """문서 개정 (conventions §4): 리비전, 날짜, 이력 줄, 이력 보관."""
    DOC = "docs/spec/storage.md"
    ARC = "docs/archive/changelog/spec-storage.changelog.md"

    def doc(self, rows=1, rev="1.{}", body="본문 | 그대로 - 리비전: 9.9\n", tail=""):
        """이력이 rows줄인 확정 문서. 리비전은 1.0부터 센다."""
        last = rev.format(rows - 1)
        return (f"# 저장소\n\n- 리비전: {last}   - 상태: 확정   - 최근 개정: 2020-01-01\n- 근거: 없음\n\n## 저장\n\n{body}\n"
                "## 변경 이력 (최근 5줄)\n\n| 리비전 | 날짜 | 바뀐 내용 | 이유 |\n| --- | --- | --- | --- |\n"
                + "".join(f"| {rev.format(n)} | 2020-01-01 | 내용 {n} | T-00{n} |\n" for n in range(rows)) + tail)

    def rev(self, *args):
        return run(["rev", *args, "--root", self.proj])

    def ok(self, *args):
        code, out, err = self.rev(*args)
        self.assertEqual((code, err), (0, ""), out)
        return out

    def rows(self, rel=DOC):
        return [x for x in self.read(rel).split("\n") if re.match(r"\| \d", x)]

    def test_bump(self):
        today = date.today().isoformat()
        for major, was, want in ((False, "1.9", "1.10"), (True, "1.9", "2.0")):
            with self.subTest(want):
                old = self.doc(rev=was)
                write(self.proj, {self.DOC: old})
                self.assertIn(f"{was} → {want}", self.ok(self.DOC, "a | b\n c \\| d", "D-001", *["--major"] * major))
                head = f"- 리비전: {was}   - 상태: 확정   - 최근 개정: 2020-01-01"
                self.assertEqual(self.read(self.DOC), old.replace(head, f"- 리비전: {want}   - 상태: 확정   - 최근 개정: {today}")
                                 + f"| {want} | {today} | a \\| b c \\| d | D-001 |\n")

    def test_line_ends(self):
        for old in (self.doc(6).replace("\n", "\r\n"), self.doc(6).rstrip("\n"), self.doc(6).replace("\n", "\r\n").rstrip("\r\n")):
            write(self.proj, {self.DOC: ""})
            path = os.path.join(self.proj, self.DOC)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(old)
            self.ok(self.DOC, "새 내용", "T-009")
            with open(path, encoding="utf-8", newline="") as f:
                new = f.read()
            self.assertEqual(new.count("\r\n"), new.count("\n") if "\r\n" in old else 0)
            self.assertEqual(len(self.rows()), 5)
            self.assertTrue(new.endswith("\n"))

    def test_once_per_task(self):
        write(self.proj, {self.DOC: self.doc(2)})
        git_init(self.proj)
        self.ok(self.DOC, "하나", "T-009")
        self.assertIn("1.2 (그대로)", self.ok(self.DOC, "둘", "T-009"))
        self.ok(self.DOC, "둘", "T-009")  # 되풀이해도 또 적지 않는다
        self.assertEqual([x.split(" | ")[2:] for x in self.rows()[2:]], [["하나; 둘", "T-009 |"]])
        self.assertIn("1.2 → 2.0", self.ok(self.DOC, "셋", "T-009", "--major"))
        self.assertIn("2.0 (그대로)", self.ok(self.DOC, "셋", "T-009", "--major"))
        self.assertEqual([x.split(" | ")[0] for x in self.rows()], ["| 1.0", "| 1.1", "| 2.0"])
        self.assertIn("2.0 → 2.1", self.ok(self.DOC, "다른 이유", "D-002"))
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-q", "-m", "x")
        self.assertIn("2.1 → 2.2", self.ok(self.DOC, "커밋한 뒤", "D-002"))

    def test_mixed_reasons(self):
        """한 번에 여러 이유로 고칠 때도 이유마다 한 번만 올리고, 큰 개정이 앞에 있어도 리비전이 내려가지 않는다."""
        write(self.proj, {self.DOC: self.doc(2)})
        git_init(self.proj)
        self.ok(self.DOC, "하나", "T-009", "--major")
        self.ok(self.DOC, "가; 나", "D-002")
        self.assertIn("2.1 (그대로)", self.ok(self.DOC, "가; 나", "D-002"))
        self.assertIn("2.1 (그대로)", self.ok(self.DOC, "둘", "T-009"))
        self.assertEqual([x.split(" | ")[2:] for x in self.rows()[2:]], [["하나; 둘", "T-009 |"], ["가; 나", "D-002 |"]])
        was = self.read(self.DOC)
        self.assertEqual(self.rev(self.DOC, "셋", "T-009", "--major")[0], 1)  # 뒤에 다른 개정이 있는 줄은 번호를 바꿀 수 없다
        self.assertEqual(self.read(self.DOC), was)
        self.assertIn("2.1 → 3.0", self.ok(self.DOC, "다", "D-002", "--major"))
        self.assertEqual([x.split(" | ")[0] for x in self.rows()], ["| 1.0", "| 1.1", "| 2.0", "| 3.0"])

    def test_same_file_by_another_name(self):
        """대소문자를 다르게 적었거나 링크로 둔 문서도 커밋한 문서로 알아본다."""
        write(self.proj, {self.DOC: self.doc(6)})
        names = {}
        if os.path.exists(os.path.join(self.proj, "docs/SPEC/Storage.md")):
            names["docs/SPEC/Storage.md"] = self.ARC
        try:
            os.symlink(os.path.join(self.proj, *self.DOC.split("/")), os.path.join(self.proj, "docs", "link.md"))
            names["docs/link.md"] = "docs/archive/changelog/link.changelog.md"
        except OSError:
            pass  # Windows에서 링크를 만들 권한이 없음
        if not names:
            self.skipTest("이름이 다른 같은 파일을 만들 수 없음")
        git_init(self.proj)
        for name, arc in names.items():
            with self.subTest(name):
                self.assertIn("1.5 → 1.6", self.ok(name, "하나", "T-005"))
                self.assertIn(os.path.basename(arc), os.listdir(os.path.join(self.proj, "docs", "archive", "changelog")))
                git(self.proj, "checkout", "-q", "--", "docs")

    def test_not_committed_yet(self):
        """커밋이 하나도 없거나 새로 쓴 문서는 처음 줄에 합치고, git이 없으면 커밋한 문서로 본다."""
        write(self.proj, {self.DOC: self.doc()})
        out = self.ok(self.DOC, "하나", "T-000")
        self.assertIn("1.0 → 1.1", out)
        self.assertIn("git에서 읽지 못해", out)
        git(self.proj, "init", "-q")
        self.assertIn("(그대로)", self.ok(self.DOC, "둘", "T-000"))
        git_init(self.proj)
        write(self.proj, {"docs/새 [문서].md": self.doc()})
        self.assertIn("1.0 (그대로)", self.ok("docs/새 [문서].md", "둘", "T-000"))
        code, out, err = run_without_git(["rev", self.DOC, "셋", "T-000", "--root", self.proj])  # git을 실행하지 못할 때도 같다
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("git에서 읽지 못해", out)

    def test_archive(self):
        write(self.proj, {self.DOC: self.doc(7).replace("내용 0", "[가](../prd.md#x) [나](https://a.b/c) [다](#저장) [마](/a/b.md) [바](Q:/x.md) `[라](x.md)`")
                          + "\n## 부록\n\n글\n"})
        self.assertIn(f"3줄 → {self.ARC}", self.ok(self.DOC, "하나", "D-001"))
        self.assertEqual([x.split(" | ")[0] for x in self.rows()], ["| 1.3", "| 1.4", "| 1.5", "| 1.6", "| 1.7"])
        link = "이전 이력: [spec-storage.changelog.md](../archive/changelog/spec-storage.changelog.md)"
        self.assertTrue(self.read(self.DOC).endswith(f"D-001 |\n\n{link}\n\n## 부록\n\n글\n"), self.read(self.DOC))
        arc = self.read(self.ARC)
        self.assertTrue(arc.startswith("# spec/storage.md 이전 이력\n\n| 리비전 |"))
        self.assertIn("[가](../../prd.md#x) [나](https://a.b/c) [다](../../spec/storage.md#저장) [마](/a/b.md) [바](Q:/x.md) `[라](x.md)`", arc)
        self.ok(self.DOC, "둘", "D-002")
        self.assertEqual([x.split(" | ")[0] for x in self.rows(self.ARC)], ["| 1.0", "| 1.1", "| 1.2", "| 1.3"])
        self.assertEqual(self.read(self.DOC).count("이전 이력:"), 1)

    def test_archive_settings(self):
        """기준 숫자, 문서 위치, 이미 가리키는 다른 보관 파일."""
        write(self.proj, {"docs/.docket.json": json.dumps({"paths": {"archive": "old", "spec": "design"}, "limits": {"changelogRows": 2}}),
                          "design/a.md": self.doc(2), self.DOC: self.doc(2, tail="\n이전 이력: [옛것](../../old/x.md)\n"),
                          "old/x.md": "# 옛것\n\n| 리비전 | 날짜 | 바뀐 내용 | 이유 |\n| --- | --- | --- | --- |\n"})
        self.ok("design/a.md", "하나", "D-001")
        self.assertEqual(len(self.rows("old/changelog/design-a.changelog.md")), 1)
        self.assertIn("](../old/changelog/design-a.changelog.md)", self.read("design/a.md"))
        self.ok(self.DOC, "하나", "D-001")
        self.assertEqual(len(self.rows("old/x.md")), 1)
        self.assertIn("이전 이력: [옛것](../../old/x.md)\n", self.read(self.DOC))
        link = "[design-b.changelog.md](../old/changelog/design-b.changelog.md)"
        for was, want in ((f"{link} (그 전은 git)", f"{link} (그 전은 git)"), ("git log 참고", f"{link} git log 참고"),
                          ("[b](../old/b.md) (그 전은 git)", f"{link} (그 전은 git)")):
            with self.subTest(was):
                write(self.proj, {"design/b.md": self.doc(2, tail=f"\n이전 이력: {was}\n")})
                self.ok("design/b.md", "하나", "D-001")
                self.assertTrue(self.read("design/b.md").endswith(f"\n\n이전 이력: {want}\n"), self.read("design/b.md"))

    def test_joined_row_is_archived(self):
        """합친 줄이 바로 보관할 차례여도 합친 글이 남는다."""
        write(self.proj, {"docs/.docket.json": json.dumps({"limits": {"changelogRows": 1}}), self.DOC: self.doc(2)})
        git(self.proj, "init", "-q")
        self.ok(self.DOC, "둘", "T-000")
        self.assertEqual([x.split(" | ")[2] for x in self.rows(self.ARC)], ["내용 0; 둘"])

    def test_refused(self):
        adr = "docs/decisions/0001-a.md"
        good = self.doc(5)
        cases = {"docs/no-head.md": good.replace("- 리비전: 1.4", "- 판: 1.4"), "docs/no-date.md": good.replace("최근 개정: 2020-01-01", "최근 개정: 어제"),
                 "docs/no-table.md": good.split("## 변경")[0], "docs/two.md": good + "\n" + good.split("본문")[1],
                 "docs/cells.md": good.replace("내용 1", "a | b"), "docs/order.md": good.replace("| 1.0 |", "| 1.4 |"),
                 "docs/higher.md": good.replace("- 리비전: 1.4", "- 리비전: 1.2"), "docs/in-code.md": good.replace("## 변경", "```\n## 변경") + "```\n",
                 "docs/twice.md": good.replace("| 1.3 |", "| 1.4 |"), "docs/space.md": good.replace("| 1.4 |", " | 1.4 |"),
                 "docs/gap.md": good.replace("| 1.4 |", "\n| 1.4 |"),
                 "docs/arc.md": good, adr: good, "docs/a.txt": good}
        write(self.proj, {**cases, "docs/archive/changelog/arc.changelog.md": "# 표가 아님\n"})
        outside = os.path.join(self.tmp, "out.md")
        write(self.tmp, {"out.md": good})
        was = tree(self.proj)
        for rel in [*cases, "docs/없음.md", "../out.md", outside]:
            with self.subTest(rel):
                code, out, err = self.rev(rel, "하나", "D-001")
                self.assertEqual((code, out), (1, ""), err)
                self.assertIn("아무것도 바꾸지 않았습니다", err)
        self.assertEqual(tree(self.proj), was)
        for args in ([], [adr], ["docs/arc.md", "하나"], ["docs/arc.md", " ", "D-001"], ["docs/arc.md", "하나", "D-001", "더"]):
            self.assertEqual(self.rev(*args)[0], 2, args)
        self.assertEqual(run(["rev", "a.md", "하나", "D-001", "--root", self.plain])[0], 2)

    def test_cannot_write(self):
        """문서를 쓸 수 없으면 새로 만든 보관 파일과 폴더도 남기지 않는다."""
        write(self.proj, {self.DOC: self.doc(5)})
        path, was = os.path.join(self.proj, self.DOC), tree(self.proj)
        os.chmod(path, stat.S_IREAD)
        code, _, err = self.rev(self.DOC, "하나", "D-001")
        self.assertEqual(code, 1)
        self.assertIn("아무것도 바꾸지 않았습니다", err)
        self.assertEqual(tree(self.proj), was)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "docs", "archive")))
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        for rel in ("docs/archive", "docs/archive/changelog"):  # 폴더 자리에 사용자의 파일이 있으면 그대로 둔다
            with self.subTest(rel):
                write(self.proj, {rel: "내 파일\n"})
                was = tree(self.proj)
                code, _, err = self.rev(self.DOC, "하나", "D-001")
                self.assertEqual(code, 1, err)
                self.assertEqual(tree(self.proj), was)
                os.remove(os.path.join(self.proj, rel))
        with contextlib.redirect_stderr(io.StringIO()) as err:  # UTF-8로 적을 수 없는 글 (Linux의 잘못된 인자)
            self.assertEqual(docket_rev.main(["rev", self.DOC, "하나\udcff", "D-001", "--root", self.proj]), 1)
        self.assertIn("아무것도 바꾸지 않았습니다", err.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.proj, "docs", "archive", "changelog")))
        raw = spoil(self.proj, self.DOC)
        self.assertEqual(self.rev(self.DOC, "하나", "D-001")[0], 1)
        self.assertEqual(tree(self.proj)[os.path.normpath(self.DOC)], raw)


class Adopted(AdoptedBase):
    """adopt로 연결한 저장소의 사전 점검."""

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


class RequirementTables(Base):
    """요구사항 표의 `| REQ-001 |` 줄을 정의로 볼 문서와 보지 않을 문서."""
    PRD = "# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\n| ID | 내용 |\n| --- | --- |\n| REQ-001 | 더하기 |\n"
    HEAD = PHASE_HEAD.replace("## 작업", "## 준비 점검\n\n| 요구 | 작업 |\n| --- | --- |\n| REQ-001 | T-001 |\n\n## 작업")

    def ids(self, files, **paths):
        """files를 새로 쓴 저장소를 점검해 ID에 대한 줄만 돌려준다."""
        shutil.rmtree(os.path.join(self.proj, "docs"))
        write(self.proj, {"docs/.docket.json": json.dumps({"paths": paths}), "docs/STATUS.md": "# 현황\n", **files})
        out = run(["precheck", self.proj])[1]
        self.assertIn("사전 점검: 문서", out)
        return [x for x in out.splitlines() if " ID] " in x]

    def closed(self, path, tid="T-001"):
        """닫은 단계 파일과 카드 하나."""
        text = self.HEAD.replace("T-001", tid)
        self.assertIn("| REQ-001 | " + tid, text)
        return {path: text, f"{path[:-3]}/{tid}.md": card(tid, "일", "완료") + "- 근거: REQ-001\n"}

    def test_archived_phase(self):
        """보관한 단계 파일의 표는 정의가 아니다. 여럿이거나 보관 폴더와 단계 파일의 이름이 달라도 같다."""
        prd = {"docs/prd.md": self.PRD}
        one = self.closed("docs/archive/plan/phase-1.md")
        self.assertEqual(self.ids({**prd, **one}), [])
        self.assertEqual(self.ids({**prd, **one, **self.closed("docs/archive/plan/phase-2.md", "T-002")}), [])
        self.assertEqual(self.ids({**prd, **self.closed("docs/old/plan/phase-1.md")}, archive="docs/old/"), [])
        self.assertEqual(self.ids({**prd, **self.closed("docs/archive/tasks/step1.md")}, phases=["docs/tasks/step*.md"]), [])

    def test_records(self):
        """기록 전용 문서의 표는 중복으로 세지 않지만, 거기에만 있어도 정의된 것이다."""
        old = {"docs/tasks/phase1-done.md": "| REQ-001 | 더하기 |\n| REQ-002 | 빼기 |\n", "docs/spec/a.md": "# 스펙\n\n- 리비전: 1.0   - 상태: 확정\n\nREQ-002\n"}
        self.assertEqual(self.ids({"docs/prd.md": self.PRD, **old}, records=["docs/tasks/"]), [])
        moved = {"docs/archive/plan/phase-1-done.md": old["docs/tasks/phase1-done.md"], "docs/spec/a.md": old["docs/spec/a.md"]}  # relocate가 옮긴 자리
        self.assertEqual(self.ids({"docs/prd.md": self.PRD, **moved}, records=["docs/archive/plan/phase-1-done.md"]), [])

    def test_still_reported(self):
        """두 문서의 정의는 중복이고, 보관한 PRD는 정의이며, 보관한 단계 파일에만 있는 요구는 정의가 없다."""
        out = self.ids({"docs/prd.md": self.PRD, "docs/spec/a.md": self.PRD})
        self.assertEqual(len(out), 1)
        self.assertIn("[중복 ID] REQ-001", out[0])
        one = self.closed("docs/archive/plan/phase-1.md")
        self.assertEqual(self.ids({"docs/archive/prd.md": self.PRD, **one}), [])
        self.assertIn("[중복 ID] REQ-001", "".join(self.ids({"docs/prd.md": self.PRD, "docs/archive/prd.md": self.PRD})))
        out = self.ids(one)
        self.assertEqual(len(out), 1)
        self.assertIn("[정의 없는 ID] REQ-001", out[0])

    def test_wide_phase_names(self):
        """단계 파일의 이름이 `*.md`여도 보관한 PRD는 정의이고, 보관한 단계 파일은 정의가 아니다."""
        for folder in ("plan", "tasks"):
            one = self.closed(f"docs/archive/{folder}/first.md")
            self.assertEqual(self.ids({"docs/archive/prd.md": self.PRD, **one}, phases=["docs/tasks/*.md"]), [])
            self.assertIn("[정의 없는 ID] REQ-001", "".join(self.ids(one, phases=["docs/tasks/*.md"])))

    def test_archived_tasks(self):
        """보관한 단계의 작업 ID는 그대로 정의다."""
        one = self.closed("docs/archive/plan/phase-1.md")
        spec = {"docs/prd.md": self.PRD + "\nT-001, T-009\n"}
        out = self.ids({**spec, **one})
        self.assertEqual(len(out), 1)
        self.assertIn("[정의 없는 ID] T-009", out[0])
        self.assertIn("[중복 ID] T-001", "".join(self.ids({**spec, **one, "docs/archive/plan/phase-2/T-001.md": card("T-001", "일", "완료")})))


class Relocate(AdoptedBase):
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
        git_init(self.proj)

    def test_dry_run_changes_nothing(self):
        code, out, err = run(["relocate", self.proj])
        self.assertEqual(code, 0, out + err)
        self.assertIn("docs/tasks/phase2.md → docs/plan/phase-2.md", out)
        self.assertIn("docs/tasks/checklist.md", out)
        self.assertIn("tool.sh:1", out)
        st = subprocess.run(["git", "-C", self.proj, "status", "--porcelain"], capture_output=True).stdout
        self.assertEqual(st, b"")

    def test_git_not_installed(self):
        before = tree(self.proj)
        code, out, err = run_without_git(["relocate", self.proj, "--apply"])
        self.assertEqual((code, err), (1, ""), out)
        self.assertIn("git을 실행하지 못함", out)
        self.assertEqual(tree(self.proj), before)

    def test_apply(self):
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("[P2-08](phase-2/P2-08.md)", self.read("docs/plan/phase-2.md"))
        self.assertIn("(../../../prd/prd.md)", self.read("docs/archive/plan/phase-1/P1-01.md"))
        self.assertIn("(phase-2.md#작업)", self.read("docs/plan/debt.md"))
        self.assertIn("(../plan/debt.md)", self.read("docs/tasks/checklist.md"))
        self.assertIn("`docs/tasks/phase2.md` [단계](../plan/phase-2.md)", self.read("docs/log/2026-12.md"))  # 일지의 글은 그대로
        doc = self.read("docs/README.md")
        self.assertIn("[단계](plan/) `plan/phase-2.md` `phase-2/P2-08.md` 옛 `archive/plan/phase-1.md` `src/phase2.md` `docs/tasks/checklist.md`", doc)
        self.assertIn("| `phase2.md` 추가 |", doc)  # 변경 이력 줄은 그대로
        self.assertEqual(self.read("CLAUDE.md"), "단계 `docs/plan/phase-2.md`, [카드](docs/plan/phase-2/P2-08.md)\n")
        self.assertEqual(self.read("tool.sh"), "cat docs/tasks/phase2.md\n")
        paths = json.loads(self.read("docs/.docket.json"))["paths"]
        self.assertNotIn("plan", paths)
        self.assertNotIn("phases", paths)
        self.assertEqual(paths["records"], ["docs/archive/plan/phase-2-done.md", "docs/research/"])
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs", "archive", "plan", "phase-2-done.md")))
        self.assertNotIn("깨진 링크", run(["precheck", self.proj])[1])
        code, out, _ = run(["relocate", self.proj])
        self.assertEqual((code, "옮길 것이 없습니다" in out), (0, True), out)

    def test_code_block_untouched(self):
        """코드 블록 안의 예시는 닫지 않았어도 링크로 보지 않는다. 글에 적힌 경로는 바꾸지 않는 일지로 확인한다."""
        rel, block = "docs/log/2026-12.md", "```\n[예시](../tasks/phase2.md)\n```\n\n```\n[예시](../tasks/phase2.md)\n"
        write(self.proj, {rel: self.read(rel) + "\n" + block})
        git(self.proj, "commit", "-qam", "x")
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertIn(block, self.read(rel))
        self.assertIn("[단계](../plan/phase-2.md)", self.read(rel))

    def test_percent_links(self):
        """`%`로 적은 링크도 옮긴 파일을 따라가고, 새 링크에 다시 `%`로 적는다."""
        write(self.proj, {
            "docs/tasks/phase2/a b%20(1).md": "# 메모\n",
            "docs/research/notes.md": "[메모](../tasks/phase2/a%20b%2520%281%29.md#절) [밖](HTTPS://example.com/a%20b)\n",
            "docs/tasks/phase2.md": self.read("docs/tasks/phase2.md") + "\n[조사](../research/no%74es.md) [메모](phase2/a%20b%2520%281%29.md)\n"})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "x")
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs", "plan", "phase-2", "a b%20(1).md")))
        self.assertEqual(self.read("docs/research/notes.md"), "[메모](../plan/phase-2/a%20b%2520%281%29.md#절) [밖](HTTPS://example.com/a%20b)\n")
        self.assertIn("[조사](../research/no%74es.md) [메모](phase-2/a%20b%2520%281%29.md)", self.read("docs/plan/phase-2.md"))
        self.assertNotIn("깨진 링크", run(["precheck", self.proj])[1])

    def test_rewritten_links_keep_their_text(self):
        """다시 쓰는 링크에서 그대로 적혀 있던 글자와 풀 수 없는 글자는 바뀌지 않는다."""
        same = "".join(f"[메모](DIR{x})\n" for x in ("notes_(1).md", "x.md?plain=1", "%B0%A1.md", "100%.md", "a%2520b.md#절%201"))
        write(self.proj, {"docs/tasks/phase2.md": self.read("docs/tasks/phase2.md") + same.replace("DIR", "")})
        git(self.proj, "commit", "-aqm", "x")
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertIn(same.replace("DIR", "../tasks/"), self.read("docs/plan/phase-2.md"))

    def test_cannot_write(self):
        """글을 쓰지 못하면 모두 전과 같다."""
        p, before = os.path.join(self.proj, "docs", "tasks", "phase2.md"), tree(self.proj)
        os.chmod(p, stat.S_IREAD)
        try:
            code, _, err = run(["relocate", self.proj, "--apply"])
        finally:
            os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
        self.assertEqual(code, 1)
        self.assertIn("Docket relocate: docs/tasks/phase2.md 파일에 쓸 수 없어 멈췄습니다 (읽기 전용). 아무것도 바꾸지 않았습니다.", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(tree(self.proj), before)

    def test_untouched_links(self):
        """옮기지 않는 문서에서 옮기지 않는 곳을 가리키는 링크는, 돌아가는 모양이어도 적힌 그대로 둔다."""
        text = "# 메모\n\n[가](../docs/README.md), [나](./README.md), [다](../../../issues), [라](../docs/)\n"
        write(self.proj, {"docs/memo.md": text})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "x")
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.read("docs/memo.md"), text)

    def stop_at(self, name, at, back=True):
        """os의 name이 at번째에 실패할 때(back이 아니면 그 뒤에도) 옮기기를 돌린 (종료 코드, 오류 글)."""
        real, calls, err = getattr(os, name), [], io.StringIO()

        def call(*args):
            calls.append(args)
            if len(calls) == at or (len(calls) > at and not back):
                raise PermissionError(13, "Permission denied")
            return real(*args)
        with mock.patch.object(os, name, call), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            return docket_relocate.main(["relocate", self.proj, "--apply"]), err.getvalue()

    def test_cannot_move(self):
        """옮기다 실패하면 git이 무시하는 파일까지 모두 되돌린다."""
        write(self.proj, {".gitignore": "*.tmp.md\n"})
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "x")
        write(self.proj, {"docs/tasks/phase2/a.tmp.md": "[단계](../phase2.md)\n"})
        docs = os.path.join(self.proj, "docs")
        before, dirs = tree(self.proj), sorted(d for d, _, _ in os.walk(docs))
        for at in (1, 2, 5):
            with self.subTest(at):
                code, err = self.stop_at("rename", at)
                self.assertEqual(code, 1)
                self.assertRegex(err, r"^Docket relocate: docs/\S+ 파일을 옮길 수 없어 멈췄습니다 \(Permission denied\)\. 아무것도 바꾸지 않았습니다\.\n$")
                self.assertEqual((tree(self.proj), sorted(d for d, _, _ in os.walk(docs))), (before, dirs))

    def test_cannot_put_back(self):
        for name in ("rename", "replace"):
            with self.subTest(name):
                code, err = self.stop_at(name, 2, back=False)
                self.assertEqual(code, 1)
                self.assertRegex(err, r"되돌리지 못한 파일: \S+\. git (status|diff)로 확인하세요\. 시작할 때 .*git stash -u")
                git(self.proj, "stash", "-u")

    def test_two_names_for_one_file(self):
        """README.md가 docs/README.md의 링크여도 옮긴다."""
        try:
            os.symlink(os.path.join("docs", "README.md"), os.path.join(self.proj, "README.md"))
        except OSError:
            self.skipTest("링크를 만들 권한이 없음 (Windows)")
        git(self.proj, "add", "-A")
        git(self.proj, "commit", "-qm", "x")
        code, out, err = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 0, out + err)
        self.assertIn("[단계](plan/)", self.read("docs/README.md"))  # 링크는 docs/를 기준으로 푼다

    def test_does_not_overwrite(self):
        """옮길 자리에 아직 옮기지 않은 파일이 있으면 덮어쓰지 않는다 (os.rename은 POSIX에서 덮어쓴다)."""
        before = tree(self.proj)
        move = docket_relocate.Move(self.proj, docket_paths.Layout(self.MARKER))
        move.map = {"docs/tasks/debt.md": "docs/tasks/checklist.md", "docs/tasks/checklist.md": "docs/plan/checklist.md"}
        with mock.patch.object(os, "rename", os.replace), self.assertRaises(docket_files.CannotWrite) as e:
            docket_files.move_files(self.proj, move.map, {})
        self.assertTrue(before)
        self.assertEqual((e.exception.left, tree(self.proj)), ([], before))

    def test_names_what_is_left(self):
        """옮기기에 실패하고 글 하나를 되돌리지도 못하면 그 파일만 알린다."""
        before, real, calls = tree(self.proj), os.replace, []

        def replace(a, b):
            calls.append(b)
            if calls.count(b) == 2 and b.endswith("debt.md"):
                raise PermissionError(13, "Permission denied")
            real(a, b)
        with mock.patch.object(os, "replace", replace):
            code, err = self.stop_at("rename", 2)
        self.assertEqual(code, 1)
        self.assertIn("되돌리지 못한 파일: docs/tasks/debt.md. git status", err)
        now = tree(self.proj)
        self.assertEqual([k for k in now if now[k] != before.get(k)], [os.path.join("docs", "tasks", "debt.md")])

    def test_blocked(self):
        write(self.proj, {"docs/tasks/phase2/P2-08.md": card("P2-08", "새 카드", "진행")})
        code, out, _ = run(["relocate", self.proj, "--apply"])
        self.assertEqual(code, 1)
        self.assertIn("커밋하지 않은 변경 1개", out)
        self.assertIn("진행 중인 작업 P2-08", out)
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs", "tasks", "phase2.md")))


class ArchivePhase(Base):
    """docket.sh archive: 끝난 단계를 archive/plan/으로 옮기고 링크와 단계 목록을 맞춘다 (conventions §12)."""
    PHASE = ("# 단계 1: 처음\n\n- 리비전: 1.1   - 상태: 검토됨   - 최근 개정: 2026-01-01\n- 근거: [스펙](../spec/a.md)\n\n## 작업\n\n"
             "- [T-001](phase-1/T-001.md) 저장 — 상태를 지킴 — 완료\n- [T-002](phase-1/T-002.md) 목록 — 완료\n\n"
             "## 변경 이력 (최근 5줄)\n\n| 리비전 | 날짜 | 바뀐 내용 | 이유 |\n| --- | --- | --- | --- |\n| 1.0 | 2026-01-01 | 처음 | 계획 |\n")

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/plan/phase-1.md": self.PHASE,
            "docs/plan/phase-1/T-001.md": card("T-001", "저장", "완료") + "- 읽을 것: [스펙](../../spec/a.md#저장), [앞](T-002.md), [단계](../phase-1.md)\n",
            "docs/plan/phase-1/T-002.md": card("T-002", "목록", "완료"),
            "docs/plan/phase-2.md": "# 단계 2\n\n- 상태: 초안\n\n[앞 단계](phase-1.md), `phase-1.md`\n",
            "docs/plan/roadmap.md": roadmap((1, "phase-1.md", "진행"), (2, "phase-2.md", "대기")),
            "docs/log/2026-01.md": "# 일지\n\n## T-001 저장 — 2026-01-02\n\n- 한 일: [카드](../plan/phase-1/T-001.md), `plan/phase-1.md`\n",
            "docs/log/2026-02.md": "# 일지\n\n## T-002 목록 — 2026-02-01\n\n## T-001 저장 — 2026-02-02\n",
            "docs/spec/a.md": "# 가\n\n[폴더](../plan/phase-1/), `[x](../plan/phase-1.md)`, [돌아가는](../spec/a.md)\n\nplan/phase-1.md에 적었다\n",
            "docs/README.md": "# 지도\n\n| [plan/phase-1.md](plan/phase-1.md) | 단계 1 |\n",
            "CLAUDE.md": "[단계](docs/plan/phase-1.md)\n",
            "src/a.py": "# docs/plan/phase-1.md\n# docs/plan/phase-10.md\n",
        })
        git_init(self.proj)

    def archive(self, *args):
        return run(["archive", *args, "--root", self.proj])

    def set(self, rel, old, new):
        text = self.read(rel)
        self.assertIn(old, text)
        write(self.proj, {rel: text.replace(old, new)})

    def links(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_links.py"), self.proj], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return r.stdout.decode("utf-8")

    def refused(self, name, *says):
        """아무것도 바꾸지 않고 이유를 알린다."""
        before = tree(self.proj)
        code, out, err = self.archive(name, "--apply")
        self.assertEqual(code, 1, out + err)
        for s in says:
            self.assertIn(s, out + err)
        self.assertIn("아무것도 바꾸지 않았습니다", out + err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(tree(self.proj), before)

    def test_shows_only(self):
        before = tree(self.proj)
        code, out, err = self.archive("1")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("옮길 파일 3개, 일지 링크가 있는 작업 2개", out)
        self.assertIn("--apply", out)
        self.assertRegex(out, r"옛 경로 \(직접 확인\): docs/spec/a\.md:3, docs/spec/a\.md:5, src/a\.py:1\r?\n")
        self.assertEqual(tree(self.proj), before)

    def test_apply(self):
        code, out, err = self.archive("1", "--apply")
        self.assertEqual((code, err), (0, ""), out)
        self.assertFalse(os.path.exists(os.path.join(self.proj, "docs", "plan", "phase-1")))
        phase = self.read("docs/archive/plan/phase-1.md")
        self.assertIn("- [T-001](phase-1/T-001.md) 저장 — 상태를 지킴 — 완료, [일지](../../log/2026-02.md)\n- [T-002](phase-1/T-002.md) 목록 — 완료, [일지](../../log/2026-02.md)\n", phase)
        self.assertIn("- 리비전: 1.1   - 상태: 확정   - 최근 개정: 2026-01-01\n- 근거: [스펙](../../spec/a.md)\n", phase)
        self.assertIn("[스펙](../../../spec/a.md#저장), [앞](T-002.md), [단계](../phase-1.md)", self.read("docs/archive/plan/phase-1/T-001.md"))
        self.assertIn("| 1 | 이름 1: 목표 | 된다 | [phase-1.md](../archive/plan/phase-1.md) | 완료 |\n| 2 | 이름 2: 목표 | 된다 | [phase-2.md](phase-2.md) | 대기 |", self.read("docs/plan/roadmap.md"))
        self.assertIn("[앞 단계](../archive/plan/phase-1.md), `phase-1.md`", self.read("docs/plan/phase-2.md"))
        self.assertIn("[카드](../archive/plan/phase-1/T-001.md), `plan/phase-1.md`", self.read("docs/log/2026-01.md"))
        self.assertIn("[폴더](../archive/plan/phase-1/), `[x](../plan/phase-1.md)`, [돌아가는](../spec/a.md)", self.read("docs/spec/a.md"))
        self.assertIn("| [archive/plan/phase-1.md](archive/plan/phase-1.md) | 단계 1 |", self.read("docs/README.md"))
        self.assertEqual(self.read("CLAUDE.md"), "[단계](docs/archive/plan/phase-1.md)\n")
        self.assertIn("깨진 링크 0개", self.links())
        staged = subprocess.run(["git", "-C", self.proj, "diff", "--cached", "--name-status", "-M30"], capture_output=True).stdout.decode("utf-8").splitlines()
        self.assertEqual([x[0] for x in staged], ["R"] * 3, staged)
        code, out, _ = run(["precheck", self.proj])
        self.assertNotRegex(out, r"\[(링크|단계 목록|작업 카드)\]")
        code, out, err = self.archive("1", "--apply")  # 다시 부르면 이미 보관된 것을 알린다
        self.assertEqual((code, err), (0, ""))
        self.assertIn("이미 보관된 단계입니다: docs/archive/plan/phase-1.md", out)

    def test_keeps_line_ends(self):
        for rel in ("docs/plan/phase-1.md", "docs/plan/roadmap.md"):
            p = os.path.join(self.proj, *rel.split("/"))
            with open(p, "rb") as f:
                raw = f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            with open(p, "wb") as f:
                f.write(raw)
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        for rel in ("docs/archive/plan/phase-1.md", "docs/plan/roadmap.md"):
            with open(os.path.join(self.proj, *rel.split("/")), "rb") as f:
                raw = f.read()
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), rel)
            self.assertIn("완료".encode("utf-8"), raw)
            self.assertNotIn(b"\r,", raw)

    def test_open_work(self):
        cases = [
            ("진행 중인 카드", "docs/plan/phase-1/T-002.md", "- 상태: 완료", "- 상태: 진행", "T-002 (진행)"),
            ("검증대기", "docs/plan/phase-1/T-002.md", "- 상태: 완료", "- 상태: 검증대기", "T-002 (검증대기)"),
            ("목록만 다름", "docs/plan/phase-1.md", "목록 — 완료", "목록 — 진행", "T-002 (카드는 완료인데 목록은 진행)"),
            ("목록에 없음", "docs/plan/phase-1.md", "- [T-002](phase-1/T-002.md) 목록 — 완료\n", "", "T-002 (단계 파일의 목록에 없음)"),
            ("카드 파일이 없음", "docs/plan/phase-1.md", "## 변경", "- [T-003](phase-1/T-003.md) 셋 — 완료\n\n## 변경", "T-003 (카드 파일이 없음)"),
            ("옛 형식의 작업", "docs/plan/phase-1.md", "## 변경", "- [ ] **T-004 넷**\n\n## 변경", "체크하지 않은 옛 형식의 작업: T-004"),
            ("링크가 다른 곳을 가리킴", "docs/plan/phase-1.md", "## 변경", "- [T-006](T-006.md) 여섯 — 대기\n\n## 변경", "T-006 (링크가 이 단계의 카드를 가리키지 않음)"),
            ("단계 파일 안의 카드", "docs/plan/phase-1.md", "## 변경", "### T-005 다섯\n\n- 상태: 완료\n\n## 변경", "카드 본문 (먼저 카드 파일로 나눌 것: /docket:plan): T-005"),
        ]
        for name, rel, old, new, says in cases:
            with self.subTest(name):
                was = self.read(rel)
                self.set(rel, old, new)
                self.refused("1", says)
                write(self.proj, {rel: was})
        self.set("docs/plan/phase-1.md", "## 변경", "- [x] **T-004 넷**\n- [ ] 작업이 아닌 줄\n- [T-201](phase-2/T-201.md) 넘긴 것 — 대기\n\n## 변경")  # 끝낸 옛 작업, 작업이 아닌 줄, 다른 단계의 카드는 막지 않는다
        self.assertEqual(self.archive("1", "--apply")[0], 0)

    def test_no_work(self):
        """작업을 하나도 읽지 못한 단계는 모두 끝난 것으로 보지 않는다. 옛 형식으로 끝낸 작업만 있는 단계는 된다."""
        self.refused("2", "작업을 하나도 찾지 못함")
        write(self.proj, {"docs/plan/phase-2.md": "# 단계 2\n\n- [x] **T-021 옛 작업**\n"})
        self.assertEqual(self.archive("2", "--apply")[0], 0)

    def test_sub_folder(self):
        """카드 폴더 안의 폴더와 그것을 가리키는 링크도 함께 옮기고 빈 폴더를 남기지 않는다."""
        write(self.proj, {"docs/plan/phase-1/img/home/a.txt": "x", "docs/spec/a.md": "[그림](../plan/phase-1/img/home/)\n"})
        self.set("docs/plan/phase-1/T-002.md", "- 목표: a", "- 목표: [그림](img/), [홈](img/home/)")
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        self.assertIn("- 목표: [그림](img/), [홈](img/home/)", self.read("docs/archive/plan/phase-1/T-002.md"))
        self.assertEqual(self.read("docs/spec/a.md"), "[그림](../archive/plan/phase-1/img/home/)\n")
        self.assertFalse(os.path.exists(os.path.join(self.proj, "docs", "plan", "phase-1")))

    def test_git_add_fails(self):
        """옮긴 뒤 git에 올리지 못하면 할 일을 알리고, 다시 불러도 다 됐다고 하지 않는다."""
        lock = os.path.join(self.proj, ".git", "index.lock")
        write(self.proj, {".git/index.lock": ""})
        for _ in range(2):
            code, out, err = self.archive("1", "--apply")
            self.assertEqual(code, 1, out + err)
            self.assertIn("git add -A -- docs/plan/phase-1.md docs/plan/phase-1/ docs/archive/plan/phase-1.md docs/archive/plan/phase-1/", out)
        os.remove(lock)
        git(self.proj, "add", "-A", "--", "docs/plan/phase-1.md", "docs/plan/phase-1/", "docs/archive/plan/phase-1.md", "docs/archive/plan/phase-1/")
        self.assertEqual(self.archive("1", "--apply")[0], 0)

    def test_bom_and_outside_docs(self):
        """BOM이 있는 문서와 docs/ 밖의 계획·일지 폴더에서도 된다."""
        root = os.path.join(self.tmp, "outside")
        write(root, {
            "docs/.docket.json": json.dumps({"paths": {"plan": "work/plan/", "log": "work/log/"}}),
            "work/plan/phase-1.md": "\ufeff" + self.PHASE.replace("../spec/a.md", "../../docs/a.md"), "docs/a.md": "[단계](../work/plan/phase-1.md)\n",
            "work/plan/phase-1/T-001.md": card("T-001", "저장", "완료"), "work/plan/phase-1/T-002.md": card("T-002", "목록", "완료"),
            "work/plan/roadmap.md": "\ufeff" + roadmap((1, "phase-1.md", "진행")), "work/log/2026-01.md": "## T-001 저장 — 2026-01-02\n\n## T-002 목록 — 2026-01-02\n"})
        git_init(root)
        code, out, err = run(["archive", "1", "--root", root, "--apply"])
        self.assertEqual((code, err), (0, ""), out)

        def text(rel):
            with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as f:
                return f.read()
        phase = text("docs/archive/plan/phase-1.md")
        self.assertTrue(phase.startswith("\ufeff# 단계 1"))
        self.assertIn("완료, [일지](../../../work/log/2026-01.md)", phase)
        self.assertIn("[스펙](../../a.md)", phase)
        self.assertEqual(text("docs/a.md"), "[단계](archive/plan/phase-1.md)\n")
        self.assertTrue(text("work/plan/roadmap.md").startswith("\ufeff# 로드맵"))
        self.assertIn("[phase-1.md](../../docs/archive/plan/phase-1.md) | 완료 |", text("work/plan/roadmap.md"))

    def test_place_taken(self):
        for rel in ("docs/archive/plan/phase-1.md", "docs/archive/plan/phase-1/note.txt"):
            with self.subTest(rel):
                write(self.proj, {rel: "내 메모\n"})
                self.refused("1", "옮길 자리에 이미 파일이 있음")
                shutil.rmtree(os.path.join(self.proj, "docs", "archive"))

    def test_other_job(self):
        write(self.proj, {"docs/STATUS.md": "# 현황\n\n- 진행 중: 문서 개정 (T-003 전)\n"})
        self.refused("1", "다른 특수 작업이 진행 중: 문서 개정 (T-003 전)")
        write(self.proj, {"docs/STATUS.md": "# 현황\n\n- 진행 중: 단계 정리 (단계 1)\n"})
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        self.assertIn("- 진행 중: 단계 정리 (단계 1)", self.read("docs/STATUS.md"))

    def test_phase_list(self):
        """줄이 없거나 단계 목록이 없으면 옮기지 않는다. 링크가 없는 줄은 단계 번호로 찾는다."""
        write(self.proj, {"docs/plan/roadmap.md": roadmap((2, "phase-2.md", "대기"))})
        self.refused("1", "docs/plan/phase-1.md의 줄이 없음")
        write(self.proj, {"docs/plan/roadmap.md": roadmap((1, "phase-2.md", "대기"))})  # 번호는 같지만 다른 파일을 가리킨다
        self.refused("1", "docs/plan/phase-1.md의 줄이 없음")
        os.remove(os.path.join(self.proj, "docs", "plan", "roadmap.md"))
        self.refused("1", "단계 목록 docs/plan/roadmap.md이 없음")
        write(self.proj, {"docs/plan/roadmap.md": roadmap((1, "없음", "보류 (준비 중)")).replace("된다", "`a|b`가 된다")})
        self.refused("1", "칸이 6개")  # 칸이 밀려 다른 칸을 고치게 된다
        write(self.proj, {"docs/plan/roadmap.md": roadmap(("처음", "phase-1.md", "진행")).replace("된다", "a | b가 된다")})  # 이름이 달라도 링크로 안다
        self.refused("1", "칸이 6개")
        text = roadmap((1, "phase-1.md", "진행")).replace("이름 1", "a|b").rstrip()
        write(self.proj, {"docs/plan/roadmap.md": text.rstrip("|") + "\n"})  # 줄 끝의 `|`가 없어도 밀린 것을 안다
        self.refused("1", "칸이 6개")
        other = roadmap((2, "phase-2.md", "대기")).split("\n")[-2].replace("된다", "a | b가 된다")  # 다른 단계의 줄은 막지 않는다
        mention = other.replace("이름 2", "[앞](phase-1.md) 뒤")
        write(self.proj, {"docs/plan/roadmap.md": roadmap((1, "phase-1.md", "진행")) + mention + "\n"})
        self.assertEqual(self.archive("1")[0], 0)
        write(self.proj, {"docs/plan/roadmap.md": roadmap((1, "없음", "보류 (준비 중)")).replace("된다", "`a\\|b`가 된다") + other + "\n"})
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        self.assertIn(other, self.read("docs/plan/roadmap.md"))
        self.assertIn("| 1 | 이름 1: 목표 | `a\\|b`가 된다 | [phase-1.md](../archive/plan/phase-1.md) | 완료 |", self.read("docs/plan/roadmap.md"))

    def test_track(self):
        """이름 붙은 트랙은 단계 목록에 줄이 없어도 된다."""
        write(self.proj, {
            "docs/plan/phase-ble.md": "# 트랙 BLE\n\n## 작업\n\n- [T-011](phase-ble/T-011.md) 연결 — 완료\n",
            "docs/plan/phase-ble/T-011.md": card("T-011", "연결", "완료"),
        })
        code, out, err = self.archive("BLE", "--apply")
        self.assertEqual((code, err), (0, ""), out)
        for s in ("이름 붙은 트랙이라 그대로 둠", "머리말에 상태가 없어", "일지에 항목이 없어 링크를 붙이지 않은 작업: T-011"):
            self.assertIn(s, out)
        self.assertEqual(self.read("docs/archive/plan/phase-ble.md"), "# 트랙 BLE\n\n## 작업\n\n- [T-011](phase-ble/T-011.md) 연결 — 완료\n")
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs/archive/plan/phase-ble/T-011.md")))
        for name, named in (("phase-v2", True), ("phase-2-board", False), ("phase-3", False), ("step4", False), ("first", True)):
            with self.subTest(name):
                self.assertEqual(docket_archive.is_named("docs/plan/" + name + ".md"), named)

    def test_archived_before_loose_name(self):
        """이미 보관한 단계 1을 다시 부르면 번호로 끝나는 다른 트랙을 고르지 않는다."""
        write(self.proj, {"docs/plan/phase-ble-1.md": "# 트랙\n\n- [T-011](phase-ble-1/T-011.md) 연결 — 완료\n", "docs/plan/phase-ble-1/T-011.md": card("T-011", "연결", "완료"),
                          "docs/plan/roadmap.md": roadmap((1, "phase-1.md", "진행"), ("BLE", "phase-ble-1.md", "진행"))})
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        code, out, _ = self.archive("1", "--apply")
        self.assertEqual(code, 0)
        self.assertIn("이미 보관된 단계입니다: docs/archive/plan/phase-1.md", out)
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs/plan/phase-ble-1.md")))

    def test_which_phase(self):
        for args in ((), ("1", "2"), ("--force",), (" ",)):
            with self.subTest(args):
                self.assertEqual(self.archive(*args)[0], 2)
        self.refused("9", "단계 파일을 찾지 못했습니다: 9")
        self.assertEqual(run(["archive", "1", "--root", self.plain])[0], 2)
        cases = [("1", ["phase-1.md", "phase-11.md"], ["phase-1.md"]), ("1", ["step1.md", "step11.md"], ["step1.md"]), ("2", ["a2.md", "b2.md"], ["a2.md", "b2.md"]),
                 ("단계 3", ["phase-3.md"], ["phase-3.md"]), ("first", ["first.md", "phase-first.md"], ["first.md"]), ("phase-1", ["phase-1.md"], ["phase-1.md"]),
                 ("BLE", ["phase-ble.md"], ["phase-ble.md"]), ("7", ["phase-07.md"], ["phase-07.md"])]
        for name, files, want in cases:
            with self.subTest(name=name, files=files):
                self.assertEqual(docket_paths.Layout.find_phase(["docs/plan/" + f for f in files], [], name)[0], ["docs/plan/" + f for f in want])

    def test_other_names(self):
        """표준이 아닌 단계 파일의 이름과 폴더에서도 된다 (공용 표 PHASE_FILES)."""
        for n, (paths, phases, _, _) in enumerate(PHASE_FILES):
            with self.subTest(paths):
                root = os.path.join(self.tmp, f"other{n}")
                phase = phases[0]
                stem, plan = os.path.basename(phase)[:-3], paths.get("plan", "docs/plan/")
                link = os.path.relpath(phase, plan).replace("\\", "/")
                write(root, {
                    "docs/.docket.json": json.dumps({"paths": paths}), phase: f"# 단계\n\n- 상태: 확정\n\n- [T-001]({stem}/T-001.md) 가 — 완료\n",
                    f"{phase[:-3]}/T-001.md": card("T-001", "가", "완료"), plan + "roadmap.md": roadmap((1, link, "진행")), "docs/log/2026-01.md": "# 일지\n\n## T-001 가 — 2026-01-01\n"})
                git_init(root)
                code, out, err = run(["archive", stem, "--root", root, "--apply"])
                self.assertEqual((code, err), (0, ""), out)
                with open(os.path.join(root, "docs/archive/plan", stem + ".md"), encoding="utf-8") as f:
                    self.assertIn(f"- [T-001]({stem}/T-001.md) 가 — 완료, [일지](../../log/2026-01.md)", f.read())
                with open(os.path.join(root, plan, "roadmap.md"), encoding="utf-8") as f:
                    self.assertIn("| 완료 |", f.read())
                self.assertTrue(os.path.isfile(os.path.join(root, "docs/archive/plan", stem, "T-001.md")))
                self.assertFalse(os.path.exists(os.path.join(root, *phase[:-3].split("/"))))

    def test_put_back(self):
        """옮기다 실패하면 git이 무시하는 파일까지 모두 되돌린다."""
        write(self.proj, {".gitignore": "*.tmp\n", "docs/plan/phase-1/a.tmp": "x"})
        before, dirs, real = tree(self.proj), sorted(d for d, _, _ in os.walk(self.proj) if ".git" not in d), os.rename
        for at in (1, 3):
            with self.subTest(at):
                calls, out, err = [], io.StringIO(), io.StringIO()

                def rename(a, b):
                    calls.append(a)
                    if len(calls) == at:
                        raise PermissionError(13, "Permission denied")
                    real(a, b)
                with mock.patch.object(os, "rename", rename), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = docket_archive.main(["archive", "1", "--root", self.proj, "--apply"])
                self.assertEqual(code, 1)
                self.assertIn("아무것도 바꾸지 않았습니다.", err.getvalue())
                self.assertEqual((tree(self.proj), sorted(d for d, _, _ in os.walk(self.proj) if ".git" not in d)), (before, dirs))
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        self.assertEqual(self.read("docs/archive/plan/phase-1/a.tmp"), "x")

    def test_not_utf8(self):
        raw = spoil(self.proj, "docs/spec/a.md")
        code, out, err = self.archive("1", "--apply")
        self.assertEqual(code, 1)
        self.assertIn("docs/spec/a.md 파일이 UTF-8이 아니어서 멈췄습니다", err)
        with open(os.path.join(self.proj, "docs/spec/a.md"), "rb") as f:
            self.assertEqual(f.read(), raw)
        self.assertTrue(os.path.isfile(os.path.join(self.proj, "docs/plan/phase-1.md")))

    def test_without_git(self):
        shutil.copytree(os.path.join(self.proj, "docs"), os.path.join(self.plain, "docs"))
        code, out, _ = run(["archive", "1", "--root", self.plain, "--apply"])
        self.assertEqual(code, 1)
        self.assertIn("git 저장소가 아님", out)

    def test_git_not_installed(self):
        """Git이 없는 PC에서는 그 까닭을 알리고 아무것도 바꾸지 않는다 (구조 점검 2027-01-02 R-2)."""
        def check(*args):
            before = tree(self.proj)
            code, out, err = run_without_git(args)
            self.assertEqual((code, err), (1, ""), out)
            self.assertIn("git을 실행하지 못함", out)
            self.assertNotIn("git 저장소가 아님", out)
            self.assertEqual(tree(self.proj), before)
        check("archive", "1", "--root", self.proj, "--apply")
        self.assertEqual(self.archive("1", "--apply")[0], 0)
        check("archive", "1", "--root", self.proj)  # 이미 보관된 단계

    def test_record_is_not_open_phase(self):
        """`paths.phases`에 맞는 기록 문서는 열린 단계가 아니다 (구조 점검 2027-01-02 R-1)."""
        old = {"docs/old/phase-1.md": self.PHASE, "docs/old/phase-7.md": self.PHASE, "docs/old/phase-7/T-001.md": card("T-001", "저장", "완료") + "- 걸린 시간: 9분\n"}
        write(self.proj, {"docs/.docket.json": json.dumps({"paths": {"phases": ["docs/plan/phase-*.md", "docs/old/phase-*.md"], "records": ["docs/old/"]}}), **old})
        code, out, err = self.archive("1")
        self.assertEqual(code, 0, out + err)
        self.assertIn("docs/plan/phase-1.md → docs/archive/plan/phase-1.md", out)
        for command in ("archive", "time"):
            code, _, err = run([command, "7", "--root", self.proj])
            self.assertEqual(code, 1)
            self.assertIn("단계 파일을 찾지 못했습니다: 7", err)
        self.assertNotIn("9분", run(["time", "--root", self.proj])[1])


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
        write(self.proj, {"docs/plan/roadmap.md": roadmap(("0", "../archive/plan/phase-0.md", "완료"), ("1", "phase-1.md", "대기")).replace("된다", "`a|b`", 1).replace("된다", "`a\\|b`")})
        self.assertEqual(len(lines()), 1, lines())
        self.assertIn("단계 0의 칸이 6개", lines()[0])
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
        body = "# 기획 문답\n\n" + "| 물은 것 | REQ-999 |\n" * 320
        write(self.proj, {"docs/interview/prd.md": body})
        out = run(["precheck", self.proj])[1]
        self.assertNotIn("interview/prd.md", out)
        self.assertNotIn("REQ-999", out)
        write(self.proj, {"docs/interview/prd.md": body + "[없음](../none.md) {{답}}\n"})
        out = run(["precheck", self.proj])[1]
        self.assertIn("깨진 링크 ../none.md", out)
        self.assertIn("자리표시", out)

    def test_orphan_card_folder(self):
        write(self.proj, {"docs/plan/phase-2/T-009.md": card("T-009", "단계 파일 없음")})
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 1)
        self.assertIn("단계 파일 docs/plan/phase-2.md이 없음", out)

    def test_card_file_counts_as_doc(self):
        git_init(self.proj)
        write(self.proj, {"src/a.py": "x = 1\n", "docs/plan/phase-1/T-002.md": card("T-002", "할 일 추가", "완료")})
        git(self.proj, "add", "-A")
        _, out, _ = self.commit_hook("git commit -m 'T-002: 할 일 추가'")
        self.assertIn("일지(docs/log/)가 없습니다", json.loads(out)["systemMessage"])


class RelocateOtherNames(Base):
    """표준 이름이나 자리로 바꿀 수 없는 단계 파일이 있으면 아무것도 옮기지 않는다."""

    def test_readme_named(self):
        """`paths.phases`에 바로 적은 README.md는 단계이므로, 옮기면 단계가 아니게 되는 것을 알리고 멈춘다."""
        self.stopped({"plan": "docs/tasks/", "phases": ["docs/tasks/phase*.md", "docs/tasks/README.md"]}, ["docs/tasks/phase1.md", "docs/tasks/README.md"], "docs/tasks/README.md")

    def test_record_folder(self):
        """기록 문서 폴더는 끝의 `/`가 있든 없든 함께 옮겨지고, 값도 새 폴더를 가리킨다."""
        for value in ("docs/tasks/phase9-old", "docs/tasks/phase9-old/"):
            with self.subTest(value):
                root = self.repo({"plan": "docs/tasks/", "records": [value]}, ["docs/tasks/phase9-old/a.md", "docs/tasks/phase9-old/b/c.md"])
                code, out, err = run(["relocate", root, "--apply"])
                self.assertEqual((code, err), (0, ""), out)
                with open(os.path.join(root, "docs", ".docket.json"), encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["paths"]["records"], ["docs/archive/plan/phase-9-old/"])
                self.assertTrue(os.path.isfile(os.path.join(root, "docs/archive/plan/phase-9-old/b/c.md")))

    def repo(self, paths, files):
        root = os.path.join(self.tmp, "other")
        shutil.rmtree(root, ignore_errors=True)
        write(root, {"docs/.docket.json": json.dumps({"paths": paths}), "docs/STATUS.md": "# 현황\n",
                     "docs/tasks/debt.md": "# 구조 부채\n", **{f: "# 글\n" for f in files}})
        git_init(root)
        return root

    def stopped(self, paths, files, *names):
        root = self.repo(paths, files)
        before = tree(root)
        for apply in ([], ["--apply"]):
            code, out, err = run(["relocate", root, *apply])
            self.assertEqual((code, err), (1, ""), out)
            self.assertNotIn("모두 표준 위치", out)
            line = [x for x in out.splitlines() if x.startswith("옮길 수 없음:")]
            self.assertEqual(len(line), 1, out)
            for n in names:
                self.assertIn(n, line[0])
            self.assertNotIn("단계 문서가 아님", out)
        self.assertEqual(tree(root), before)

    def test_other_name(self):
        self.stopped({"plan": "docs/tasks/", "phases": ["docs/tasks/step*.md"]}, ["docs/tasks/roadmap.md", "docs/tasks/step1.md", "docs/tasks/step1/T-001.md"], "docs/tasks/step1.md")

    def test_nothing_else_to_move(self):
        self.stopped({"phases": ["docs/plan/*.md"]}, ["docs/plan/first.md", "docs/plan/roadmap.md"], "docs/plan/first.md")

    def test_other_folder(self):
        """이름은 맞지만 계획 폴더(`paths.plan`) 밖에 있다."""
        self.stopped({"plan": "docs/tasks/", "phases": ["docs/tasks/phase*.md", "docs/more/phase*.md"]}, ["docs/tasks/phase1.md", "docs/more/phase2.md"], "docs/more/phase2.md")

    def test_archived(self):
        self.stopped({"plan": "docs/tasks/", "phases": ["docs/tasks/step*.md"]}, ["docs/archive/tasks/step0.md"], "docs/archive/tasks/step0.md")

    def test_not_phases(self):
        """단계 파일이 아닌 문서는 이름이 비슷해도 옮기기를 멈추게 하지 않는다."""
        usual, wide = {"plan": "docs/tasks/", "phases": ["docs/tasks/phase*.md"]}, {"plan": "docs/tasks/", "phases": ["docs/tasks/*.md"]}
        for paths, name in ((usual, "docs/archive/research/phase2-results.md"), (usual, "docs/archive/tasks/phase1/phase1-notes.md"), (usual, "docs/tasks/phase_9.md"),
                            (usual, "docs/tasks/phase-track.md"), (wide, "docs/tasks/README.md"), (wide, "docs/archive/tasks/README.md")):
            with self.subTest(name):
                root = self.repo(paths, ["docs/tasks/phase1.md", name])
                code, out, err = run(["relocate", root, "--apply"])
                self.assertEqual((code, err), (0, ""), out)
                self.assertTrue(os.path.isfile(os.path.join(root, "docs/plan/phase-1.md")))

    def test_after_renaming(self):
        """알린 대로 이름과 `paths.phases`를 바꿔 커밋하면 옮겨진다."""
        root = self.repo({"plan": "docs/tasks/", "phases": ["docs/tasks/phase-*.md"]}, ["docs/tasks/phase-1.md", "docs/tasks/phase-1/T-001.md", "docs/archive/plan/phase-0.md"])
        code, out, err = run(["relocate", root, "--apply"])
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(os.path.isfile(os.path.join(root, "docs/plan/phase-1/T-001.md")))


class RelocateNotUtf8(AdoptedBase):
    def test_changes_nothing(self):
        git_init(self.proj)
        spoil(self.proj, "docs/research/notes.md")
        git(self.proj, "commit", "-aqm", "x")
        before = tree(self.proj)
        for apply in ([], ["--apply"]):
            code, _, err = run(["relocate", self.proj, *apply])
            self.assertEqual(code, 1)
            self.assertIn("Docket relocate: docs/research/notes.md 파일이 UTF-8이 아니어서", err)
            self.assertNotIn("Traceback", err)
        self.assertEqual(tree(self.proj), before)

    def test_code_outside_docs(self):
        """옛 경로가 적힌 cp949 코드 파일은 자리만 알리면 된다."""
        with open(os.path.join(self.proj, "tool.c"), "wb") as f:
            f.write("// 단계 문서 docs/tasks/phase2.md\n".encode("cp949"))
        git_init(self.proj)
        code, out, err = run(["relocate", self.proj])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("tool.c:1", out)


class PrecheckReading(CardBase):
    """precheck가 카드 필드, 목록 줄, 묶음 줄, 코드 블록을 읽는 방식. card 쪽은 test_cards.py의 CardReading."""
    PHASE = "docs/plan/phase-1.md"

    def check(self, *lines, **cards):
        """목록 뒤에 줄을, 카드 폴더에 카드를 더하고 점검한 (종료 코드, 출력)."""
        write(self.proj, {self.PHASE: self.read(self.PHASE) + "".join(x + "\n" for x in lines),
                          **{f"docs/plan/phase-1/{k.replace('_', '-')}.md": v for k, v in cards.items()}})
        return run(["precheck", self.proj])[:2]

    def test_state_word_and_rest_of_line(self):
        text = self.read(self.PHASE).replace("뼈대 — 완료", "뼈대 — 완료, [일지](../STATUS.md)")
        write(self.proj, {self.PHASE: text})
        self.assertEqual(self.check()[0], 0)
        _, out = self.check(T_002=card("T-002", "할 일 — 추가", "막힘(이유 — 하나)"))
        self.assertIn("목록 상태 '대기'와 카드 상태 '막힘'가 다름", out)
        _, out = self.check(T_001=card("T-001", "뼈대", "완료 (메모)"))
        self.assertIn("상태 값 '완료 (메모)'", out)

    def test_repeated_field_uses_first(self):
        """같은 필드가 두 번 있으면 첫 줄을 쓰고 알린다. 여러 번 적는 메모와 코드 블록 안의 예시는 알리지 않는다."""
        _, out = self.check(T_002=card("T-002", "할 일 — 추가") + "- 상태: 완료\n")
        self.assertIn("'상태' 줄이 2번 있음", out)
        self.assertNotIn("목록 상태", out)
        _, out = self.check(T_002=card("T-002", "할 일 — 추가").replace("- 상태:", "- 상태 :"))
        self.assertIn("'상태' 없음", out)
        code, out = self.check(T_002=card("T-002", "할 일 — 추가") + "- 앞 작업 메모: a\n- 앞 작업 메모: b\n\n```\n- 상태: 완료\n```\n")
        self.assertEqual(code, 0, out)

    def test_mockup_states(self):
        """알 수 없는 시안 상태와 끝난 카드에 남은 필요, 초안을 알린다. 시안 줄은 여러 번 적어도 된다."""
        home, shop = "- 시안: [home](../../STATUS.md) — ", "- 시안: [shop](../../STATUS.md) — "
        code, out = self.check(T_002=card("T-002", "할 일 — 추가") + home + "초안\n" + shop + "확정 (2026-12-24)\n")
        self.assertEqual(code, 0, out)
        _, out = self.check(T_002=card("T-002", "할 일 — 추가") + home + "확정 (2026-12-24)\n" + shop + "검토중\n")
        self.assertIn("시안 상태 '검토중'", out)
        _, out = self.check(T_002=card("T-002", "할 일 — 추가") + "- 시안: 나중에\n")
        self.assertIn("시안 상태 '나중에'", out)
        for lines, want in ((home + "초안\n", "완료인데 시안 home '초안'이 남음"), ("- 시안: 필요\n", "완료인데 시안 '필요'이 남음")):
            _, out = self.check(T_001=card("T-001", "뼈대", "완료") + lines)
            self.assertIn(want, out)
        write(self.proj, {"docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가")})
        for tail in ("확정 (2026-12-24)\n", "홈 화면\n"):  # 완료 카드의 옛 줄은 기록이다
            code, out = self.check(T_001=card("T-001", "뼈대", "완료") + home + tail)
            self.assertEqual(code, 0, out)
        _, out = self.check(T_001=card("T-001", "뼈대", "검증대기") + home + "초안\n")
        self.assertIn("검증대기인데 시안 home '초안'이 남음", out)

    def test_inline_code(self):
        """줄 안의 코드 표시는 그대로 읽고, 한 줄로 여닫은 ``` 뒤는 본문으로 본다."""
        _, out = self.check("- 묶음 B1 (T-004): `make all` — 대기", "", "```x```", "- [T-009](phase-1/T-009.md) 예시 — 대기")
        self.assertNotIn("묶음 B1", out)
        self.assertIn("T-009 — 카드 파일 docs/plan/phase-1/T-009.md이 없음", out)

    def test_code_block_is_not_a_list(self):
        code, out = self.check("", "```", "- [T-009](phase-1/T-009.md) 예시 — 이상함", "- 묶음 형식이 아님", "```")
        self.assertEqual(code, 0, out)

    def test_unclosed_code_block(self):
        """닫지 않은 코드 블록 뒤는 모두 코드로 본다. 안에 있는 ```py는 블록을 닫지 않는다."""
        code, out = self.check("", "```", "```py", "- [T-009](phase-1/T-009.md) 예시 — 대기")
        self.assertEqual(code, 0, out)

    def test_multiline_field(self):
        """값이 비고 아래에 들여 쓴 줄이 있으면 값으로 읽는다. 빈 줄이나 들여 쓰지 않은 줄에서 멈춘다."""
        full = card("T-003", "지우기") + "- 종류: 기능\n- 근거: a\n- 검증 방법: b\n- 읽을 것: c\n- 바뀔 것 같은 문서: 없음\n- 크기: S\n"
        code, out = self.check(T_003=full + "- 선행 작업:\n  - T-002\n")
        self.assertEqual(code, 0, out)
        for rest in ("\n  - T-002\n", "- 메모: T-002\n"):
            _, out = self.check(T_003=full + "- 선행 작업:\n" + rest)
            self.assertIn("'선행 작업' 없음", out)

    def test_no_space_before_dash(self):
        """`—` 앞에 공백이 없는 목록 줄과 묶음 줄도 읽는다."""
        code, out = self.check("- [T-005](phase-1/T-005.md) 찾기— 대기", "- 묶음 B1 (T-005): 빌드— 대기", T_005=card("T-005", "찾기"))
        self.assertEqual(code, 0, out)
        _, out = self.check(T_005=card("T-005", "찾기", "완료"))
        self.assertIn("목록 상태 '대기'와 카드 상태 '완료'가 다름", out)
        _, out = self.check("- 묶음 B2 (T-004): 빌드— 완료")
        self.assertIn("묶음 B2 — 묶음은 완료인데 완료가 아닌 카드: T-004", out)


def has_browser():
    import sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(DOCKET_SH)))
    from docket_shot import find_browser
    return find_browser() is not None


class NotUtf8(CardBase):
    """UTF-8이 아닌 문서가 있어도 precheck는 나머지를 점검하고, 읽지 못한 문서를 없는 것으로 알리지 않는다."""

    def check(self, *rels):
        before = run(["precheck", self.proj])[1].splitlines()[1:]
        for rel in rels:
            spoil(self.proj, rel)
        code, out, err = run(["precheck", self.proj])
        self.assertEqual((code, err), (1, ""))
        lines = out.splitlines()[1:]
        for rel in rels:
            self.assertEqual(len([x for x in lines if x.startswith(f"- [읽기] {rel} — UTF-8이 아니어서")]), 1, out)
        return [x for x in lines if not x.startswith("- [읽기]") and x not in before]

    def test_card_and_status(self):
        write(self.proj, {"docs/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\n[없음](gone.md)\n"})
        self.assertEqual(self.check("docs/plan/phase-1/T-004.md", "docs/STATUS.md"), [])
        self.assertIn("깨진 링크 gone.md", run(["precheck", self.proj])[1])  # 다른 문서는 계속 점검한다

    def test_phase_and_roadmap(self):
        self.assertEqual(self.check("docs/plan/phase-1.md", "docs/plan/roadmap.md"), [])

    def test_backlog(self):
        write(self.proj, {"docs/plan/phase-2.md": "# 단계 2\n\n- 리비전: 1.0   - 상태: 초안\n", "docs/plan/backlog.md": "# 백로그\n\n- 리비전: 1.0   - 상태: 확정\n\n[단계 2](phase-2.md)\n"})
        self.assertEqual(self.check("docs/plan/backlog.md"), [])

    def test_ids_from_file_names(self):
        write(self.proj, {"docs/decisions/0001-a.md": "# ADR-0001: 가\n\n- 상태: 채택\n", "docs/feedback/FB-001-a.md": "# FB-001 나\n\n- 상태: 새로\n",
                          "docs/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정\n\nADR-0001 FB-001\n"})
        self.assertEqual(self.check("docs/decisions/0001-a.md", "docs/feedback/FB-001-a.md"), [])

    def test_batch(self):
        p = "docs/plan/phase-1/T-001.md"
        write(self.proj, {"docs/plan/phase-1.md": self.read("docs/plan/phase-1.md") + "- 묶음 B1 (T-001): 빌드 — 완료\n"})
        self.assertEqual([x for x in self.check(p) if "완료가 아닌" in x], [])

    def test_claude_md(self):
        write(self.proj, {"CLAUDE.md": "# 규칙\n"})
        self.assertEqual(self.check("CLAUDE.md"), [])


class CheckLinks(Base):
    """이 저장소의 링크 검사(check_links.py). 코드를 거르는 기준은 precheck와 같다."""

    def check(self, readme):
        write(self.proj, {"plugins/a/README.md": readme, "docs/a.md": "[있음](STATUS.md)\n"})
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_links.py"), self.proj], capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
        return r.returncode, r.stdout.decode("utf-8").replace("\r\n", "\n"), r.stderr.decode("utf-8")

    def test_plugin_readme(self):
        self.assertEqual(self.check("[문서](../../docs/a.md#절) [밖](https://example.com) [여기](#절)\n"), (0, "링크 2개 검사, 깨진 링크 0개\n", ""))
        code, out, _ = self.check("[문서](../../docs/a.md) [없음](../../docs/gone.md)\n")
        self.assertEqual((code, out), (1, f"깨짐: {os.path.join('plugins', 'a', 'README.md')} → ../../docs/gone.md\n링크 3개 검사, 깨진 링크 1개\n"))

    def test_app_readme(self):
        write(self.proj, {"apps/b/README.md": "[없음](../../docs/gone.md)\n"})
        code, out, _ = self.check("없음\n")
        self.assertEqual((code, out), (1, f"깨짐: {os.path.join('apps', 'b', 'README.md')} → ../../docs/gone.md\n링크 2개 검사, 깨진 링크 1개\n"))

    def test_percent(self):
        """보드처럼 `%`로 적은 글자를 풀어 찾는다. precheck도 같다 (conventions §16)."""
        write(self.proj, {"docs/a%20b.md": "# 가\n", "docs/c d.md": "# 나\n"})
        for link, ok in (("a%2520b.md", True), ("c%20d.md#절%201", True), ("a%20b.md", False), ("c%2520d.md", False), ("HTTPS://example.com/x", True)):
            with self.subTest(link):
                self.assertEqual(self.check(f"[문서](../../docs/{link})\n" if ":" not in link else f"[밖]({link})\n")[0], 0 if ok else 1)
                write(self.proj, {"docs/b.md": f"# 다\n\n[문서]({link})\n"})
                self.assertEqual(f"깨진 링크 {link}" in run(["precheck", self.proj])[1], not ok)
                os.remove(os.path.join(self.proj, "docs", "b.md"))

    def test_link_text(self):
        for path, was, want in (("a:b.md", "../x/a%3Ab.md", "a%3Ab.md"), ("../b c%.md", "b%20c%25.md", "../b%20c%25.md"), ("my plan/a.md", "a.md", "my%20plan/a.md"), ("../my%20plan/100%.md", "100%.md", "../my%2520plan/100%25.md"),
                                ("../가/나.md", "%EA%B0%80/나.md", "../가/나.md")):
            with self.subTest(path):
                self.assertEqual(docket_format.link_text(path, was), want)
                self.assertEqual(docket_format.link_path(want), path)

    def test_lists_read_percent(self):
        """precheck가 단계 목록과 카드 목록의 링크도 같게 푼다."""
        def problems(road, item):
            write(self.proj, {"docs/plan/roadmap.md": roadmap(("1", road, "진행")), "docs/plan/phase-1.md": PHASE_HEAD + f"- [T-001]({item}) 일 — 대기\n",
                              "docs/plan/phase-1/T-001.md": card("T-001", "일")})
            out = run(["precheck", self.proj])[1]
            return ["docs/plan/phase-1.md의 줄이 없음" in out, "카드 파일 docs/plan/phase-1/T-001.md가 아님" in out]
        self.assertEqual(problems("phase%2D1.md", "phase%2D1/T-001.md"), [False, False])
        self.assertEqual(problems("https://example.com/phase-1.md", "https://example.com/T-001.md"), [True, True])

    def test_code_is_not_a_link(self):
        """전에 쓰던 정규식은 네 개 백틱 블록 안의 세 개 백틱에서 블록이 끝난 것으로 읽었다."""
        text = "`[a](x1.md)`\n\n```\n[a](x2.md)\n```\n\n````\n```\n[a](x3.md)\n```\n[a](x4.md)\n````\n"
        self.assertEqual(self.check(text), (0, "링크 1개 검사, 깨진 링크 0개\n", ""))
        self.assertEqual(self.check(text + "\n[a](x5.md)\n")[0], 1)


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

    @unittest.skipUnless(has_browser(), "Edge·Chrome·Chromium 없음")
    def test_screen_size(self):
        """화면은 --size 크기로 배치되어야 한다: 페이지가 자기 크기를 시험 서버에 알린다."""
        import http.server
        import threading
        seen = []

        def tell(base):
            return ("<!DOCTYPE html><script>document.write('<img src=\"%s/w' + innerWidth + 'x' + innerHeight + '\">')"
                    "</script>" % base)

        class Page(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/w"):
                    seen.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                if self.path == "/deny":
                    self.send_header("Content-Security-Policy", "default-src *")
                    self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(tell("").encode())

            def log_message(self, *args):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        srv.handle_error = lambda *args: None  # 브라우저가 연결을 먼저 끊는 것은 오류가 아니다
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        out = os.path.join(self.tmp, "n.png")
        url = f"http://127.0.0.1:{srv.server_port}"
        page = os.path.join(self.tmp, "좁은 화면.html")  # 시안 파일의 경로에는 한글과 공백이 있을 수 있다
        with open(page, "w", encoding="utf-8") as f:
            f.write(tell(url))
        for src, w, h in ((url + "/", 390, 300), (url + "/", 1280, 800), (page, 390, 844)):
            seen.clear()
            code, _, err = run(["shot", src, out, "--size", f"{w}x{h}"])
            self.assertEqual((code, err.strip()), (0, ""))
            self.assertEqual(self.png_size(out), (w, h))
            self.assertEqual(seen, [f"/w{w}x{h}"])
        code, _, err = run(["shot", url + "/deny", out, "--size", "390x300"])
        self.assertEqual(code, 0, err)
        self.assertIn("직접 찍은 스크린샷을 쓰세요", err)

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


if __name__ == "__main__":
    unittest.main()
