"""Docket 작업 카드 시험: card, job, 묶음 검증. test_hooks.py가 함께 돌린다."""
import json
import os
import re
import shutil
import stat
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from base import BATCH_LINES, DOC_STATES, FIELDS, LIST_LINES, MARKERS, MOCKUPS, NEXT_PHASES, PHASE_FILES, STATE_WORDS, TABLE_ROWS, WITH_RECORD, Base, CardBase, PHASE_HEAD, card, docket_format, next_cases, next_phase_files, roadmap, run, spoil, tree, write
import docket_card
import docket_files
import docket_time
from docket_paths import Layout


class OpenRepo(Base):
    """네 명령이 저장소를 여는 절차: 어느 폴더를 보는지, 저장소가 아니거나 설정값이 잘못됐을 때 무엇을 어디에 쓰고 어떤 종료 코드로 끝나는지."""
    CALLS = (("Docket card", lambda root: ["card", "T-002", "진행", "--root", root], False),
             ("Docket job", lambda root: ["job", "구조점검", "시작", "--root", root], False),
             ("Docket precheck", lambda root: ["precheck", root], True),
             ("Docket relocate", lambda root: ["relocate", root], True))

    def test_not_a_repository(self):
        for name, args, to_stdout in self.CALLS:
            with self.subTest(name):
                code, out, err = run(args(self.plain))
                want = f"Docket 저장소가 아닙니다 (docs/.docket.json 없음): {os.path.abspath(self.plain)}\n" if to_stdout else ""
                self.assertEqual((code, out.replace("\r\n", "\n")), (2, want))
                self.assertEqual(err.replace("\r\n", "\n"), "" if to_stdout else f"{name}: Docket 저장소가 아닙니다 (docs/.docket.json 없음).\n")

    def test_wrong_value(self):
        write(self.proj, {"docs/.docket.json": '{"taskPrefix": 7, "limits": {"docLines": "많이"}}'})
        for name, args, _ in self.CALLS:
            with self.subTest(name):
                code, out, err = run(args(self.proj))
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(err.replace("\r\n", "\n"),
                                 f"{name}: docs/.docket.json에 잘못된 값이 있어 멈췄습니다. 아무것도 바꾸지 않았습니다.\n- taskPrefix: 글자가 아님\n"
                                 f"{name}: docs/.docket.json의 잘못된 값은 기본값으로 읽었습니다.\n- limits.docLines: 숫자가 아님\n")

    def where(self, n):
        """폴더를 주지 않으면 CLAUDE_PROJECT_DIR, 그것도 없으면 지금 폴더. 준 폴더가 먼저다."""
        name, args, to_stdout = self.CALLS[n]
        here = args("")[:-1] if to_stdout else args("")[:-2]
        for call, env, cwd, found in ((here, {"CLAUDE_PROJECT_DIR": self.proj}, self.plain, True), (here, {}, self.proj, True),
                                      (here, {"CLAUDE_PROJECT_DIR": self.plain}, self.proj, False),
                                      (args(self.proj), {"CLAUDE_PROJECT_DIR": self.plain}, self.plain, True)):
            with self.subTest(name, call=call, env=env):
                _, out, err = run(call, env=env, cwd=cwd)
                self.assertEqual("저장소가 아닙니다" not in out + err, found, out + err)

    def test_where_card(self):
        self.where(0)

    def test_where_job(self):
        self.where(1)

    def test_where_precheck(self):
        self.where(2)

    def test_where_relocate(self):
        self.where(3)

    def test_root_without_value(self):
        for name, args, to_stdout in self.CALLS:
            if not to_stdout:
                code, out, err = run(args("")[:-1])
                self.assertEqual((code, out), (2, ""), name)
                self.assertIn("사용법", err)


class CardCommand(CardBase):
    """docket.sh card: 카드 파일, 목록 줄, STATUS를 함께 바꾼다."""

    def test_start_block_finish(self):
        code, out, err = self.card_cmd("T-002", "진행")
        self.assertEqual(code, 0, err)
        self.assertIn("- 상태: 진행", self.read("docs/plan/phase-1/T-002.md"))
        self.assertIn("- [T-002](phase-1/T-002.md) 할 일 — 추가 — 진행", self.read("docs/plan/phase-1.md"))
        self.assertIn("- 진행 중: T-002 (진행)", self.read("docs/STATUS.md"))
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)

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

    def test_next_leaves_out_draft_phase(self):
        """확정하지 않은 다른 단계의 카드는 다음 작업으로 고르지 않는다. 단계의 마지막 카드 뒤에는 단계 정리가 온다."""
        for t in ("T-002", "T-003"):  # T-004만 남긴다
            self.assertEqual(self.card_cmd(t, "완료")[0], 0)
        one, two = self.read("docs/plan/phase-1.md"), "- [T-010](phase-2/T-010.md) 합계 — 대기\n"
        head = "# 단계 2: 다음\n\n- 리비전: 1.0   - 상태: {}   - 최근 개정: 2026-01-01\n\n## 작업\n\n"
        end = "phase-1 작업 끝 → /docket:phase-end"
        for name, phase1, phase2, last, want in (
                ("다음 단계가 초안", one, head.format("초안") + two, "완료", end),
                ("다음 단계가 검토됨", one, head.format("검토됨") + two, "완료", end),
                ("다음 단계도 확정", one, head.format("확정") + two, "완료", "T-010 합계 (/docket:next)"),
                ("머리말에 상태가 없음", one, "# 단계 2: 다음\n\n## 작업\n\n" + two, "완료", "T-010 합계 (/docket:next)"),
                ("본문에만 초안이라는 말이 있음", one, "# 단계 2: 다음\n\n## 작업\n\n" + two + "\n## 메모\n\n- 상태: 초안\n", "완료", "T-010 합계 (/docket:next)"),
                ("머리말 없이 옛 형식 작업으로 시작함", one, "# 단계 2\n\n### T-020 옛 작업\n\n- 상태: 완료\n\n" + two, "완료", "T-010 합계 (/docket:next)"),
                ("검증대기가 남음", one, head.format("초안") + two, "검증대기", "phase-1 작업 끝 → /docket:verify (검증대기 1개) 뒤 /docket:phase-end")):
            with self.subTest(name):
                write(self.proj, {"docs/plan/phase-1.md": phase1, "docs/plan/phase-2.md": phase2, "docs/plan/phase-2/T-010.md": card("T-010", "합계") + "- 선행 작업: 없음\n"})
                code, out, _ = self.card_cmd("T-004", last)
                self.assertEqual((code, "docs/plan/phase-2.md는 상태가" in out), (0, "phase-1 작업 끝" in want))
                self.assertIn(f"- 다음 작업: {want}\n", self.read("docs/STATUS.md"))
        # 끝낸 카드의 단계가 초안이면 그 단계의 다음 카드로 이어 간다. 초안의 끝나지 않은 작업은 여전히 앞을 막는다
        write(self.proj, {"docs/plan/phase-1.md": re.sub(r"- 상태: 확정", "- 상태: 초안", one, count=1), "docs/plan/phase-2.md": head.format("초안") + two})
        self.assertIn("상태: 초안", self.read("docs/plan/phase-1.md"))
        write(self.proj, {"docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업: 없음\n", "docs/plan/phase-1/T-004.md": card("T-004", "목록") + "- 선행 작업: 없음\n"})
        self.card_cmd("T-002", "완료")
        self.assertIn("- 다음 작업: T-003 지우기 (/docket:next)", self.read("docs/STATUS.md"))
        write(self.proj, {"docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업: T-010\n"})
        self.card_cmd("T-002", "완료")
        self.assertIn("- 다음 작업: T-004 목록 (/docket:next)", self.read("docs/STATUS.md"))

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

    def test_mockup_locks_start(self):
        """확정되지 않은 시안이 있으면 시작하지 않는다 (conventions §16)."""
        rels = ("docs/plan/phase-1.md", "docs/plan/phase-1/T-002.md", "docs/STATUS.md")
        def start(lines):
            write(self.proj, {rels[1]: card("T-002", "할 일 — 추가") + lines})
            before = [self.read(r) for r in rels]
            code, _, err = self.card_cmd("T-002", "진행")
            if code:
                self.assertEqual([self.read(r) for r in rels], before)
            else:
                self.assertEqual(self.card_cmd("T-002", "대기")[0], 0)
            return code, err
        for name, lines, locked in MOCKUPS:  # 줄 모양은 읽는 함수로 모두 보고, 명령은 대표만 돌린다
            with self.subTest(name):
                self.assertEqual(bool(docket_format.open_mockups("# T-002 이름\n\n" + lines)), locked)
                if name not in ("줄 없음", "옛 형식", "필요", "확정", "첫 줄 확정, 둘째 줄 초안"):
                    continue
                code, err = start(lines)
                self.assertEqual(code, 3 if locked else 0, err)
                if locked:
                    self.assertIn("시안이 확정되지 않아", err)
                    self.assertIn("/docket:ui T-002", err)
        # 이미 진행 중이거나 막힌 카드도 같다
        for state in ("진행", "막힘(이유)"):
            write(self.proj, {rels[1]: card("T-002", "할 일 — 추가", state) + "- 시안: 필요\n"})
            self.assertEqual(self.card_cmd("T-002", "진행")[0], 3, state)
        # 시작이 아닌 상태는 막지 않는다
        self.assertEqual(self.card_cmd("T-002", "막힘", "이유")[0], 0)
        # 고칠 문서도 있으면 문서를 먼저 알린다
        write(self.proj, {rels[2]: self.read(rels[2]) + "\n## 고칠 문서\n\n- a.md: x — R-1, T-002 전에: y\n"})
        code, _, err = self.card_cmd("T-002", "진행")
        self.assertEqual(code, 3)
        self.assertIn("고칠 문서가 1건", err)
        self.assertNotIn("시안", err)

    def test_errors(self):
        self.assertEqual(self.card_cmd("T-009", "진행")[0], 1)       # 목록에 없음
        self.assertEqual(self.card_cmd("T-002", "막힘")[0], 2)       # 이유 없음
        self.assertEqual(self.card_cmd("T-002", "끝")[0], 2)         # 상태 값
        self.assertEqual(run(["card", "T-002", "진행", "--root", self.plain])[0], 2)
        self.assertIn("- 상태: 대기", self.read("docs/plan/phase-1/T-002.md"))  # 아무것도 안 바뀜

    def test_failure_changes_nothing(self):
        """STATUS를 읽지 못해 도중에 멈추면 카드와 목록도 바뀌지 않는다."""
        for rel in ("docs/STATUS.md", "docs/plan/phase-1/T-003.md", "docs/plan/phase-1.md"):  # 앞에서 망친 파일이 있어도 먼저 읽는 것을 알린다
            with self.subTest(rel):
                spoil(self.proj, rel)
                before = tree(self.proj)
                code, out, err = self.card_cmd("T-004", "완료")
                self.assertEqual((code, out), (1, ""))
                self.assertIn(f"Docket card: {rel} 파일이 UTF-8이 아니어서 멈췄습니다. 아무것도 바꾸지 않았습니다.", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(tree(self.proj), before)


class SharedTables(Base):
    """보드와 함께 쓰는 표 (base.py). 보드 쪽은 test_board.py의 BoardTables가 본다."""

    def test_lines(self):
        lay = Layout({})
        for name, lines, field, want in FIELDS:
            with self.subTest(name):
                self.assertEqual(docket_format.card_field("# T-001 이름\n\n" + lines, field), want)
        self.assertEqual([docket_format.state_word(v) for v, _ in STATE_WORDS], [w for _, w in STATE_WORDS])
        for read, table in ((docket_format.list_item, LIST_LINES), (docket_format.batch_item, BATCH_LINES)):
            for line, want in table:
                with self.subTest(line):
                    got = read(lay, line)
                    self.assertEqual(got and got[:4], want)

    def test_markers(self):
        for marker, records, others, tid, no, pending, bad in MARKERS:
            with self.subTest(marker):
                lay = Layout(marker)
                self.assertEqual([p for p in records + others if lay.is_record(p)], records)
                self.assertEqual([p for p in records + others if lay.is_doc(p)], [p for p in records + others if p in records or p.startswith("docs/")])
                self.assertTrue(re.fullmatch(lay.task_pattern, tid))
                self.assertFalse(re.fullmatch(lay.task_pattern, no))
                self.assertEqual(lay.pending_verify, pending)
                self.assertEqual([x.split(":")[0] for x in lay.problems], bad)

    def test_folders(self):
        lay = next(Layout(m[0]) for m in MARKERS if "ui" in m[0].get("paths", []))
        self.assertEqual([lay.dir_of(k) for k in ("plan", "log", "archive", "ui")] + [lay.paths["status"]], ["docs/plan/", "docs/log/", "docs/old/", "docs/ui/", "docs/now.md"])
        self.assertEqual(lay.phases, ["docs/plan/phase-*.md"])

    def test_phase_files(self):
        """단계 파일, 보관한 단계 파일, 단계가 아닌 문서를 가린다."""
        for paths, phases, old, others in PHASE_FILES:
            with self.subTest(paths):
                lay, every = Layout({"paths": paths}), phases + old + others
                self.assertEqual([p for p in every if lay.is_open_phase(p)], phases)
                self.assertEqual([p for p in every if lay.is_archived_phase(p)], old)

    def test_phase_files_in_commands(self):
        """card와 precheck도 계획 폴더의 단계가 아닌 문서를 단계로 읽지 않는다."""
        paths, phases, old, others = PHASE_FILES[0]
        root = os.path.join(self.tmp, "wide")
        write(root, {"docs/.docket.json": json.dumps({"paths": paths}), "docs/STATUS.md": "# 현황\n", **{p: "# 글\n" for p in phases + old + others}})
        self.assertEqual(docket_card.phase_files(docket_card.Files(root), Layout({"paths": paths})), phases)
        out = run(["precheck", root])[1]
        self.assertEqual(sorted(re.findall(r"\[단계 목록\].*?([\w-]+\.md)의 줄이 없음", out)), sorted(os.path.basename(p) for p in phases + old))

    def test_next_phases(self):
        for n, (name, one, two, at, want) in enumerate(NEXT_PHASES):
            with self.subTest(name):
                root, lay = os.path.join(self.tmp, f"p{n}"), Layout({})
                write(root, next_phase_files(one, two))
                f = docket_card.Files(root)
                got = docket_card.next_task(f, lay, docket_card.phase_files(f, lay), f"docs/plan/phase-{at}.md", [])[0]
                self.assertEqual(got, want and f"{want} 이름 (/docket:next)")

    def test_table_rows(self):
        for line, want in TABLE_ROWS:
            with self.subTest(line):
                spans = [line[a:b] for a, b in docket_format.cell_spans(line)]
                self.assertEqual(spans, docket_format.table_cells(line))
                self.assertEqual([c.replace("\\|", "|") for c in spans], want)

    def test_command_with_bar(self):
        """명령 표의 `\\|`는 명령의 `|`다. 그냥 적어 칸이 밀린 줄은 나뉜 앞부분만 읽는다."""
        head = "| 할 일 | 명령 |\n| --- | --- |\n"
        self.assertEqual(docket_format.command_rows(head + "| 테스트 | `pytest -q \\| tee log` |\n"), [("테스트", ["pytest -q | tee log"])])
        self.assertEqual(docket_format.command_rows(head + "| 테스트 | `pytest -q | tee log` |\n"), [("테스트", ["pytest -q"])])
        more = "| 할 일 | 설명 | 명령 | 참고 |\n| --- | --- | --- | --- |\n"  # 어느 칸이 명령인지 모르는 줄은 읽지 않는다
        self.assertEqual(docket_format.command_rows(more + "| 테스트 | `x|y` | `pytest` | - |\n| 빌드 | 가 | `make` |\n"), [("빌드", ["make"])])

    def test_doc_states(self):
        self.assertEqual([docket_format.doc_state(t) for t, _ in DOC_STATES], [w for _, w in DOC_STATES])

    def test_next(self):
        for n, (name, files, wait) in enumerate(next_cases()):
            with self.subTest(name):
                root, lay = os.path.join(self.tmp, str(n)), Layout({})
                write(root, files)
                f = docket_card.Files(root)
                phases = docket_card.phase_files(f, lay)
                self.assertEqual(docket_card.next_task(f, lay, phases, phases[0], [])[0], f"{'T-002' if wait else 'T-001'} 이름 (/docket:next)")


class PhaseFiles(Base):
    """card가 단계 파일을 찾는 방법."""

    def finish(self, root):
        write(root, WITH_RECORD)
        code, out, err = run(["card", "T-002", "완료", "--root", root])
        self.assertEqual(code, 0, err)
        self.assertIn("STATUS: 다음 작업 T-003 이름", out)
        code, _, err = run(["card", "T-003", "진행", "--root", root])
        self.assertEqual(code, 0, err)
        with open(os.path.join(root, "docs", "plan", "phase-2.md"), encoding="utf-8") as f:
            self.assertIn("이름 — 완료\n- [T-003](phase-2/T-003.md) 이름 — 진행\n", f.read())
        with open(os.path.join(root, "docs", "plan", "phase-2", "T-003.md"), encoding="utf-8") as f:
            self.assertIn("- 상태: 진행\n", f.read())

    def test_records_are_not_open(self):
        self.finish(self.proj)

    def test_brackets_in_folder(self):
        self.finish(os.path.join(self.tmp, "앱[1]"))


class CardWrites(CardBase):
    """card는 세 문서를 모두 바꾸거나 아무것도 바꾸지 않고, 고치지 않은 줄의 줄 끝을 지킨다."""
    RELS = ("docs/plan/phase-1/T-002.md", "docs/plan/phase-1.md", "docs/STATUS.md")

    def test_read_only(self):
        for rel in self.RELS:
            with self.subTest(rel):
                p, before = os.path.join(self.proj, rel), tree(self.proj)
                os.chmod(p, stat.S_IREAD)
                try:
                    code, out, err = self.card_cmd("T-002", "완료")
                finally:
                    os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
                self.assertEqual((code, out), (1, ""))
                self.assertIn(f"Docket card: {rel} 파일에 쓸 수 없어 멈췄습니다 (읽기 전용). 아무것도 바꾸지 않았습니다.", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(tree(self.proj), before)

    def save(self, fail_at, name="replace", back=True):
        """세 문서를 바꾸다가 fail_at번째 os.replace(또는 put_temp)에서 실패한다. back이 아니면 그 뒤의 되돌리기도 실패한다."""
        files, calls = docket_card.Files(self.proj), []
        for rel in self.RELS:
            files.set(rel, files.read(rel) + "새 줄\n")
        owner = os if name == "replace" else docket_files
        real = getattr(owner, name)

        def call(*args):
            calls.append(args)
            if len(calls) == fail_at or (len(calls) > fail_at and not back):
                raise PermissionError(13, "Permission denied")
            return real(*args)
        with mock.patch.object(owner, name, call), self.assertRaises(docket_files.CannotWrite) as e:
            files.save()
        return str(e.exception)

    def test_failure_on_the_way(self):
        before = tree(self.proj)
        for name in ("replace", "put_temp"):
            for n, rel in enumerate(self.RELS, 1):
                with self.subTest(name, n=n):
                    self.assertEqual(self.save(n, name), f"{rel} 파일에 쓸 수 없어 멈췄습니다 (Permission denied). 아무것도 바꾸지 않았습니다.")
                    self.assertEqual(tree(self.proj), before)  # 임시 파일도 남지 않는다

    def test_cannot_put_back(self):
        names = set(tree(self.proj))
        self.assertIn(f"되돌리지 못한 파일: {self.RELS[0]}. git diff로 확인하세요.", self.save(2, back=False))
        self.assertEqual(set(tree(self.proj)), names)

    def test_two_names_for_one_file(self):
        docket_files.write_files(self.proj, {"docs/STATUS.md": b"1\n", "docs/../docs/STATUS.md": b"2\n"})
        self.assertEqual(self.read("docs/STATUS.md"), "2\n")

    def test_linked_document(self):
        """링크로 둔 문서는 링크를 남기고 원본을 고친다."""
        p, real = os.path.join(self.proj, "docs", "STATUS.md"), os.path.join(self.tmp, "real.md")
        shutil.move(p, real)
        try:
            os.symlink(real, p)
        except OSError:
            self.skipTest("링크를 만들 권한이 없음 (Windows)")
        self.assertEqual(self.card_cmd("T-002", "진행")[0], 0)
        self.assertTrue(os.path.islink(p))
        with open(real, encoding="utf-8") as f:
            self.assertIn("- 진행 중: T-002 (진행)", f.read())

    def test_line_ends(self):
        """줄 끝만 다른 저장소에서 같은 명령을 돌리면 줄 끝만 다르고, 섞인 문서에서는 고치지 않은 줄이 그대로다."""
        lf = {rel: self.read(rel) for rel in self.RELS}

        def go(change):
            for rel, text in lf.items():
                with open(os.path.join(self.proj, rel), "wb") as f:
                    f.write(change(text).encode("utf-8"))
            for state in ("진행", "막힘", "대기"):
                self.assertEqual(run(["card", "T-002", state, *(["이유"] if state == "막힘" else []), "--root", self.proj],
                                     env={"CLAUDE_CONFIG_DIR": self.plain, "CLAUDE_CODE_SESSION_ID": ""})[0], 0)  # 이 PC의 대화 기록을 보지 않는다
            now = tree(self.proj)
            return [re.sub(rb"\d+", b"0", now[os.path.normpath(rel)]) for rel in self.RELS]  # 시각과 걸린 시간은 돌릴 때마다 다르다

        plain = go(lambda t: t)
        self.assertNotIn(b"\r", b"".join(plain))
        self.assertEqual(go(lambda t: t.replace("\n", "\r\n")), [x.replace(b"\n", b"\r\n") for x in plain])

        def mixed(text):  # 짝수 번째 줄만 CRLF
            return "".join(x.replace("\n", "\r\n") if n % 2 else x for n, x in enumerate(text.splitlines(keepends=True)))
        for rel, raw in zip(self.RELS, go(mixed)):
            left = raw.decode("utf-8").splitlines(keepends=True)
            for x in mixed(lf[rel]).splitlines(keepends=True):
                if not x.startswith(("- 상태:", "- [T-002]", "- 진행 중:", "- 없음")) and x.strip():
                    self.assertIn(re.sub(r"\d+", "0", x), left)


class JobNotUtf8(CardBase):
    def test_changes_nothing(self):
        spoil(self.proj, "docs/STATUS.md")
        before = tree(self.proj)
        code, out, err = run(["job", "구조점검", "시작", "--root", self.proj])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Docket job: docs/STATUS.md 파일이 UTF-8이 아니어서", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(tree(self.proj), before)

class TimeSplit(CardBase):
    """시간 나눔 (conventions §6): 값을 아는 가짜 대화 기록으로 종류, 횟수, 뺀 시간을 본다."""
    TECH = ("# 기술 스택\n\n## 명령\n\n| 할 일 | 명령 |\n| --- | --- |\n| 형식 검사 | `lint .` |\n| 빌드 | `make app` |\n"
            "| 전체 테스트 | `python tools/test.py -j 8` (예: `-j 6`) |\n| 시험 일부 | `python tools/one.py <이름>` |\n| 웹 테스트 / 실행 | `npm test`, `npm run dev` |\n"
            "| 화면 만들기 / 화면 시험 | `sim <폴더>`, `sim --check` |\n| 서버 시험 | `python -m pytest tests` |\n| 기기 시험 (하나만 할 때는 선택 값) | `dev test` (하나만: `--unit`) |\n")
    REL = "docs/plan/phase-1/T-002.md"
    NOW = datetime(2026, 5, 2, 12, 0)

    def setUp(self):
        super().setUp()
        write(self.proj, {"docs/tech-stack.md": self.TECH, "package.json": '{"scripts": {"test": "vitest run", "dev": "vite"}}'})
        self.conf = os.path.join(self.tmp, "conf")
        env = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.conf, "CLAUDE_CODE_SESSION_ID": ""})
        env.start()
        self.addCleanup(env.stop)
        self.lay = docket_files.open_repo(self.proj, "시험")[1]
        self.rows, self.at, self.n = [], self.NOW - timedelta(hours=1), 0

    # 대화 만들기: 초를 주면 그만큼 지난 뒤의 줄이다
    def put(self, seconds, kind, content, **more):
        self.at += timedelta(seconds=seconds)
        self.rows.append({"type": kind, "timestamp": self.at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "message": {"content": content}, **more})

    def use(self, think, took, name="Bash", said="ok", **given):
        """think초 생각하고 도구를 써서 took초 뒤에 답을 받음. 도구의 ID를 돌려준다."""
        self.n += 1
        self.put(think, "assistant", [{"type": "tool_use", "id": f"u{self.n}", "name": name, "input": given}])
        self.put(took, "user", [{"type": "tool_result", "tool_use_id": f"u{self.n}", "content": said}])
        return f"u{self.n}"

    def told(self, seconds, task):
        self.put(seconds, "user", f"<task-notification>\n<task-id>{task}</task-id>\n</task-notification>", promptSource="system", origin={"kind": "task-notification"})

    def save(self, name="a"):
        folder = os.path.join(self.conf, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(self.proj)))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name + ".jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in self.rows)

    def finish(self, text=None, new="완료", hours=1):
        """(걸린 시간, 시간 나눔, 알린 것, 카드의 글)"""
        began = (self.NOW - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        text = text or card("T-002", "할 일", "진행").replace("- 상태: 진행\n", f"- 상태: 진행\n- 시작: {began}\n")
        text, _, notes = docket_time.stamp_card(text, "진행", new, self.proj, self.lay, "T-002", self.NOW)
        return docket_format.card_field(text, "걸린 시간"), docket_format.card_field(text, "시간 나눔"), notes, text

    def test_kinds(self):
        self.put(0, "user", "T-002 해줘")
        self.use(60, 300, command="cd x && python tools/test.py -j 4 2>&1 | tail -3", timeout=600000)
        self.use(60, 60, command="python tools/test.py Cards")
        self.use(0, 60, command="python tools/one.py Cards")
        self.use(60, 120, command="make app")
        self.use(0, 60, command="lint .")
        self.use(60, 0, "Agent", "Async agent launched successfully.\nagentId: a1 (internal)", subagent_type="docket:code-reviewer", run_in_background=True)
        self.put(60, "assistant", "기다립니다")
        self.put(240, "user", '<agent-message from="a1">\n지적 없음', isMeta=True, promptSource="system", origin={"kind": "peer"})
        self.use(60, 300, command="python tools/test.py -j 8")
        self.put(60, "assistant", "끝")
        self.save()
        spent, split, notes, text = self.finish()
        self.assertEqual(spent, "26분 (답 기다림 34분 제외)")
        self.assertEqual(split, "전체 시험 10분(2번), 일부 시험 2분(2번), 빌드 2분, 리뷰 4분, 그 밖의 명령 1분, 생각하고 쓰기 7분")
        self.assertEqual(notes, ["전체 시험 한 번에 가장 오래 걸린 시간: 5분"])
        self.assertNotIn("test.py", text.split("- 종류")[0])

    def test_waiting_for_background(self):
        """뒤에서 돌린 시험을 기다린 시간은 그 시험의 시간이고, 겹친 시간은 한 번만 센다."""
        self.put(0, "user", "T-002 해줘")
        self.use(0, 0, said="Command running in background with ID: b1. Output is", command="python tools/test.py -j 8", run_in_background=True)
        self.use(60, 120, command="make app")  # 시험과 겹침
        self.use(0, 180, command="while ! grep -q done b1.output; do sleep 5; done")
        self.told(0, "b1")
        self.use(0, 300, command="for i in 1 2; do sleep 60; done")  # 무엇을 기다리는지 모름
        self.save()
        spent, split, notes, _ = self.finish()
        self.assertEqual(split, "전체 시험 3분(1번), 빌드 2분, 생각하고 쓰기 1분, 기다림 5분")
        self.assertEqual(notes, ["전체 시험 한 번에 가장 오래 걸린 시간: 6분"])

    def test_notice_while_working(self):
        """일하는 도중에 온 알림(attachment)으로도 뒤에서 돌던 시험이 끝난 때를 안다."""
        self.put(0, "user", "T-002 해줘")
        self.use(0, 0, said="Command running in background with ID: b1. Output is", command="python tools/test.py", run_in_background=True)
        self.put(120, "attachment", "", attachment={"type": "queued_command", "prompt": "<task-notification>\n<task-id>b1</task-id>"})
        self.use(60, 60, command="make app")
        self.save()
        self.assertEqual(self.finish()[1:3], ("전체 시험 0분(1번), 빌드 1분, 생각하고 쓰기 3분", ["전체 시험 한 번에 가장 오래 걸린 시간: 2분"]))

    def test_scripts(self):
        """스크립트를 부르면 그 안의 명령으로 가린다: 대화에서 만든 것, 고친 것, 지금 있는 파일."""
        write(self.proj, {"run.py": "import subprocess, sys\n# make app\nsubprocess.run([sys.executable, 'tools/test.py', '-j', '2'])\n",
                          "edit.py": "text = 'python tools/test.py'\nprint(text)\n"})
        self.put(0, "user", "T-002 해줘")
        self.use(0, 60, command="cat > /tmp/a.sh <<'E'\npython tools/test.py One\nE\nbash /tmp/a.sh")
        self.use(0, 60, command='powershell.exe -NoProfile -File "$(cygpath -w /tmp/a.sh)" | tail -2')
        self.use(0, 0, "Write", file_path="C:\\x\\b.ps1", content='cmd /c "make app > out.txt 2>&1"')
        self.use(0, 60, "PowerShell", command="& C:\\x\\b.ps1")
        self.use(0, 0, "Edit", file_path="C:\\x\\b.ps1", old_string="make app", new_string="lint .")
        self.use(0, 60, "PowerShell", command="& C:\\x\\b.ps1")
        self.use(0, 60, command="python run.py")
        self.use(0, 60, command="python edit.py")
        self.save()
        _, split, notes, _ = self.finish()
        self.assertEqual(split, "전체 시험 1분(1번), 일부 시험 2분(2번), 빌드 1분, 그 밖의 명령 2분")

    def test_same_command(self):
        self.put(0, "user", "T-002 해줘")
        for _ in range(3):
            self.use(0, 60, command="python tools/test.py Cards")
        self.save()
        self.assertEqual(self.finish()[2], ["같은 시험 명령을 가장 많이 되풀이한 횟수: 3번"])

    def test_asleep(self):
        """명령의 시간 제한을 훨씬 넘긴 구간은 제한까지만 세고, 뺀 만큼을 알린다."""
        self.at = self.NOW - timedelta(hours=9)
        self.put(0, "user", "T-002 해줘")
        self.use(60, 8 * 3600, command="make app", timeout=600000)
        self.save()
        spent, split, _, _ = self.finish(hours=9)
        self.assertEqual(spent, "11분 (답 기다림 59분, 잠든 시간 7시간 50분 제외)")
        self.assertEqual(split, "빌드 10분, 생각하고 쓰기 1분")

    def test_stopped_and_resumed(self):
        """막힌 동안은 빼고, 그 구간을 카드에 적는다. 나눔은 앞에 적은 것에 더한다."""
        self.put(0, "user", "T-002 해줘")
        self.use(0, 600, command="make app")
        self.save()
        _, _, _, text = self.finish(new="막힘")
        self.assertIn("- 멈춘 때: 2026-05-02 12:00\n- 걸린 시간: 10분", text)
        text, _, _ = docket_time.stamp_card(text, "막힘", "진행", self.proj, self.lay, "T-002", self.NOW + timedelta(hours=2))
        self.assertIn("- 쉰 때: 2026-05-02 12:00 ~ 2026-05-02 14:00", text)
        self.assertNotIn("멈춘 때", text)
        self.at = self.NOW + timedelta(minutes=30)  # 막힌 동안 다른 카드를 함
        self.use(0, 1200, command="make app")
        self.at = self.NOW + timedelta(hours=2)
        self.put(0, "user", "계속")
        self.use(300, 300, command="python tools/test.py")
        self.save()
        text, _, _ = docket_time.stamp_card(text, "진행", "완료", self.proj, self.lay, "T-002", self.at)
        self.assertEqual(docket_format.card_field(text, "걸린 시간"), "20분 (답 기다림 50분 제외)")
        self.assertEqual(docket_format.card_field(text, "시간 나눔"), "전체 시험 5분(1번), 빌드 10분, 생각하고 쓰기 5분")
        write(self.proj, {self.REL: text, "docs/plan/phase-1.md": self.read("docs/plan/phase-1.md").replace("추가 — 대기", "추가 — 완료")})
        before = tree(self.proj)
        code, out, err = run(["time", "1", "--root", self.proj])
        self.assertEqual((code, tree(self.proj)), (0, before), err)
        self.assertIn("phase-1 — 카드 1개, 걸린 시간 20분", out)
        self.assertNotIn("다시 잰 카드", out)

    def test_report_again(self):
        """나눔이 적히지 않은 카드는 대화 기록으로 다시 재고, 그사이에 한 다른 카드의 시간은 뺀다."""
        day = self.NOW.strftime("%Y-%m-%d ")
        lines = lambda a, b: f"- 상태: 완료\n- 시작: {day}{a}\n- 끝: {day}{b}\n- 걸린 시간: 1분\n"
        write(self.proj, {self.REL: card("T-002", "할 일", "완료").replace("- 상태: 완료\n", lines("11:00", "11:59")),
                          "docs/plan/phase-1/T-003.md": card("T-003", "지우기", "완료").replace("- 상태: 완료\n", lines("11:20", "11:29"))})
        self.put(0, "user", "T-002와 T-003 해줘")
        for minute, took in ((5, 300), (20, 300), (40, 600)):
            self.at = self.NOW - timedelta(minutes=60 - minute)
            self.put(0, "user", "계속")
            self.use(0, took, command="python tools/test.py -j 2")
        self.save()
        code, out, err = run(["time", "--root", self.proj])
        self.assertEqual(code, 0, err)
        self.assertIn("카드 2개, 걸린 시간 20분\n- 전체 시험 20분(3번), 100%\n- 오래 걸린 카드: T-002 15분, T-003 5분\n- 시험 명령: 20분, 3번 — python tools/test.py -j 2", out.replace("\r\n", "\n"))
        self.assertIn("다시 잰 카드: T-002, T-003", out)
        self.assertEqual(run(["time", "9", "--root", self.proj])[0], 1)
        self.assertEqual(run(["time", "1", "2", "--root", self.proj])[0], 2)

    def test_no_transcript(self):
        """대화 기록이 없거나 읽지 못하면 알리고, 상태는 바꾼다."""
        self.assertEqual(self.finish()[:3], ("1시간 (답 기다림 포함)", None, ["대화 기록을 찾지 못해 시간을 나누지 못함"]))
        self.save()
        os.makedirs(os.path.join(self.conf, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(self.proj)), "b.jsonl"))  # 열 수 없는 기록
        self.assertEqual(self.finish()[2], ["대화 기록 1개를 읽지 못해 시간을 나누지 못함"])
        code, out, err = self.card_cmd("T-002", "진행")
        self.assertEqual((code, self.card_cmd("T-002", "완료")[0]), (0, 0), err)

    def test_special_job(self):
        self.assertEqual(run(["job", "구조점검", "시작", "--root", self.proj])[0], 0)
        self.at = datetime.now() - timedelta(minutes=40)
        for state in ("시작", "끝", "시작"):  # 마지막 끝 뒤의 시작부터 센다
            self.use(0, 0, command=f'sh "x/docket.sh" job 구조점검 {state}')
            self.use(0, 300, command="make app")
        self.put(300, "user", "답")
        self.save()
        code, out, err = run(["time", "구조점검", "--root", self.proj])
        self.assertEqual(code, 0, err)
        self.assertRegex(out, r"^- 걸린 시간: 5분 \(답 기다림 (24|25|26)분 제외\)\r?\n- 시간 나눔: 빌드 5분\r?\n$")
        self.assertEqual(run(["time", "문서개정", "--root", self.proj])[0], 1)
        shutil.rmtree(self.conf)
        code, out, err = run(["time", "구조점검", "--root", self.proj])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("시작한 때를 찾지 못해", err)

    def test_special_job_marks(self):
        """함께 부른 끝, 거절된 시작, 다른 저장소의 시작, 끝 없이 지워진 문서 개정은 시작한 때를 바꾸지 않는다."""
        job = 'sh "x/docket.sh" job 문서개정 '
        self.assertEqual(run(["job", "문서개정", "시작", "--root", self.proj])[0], 0)
        self.at = datetime.now() - timedelta(minutes=50)
        self.use(0, 0, command=job + '시작 "T-002 전"')
        self.use(0, 300, command="sh x/docket.sh card T-002 진행")
        self.use(0, 0, command=job + "시작", said="Docket job: 구조 점검이(가) 진행 중이라 시작하지 않았습니다.")
        self.use(0, 300, command=job + "시작 --root /other")
        self.use(0, 0, command=job + "시작")
        self.use(0, 600, command="make app")
        self.use(0, 0, command=job + "끝")
        self.put(1200, "user", "답")
        self.save()
        code, out, err = run(["time", "문서개정", "--root", self.proj])
        self.assertEqual(code, 0, err)
        self.assertIn("- 걸린 시간: 10분 (", out)

    def test_odd_rows(self):
        """JSON은 맞지만 모양이 낯선 줄은 건너뛰고, 그렇다고 알린다."""
        self.put(0, "user", "T-002 해줘")
        for odd in ({"message": "글"}, {"origin": "human"}, {"message": {"content": [{"type": "tool_result", "tool_use_id": ["a"], "content": 3}]}},
                    {"message": {"content": [{"type": "tool_use", "id": {}, "name": 3, "input": "x"}]}}):
            self.put(0, "user", "글", **odd)
        self.use(0, 0, said=3, command="sh a.sh", cwd=7)
        self.rows[-2]["cwd"] = 7
        self.rows.append({"type": "attachment", "timestamp": self.rows[-1]["timestamp"], "attachment": {"type": "queued_command", "prompt": ["x"]}})
        self.use(0, 300, command="make app")
        self.save()
        spent, split, notes, text = self.finish()
        self.assertIn("빌드 5분", split)
        self.assertIn("- 상태: 진행", text)
        self.assertEqual(notes, ["대화 기록 1개를 읽지 못해 빠진 시간이 있을 수 있음"])

    def test_no_command_table(self):
        write(self.proj, {"docs/tech-stack.md": "# 기술 스택\n"})
        self.put(0, "user", "T-002 해줘")
        self.use(0, 300, command="python tools/test.py")
        self.save()
        _, split, notes, _ = self.finish()
        self.assertEqual((split, len(notes)), ("그 밖의 명령 5분", 1))
        self.assertIn("명령 표에서 시험과 빌드 명령을 찾지 못해", notes[0])

    def test_old_cards(self):
        """시간을 나누지 않던 때의 카드: 적힌 시간은 빠지지 않고, 막힌 카드를 지금까지 일한 것으로 보지 않는다."""
        day = self.NOW.strftime("%Y-%m-%d ")
        write(self.proj, {self.REL: card("T-002", "할 일", "완료").replace("- 상태: 완료\n", f"- 상태: 완료\n- 시작: {day}11:00\n- 끝: {day}11:59\n- 걸린 시간: 50분\n"),
                          "docs/plan/phase-1/T-003.md": card("T-003", "지우기", "막힘(이유)").replace("막힘(이유)\n", f"막힘(이유)\n- 시작: {day}11:30\n- 걸린 시간: 20분\n")})
        self.put(0, "user", "T-002와 T-003 해줘")
        self.use(0, 300, command="make app")
        self.at = self.NOW + timedelta(hours=1)
        self.use(0, 600, command="make app")
        self.save()
        code, out, err = run(["time", "--root", self.proj])
        self.assertEqual(code, 0, err)
        self.assertIn("걸린 시간 1시간 10분\n- 알 수 없음 1시간 5분, 92%\n- 빌드 5분, 7%\n- 오래 걸린 카드: T-002 50분, T-003 20분\n", out.replace("\r\n", "\n"))

    def test_script_of_other_folder(self):
        write(self.proj, {"b/run.sh": "python tools/test.py\n"})
        scripts = docket_time.Scripts(self.proj)
        scripts.learn("Write", {"file_path": "/x/a/run.sh", "content": "make app"})
        for path, want in (("b/run.sh", "python tools/test.py\n"), ("a/run.sh", "make app"), ("$S/run.sh", "make app")):
            self.assertEqual(scripts.read(path, None), want)

    def test_command_table(self):
        rules, scripts = docket_time.command_rules(self.TECH, docket_time.npm_scripts(self.proj)), docket_time.Scripts(self.proj)
        full, part, build = docket_time.FULL, docket_time.PART, docket_time.BUILD
        for text, want in (("npm test", full), ("npm run test -- --maxWorkers 3", full), ("npx vitest run", full), ("npx vitest run src/a.test.ts", part),
                           ("vitest run --project unit", part), ("npm run dev", None), ("python -m pytest tests/a.py -q", part), ("pytest tests -q", full), ("make app --help", None), ("npm test -- --runInBand src/a.test.ts", part), ("npx vitest run --coverage", full),
                           ("npm test -- --config x/a.ts", full), ("python tools/test.py --failfast Cards", part), ("sim --check", full), ("sim app", None), ("dev test", full),
                           ("dev test --unit", part), ("dev test --build-only", build), ("py -3 C:\\p\\tools\\test.py -j 2", full), ("timeout 60 ./tools/test.py", None),
                           ("echo python tools/test.py", None), ("grep x tools/test.py", None), ("git commit -m 'python tools/test.py'", None),
                           ("cat > note.md <<'E'\npython tools/test.py\nE", None), ("X=1 python -X utf8 tools/test.py > out.txt 2>&1 &", full),
                           ("make app; python tools/test.py One", part), ("for i in 1 2; do python tools/test.py; done", full), ("python 'tools/test.py", full)):
            with self.subTest(text):
                self.assertEqual(docket_time.command_kind(text, rules, scripts, self.proj)[0], want)
        rules = docket_time.command_rules("| 할 일 | 명령 |\n| --- | --- |\n| 테스트 | `pytest -q \\| tee log` |\n| 빌드 | `make app` |\n", {})
        self.assertEqual([docket_time.command_kind(t, rules, scripts, self.proj)[0] for t in ("pytest -q | tee log", "make app | tee log")], [full, build])


class JobCommand(CardBase):
    """docket.sh job: 특수 작업을 STATUS 진행 중 줄에 적고 지운다."""

    def job(self, *args):
        return run(["job", *args, "--root", self.proj])

    def running(self):
        return next(x for x in self.read("docs/STATUS.md").splitlines() if x.startswith("- 진행 중:"))

    def test_start_and_end(self):
        before = self.read("docs/STATUS.md")
        for kind, target, want in (("문서개정", "T-002 전", "문서 개정 (T-002 전)"), ("구조점검", "", "구조 점검"), ("묶음 검증", "B1 (급함)", "묶음 검증 (B1 급함)"),
                                   ("단계정리", "단계 4", "단계 정리 (단계 4)")):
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
        self.job("묶음검증", "끝")
        self.job("단계정리", "시작", "단계 4")
        code, _, err = self.job("문서개정", "시작", "고칠 문서")
        self.assertEqual(code, 3)
        self.assertIn("단계 정리 (단계 4)", err)
        self.assertEqual(self.running(), "- 진행 중: 단계 정리 (단계 4)")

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

    def test_read_only(self):
        p, before = os.path.join(self.proj, "docs", "STATUS.md"), tree(self.proj)
        os.chmod(p, stat.S_IREAD)
        try:
            code, out, err = self.job("구조점검", "시작")
        finally:
            os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err.replace("\r\n", "\n"), "Docket job: docs/STATUS.md 파일에 쓸 수 없어 멈췄습니다 (읽기 전용). 아무것도 바꾸지 않았습니다.\n")
        self.assertEqual(tree(self.proj), before)

    def test_line_ends(self):
        p = os.path.join(self.proj, "docs", "STATUS.md")
        old = self.read("docs/STATUS.md").replace("\n", "\r\n").encode("utf-8")
        with open(p, "wb") as f:
            f.write(old)
        self.assertEqual(self.job("구조점검", "시작")[0], 0)
        with open(p, "rb") as f:
            self.assertEqual(f.read(), old.replace("진행 중: 없음".encode("utf-8"), "진행 중: 구조 점검".encode("utf-8")))

    def test_bad_input(self):
        self.assertEqual(self.job("청소", "시작")[0], 2)
        self.assertEqual(self.job("문서개정")[0], 2)
        write(self.proj, {"docs/STATUS.md": "# 현황\n"})
        self.assertEqual(self.job("문서개정", "시작")[0], 1)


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

    def test_flow(self):
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)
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
        code, out, _ = run(["precheck", self.proj])
        self.assertEqual(code, 0, out)

    def test_limit_and_phase_end_hint(self):
        write(self.proj, {"docs/.docket.json": json.dumps({"docket": "1", "paths": {}, "taskPrefix": "T-", "limits": {"pendingVerify": 2}})})
        self.card_cmd("T-002", "검증대기")
        self.card_cmd("T-003", "검증대기")
        code, out, _ = self.card_cmd("T-004", "검증대기")
        self.assertIn("검증대기 카드가 3개 (기준 2)", out)
        self.assertIn("작업 끝 → /docket:verify (검증대기 3개) 뒤 /docket:phase-end", self.read("docs/STATUS.md"))

    def test_limit_values(self):
        """숫자로 읽을 수 없으면 알리고 5로, 글자로 적은 숫자는 그 숫자로 읽는다."""
        write(self.proj, {f"docs/plan/phase-1/T-00{n}.md": card(f"T-00{n}", "쌓임", "검증대기") for n in (1, 2, 3)})
        write(self.proj, {"docs/plan/phase-1.md": self.read("docs/plan/phase-1.md") + "- [T-005](phase-1/T-005.md) 더 — 대기\n"})
        for value, limit in (("많이", 5), (None, 5), ("4", 4), (4, 4), (4.5, 4), (0, 0)):
            with self.subTest(value):
                write(self.proj, {"docs/.docket.json": json.dumps({"docket": "1", "limits": {"pendingVerify": value}}),
                                  "docs/plan/phase-1/T-004.md": card("T-004", "저장"), "docs/plan/phase-1/T-005.md": card("T-005", "더")})
                code, out, err = self.card_cmd("T-004", "검증대기")
                self.assertEqual(code, 0, err)
                self.assertEqual("검증대기 카드가 4개" in out, limit <= 4)
                self.assertEqual("limits.pendingVerify: 숫자가 아님" in err, limit == 5)
                self.assertIn(f"검증대기 카드가 5개 (기준 {limit})", self.card_cmd("T-005", "검증대기")[1])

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


class CardReading(CardBase):
    """card가 카드 필드, 목록 줄, 묶음 줄, 코드 블록을 읽는 방식. precheck 쪽은 test_docs.py의 PrecheckReading."""
    PHASE = "docs/plan/phase-1.md"

    def put_lines(self, *lines):
        """카드 네 개가 있는 목록 뒤에 줄을 더한다."""
        write(self.proj, {self.PHASE: self.read(self.PHASE) + "".join(x + "\n" for x in lines)})

    def test_state_word_and_rest_of_line(self):
        """상태는 첫 낱말만 읽고, 목록 줄에서는 상태 낱말만 바꾼다."""
        text = self.read(self.PHASE).replace("뼈대 — 완료", "뼈대 — 완료, [일지](../log/2026-12.md)")
        write(self.proj, {self.PHASE: text, "docs/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료 (메모)")})
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-002 할 일 — 추가 (/docket:next)", self.read("docs/STATUS.md"))  # 선행 T-001을 완료로 읽음
        self.assertEqual(self.card_cmd("T-001", "대기")[0], 0)  # 목록 줄의 뒷말은 그대로
        self.assertIn("- [T-001](phase-1/T-001.md) 뼈대 — 대기, [일지](../log/2026-12.md)\n", self.read(self.PHASE))

    def test_waiting_card_with_note(self):
        write(self.proj, {"docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가", "대기 (메모)")})
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-002 할 일 — 추가 (/docket:next)", self.read("docs/STATUS.md"))

    def test_repeated_field_uses_first(self):
        """같은 필드가 두 번 있으면 첫 줄을 쓴다 (precheck도 같고, 중복을 알린다)."""
        write(self.proj, {"docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가") + "- 상태: 완료\n"})
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-002 할 일 — 추가 (/docket:next)", self.read("docs/STATUS.md"))

    def test_code_block_in_status_and_old_form(self):
        """코드 블록 안의 고칠 문서 줄은 시작을 막지 않고, 옛 형식 예시는 선행 작업을 막지 않는다."""
        write(self.proj, {"docs/STATUS.md": self.read("docs/STATUS.md") + "\n## 고칠 문서\n\n```\n- a.md: 예시 — R-1, T-002 전에: 틀어짐\n```\n",
                          "docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업: T-020, T-021\n"})
        self.put_lines("", "```", "### T-020 예시", "- [ ] **T-021 예시**", "```")
        self.assertEqual(self.card_cmd("T-002", "진행")[0], 0)
        self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-003 지우기 (/docket:next)", self.read("docs/STATUS.md"))

    def test_time_lines(self):
        """시작을 적지 않은 카드는 시각을 적지 않고, 끝낸 카드를 다시 시작하면 끝을 지운다."""
        rel = "docs/plan/phase-1/T-002.md"
        write(self.proj, {rel: card("T-002", "할 일 — 추가", "진행")})
        self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
        self.assertNotIn("- 끝:", self.read(rel))
        for state in ("진행", "완료", "진행"):
            self.assertEqual(self.card_cmd("T-002", state)[0], 0)
        self.assertNotIn("- 끝:", self.read(rel))
        self.assertIn("- 다시 시작:", self.read(rel))

    def test_inline_code(self):
        """줄 안의 코드 표시는 그대로 읽고, 한 줄로 여닫은 ``` 뒤는 본문으로 본다."""
        write(self.proj, {"docs/plan/phase-1/T-009.md": card("T-009", "예시")})
        self.put_lines("- 묶음 B1 (T-004): `make all` — 대기", "", "```x```", "- [T-009](phase-1/T-009.md) 예시 — 대기")
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 묶음 B1 (T-004): `make all` — 완료", self.read(self.PHASE))
        self.assertEqual(self.card_cmd("T-009", "진행")[0], 0)

    def test_unknown_list_state(self):
        """상태가 없는 목록 줄의 이름을 상태로 읽고 덮어쓰지 않는다."""
        write(self.proj, {"docs/plan/phase-1/T-005.md": card("T-005", "찾기—지우기")})
        self.put_lines("- [T-005](phase-1/T-005.md) 찾기—지우기")
        code, _, err = self.card_cmd("T-005", "진행")
        self.assertEqual(code, 1)
        self.assertIn("상태 '지우기'를 알 수 없어", err)
        self.assertIn("- [T-005](phase-1/T-005.md) 찾기—지우기\n", self.read(self.PHASE))
        self.assertIn("- 상태: 대기", self.read("docs/plan/phase-1/T-005.md"))

    def test_space_before_colon(self):
        """`- 상태 : 대기`는 필드로 읽지 않는다 (고쳐 쓰지 못한 채 바꿨다고 알리지 않게)."""
        write(self.proj, {"docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가").replace("- 상태:", "- 상태 :")})
        code, _, err = self.card_cmd("T-002", "진행")
        self.assertEqual(code, 1)
        self.assertIn("'- 상태:' 줄이 없습니다", err)
        self.assertIn("— 추가 — 대기", self.read(self.PHASE))

    def test_code_block_is_not_a_list(self):
        write(self.proj, {"docs/plan/phase-1/T-009.md": card("T-009", "예시")})
        self.put_lines("", "```", "- [T-009](phase-1/T-009.md) 예시 — 대기", "- 묶음 B1 (T-004): 빌드 — 대기", "```")
        self.assertEqual(self.card_cmd("T-009", "진행")[0], 1)
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 묶음 B1 (T-004): 빌드 — 대기", self.read(self.PHASE))

    def test_unclosed_code_block(self):
        """닫지 않은 코드 블록 뒤는 모두 코드로 본다. 안에 있는 ```py나 더 짧은 ```는 블록을 닫지 않는다."""
        write(self.proj, {"docs/plan/phase-1/T-009.md": card("T-009", "예시")})
        text = self.read(self.PHASE)
        for fence in (["```", "```py"], ["````", "```"]):
            with self.subTest(fence):
                write(self.proj, {self.PHASE: text})
                self.put_lines("", *fence, "- [T-009](phase-1/T-009.md) 예시 — 대기")
                self.assertEqual(self.card_cmd("T-009", "진행")[0], 1)

    def test_multiline_prerequisite(self):
        """아래 줄에 적은 선행 작업이 끝나기 전에는 다음 작업으로 고르지 않는다."""
        write(self.proj, {"docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업:\n  - T-002\n"})
        self.assertEqual(self.card_cmd("T-002", "막힘", "이유")[0], 0)
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 다음 작업: 없음 — 남은 대기 카드 1개", self.read("docs/STATUS.md"))
        self.assertEqual(self.card_cmd("T-002", "완료")[0], 0)
        self.assertIn("- 다음 작업: T-003 지우기 (/docket:next)", self.read("docs/STATUS.md"))

    def test_no_space_before_dash(self):
        """`—` 앞에 공백이 없는 목록 줄과 묶음 줄도 찾아 상태를 바꾼다."""
        write(self.proj, {"docs/plan/phase-1/T-005.md": card("T-005", "찾기")})
        self.put_lines("- [T-005](phase-1/T-005.md) 찾기— 대기", "- 묶음 B1 (T-004): 빌드— 대기")
        self.assertEqual(self.card_cmd("T-005", "진행")[0], 0)
        self.assertIn("- [T-005](phase-1/T-005.md) 찾기— 진행\n", self.read(self.PHASE))
        self.assertEqual(self.card_cmd("T-004", "완료")[0], 0)
        self.assertIn("- 묶음 B1 (T-004): 빌드— 완료", self.read(self.PHASE))


if __name__ == "__main__":
    unittest.main()
