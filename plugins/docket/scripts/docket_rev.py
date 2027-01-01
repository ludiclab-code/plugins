"""Docket 문서 개정: 머리말의 리비전과 날짜, 변경 이력 한 줄, 이력 보관을 한 번에 맞춘다.

사용법: sh <plugin>/scripts/docket.sh rev <문서> '<바뀐 내용>' '<이유 ID>' [--major] [--root 저장소]

고치는 것 (conventions §4). 문서의 본문과 `상태`는 바꾸지 않고, 커밋하지 않는다.
  리비전        0.1 올린다 (1.9 → 1.10). --major면 다음 정수의 .0 (1.9 → 2.0)
  최근 개정     오늘
  변경 이력     표의 끝에 한 줄. 같은 이유로 이미 올렸고 아직 커밋하지 않았으면 리비전을 또 올리지 않고 그 줄에 합친다
                (작업 하나에 한 번). 그때 --major를 주면 그 리비전을 다음 정수의 .0으로 바꾼다. 커밋했는지는 git의 마지막
                커밋에 있는 같은 경로의 문서로 안다. 이름만 바꾸고 커밋하지 않은 문서는 새 문서로 본다
  이력 보관     limits.changelogRows(기본 5)를 넘은 오래된 줄을 archive/changelog/의 보관 파일로 옮기고 `이전 이력` 링크를 둔다
문서는 저장소 기준 경로나 절대 경로로 준다. 머리말이나 이력 표를 알아볼 수 없는 문서, ADR, 저장소 밖의 문서는 고치지 않는다.
종료 코드 0 = 고침(또는 이미 적혀 있어 고칠 것 없음), 1 = 고칠 수 없음 (문서는 모두 전과 같다), 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import os
import re
import subprocess
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import LINK, REWRITE, code_spans, history, link_path, link_text, revision_head  # noqa: E402
from docket_paths import CannotWrite, NotUtf8, open_repo, read_text, stop_not_utf8, take_root, write_files  # noqa: E402

USAGE = "사용법: docket.sh rev <문서> '<바뀐 내용>' '<이유 ID>' [--major] [--root 폴더]"
TABLE = ["| 리비전 | 날짜 | 바뀐 내용 | 이유 |", "| --- | --- | --- | --- |"]


class Stop(Exception):
    """고칠 수 없는 까닭. 아무것도 바꾸기 전에만 낸다."""


def inside(root, doc):
    """문서의 저장소 기준 경로. 저장소 밖이면 None."""
    full = os.path.join(root, doc)
    for base, path in ((root, full), (os.path.realpath(root), os.path.realpath(full))):
        try:
            rel = os.path.relpath(path, base).replace("\\", "/")
        except ValueError:  # 다른 드라이브
            continue
        if rel != ".." and not rel.startswith("../"):
            return real_names(root, rel)
    return None


def real_names(root, rel):
    """대소문자를 가리지 않는 OS에서 다르게 적은 이름을 실제 이름으로 바꾼 경로. git과 보관 파일의 이름은 대소문자를 가린다."""
    out, at = [], root
    for name in rel.split("/"):
        try:
            names = os.listdir(at)
        except OSError:
            names = []
        out.append(name if name in names else next((x for x in names if x.lower() == name.lower()), name))
        at = os.path.join(at, out[-1])
    return "/".join(out)


def committed(root, rel):
    """마지막 커밋의 글: (알 수 있는지, 글). 커밋에 없는 문서는 (True, None)."""
    folder, name = os.path.split(os.path.realpath(os.path.join(root, rel)))  # 링크로 둔 문서는 원본의 커밋을 본다

    def git(*args):
        r = subprocess.run(["git", "--literal-pathspecs", *args], cwd=folder, capture_output=True)
        return r.returncode, r.stdout.decode("utf-8", "replace")

    try:
        code, out = git("ls-tree", "HEAD", "--", name)
        if code:  # 첫 커밋 전이거나, git 저장소가 아님
            return git("rev-parse", "--git-dir")[0] == 0 and git("rev-parse", "--verify", "-q", "HEAD")[0] == 1, None
        if not out.strip():
            return True, None
        code, out = git("show", f"HEAD:./{name}")
        return code == 0, out
    except OSError:  # git이 없음
        return False, None


def cell(text):
    """표의 한 칸에 적을 글: 한 줄로 만들고 `|`가 칸을 나누지 않게 한다."""
    return re.sub(r"(?<!\\)\|", r"\\|", " ".join(text.split()))


def row(rev, day, what, why):
    return f"| {rev[0]}.{rev[1]} | {day} | {what} | {why} |"


def moved_links(line, rel, to):
    """rel에 있던 줄을 to로 옮길 때 상대 링크가 같은 곳을 가리키게 한 글."""
    def link(m):
        t = m.group(2)
        path, (_, sharp, anchor) = link_path(t), t.partition("#")
        if not t.startswith("#") and (path is None or re.match(r"/|[a-zA-Z]:", path)):
            return m.group(0)  # 저장소 밖
        full = os.path.normpath(os.path.join(os.path.dirname(rel), path)) if path else rel
        new = os.path.relpath(full, os.path.dirname(to)).replace("\\", "/") + ("/" if (path or "").endswith("/") else "")
        return m.group(1) + link_text(new, t) + sharp + anchor + m.group(3)

    out, at = [], 0
    for a, b in code_spans(line):
        out += [REWRITE.sub(link, line[at:a]), line[a:b]]
        at = b
    return "".join(out) + REWRITE.sub(link, line[at:])


class Lines:
    """줄마다 제 줄 끝을 지키며 고치는 글."""

    def __init__(self, text):
        self.raw = text.split("\n")
        self.end = "\r" if self.raw[0].endswith("\r") else ""

    def put(self, n, line):
        self.raw[n] = line + ("\r" if self.raw[n].endswith("\r") else "")

    def add(self, n, lines):
        """n번째 줄 뒤에 넣는다. 글의 마지막 줄 뒤에 넣으면 줄 끝도 맞춘다."""
        if n == len(self.raw) - 1:
            self.raw[n] = self.raw[n].rstrip("\r") + self.end
            self.raw += [x + self.end for x in lines] + [""]
        else:
            self.raw[n + 1:n + 1] = [x + self.end for x in lines]

    def text(self):
        return "\n".join(self.raw)


def older_line(line, link):
    """`이전 이력:` 줄이 link를 가리키게 한 글. 링크 말고 적힌 글은 남긴다."""
    if LINK.search(line):
        return LINK.sub(lambda m: link, line, count=1)
    return f"이전 이력: {link} {line.split(':', 1)[1].strip()}".rstrip()


def archive_file(root, lay, rel, linked):
    """이력을 보관할 파일. 문서가 이미 다른 보관 파일을 가리키면 이력이 둘로 나뉘지 않게 그 파일을 쓴다."""
    old = link_path(linked) if linked else None
    if old:
        path = os.path.normpath(os.path.join(os.path.dirname(rel), old)).replace("\\", "/")
        if path.startswith(lay.dir_of("archive")) and os.path.isfile(os.path.join(root, path)):
            return path
    name = rel[len("docs/"):] if rel.startswith("docs/") else rel
    return f"{lay.dir_of('archive')}changelog/{name[:-3].replace('/', '-')}.changelog.md"


def revise(root, lay, rel, what, why, major):
    """(새 글 {경로: 바이트}, 한 일, 알릴 말들). 고칠 수 없으면 Stop."""
    text = read_text(root, rel, newline="")
    plain = text.replace("\r\n", "\n")
    head, table = revision_head(plain), history(plain)
    if not head:
        raise Stop(f"{rel}의 머리말에서 '- 리비전: 1.0'과 '최근 개정: 2027-01-01' 모양을 찾지 못했습니다.")
    if not table:
        raise Stop(f"{rel}의 '## 변경 이력' 표를 알아볼 수 없습니다. 칸은 리비전, 날짜, 바뀐 내용, 이유 넷이고, 내용 안의 |는 \\|로 적습니다.")
    (rev, rev_at, day_at), (rows, last, link_at, linked) = head, table
    revs = [r for _, r, _ in rows]
    if any(a >= b for a, b in zip(revs, revs[1:])) or (revs and revs[-1] > rev):
        raise Stop(f"{rel}의 이력이 오래된 줄부터 한 번씩 적혀 있지 않거나, 머리말의 리비전 {rev[0]}.{rev[1]}보다 높은 줄이 있습니다.")

    today, notes = date.today().isoformat(), []
    known, before = committed(root, rel)
    base = revision_head(before.replace("\r\n", "\n")) if before else None
    if before and not base:
        known = False
    if not known:
        notes.append("참고: 커밋된 리비전을 git에서 읽지 못해, 이미 커밋한 문서로 보고 새 줄을 더함")
    # 커밋하지 않은 줄 가운데 같은 이유로 적은 줄
    mine = [i for i, (_, r, cells) in enumerate(rows) if known and (not base or r > base[0]) and cells[3] == why]
    same = mine[-1] if mine and revs[-1] == rev else None
    if same is None:
        new = (rev[0] + 1, 0) if major else (rev[0], rev[1] + 1)
        notes.insert(0, "이력: 한 줄 더함")
    else:
        final = same == len(rows) - 1
        if major and not final:
            raise Stop(f"{rel}에서 {why}의 줄 뒤에 아직 커밋하지 않은 다른 개정이 있어 그 줄의 리비전을 바꿀 수 없습니다.")
        prev = max(([base[0]] if base else []) + revs[:same][-1:], default=None)
        new = rev if not major else (prev[0] + 1, 0) if prev else (rev if rev[1] == 0 else (rev[0] + 1, 0))
        said = rows[same][2][2]
        what_row = said if f"; {what}; " in f"; {said}; " else f"{said}; {what}"
        day_row = today if final else rows[same][2][1]
        notes.insert(0, f"이력: 아직 커밋하지 않은 {why} 줄에 합침")

    doc, plain_lines = Lines(text), plain.split("\n")
    line = re.sub(r"(- 리비전: )\d+\.\d+", lambda m: f"{m.group(1)}{new[0]}.{new[1]}", plain_lines[rev_at], count=1)
    doc.put(rev_at, line)
    line = line if day_at == rev_at else plain_lines[day_at]
    doc.put(day_at, re.sub(r"(최근 개정: )\d{4}-\d{2}-\d{2}", lambda m: m.group(1) + today, line, count=1))

    if same is None:
        entry = [row(new, today, what, why)]
    else:
        entry = []
        doc.put(rows[same][0], row(new if final else revs[same], day_row, what_row, why))
    count = len(rows) + len(entry)
    old = [n for n, _, _ in rows][:max(0, count - max(1, lay.changelog_rows))]
    out = {}
    if old:
        arc = archive_file(root, lay, rel, linked)
        gone = [moved_links(doc.raw[n].rstrip("\r"), rel, arc) for n in old]
        if os.path.isfile(os.path.join(root, arc)):
            kept = Lines(read_text(root, arc, newline=""))
            end = max((n for n, x in enumerate(kept.raw) if x.strip()), default=0)
            if not kept.raw[end].startswith("|"):
                raise Stop(f"보관 파일 {arc}이 표로 끝나지 않아 오래된 이력을 옮길 수 없습니다.")
            kept.add(end, gone)
            out[arc] = kept.text()
        else:
            name = rel[len("docs/"):] if rel.startswith("docs/") else rel
            out[arc] = "".join(x + doc.end + "\n" for x in [f"# {name} 이전 이력", "", *TABLE, *gone])
        link = f"[{os.path.basename(arc)}]({link_text(os.path.relpath(arc, os.path.dirname(rel) or '.').replace(os.sep, '/'), '')})"
        if link_at is None:
            doc.add(last, [*entry, "", f"이전 이력: {link}"])
        else:
            if not linked or os.path.normpath(os.path.join(os.path.dirname(rel), link_path(linked) or "")) != os.path.normpath(arc):
                doc.put(link_at, older_line(plain_lines[link_at], link))
            if entry:
                doc.add(last, entry)
        for n in reversed(old):
            del doc.raw[n]
        notes.insert(1, f"이력 보관: {len(old)}줄 → {arc}")
    elif entry:
        doc.add(last, entry)
    out[rel] = doc.text()
    try:
        out = {r: x.encode("utf-8") for r, x in out.items()}
    except UnicodeEncodeError:
        raise Stop("바뀐 내용이나 이유에 UTF-8로 적을 수 없는 글자가 있습니다.") from None
    return out, f"{rel} {rev[0]}.{rev[1]} → {new[0]}.{new[1]}" if new != rev else f"{rel} {rev[0]}.{rev[1]} (그대로)", notes


def save(root, new):
    """모두 쓰거나 아무것도 바꾸지 않는다. 없던 보관 파일은 먼저 만들고, 문서를 쓰지 못하면 이번에 만든 것만 지운다."""
    dirs, files = [], []
    try:
        for rel in [r for r in new if not os.path.exists(os.path.join(root, r))]:
            at = root
            for name in rel.split("/")[:-1]:
                at = os.path.join(at, name)
                if not os.path.isdir(at):
                    os.mkdir(at)
                    dirs.insert(0, at)
            with open(os.path.join(root, rel), "xb") as f:
                files.append(rel)
                f.write(new[rel])
        write_files(root, {rel: data for rel, data in new.items() if rel not in files})
    except (OSError, CannotWrite) as e:
        for undo, paths in ((os.remove, [os.path.join(root, r) for r in files]), (os.rmdir, dirs)):
            for path in paths:
                try:
                    undo(path)
                except OSError:
                    pass
        if isinstance(e, CannotWrite):
            raise
        raise CannotWrite(f"보관 파일을 만들 수 없어 멈췄습니다 ({e.strerror or e}). 아무것도 바꾸지 않았습니다.") from None


def main(argv):
    args = list(argv[1:])
    root = take_root(args)
    major = "--major" in args
    args = [a for a in args if a != "--major"]
    if root is None or len(args) != 3 or not all(a.strip() for a in args):
        print(USAGE, file=sys.stderr)
        return 2
    root, lay, code = open_repo(root, "Docket rev")
    if code:
        return code
    try:
        rel = inside(root, args[0])
        if rel is None:
            raise Stop(f"{args[0]}은(는) 저장소 밖에 있습니다.")
        if not rel.endswith(".md") or not os.path.isfile(os.path.join(root, rel)):
            raise Stop(f"문서 {rel}이 없습니다. 저장소 기준 경로로 적으세요 (예: docs/prd.md).")
        if rel.startswith((lay.dir_of("decisions"), lay.dir_of("archive") + "decisions/")):
            raise Stop(f"{rel}은(는) ADR이라 개정하지 않습니다. 새 ADR로 바꾸세요 (/docket:decide).")
        new, done, notes = revise(root, lay, rel, cell(args[1]), cell(args[2]), major)
        save(root, new)
    except Stop as e:
        print(f"Docket rev: {e} 아무것도 바꾸지 않았습니다.", file=sys.stderr)
        return 1
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket rev")
    except CannotWrite as e:
        print(f"Docket rev: {e}", file=sys.stderr)
        return 1
    print(f"Docket rev: {done}")
    for x in notes:
        print("- " + x)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
