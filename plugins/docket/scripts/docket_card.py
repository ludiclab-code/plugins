"""Docket 작업 카드 상태 바꾸기: 카드 파일, 단계 파일 목록 줄, STATUS를 한 번에 고친다.

사용법: sh <plugin>/scripts/docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [막힘 이유] [--root 저장소]

고치는 것 (conventions §6):
  카드 파일      `- 상태:` 줄 (막힘은 `막힘(<이유>)`), 시작·끝 시각과 걸린 시간 (docket_time.py)
  단계 파일      목록 줄 `- [ID](...) 이름 — <상태>`의 상태 낱말
  STATUS         `- 진행 중:` (진행·막힘이면 `<ID> (<상태>)`, 아니면 `없음`. 함께 적힌 특수 작업은 남긴다, docket_format.py),
                 `## 막힌 것` (막힘이면 `- <ID>: <이유>`, 풀리면 그 줄을 빼고 비면 `- 없음`),
                 `- 검증대기:` (검증대기 카드 목록, 묶음 표시),
                 검증대기·완료이면 `- 다음 작업:`을 목록 순서에서 선행 작업이 끝난(완료,
                 검증대기 또는 보관된 단계의 작업) 첫 `대기` 카드로 (없으면 묶음 검증이나 단계 끝 안내).
                 최근 작업 표와 그 밖의 줄은 스킬이 쓴다.
  묶음 줄        `- 묶음 B1 (T-012, T-013): <느린 검증> — 대기`: 묶음의 카드가 모두 완료이면 완료,
                 아니면 대기 (conventions §6 묶음 검증).
진행으로 바꿀 때 STATUS `## 고칠 문서`에 `<ID> 전에`인 줄이 있으면 아무것도 고치지 않고 멈춘다 (conventions §9).
카드의 `시안` 줄에 `필요`나 `초안`이 하나라도 있어도 멈춘다 (conventions §16). 이미 진행 중인 카드도 같다.
종료 코드 0 = 고침, 3 = 먼저 할 일이 있음 (고칠 문서 또는 확정되지 않은 시안), 1 = 고칠 수 없음 (카드를 못 찾음, .docket.json의 잘못된 값, 쓸 수 없는 파일 등. 문서는 모두 전과 같고, 되돌리지 못한 파일이 있으면 이름을 알린다), 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import difflib
import glob
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import (  # noqa: E402
    CARD_STATES, DONE_STATES, RUN, batch_lines, card_field, is_done, join_run, list_lines, merged_ids, must_revise, open_mockups,
    phase_tasks, split_run, state_word)
from docket_paths import NotUtf8, open_repo, read_text, stop_not_utf8, take_root  # noqa: E402
from docket_time import stamp_card  # noqa: E402

USAGE = "사용법: docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [막힘 이유] [--root 폴더]"
TEMP = ".docket-tmp"  # save가 쓰는 임시 파일의 끝 이름


class CannotWrite(Exception):
    """쓸 수 없는 문서. str()은 사용자에게 보일 이유."""


def keep_ends(old, new):
    """새 글(LF)에 옛 글의 줄 끝을 준다. 섞여 있으면 고치지 않은 줄은 그대로, 고친 줄은 그 자리의 옛 줄을 따른다."""
    if "\r\n" not in old:
        return new
    if old.count("\r\n") == old.count("\n"):
        return new.replace("\n", "\r\n")
    was, out = old.splitlines(keepends=True), []
    lines = new.splitlines(keepends=True)
    plain = [x.replace("\r\n", "\n") for x in was]
    for _, i, i2, j, j2 in difflib.SequenceMatcher(None, plain, lines, autojunk=False).get_opcodes():
        for n, line in enumerate(lines[j:j2]):
            like = was[min(i + n, max(i2 - 1, i), len(was) - 1)]
            out.append(line.replace("\n", "\r\n") if like.endswith("\r\n") else line)
    return "".join(out)


class Files:
    """저장소의 글. set한 새 글은 save할 때 한꺼번에 쓰고, 그 전에도 read가 새 글을 돌려준다. 경로는 저장소 기준이다.

    글의 줄 끝은 늘 LF로 주고받는다. 파일의 줄 끝은 save가 지킨다.
    """

    def __init__(self, root):
        self.root, self.new = root, {}

    def path(self, rel):
        return os.path.join(self.root, rel)

    def exists(self, rel):
        return os.path.isfile(self.path(rel))

    def read(self, rel):
        if rel in self.new:
            return self.new[rel]
        return read_text(self.root, rel)

    def set(self, rel, text):
        self.new[rel] = text

    def save(self):
        """모두 쓰거나 아무것도 바꾸지 않는다. 새 글을 옆의 임시 파일에 다 쓴 뒤 하나씩 바꿔 끼우고, 실패하면 되돌린다."""
        todo = []  # (문서, 실제 파일, 옛 바이트, 새 바이트)
        for rel, text in self.new.items():
            path = os.path.realpath(self.path(rel))  # 링크로 둔 문서는 링크를 남기고 원본을 고친다
            with open(path, "rb") as f:
                old = f.read()
            new = keep_ends(old.decode("utf-8"), text).encode("utf-8")
            if new != old:
                todo.append((rel, path, old, new))
        for rel, path, _, _ in todo:
            # 바꿔 끼우기는 읽기 전용 파일도 덮을 수 있는 OS가 있어 먼저 본다
            if not os.stat(path).st_mode & 0o222 or not os.access(path, os.W_OK):
                raise CannotWrite(f"{rel} 파일에 쓸 수 없어 멈췄습니다 (읽기 전용). 아무것도 바꾸지 않았습니다.")
        done = []
        try:
            for rel, path, _, new in todo:
                put_temp(path, new)
            for rel, path, old, _ in todo:
                os.replace(path + TEMP, path)
                done.append((rel, path, old))
        except OSError as e:
            left = [r for r, p, old in done if not put_back(p, old)]
            raise CannotWrite(f"{rel} 파일에 쓸 수 없어 멈췄습니다 ({e.strerror or e}). " + (
                f"되돌리지 못한 파일: {', '.join(left)}. git diff로 확인하세요." if left else "아무것도 바꾸지 않았습니다.")) from None
        finally:
            for _, path, _, _ in todo:
                try:
                    os.remove(path + TEMP)
                except OSError:
                    pass  # 바꿔 끼운 것은 이미 없다


def put_temp(path, data):
    with open(path + TEMP, "wb") as f:
        f.write(data)
    shutil.copymode(path, path + TEMP)


def put_back(path, data):
    """바꿔 끼운 파일을 옛 글로 되돌린다. 되돌렸으면 True."""
    try:
        put_temp(path, data)
        os.replace(path + TEMP, path)
        return True
    except OSError:
        return False


def phase_files(files, lay):
    """열린 단계 파일. 기록 전용(records)은 보관된 것처럼 뺀다 (conventions §2)."""
    found = []
    for g in lay.phases:
        for p in sorted(glob.glob(os.path.join(glob.escape(files.root), g))):
            r = os.path.relpath(p, files.root).replace("\\", "/")
            if lay.is_phase(r) and not lay.is_record(r) and r not in found:
                found.append(r)
    return found


def card_state(files, lay, phase, tid):
    rel = lay.card_dir(phase) + tid + ".md"
    return state_word(card_field(files.read(rel), "상태")) if files.exists(rel) else None


def open_tasks(files, lay, phases):
    """열린 단계의 작업: {작업 ID: 끝났는지(완료·검증대기)}.

    단계 파일의 목록 줄과 옛 형식(conventions §6: 체크박스 줄, `### ID` 절)을 먼저 모으고, 카드 파일이 있으면
    그 상태가 이긴다. 합쳐서 없어진 ID는 남은 카드의 상태를 따른다. 상태를 알 수 없으면 끝나지 않은 것으로 본다.
    """
    out = phase_tasks(lay, [files.read(ph) for ph in phases])
    for ph in phases:
        for path in glob.glob(os.path.join(glob.escape(files.path(lay.card_dir(ph))), "*.md")):
            tid = os.path.basename(path)[:-3]
            if not re.fullmatch(lay.task_pattern, tid):
                continue
            try:
                text = files.read(lay.card_dir(ph) + tid + ".md")
            except (OSError, NotUtf8):  # 목록에 없는 카드일 수 있어 멈추지 않는다
                out[tid] = False
                continue
            for i in [tid] + merged_ids(lay, text):
                out[i] = is_done(card_field(text, "상태"))
    return out


def next_task(files, lay, phases):
    """목록 순서에서 선행 작업이 모두 완료(또는 검증대기)인 첫 대기 카드. 없으면 (None, 남은 대기 수).

    열린 단계 어디에도 없는 선행 작업은 보관된 단계의 것이라 끝난 것으로 본다.
    """
    known, waiting = open_tasks(files, lay, phases), []
    for ph in phases:
        for _, tid, name, _, _ in list_lines(lay, files.read(ph)):
            if card_state(files, lay, ph, tid) == "대기":
                waiting.append((ph, tid, name))
    for ph, tid, name in waiting:
        text = files.read(lay.card_dir(ph) + tid + ".md")
        own = [tid] + merged_ids(lay, text)
        need = [i for i in lay.task_re.findall(card_field(text, "선행 작업") or "") if i not in own]
        if all(known.get(i, True) for i in need):
            return f"{tid} {name} (/docket:next)", len(waiting)
    return None, len(waiting)


def pending(files, lay, phases):
    """검증대기 카드: [(작업 ID, 묶음 ID 또는 None)]."""
    out = []
    for ph in phases:
        text = files.read(ph)
        where = {t: bid for _, bid, ids, _, _ in batch_lines(lay, text) for t in ids}
        for _, tid, _, _, _ in list_lines(lay, text):
            if card_state(files, lay, ph, tid) == "검증대기":
                out.append((tid, where.get(tid)))
    return out


def set_line(lines, prefix, value, after=None):
    for n, line in enumerate(lines):
        if line.startswith(prefix):
            lines[n] = prefix + " " + value
            return True
    if after:
        for n, line in enumerate(lines):
            if line.startswith(after):
                lines.insert(n + 1, prefix + " " + value)
                return True
    return False


def set_blocked(lines, tid, reason):
    """`## 막힌 것` 절: reason이 있으면 그 작업 줄을 넣고, None이면 뺀다."""
    h = next((n for n, line in enumerate(lines) if line.strip() == "## 막힌 것"), None)
    if h is None:
        return False
    end = next((n for n in range(h + 1, len(lines)) if lines[n].startswith("#")), len(lines))
    body = [line for line in lines[h + 1:end] if line.startswith("- ")]
    body = [line for line in body if not re.match(r"^- (없음|" + re.escape(tid) + r")(?![A-Za-z0-9])", line)]
    if reason:
        body.append(f"- {tid}: {reason}")
    if not body:
        body = ["- 없음"]
    lines[h + 1:end] = [""] + body + ([""] if end < len(lines) else [])
    return True


def put_word(text, n, span, word):
    """n번째 줄의 상태 낱말을 바꾼 글."""
    lines = text.split("\n")
    lines[n] = lines[n][:span[0]] + word + lines[n][span[1]:]
    return "\n".join(lines)


def new_batches(files, lay, phase, tid, state, changed, notes):
    """묶음 줄: 묶음의 카드가 모두 완료이면 완료, 아니면 대기."""
    for n, bid, ids, was, span in batch_lines(lay, files.read(phase)):
        if tid not in ids:
            continue
        states = [card_state(files, lay, phase, i) for i in ids]
        want = "완료" if all(st == "완료" for st in states) else "대기"
        if want != was:
            files.set(phase, put_word(files.read(phase), n, span, want))
            changed.append(f"{phase}: 묶음 {bid} — {want}")
        if state == "검증대기" and all(st in DONE_STATES for st in states):
            notes.append(f"묶음 {bid}의 카드({', '.join(ids)})가 모두 커밋됨 → /docket:verify {bid}")


def new_next(files, lay, phases, phase, waiting, lines, changed, notes):
    """STATUS의 다음 작업 줄."""
    nxt, left = next_task(files, lay, phases)
    if nxt is None:
        end = os.path.basename(phase)[:-3]
        nxt = (f"없음 — 남은 대기 카드 {left}개의 선행 작업이 끝나지 않음" if left
               else f"{end} 작업 끝 → /docket:verify (검증대기 {len(waiting)}개) 뒤 /docket:phase-end" if waiting
               else f"{end} 작업 끝 → /docket:phase-end")
    if not set_line(lines, "- 다음 작업:", nxt):
        notes.append("STATUS에 '- 다음 작업:' 줄이 없어 고치지 않음")
        return
    changed.append(f"STATUS: 다음 작업 {nxt}")
    first = nxt.split(" ", 1)[0]
    must = must_revise("\n".join(lines), first)
    if must:
        notes.append(f"{first} 전에 고칠 문서 {len(must)}건 → /docket:next가 개정부터 함")


def new_status(files, lay, phases, phase, tid, state, reason, waiting, changed, notes):
    """STATUS의 진행 중, 막힌 것, 검증대기, 다음 작업."""
    rel = lay.paths["status"]
    if not files.exists(rel):
        notes.append(f"STATUS 파일 {rel}이 없어 고치지 않음")
        return
    lines = files.read(rel).split("\n")
    was = next((x[len(RUN):] for x in lines if x.startswith(RUN)), "")
    # 이 작업을 시작하면 그 앞의 문서 개정은 끝난 것이다
    jobs = [j for j in split_run(was)[1] if not (state == "진행" and j == ("문서 개정", f"{tid} 전"))]
    prog = join_run([f"{tid} ({state})"] if state in ("진행", "막힘") else [], jobs)
    if set_line(lines, RUN, prog):
        changed.append(f"STATUS: 진행 중 {prog}")
    else:
        notes.append(f"STATUS에 '{RUN}' 줄이 없어 고치지 않음")
    listed = any(re.match(r"^- " + re.escape(tid) + r"(?![A-Za-z0-9])", line) for line in lines)
    if state == "막힘" or listed:
        if set_blocked(lines, tid, reason if state == "막힘" else None):
            changed.append("STATUS: 막힌 것 " + (f"{tid} 넣음" if state == "막힘" else f"{tid} 뺌"))
        elif state == "막힘":
            notes.append("STATUS에 '## 막힌 것' 절이 없어 고치지 않음")
    wtext = ", ".join(t + (f" (묶음 {b})" if b else "") for t, b in waiting) or "없음"
    if any(line.startswith("- 검증대기:") for line in lines) or waiting:
        if set_line(lines, "- 검증대기:", wtext, after="- 다음 작업:"):
            changed.append(f"STATUS: 검증대기 {wtext}")
    if state in DONE_STATES:
        new_next(files, lay, phases, phase, waiting, lines, changed, notes)
    files.set(rel, "\n".join(lines))


def main(argv):
    args = list(argv[1:])
    root = take_root(args)
    if root is None or len(args) < 2 or args[1] not in CARD_STATES:
        print(USAGE, file=sys.stderr)
        return 2
    tid, state = args[0], args[1]
    reason = " ".join(args[2:]).strip()
    if state == "막힘" and not reason:
        print("Docket card: 막힘에는 한 문장 이유가 필요합니다.", file=sys.stderr)
        return 2
    root, lay, code = open_repo(root, "Docket card")
    if code:
        return code
    if not re.fullmatch(lay.task_pattern, tid):
        print(f"Docket card: '{tid}'는 이 저장소의 작업 ID 형식이 아닙니다.", file=sys.stderr)
        return 1
    try:
        return change(root, lay, tid, state, reason)
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket card")
    except CannotWrite as e:
        print(f"Docket card: {e}", file=sys.stderr)
        return 1


def change(root, lay, tid, state, reason):
    """카드, 목록 줄, 묶음 줄, STATUS를 함께 바꾼다. 종료 코드를 돌려준다."""
    files = Files(root)
    phases = phase_files(files, lay)
    hit = None
    for ph in phases:
        for n, lid, _, was, span in list_lines(lay, files.read(ph)):
            if lid == tid:
                hit = (ph, n, was, span)
    if not hit:
        print(f"Docket card: 단계 파일 목록에서 {tid}를 찾지 못했습니다. 옛 형식 작업이면 /docket:plan {tid}로 카드로 바꾸세요. 보관했거나 기록 전용(paths.records)인 단계 문서는 보지 않습니다.", file=sys.stderr)
        return 1
    phase, n, was, span = hit
    if was not in CARD_STATES:  # 이름에 든 —를 상태로 읽었을 수 있다
        print(f"Docket card: {phase}의 {tid} 목록 줄에서 상태 '{was}'를 알 수 없어 고치지 않았습니다. 줄 끝에 ' — 대기'처럼 상태를 적으세요.", file=sys.stderr)
        return 1
    card_rel = lay.card_dir(phase) + tid + ".md"
    if not files.exists(card_rel):
        print(f"Docket card: 카드 파일 {card_rel}이 없습니다.", file=sys.stderr)
        return 1
    text = files.read(card_rel)
    if card_field(text, "상태") is None:
        print(f"Docket card: {card_rel}에 '- 상태:' 줄이 없습니다.", file=sys.stderr)
        return 1

    old, status = state_word(card_field(text, "상태")), lay.paths["status"]
    if state == "진행" and old != "진행" and files.exists(status):
        must = must_revise(files.read(status), tid)
        if must:
            print(f"Docket card: {tid} 전에 고칠 문서가 {len(must)}건 있어 시작하지 않았습니다. 아무것도 바꾸지 않았습니다.", file=sys.stderr)
            for x in must:
                print("- " + x, file=sys.stderr)
            print("개정하고 그 줄을 지우거나, 이 작업과 관계없으면 이유를 적어 '다음 개정 때'로 바꾼 뒤 다시 하세요.", file=sys.stderr)
            return 3
    draft = open_mockups(text) if state == "진행" else []
    if draft:
        print(f"Docket card: {tid}의 시안이 확정되지 않아 시작하지 않았습니다. 아무것도 바꾸지 않았습니다.", file=sys.stderr)
        for name, _, st in draft:
            print("- 시안: " + (f"{name} — {st}" if name else st), file=sys.stderr)
        print(f"/docket:ui {tid}로 시안을 만들고 확정한 뒤 다시 하세요. 시안 없이 하기로 했으면 그 줄을 지웁니다.", file=sys.stderr)
        return 3

    # 새 글을 모두 구한 뒤 한꺼번에 쓴다. 구하는 도중에 멈추면 아무것도 바뀌지 않는다
    word = f"막힘({reason})" if state == "막힘" else state
    text = re.sub(r"^- 상태:.*$", lambda m: "- 상태: " + word, text, count=1, flags=re.M)
    text, spent = stamp_card(text, old, state, root, tid)
    files.set(card_rel, text)
    files.set(phase, put_word(files.read(phase), n, span, state))
    changed, notes = [f"{card_rel}: 상태 {word}"] + ([f"{card_rel}: {spent}"] if spent else []) + [f"{phase}: 목록 줄 — {state}"], []
    new_batches(files, lay, phase, tid, state, changed, notes)
    waiting = pending(files, lay, phases)
    limit = lay.pending_verify
    if state == "검증대기" and len(waiting) >= limit:
        notes.append(f"검증대기 카드가 {len(waiting)}개 (기준 {limit}) → 다음 작업 전에 /docket:verify")
    new_status(files, lay, phases, phase, tid, state, reason, waiting, changed, notes)
    files.save()

    print(f"Docket card: {tid} → {word}")
    for c in changed:
        print("- " + c)
    for x in notes:
        print("- 참고: " + x)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
