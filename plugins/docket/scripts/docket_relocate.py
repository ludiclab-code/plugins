"""단계 문서와 작업 카드를 Docket 표준 위치로 옮기고 링크를 고친다 (/docket:adopt가 쓴다).

사용법: sh <plugin>/scripts/docket.sh relocate [저장소 폴더]            무엇을 옮길지 보기만 함
        sh <plugin>/scripts/docket.sh relocate [저장소 폴더] --apply    옮기고 git에 올려 둠 (커밋은 하지 않음)

표준 위치 (conventions §2, §6):
  단계 파일 docs/plan/phase-N.md, 카드 docs/plan/phase-N/<ID>.md, debt.md·backlog.md·roadmap.md는 docs/plan/,
  끝난 단계와 계획 폴더에 있던 옛 기록은 <archive>/plan/ (이름의 phase9는 phase-9로).
고치는 것: 문서의 상대 링크 전부, 지금 읽는 문서와 CLAUDE.md·README.md에 글로 적힌 경로, .docket.json의 paths.
일지·ADR·보관·기록 문서와 변경 이력 줄은 링크만 고치고 글은 그대로 둔다. 코드와 설정 파일은 고치지 않고 알려만 준다.
종료 코드 0 = 됨(옮길 것이 없을 때 포함), 1 = 지금은 옮길 수 없음(글을 쓰거나 옮기다 실패한 것 포함. 이유와 되돌리는 방법을 알린다), 2 = Docket 저장소가 아님.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import card_field, code_spans, link_path, link_text, REWRITE  # noqa: E402
from docket_paths import (  # noqa: E402
    CannotWrite, DEFAULTS, default_root, load_marker, Layout, marker_path, NotUtf8, open_repo, PLAN_DOCS, put_back, read_text, stop_not_utf8, write_files)

NEW_PLAN = DEFAULTS["plan"]
UNDO = "시작할 때 커밋하지 않은 변경이 없었으므로 git stash -u를 하면 옮기기 전으로 돌아갑니다 (git이 무시하는 파일은 직접 되돌리세요)."
HISTORY = re.compile(r"^\|\s*\d+\.\d+\s*\|")


def standard(name):
    """phase9.md, phase_9 → phase-9.md, phase-9. 다른 이름은 그대로."""
    return re.sub(r"^phase[_ ]?(?=\d)", "phase-", name)


def git(root, *args):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


class Move:
    def __init__(self, root, lay):
        self.root = root
        self.marker_file = marker_path(root)
        self.marker = load_marker(root)
        self.lay = lay
        self.plan, self.arc = self.lay.dir_of("plan"), self.lay.dir_of("archive")
        self.old_arc = self.arc + (self.plan[5:] if self.plan.startswith("docs/") else self.plan)
        self.new_arc = self.arc + "plan/"
        self.files = []
        for dp, _, fns in os.walk(os.path.join(root, "docs")):
            self.files += [os.path.relpath(os.path.join(dp, f), root).replace("\\", "/") for f in fns]
        self.map = {}
        self.build()
        self.dirs = {}
        for a, b in self.map.items():  # 폴더를 가리키는 링크와 글: 카드 폴더와 계획·보관 폴더
            da, db = a.rsplit("/", 1)[0], b.rsplit("/", 1)[0]
            if da + "/" not in (self.plan, self.old_arc):
                self.dirs[da] = db
        if self.map:
            if self.plan != NEW_PLAN:
                self.dirs[self.plan[:-1]] = NEW_PLAN[:-1]
            if self.old_arc != self.new_arc:
                self.dirs[self.old_arc[:-1]] = self.new_arc[:-1]

    def build(self):
        def put(a, b):
            if a != b:
                self.map[a] = b
        for f in self.files:
            for base, new in ((self.plan, NEW_PLAN), (self.old_arc, self.new_arc)):
                if not f.startswith(base):
                    continue
                head, _, tail = f[len(base):].partition("/")
                if re.match(r"phase", head):
                    to = self.new_arc if self.lay.is_record(f) else new
                    put(f, to + standard(head) + ("/" + tail if tail else ""))
                elif not tail and head in PLAN_DOCS:
                    put(f, new + head)
        # 옛 이력 파일의 이름은 문서 경로에서 만든다 (conventions §4)
        flat = self.plan[5:].replace("/", "-") if self.plan.startswith("docs/") else self.plan.replace("/", "-")
        for f in self.files:
            m = re.match(re.escape(self.arc + "changelog/" + flat) + r"(.+)\.changelog\.md$", f)
            if m and (m.group(1).startswith("phase") or m.group(1) + ".md" in PLAN_DOCS):
                put(f, self.arc + "changelog/plan-" + standard(m.group(1)) + ".changelog.md")

    def stuck(self):
        """옮긴 뒤의 설정으로는 단계 파일로 읽히지 않을 단계 파일. 이름이나 자리를 표준으로 바꿀 수 없는 것이다."""
        def phase(lay, f):  # 보관한 것은 단계 폴더 바로 아래만 본다. is_archived_phase는 보관한 조사 문서의 이름(phase2-results.md)도 맞는다
            return lay.is_phase(f) or os.path.dirname(f) + "/" in (self.old_arc, self.new_arc) and lay.is_archived_phase(f)
        after = Layout(self.new_marker())
        return sorted(f for f in self.files if os.path.basename(f) != "README.md" and phase(self.lay, f) and not self.lay.is_record(f) and not phase(after, self.map.get(f, f)))

    def left(self):
        stuck = self.stuck()
        return sorted(f for f in self.files if f.startswith((self.plan, self.old_arc)) and f not in self.map
                      and self.plan != NEW_PLAN and f not in stuck and self.lay.phase_of(f) not in stuck)

    def blockers(self):
        out = []
        code, st, _ = git(self.root, "status", "--porcelain", "--untracked-files=normal")
        if code:
            return ["git 저장소가 아님"]
        if st.strip():
            out.append(f"커밋하지 않은 변경 {len(st.splitlines())}개 (먼저 커밋할 것)")
        for f in self.files:
            if self.lay.is_card(f) and not f.startswith(self.arc):
                if (card_field(self.read(f), "상태") or "").startswith("진행"):
                    out.append(f"진행 중인 작업 {os.path.basename(f)[:-3]} (마친 뒤에 옮길 것)")
        have = {f.lower() for f in self.files} - {f.lower() for f in self.map}
        seen = {}
        for a, b in self.map.items():
            if b.lower() in have or b.lower() in seen:
                out.append(f"옮길 자리에 이미 파일이 있음: {b}")
            seen[b.lower()] = a
        if self.stuck():
            out.append(f"표준 이름이나 자리로 바꿀 수 없는 단계 파일 {', '.join(self.stuck())} "
                       f"(단계 번호나 트랙 이름을 정해 {self.plan}phase-N.md나 phase-<이름>.md로, 보관한 것은 {self.new_arc}phase-N.md로 바꾼다. "
                       "카드 폴더 이름, 링크, paths.phases도 맞춰 커밋한 뒤 다시 할 것. 단계 파일이 아니면 paths.phases를 그 문서가 맞지 않게 좁힐 것)")
        return out

    def read(self, f):
        return read_text(self.root, f, newline="")

    def target(self, path):
        return self.map.get(path) or self.dirs.get(path)

    def rewrite(self, f, text):
        """(새 글, 고친 링크 수, 고친 경로 글 수)"""
        new_f = self.map.get(f, f)
        old_base, new_base = os.path.dirname(f), os.path.dirname(new_f)
        keep, links, words = [], 0, 0

        def stash(s):
            keep.append(s)
            return f"\x00{len(keep) - 1}\x00"

        def link(m):
            nonlocal links
            t = m.group(2)
            path = link_path(t)
            if path is None or re.match(r"/|[a-zA-Z]:", path):  # 저장소 밖
                return m.group(1) + stash(t) + m.group(3)
            _, sharp, anchor = t.partition("#")
            full = os.path.normpath(os.path.join(old_base, path)).replace("\\", "/")
            to = self.target(full) or full
            if to != full or old_base != new_base:
                new = os.path.relpath(to, new_base or ".").replace("\\", "/") + ("/" if path.endswith("/") else "")
                if os.path.normpath(new) != os.path.normpath(path):
                    links += 1
                    t = link_text(new, t) + sharp + anchor
            return m.group(1) + stash(t) + m.group(3)

        out, at = [], 0
        for a, b in code_spans(text):  # 코드 안의 [x](y)는 링크가 아니다
            out += [REWRITE.sub(link, text[at:a]), text[a:b]]
            at = b
        text = "".join(out) + REWRITE.sub(link, text[at:])

        frozen = f.startswith((self.arc, self.lay.dir_of("log"), self.lay.dir_of("decisions"))) or self.lay.is_record(f)
        if not frozen:
            def word(m):
                nonlocal words
                t = m.group(0)
                core = t.rstrip("./")
                for pre in ("", "docs/"):  # 저장소 기준, docs 기준, 계획 폴더 기준으로 적은 경로
                    to = self.target(pre + core)
                    if to and to.startswith(pre):
                        words += 1
                        return to[len(pre):] + t[len(core):]
                to = self.target(self.plan + core)
                if to and core.startswith("phase"):
                    short = to[len(NEW_PLAN if to.startswith(NEW_PLAN) else self.new_arc):]
                    words += short != core
                    return short + t[len(core):]
                # 이미 보관된 단계를 옛 자리나 이름만으로 적은 글: tasks/phase5.md, phase5.md
                for pre in (self.plan, self.plan[5:], ""):
                    to = core.startswith(pre + "phase") and self.target(self.old_arc + core[len(pre):])
                    if to and to.startswith(self.new_arc):
                        words += 1
                        head = {self.plan: self.new_arc, "": ""}.get(pre, self.new_arc[5:])
                        return head + to[len(self.new_arc):] + t[len(core):]
                return t
            rx = re.compile(r"(?<![\w./*-])[A-Za-z][\w-]*(?:[/.][\w.-]+)*/?(?![\w*])")
            text = "\n".join(ln if HISTORY.match(ln) else rx.sub(word, ln) for ln in text.split("\n"))
        return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], text), links, words

    def new_marker(self):
        data = json.loads(json.dumps(self.marker))
        paths = data.get("paths") or {}
        paths.pop("plan", None)
        paths.pop("phases", None)
        for k, v in list(paths.items()):
            if isinstance(v, str) and v in self.map:
                paths[k] = self.map[v]
        recs = []
        for r in self.lay.records:
            hit = [f for f in self.map if (f.startswith(r) if r.endswith("/") else Layout({"paths": {"records": [r]}}).is_record(f))]
            if not hit:
                recs.append(r)
            elif r.endswith("/"):
                recs.append(self.dirs.get(r[:-1], r[:-1]) + "/")
            else:
                recs += [self.map[f] for f in sorted(hit)]
        if recs:
            paths["records"] = list(dict.fromkeys(recs))
        data["paths"] = paths
        return data

    def outside(self):
        """코드·설정에 남은 옛 경로 (고치지 않고 알려만 준다)."""
        out = []
        for d in {self.plan, self.old_arc} - {NEW_PLAN, self.new_arc}:
            _, txt, _ = git(self.root, "grep", "-nIF", d, "--", ":!docs", ":!CLAUDE.md", ":!README.md")
            out += [":".join(x.split(":", 2)[:2]) for x in txt.splitlines()]
        return sorted(set(out))

    def move(self, new):
        """글을 쓰고 파일을 옮긴다. 실패하면 모두 되돌린 뒤 CannotWrite. git이 무시하는 파일도 옮기므로 git에 맡기지 않는다."""
        old = {}
        for f in new:
            with open(os.path.join(self.root, f), "rb") as h:
                old[f] = h.read()
        write_files(self.root, new)
        moved, made = [], []  # 옮긴 것, 새로 만든 폴더
        try:
            for a, b in self.map.items():
                d = os.path.dirname(os.path.join(self.root, b))
                while not os.path.isdir(d):
                    made.append(d)
                    d = os.path.dirname(d)
                os.makedirs(os.path.dirname(os.path.join(self.root, b)), exist_ok=True)
                src, dst = os.path.join(self.root, a), os.path.join(self.root, b)
                if os.path.lexists(dst) and not os.path.samefile(src, dst):  # 이름의 대소문자만 바꾸는 것은 된다
                    raise FileExistsError(17, f"{b}에 다른 파일이 있음")
                os.rename(src, dst)
                moved.append((a, b))
        except OSError as e:
            left = []
            for x, y in reversed(moved):
                try:
                    os.rename(os.path.join(self.root, y), os.path.join(self.root, x))
                except OSError:
                    left.append(y)
            for d in sorted(made, key=len, reverse=True):
                try:
                    os.rmdir(d)
                except OSError:
                    pass
            for f, data in old.items():  # 옮긴 자리에 남은 파일은 새 글이 그 자리와 맞으므로 둔다
                path = os.path.realpath(os.path.join(self.root, f))
                if data != new[f] and os.path.exists(path) and not put_back(path, data):
                    left.append(f)
            raise CannotWrite(f"{a} 파일을 옮길 수 없어 멈췄습니다 ({e.strerror or e}). " + (
                f"되돌리지 못한 파일: {', '.join(left)}. git status로 확인하세요." if left else "아무것도 바꾸지 않았습니다."), left) from None

    def run(self, apply):
        if not self.map and not self.stuck():
            print("단계 문서가 모두 표준 위치에 있습니다. 옮길 것이 없습니다.")
            return 0
        blocks = self.blockers()
        edits, links, words = {}, 0, 0
        docs = [x for x in self.files if x.endswith(".md")]
        real = {os.path.realpath(os.path.join(self.root, x)) for x in docs}  # 루트의 문서가 docs/ 문서의 링크이면 한 번만 고친다
        tops = [x for x in ("CLAUDE.md", "README.md") if os.path.isfile(os.path.join(self.root, x)) and os.path.realpath(os.path.join(self.root, x)) not in real]
        for f in docs + tops:
            old = self.read(f)
            new, a, b = self.rewrite(f, old)
            if new != old:
                edits[f] = new
                links, words = links + a, words + b
        print(f"옮길 파일 {len(self.map)}개, 고칠 링크 {links}개, 글로 적힌 경로 {words}개 (문서 {len(edits)}개)")
        groups = {}
        for a, b in sorted(self.map.items()):
            da, db = a.rsplit("/", 1)[0], b.rsplit("/", 1)[0]
            if da != db and da in self.dirs and da + "/" not in (self.plan, self.old_arc):
                groups[(da + "/", db + "/")] = groups.get((da + "/", db + "/"), 0) + 1
            else:
                groups[(a, b)] = 0
        for (a, b), n in sorted(groups.items()):
            print(f"- {a} → {b}" + (f" ({n}개)" if n else ""))
        if self.left():
            print("그대로 두는 파일 (단계 문서가 아님): " + ", ".join(self.left()))
        if self.outside():
            print("옛 경로가 적힌 코드·설정 (직접 확인): " + ", ".join(self.outside()))
        for b in blocks:
            print(f"옮길 수 없음: {b}")
        if not apply:
            return 1 if blocks else 0
        if blocks:
            return 1
        marker = os.path.relpath(self.marker_file, self.root).replace("\\", "/")
        data = self.new_marker()
        new = {f: text.encode("utf-8") for f, text in edits.items()}
        self.move({**new, marker: (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")})
        for d in sorted({os.path.dirname(a) for a in self.map}, key=len, reverse=True):
            try:
                os.rmdir(os.path.join(self.root, d))  # 빈 폴더만 지워진다
            except OSError:
                pass
        code, _, err = git(self.root, "add", "-A", "--", "docs", marker, *[x for x in ("CLAUDE.md", "README.md") if x in edits])
        if code:
            print("옮겼지만 git add에 실패했습니다: " + err.strip())
            return 1
        print("옮겼습니다. 커밋은 하지 않았습니다. 이어서 precheck로 확인하세요.")
        return 0


def main(argv):
    args = [a for a in argv[1:] if a != "--apply"]
    root, lay, code = open_repo(args[0] if args else default_root(), "Docket relocate", to_stdout=True)
    if code:
        return code
    try:
        return Move(root, lay).run("--apply" in argv)
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket relocate")
    except CannotWrite as e:
        print(f"Docket relocate: {e}" + (f" {UNDO}" if e.left else ""), file=sys.stderr)
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
