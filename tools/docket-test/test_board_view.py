"""보드 화면 도구(board_view.py) 시험: 실제 보드를 브라우저에 그린다. test_hooks.py가 함께 돌린다."""
import json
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


LONG = "# 긴 글\n\n" + "".join(f"## 절 {n}\n\n" + "글이 이어진다. " * 60 + "[링크](other.md)" + "\n\n" for n in range(1, 21)) + "[다른 글](other.md)\n"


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

    def probe(self, js, size=(1280, 800), tab="", board=None):
        """보드를 열고 탭을 고른 뒤 js를 돌린 값. js는 비동기 함수의 본문이고 press(누르기), still(화면이 멈출 때까지), resize(창 크기)를 쓴다."""
        helpers = """const $ = s => document.querySelector(s), box = s => (typeof s === "string" ? $(s) : s).getBoundingClientRect(), go = async y => { scrollTo(0, y); await still(); };
            const lid = () => Math.round(box("#tabs").bottom + 10), floor = () => Math.round($("#cmd").hidden ? innerHeight : box("#cmd").top), pinned = () => getComputedStyle($("#mini")).visibility === "visible";
            """
        seen = board_view.show(find_browser(), board or self.BOARD, board_view.read_repo(self.repo), {"kind": "shot", "tab": tab, "card": "", "presses": [], "probe": helpers + js}, size)
        self.assertEqual((seen["errors"], seen["bad"]), ([], ""))
        return seen["probe"]

    SIZES = (1280, 800), (1280, 600), (900, 700), (860, 900), (700, 700), (600, 900), (600, 600)

    def each_size(self, js):
        """창 크기마다 js를 돌린 값 [(크기, 값)]. 브라우저는 한 번만 켠다."""
        got = self.probe("const all = []; for (const [w, h] of %s) { await resize(w, h); all.push([innerWidth, innerHeight, await (async () => {%s})()]); } return all;" % (json.dumps(self.SIZES), js))
        self.assertEqual([(w, h) for w, h, _ in got], list(self.SIZES))
        return [((w, h), v) for w, h, v in got]

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_top_stays(self):
        """내용을 내리면 한 줄 요약과 탭이 위에 남고, 나타날 때 내용이 밀리지 않으며, 맨 위로 올리면 전의 모습이다."""
        self.files("repo", {"docs/spec/long.md": LONG, "docs/feedback/FB-001.md": "# 의견\n\n- 상태: 처리됨\n"})
        for size, got in self.each_size("""const out = {}; $("#view").style.minHeight = "3000px"; // 짧은 탭도 내려 볼 수 있게
                    for (const b of [...document.querySelectorAll("#tabs [data-tab]")]) { const k = b.dataset.tab; await press($("#tab-" + k)); await go(0); const first = [pinned()], y = box("#work").top, t = box("#tabs").top; await go(1200);
                      out[k] = [...first, pinned(), box("#mini").top, box("#tabs").top, Math.round(y - box("#work").top), lid() < innerHeight / 4, document.elementFromPoint(box("#tab-" + k).left + 5, box("#tab-" + k).top + 9)?.id === "tab-" + k]; await go(box("#edge").top + scrollY - 20); out[k].push(pinned(), box("#mini").top, box("#tabs").top); await go(0); out[k].push(pinned(), box("#tabs").top === t); }
                    return out;"""):
            with self.subTest(size):
                self.assertEqual(len(got), 7, got)
                for tab, v in got.items():
                    self.assertEqual(v, [False, True, 0, 54, 1200, True, True, True, 0, 54, False, True], tab)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_nothing_hides_under_top(self):
        """단계 목록, 문서의 제목 줄과 목차, 옮겨 간 제목, 키보드 초점이 고정된 부분에 가려지지 않는다."""
        self.files("repo", {"docs/spec/long.md": LONG, "docs/spec/other.md": "# 다른 글\n", "docs/plan/roadmap.md": Path(self.repo, "docs/plan/roadmap.md").read_text(encoding="utf-8") + "".join(f"| {n} | 나중 {n}: 한다 | 보인다 | 없음 | 대기 |\n" for n in range(4, 24))})
        for size, got in self.each_size("""const out = {}; await press($("#tab-board")); await go(1e6); const on = pinned(), r = box("#rail"); out.rail = !on || innerWidth <= 1100 || r.top >= lid() && r.bottom <= floor();
                    await go(1e6); const cards = [...document.querySelectorAll("#view .card")], hid = []; for (const c of [...cards].reverse().concat(cards)) { c.focus(); await still(); const b = box(c); if (b.top < lid() - 1 && pinned() || b.bottom > floor() + 1) hid.push([c.dataset.card, b.top, b.bottom]); } out.focus = [cards.length > 5, hid];
                    const over = (l, top) => l.filter(([b, x]) => x.top < top() - 1 || x.bottom > floor() + 1).map(([b, x]) => [b.textContent.slice(0, 12), x.top, x.bottom]), walk = async l => { const out = []; for (const b of l) { b.focus(); await still(); out.push([b, box(b)]); } return out; };
                    await go(0); const rb = [...document.querySelectorAll("#rail button")]; out.railFocus = [rb.length > 20, over(await walk(rb), () => pinned() ? lid() : 0)];
                    await go(300); out.railBack = over(await walk([...rb].reverse()), () => pinned() ? lid() : 0);
                    await press($("#tab-docs")); await press($('#rail [data-doc$="long.md"]')); await go(1500); out.bar = [pinned(), Math.round(box(".dbar").top) - lid()];
                    await press($("#toc summary")); out.toc = box("#toc>div").bottom <= floor(); await press([...document.querySelectorAll("#toc [data-at]")].at(-5)); await still();
                    await go(1e6); const links = [...document.querySelectorAll(".dtx .lnk")].reverse(); out.links = [links.length > 10, over(await walk(links), () => box(".dbar").bottom)]; await press($("#toc summary")); await press([...document.querySelectorAll("#toc [data-at]")].at(-5)); await still(); const h = document.querySelectorAll(".dtx h2"), t = h[h.length - 5]; out.head = [box(t).top >= box(".dbar").bottom, box(t).bottom <= floor()]; return out;"""):
            with self.subTest(size):
                self.assertEqual(got, {"rail": True, "focus": [True, []], "bar": [True, 0], "toc": True, "railFocus": [True, []], "railBack": [], "links": [True, []], "head": [True, True]})

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_back_to_place(self):
        """문서를 열면 탭 줄 바로 아래에서 시작하고, `뒤로`는 읽던 자리로 돌아간다. 탭만 바꾸면 내린 자리를 지킨다."""
        self.files("repo", {"docs/spec/long.md": LONG, "docs/spec/other.md": LONG.replace("# 긴 글", "# 다른 글").replace("[다른 글](other.md)", "끝")})
        got = self.probe("""const out = {}; await press($("#tab-docs")); await press($('#rail [data-doc$="long.md"]')); await go(900); const y = scrollY;
            await press([...document.querySelectorAll(".dtx .lnk")].at(-1)); await still(); out.start = [$(".dbar b").textContent, pinned(), box("#doc").top - lid() < 20 && box("#doc").top >= lid()];
            await press($("#dback")); await still(); out.back = [$(".dbar b").textContent, scrollY - y];
            await press($('#rail [data-doc$="other.md"]')); await still(); out.next = [$(".dbar b").textContent, box("#doc").top >= lid()]; await press($("#tab-board")); $("#view").style.minHeight = "2000px"; await go(300); const was = scrollY; await press($("#tab-list")); await still(); out.tab = [was, pinned(), scrollY]; return out;""", (1280, 600))
        self.assertEqual((got["start"], got["back"]), (["다른 글", True, True], ["긴 글", 0]))
        self.assertEqual(got["next"], ["다른 글", True])  # `뒤로`의 자리가 다음에 여는 문서에 남지 않는다
        self.assertEqual(got["tab"], [300, True, 300])

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_terminal_fits(self):
        """터미널의 마지막 줄까지 볼 수 있고, 아래 입력 칸은 화면 안에 있다."""
        for size, got in self.each_size("""await press($("#tab-term")); await go(1e6); const t = box("#term"); return [t.bottom <= floor(), t.height >= 320, !pinned() || t.top >= lid(), box("#cmd").bottom <= innerHeight + 1];"""):
            with self.subTest(size):
                self.assertEqual(got, [True] * 4)

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_search_in_narrow(self):
        """좁은 창에서 내리면 찾기 칸은 가려지고 그 자리의 카드를 누를 수 있다. 초점이 가면 다시 보인다."""
        got = self.probe("""await go(700); const q = box("#q"), at = () => document.elementFromPoint(q.left + 20, q.top + 20), see = () => getComputedStyle($("#tools")).opacity; const a = [pinned(), see(), !at().closest("#ctl")]; $("#q").focus({preventScroll: true}); await still(); return [...a, see(), at().id];""", (600, 900))
        self.assertEqual(got, [True, "0", True, "1", "q"])

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_one_line_fits(self):
        """한 줄 요약에서 단계와 작업의 번호가 잘리지 않고, 이름이 길어도 오른쪽 버튼과 겹치지 않는다."""
        for size, got in self.each_size("""await go(900); $("#mname").textContent = "이름이 아주 긴 프로젝트 ".repeat(6); const cut = [...document.querySelectorAll("#minfo .no")].filter(e => box(e).right > box(e.closest(".nm,p")).right + 1 || box(e).right > box("#minfo").right).map(e => e.textContent); const end = box("#mini .acts").left; return [cut, document.querySelectorAll("#minfo .no").length, getComputedStyle($("#minfo")).overflowX === "hidden" && box("#minfo").right <= end && box("#mini .acts").right <= innerWidth];"""):
            with self.subTest(size):
                self.assertEqual(got, [[], 1, True])

    @unittest.skipUnless(find_browser(), "Edge·Chrome·Chromium 없음")
    def test_shot_scrolled(self):
        """--scroll은 내린 모습을 찍는다."""
        for name, more in (("a.png", []), ("b.png", ["--scroll", "600"])):
            code, out, err = self.view("shot", self.repo, name, "--size", "600x700", *more)
            self.assertEqual((code, err), (0, ""), out)
        self.assertNotEqual(*(Path(self.tmp, n).read_bytes() for n in ("a.png", "b.png")))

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
