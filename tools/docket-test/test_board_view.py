"""보드 화면 도구(board_view.py) 시험: 실제 보드를 브라우저에 그린다. test_hooks.py가 함께 돌린다."""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import board_view
from base import BoardFiles, HERE, board_page
from docket_shot import find_browser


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
