"""Docket 단계 보관: 끝난 단계 파일과 카드 폴더를 archive/plan/으로 옮기고, 링크와 단계 목록을 맞춘다 (/docket:phase-end가 쓴다).

사용법: sh <plugin>/scripts/docket.sh archive <단계 번호나 트랙 이름> [--root 저장소]            무엇을 바꿀지 보기만 함
        sh <plugin>/scripts/docket.sh archive <단계 번호나 트랙 이름> [--root 저장소] --apply    바꾸고, 옮긴 파일을 git에 올려 둠 (커밋은 하지 않음)

바꾸는 것 (conventions §6, §12):
  단계 파일     목록 줄마다 그 작업의 항목이 든 일지의 링크를 붙이고, 머리말을 `상태: 확정`으로 한 뒤 <archive>/plan/으로 옮긴다
  카드 폴더     통째로 같은 곳으로 옮긴다
  단계 목록     roadmap.md의 그 줄을 `완료`와 새 링크로 바꾼다. 이름 붙은 트랙은 줄이 없어도 된다
  링크          옮긴 문서 안의 상대 링크와, 그것을 가리키던 문서·CLAUDE.md·README.md의 링크
리비전과 변경 이력은 바꾸지 않는다. 옮기기 전에 `rev`로 적는다. 글로 적힌 옛 경로와 코드 안의 경로는 고치지 않고 알려만 준다.
끝나지 않은 작업이 있거나, 작업을 하나도 찾지 못했거나, 옮길 자리에 파일이 있거나, 단계 정리 말고 다른 특수 작업이 진행 중이면 아무것도 바꾸지 않는다.
종료 코드 0 = 됨(이미 보관된 단계 포함), 1 = 지금은 보관할 수 없음(쓰거나 옮기다 실패하면 모두 되돌린다), 또는 옮겼지만
git에 올리지 못함(직접 돌릴 명령을 알린다), 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import (  # noqa: E402
    HISTORY_ROW, LINK, RUN, archived_task, card_field, checkbox_task, doc_state, heading_task, join_run, link_path, link_text, list_item, map_links, moved_link, phase_rows,
    plain_lines, split_run, state_word)
from docket_files import CannotWrite, NotUtf8, git, move_files, open_repo, read_text, remove_empty, stop_not_utf8, take_root, top_docs  # noqa: E402

USAGE = "사용법: docket.sh archive <단계 번호나 트랙 이름> [--apply] [--root 폴더]"


def relative(path, doc):
    """doc에서 path로 가는 링크 주소."""
    return link_text(os.path.relpath(path, os.path.dirname(doc) or ".").replace("\\", "/"), "")


def resolved(doc, target):
    """doc의 링크가 가리키는 저장소 기준 경로. 밖의 주소면 None."""
    path = link_path(target)
    return os.path.normpath(os.path.join(os.path.dirname(doc), path)).replace("\\", "/") if path else None


def doc_files(root, lay):
    """문서 폴더의 모든 파일 (저장소 기준 경로)."""
    out = set()
    for d in lay.doc_dirs():
        for dp, _, names in os.walk(os.path.join(root, d)):
            out.update(os.path.relpath(os.path.join(dp, n), root).replace("\\", "/") for n in names)
    return sorted(out)


def find_phase(phases, archived, name):
    """이름에 맞는 (단계 파일들, 보관한 단계 파일들). 둘 중 하나만 찬다.

    파일 이름이나 `phase-<이름>`을 열린 것과 보관한 것에서 먼저 찾고, 번호로 끝나기만 하는 이름(step1, phase-ble-1)은 그다음에 본다."""
    key = re.sub(r"^단계\s*", "", name.strip()).replace("\\", "/").casefold()
    key = key[:-3] if key.endswith(".md") else key
    number = re.compile(r"(?:.*\D)?0*" + str(int(key))) if re.fullmatch(r"[0-9]+", key) else None

    def stem(p):
        return os.path.basename(p)[:-3].casefold()
    exact = (lambda p: p[:-3].casefold() == key, lambda p: stem(p) == key, lambda p: stem(p) == "phase-" + key)
    for tiers in (exact, (lambda p: number and number.fullmatch(stem(p)),)):
        for at, group in enumerate((phases, archived)):
            for fits in tiers:
                hit = [p for p in group if fits(p)]
                if hit:
                    return ([], hit) if at else (hit, [])
    return [], []


def is_named(phase):
    """번호가 아니라 이름이 붙은 트랙인지: phase-ble, phase-v2. phase-2, phase-2-board, step2는 번호가 붙은 단계다."""
    stem = os.path.basename(phase)[:-3]
    return not (re.match(r"phase[-_ ]?\d", stem) or not stem.startswith("phase") and re.search(r"\d$", stem))


def add_command(root, lay, done):
    """보관한 단계 파일 done을 git에 올리는 명령. 이미 올라 있으면 빈 글."""
    folder = lay.card_dir(done)
    gone = [f for f in git(root, "ls-files", "--deleted")[1].splitlines()]
    old = sorted({f for f in gone if os.path.basename(f) == os.path.basename(done)} | {lay.card_dir(lay.phase_of(f)) for f in gone if lay.is_card(f) and os.path.exists(os.path.join(root, folder, os.path.basename(f)))})
    if not old and git(root, "--literal-pathspecs", "ls-files", "--", done)[1].strip():
        return ""
    return "git add -A -- " + " ".join(f'"{p}"' if " " in p else p for p in [*old, done, *([folder] if os.path.isdir(os.path.join(root, folder)) else [])])


class Archive:
    def __init__(self, root, lay, files, phase, name):
        self.root, self.lay, self.files, self.phase, self.name = root, lay, files, phase, name
        self.folder = lay.card_dir(phase)
        home = lay.dir_of("archive") + "plan/"
        self.to = home + os.path.basename(phase)
        self.map = {phase: self.to}
        self.map.update({f: lay.card_dir(self.to) + f[len(self.folder):] for f in files if f.startswith(self.folder)})
        self.blocks, self.notes, self.texts = [], [], {}
        self.road = lay.dir_of("plan") + "roadmap.md"

    def read(self, rel):
        if rel not in self.texts:
            self.texts[rel] = read_text(self.root, rel, newline="")
        return self.texts[rel]

    def target(self, path):
        if (path + "/").startswith(self.folder):  # 카드 폴더와 그 안의 것 모두
            return (self.lay.card_dir(self.to) + path[len(self.folder):]).rstrip("/")
        return self.map.get(path)

    def log_of(self):
        """{작업 ID: 그 작업의 항목이 든 일지}. 항목이 여럿이면 마지막 것."""
        out, other = {}, {}
        for f in self.files:
            if f.startswith(self.lay.dir_of("log")) and f.endswith(".md"):
                for _, line in plain_lines(self.read(f)):
                    h = heading_task(self.lay, line)
                    if h and h[0] > 1:
                        (out if h[0] == 2 else other)[h[1]] = f
        return {**other, **out}

    def phase_text(self):
        """새 단계 파일의 글 (링크는 아직 옛 자리 기준). 보관할 수 없는 까닭은 blocks에 적는다."""
        text = self.read(self.phase)
        lines, logs = text.split("\n"), self.log_of()
        cards = {}
        for f in self.map:
            tid = f[len(self.folder):-3]
            if f.startswith(self.folder) and f.endswith(".md") and self.lay.task_re.fullmatch(tid):
                cards[tid] = state_word(card_field(self.read(f), "상태"))
        listed, wrong, old, body, nolog, other, work = {}, [], [], [], [], [], len(cards)
        for n, line in plain_lines(text):
            item, box, head = list_item(self.lay, line.rstrip("\r")), checkbox_task(self.lay, line), heading_task(self.lay, line)
            work += bool(item or box or archived_task(self.lay, line))
            if box and not box[1]:
                old.append(box[0])
            if head and head[0] > 1:
                body.append(head[1])
            if not item:
                continue
            to = resolved(self.phase, item[1]) or ""
            if not to.startswith(self.folder):
                if item[3] == "완료":
                    other.append(item[0])
                elif not self.lay.is_card(to):  # 다른 단계로 넘긴 카드를 적은 줄은 둔다
                    wrong.append(f"{item[0]} (링크가 이 단계의 카드를 가리키지 않음)")
                continue
            listed[item[0]] = item[3]
            if "[일지](" in line:
                continue
            if item[0] in logs:
                end = "\r" if lines[n].endswith("\r") else ""
                lines[n] = f"{lines[n].rstrip()}, [일지]({relative(logs[item[0]], self.phase)}){end}"
            else:
                nolog.append(item[0])
        for tid in sorted({*cards, *listed}):
            if tid not in cards:
                wrong.append(f"{tid} (카드 파일이 없음)")
            elif tid not in listed:
                wrong.append(f"{tid} (단계 파일의 목록에 없음)")
            elif cards[tid] != "완료":
                wrong.append(f"{tid} ({cards[tid] or '상태를 읽을 수 없음'})")
            elif listed[tid] != "완료":
                wrong.append(f"{tid} (카드는 완료인데 목록은 {listed[tid] or '상태가 없음'})")
        for why, items in (("완료가 아닌 카드", wrong), ("체크하지 않은 옛 형식의 작업", old),
                           ("단계 파일 안에 남은 카드 본문 (먼저 카드 파일로 나눌 것: /docket:plan)", body)):
            if items:
                self.blocks.append(f"{why}: {', '.join(items)}")
        if not work:
            self.blocks.append("작업을 하나도 찾지 못함 (단계 이름과 .docket.json의 taskPattern을 확인할 것. 작업을 글로만 적은 옛 단계면 손으로 옮길 것)")
        if other:
            self.notes.append(f"이 단계의 카드가 아닌 곳을 가리켜 그대로 둔 목록 줄: {', '.join(other)}")
        if nolog:
            self.notes.append(f"일지에 항목이 없어 링크를 붙이지 않은 작업: {', '.join(nolog)}")
        self.linked = len(listed) - len(nolog)
        if doc_state(text) is None:
            self.notes.append(f"{self.phase}의 머리말에 상태가 없어 그대로 둠")
        else:
            n = next(n for n, line in enumerate(lines) if "- 상태: " in line)
            lines[n] = re.sub(r"- 상태: [^\s]+(?: → \S+)?", "- 상태: 확정", lines[n], count=1)
        return "\n".join(lines)

    def road_text(self):
        """새 단계 목록의 글 (링크는 아직 옛 자리 기준). 고칠 줄이 없으면 None."""
        table = phase_rows(self.read(self.road)) if self.road in self.files else None
        if table and "계획" in table[0] and "상태" in table[0]:
            plan, state = table[0].index("계획"), table[0].index("상태")
            lines = self.read(self.road).split("\n")
            rows = [(n, c, [lines[n][a:b] for a, b in c]) for n, c in table[1] if len(c) > max(plan, state)]
            hit = [r for r in rows if any(resolved(self.road, t) == self.phase for t in LINK.findall(r[2][plan]))]
            if not hit:  # 아직 링크가 없는 줄은 단계의 이름으로 찾는다
                keys = {self.name.casefold(), re.sub(r"^phase-", "", os.path.basename(self.phase)[:-3]).casefold()}
                hit = [r for r in rows if r[2][0].casefold() in keys and not LINK.search(r[2][plan])]
            for n, spans, cells in hit:
                new = {state: "완료"}
                if not LINK.search(cells[plan]):
                    new[plan] = f"[{os.path.basename(self.phase)}]({relative(self.phase, self.road)})"
                for at in sorted(new, reverse=True):
                    a, b = spans[at]
                    lines[n] = lines[n][:a] + new[at] + lines[n][b:]
            if hit:
                return "\n".join(lines)
        missing = f"단계 목록 {self.road}에 {self.phase}의 줄이 없음" if self.road in self.files else f"단계 목록 {self.road}이 없음"
        if is_named(self.phase):
            self.notes.append(missing + " (이름 붙은 트랙이라 그대로 둠)")
        else:
            self.blocks.append(missing + " (줄을 먼저 더하거나 /docket:adopt로 단계 목록을 만들 것)")
        return None

    def check(self):
        """옮길 자리, 진행 중인 특수 작업, git."""
        taken = sorted({b for b in self.map.values() if os.path.lexists(os.path.join(self.root, b))})
        new = self.lay.card_dir(self.to)
        if os.path.isdir(os.path.join(self.root, new)) and os.listdir(os.path.join(self.root, new)):
            taken = [b for b in taken if not b.startswith(new)] + [new]
        if taken:
            self.blocks.append(f"옮길 자리에 이미 파일이 있음: {', '.join(taken)}")
        status = self.lay.paths["status"]
        if os.path.isfile(os.path.join(self.root, status)):
            for _, line in plain_lines(self.read(status)):
                other = [j for j in split_run(line[len(RUN):].strip())[1] if j[0] != "단계 정리"] if line.startswith(RUN) else []
                if other:
                    self.blocks.append(f"다른 특수 작업이 진행 중: {join_run([], other)}")
        if git(self.root, "rev-parse", "--git-dir")[0]:
            self.blocks.append("git 저장소가 아님")

    def frozen(self, f):
        return f.startswith((self.lay.dir_of("archive"), self.lay.dir_of("log"), self.lay.dir_of("decisions"))) or self.lay.is_record(f) or f in self.map

    def edits(self):
        """({경로: 새 글}, 고친 링크 수, 글로 적힌 옛 경로의 자리)."""
        start = {self.phase: self.phase_text()}
        road = self.road_text()
        if road is not None:
            start[self.road] = road
        docs = [f for f in self.files if f.endswith(".md")]
        docs += top_docs(self.root, docs)
        stem = os.path.basename(self.phase)[:-3]
        old = re.compile(r"(?<![\w.-])" + re.escape(os.path.basename(os.path.dirname(self.phase)) + "/" + stem) + r"(?=\.md|/)")
        now = os.path.basename(self.lay.dir_of("archive")[:-1]) + "/plan/" + stem
        out, count, left = {}, 0, []
        for f in docs:
            pairs = set()

            def link(t):
                nonlocal count
                new = moved_link(t, f, self.map.get(f, f), self.target)
                if new != t:
                    count += 1
                    pairs.add((t, new))
                return new
            text = map_links(start.get(f, self.read(f)), link)
            if not self.frozen(f):
                for a, b in pairs:  # 경로를 그대로 이름으로 적은 링크(문서 지도)는 이름도 바꾼다
                    if "/" in a:
                        text = text.replace(f"[{a}]({b})", f"[{b}]({b})")
                left += [f"{f}:{n + 1}" for n, line in enumerate(text.split("\n")) if not HISTORY_ROW.match(line) and old.search(line.replace(now, ""))]
            if text != self.read(f):
                out[f] = text
        _, found, _ = git(self.root, "grep", "-nIF", self.phase[:-3], "--", ":!CLAUDE.md", ":!README.md")
        for line in found.splitlines():
            f, n, body = (line.split(":", 2) + ["", ""])[:3]
            if f not in docs and re.search(re.escape(self.phase[:-3]) + r"(?=\.md|/|\W|$)", body):
                left.append(f"{f}:{n}")
        return out, count, left

    def stage(self):
        """옮긴 것을 git에 올려 둔다. 실패한 까닭 또는 빈 글."""
        gone = [p for p in (self.phase, self.folder) if git(self.root, "--literal-pathspecs", "ls-files", "--", p)[1].strip()]
        new = [p for p in (self.to, self.lay.card_dir(self.to)) if os.path.exists(os.path.join(self.root, p))]
        code, _, err = git(self.root, "--literal-pathspecs", "add", "-A", "--", *gone, *new)
        return err.strip() or "알 수 없는 이유" if code else ""

    def run(self, apply):
        self.check()
        edits, links, left = self.edits()
        print(f"Docket archive: {self.phase} → {self.to}")
        print(f"- 옮길 파일 {len(self.map)}개, 일지 링크가 있는 작업 {self.linked}개, 고칠 링크 {links}개 (고칠 문서 {len(edits)}개)")
        for f in sorted(edits):
            if f not in self.map:
                print(f"- 고칠 문서: {f}")
        for x in self.notes:
            print("- 참고: " + x)
        if left:
            print("- 글이나 코드에 적힌 옛 경로 (직접 확인): " + ", ".join(left))
        for x in self.blocks:
            print("보관할 수 없음: " + x)
        if self.blocks:
            print("아무것도 바꾸지 않았습니다.")
            return 1
        if not apply:
            print("보여 주기만 했습니다. 바꾸려면 --apply를 붙이세요.")
            return 0
        move_files(self.root, self.map, {f: text.encode("utf-8") for f, text in edits.items()})
        remove_empty(self.root, self.map)
        err = self.stage()
        if err:
            print(f"옮겼지만 git에 올리지 못했습니다 ({err}). 까닭을 없앤 뒤 직접 올리세요: {add_command(self.root, self.lay, self.to)}")
            return 1
        print("보관했습니다. 커밋은 하지 않았습니다. 이어서 precheck로 확인하세요.")
        return 0


def main(argv):
    args = list(argv[1:])
    root = take_root(args)
    apply = "--apply" in args
    args = [a for a in args if a != "--apply"]
    if root is None or len(args) != 1 or not args[0].strip() or args[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    root, lay, code = open_repo(root, "Docket archive")
    if code:
        return code
    files = doc_files(root, lay)
    arc = lay.dir_of("archive")
    hit, done = find_phase([f for f in files if lay.is_phase(f) and not f.startswith(arc)],
                           [f for f in files if lay.is_archived_phase(f) and os.path.dirname(f) + "/" == arc + "plan/"], args[0])
    if done:
        print(f"Docket archive: 이미 보관된 단계입니다: {', '.join(done)}")
        todo = [x for x in (add_command(root, lay, f) for f in done) if x]
        if todo:
            print("아직 git에 올리지 않았습니다. 직접 올리세요: " + "; ".join(todo))
        return 1 if todo else 0
    if len(hit) != 1:
        why = f"이 이름에 맞는 단계 파일이 여럿입니다: {', '.join(hit)}. 파일 이름으로 적으세요." if hit else f"단계 파일을 찾지 못했습니다: {args[0]}"
        print(f"Docket archive: {why} 아무것도 바꾸지 않았습니다.", file=sys.stderr)
        return 1
    try:
        return Archive(root, lay, files, hit[0], args[0].strip()).run(apply)
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket archive")
    except CannotWrite as e:
        print(f"Docket archive: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
