"""Docket 작업 카드 상태 바꾸기: 카드 파일, 단계 파일 목록 줄, STATUS를 한 번에 고친다.

사용법: sh <plugin>/scripts/docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [막힘 이유] [--root 저장소]
        python docket_card.py <작업 ID> <상태> [막힘 이유] [--root 저장소]

고치는 것 (conventions §6):
  카드 파일      `- 상태:` 줄 (막힘은 `막힘(<이유>)`), 시작·끝 시각과 걸린 시간 (docket_time.py)
  단계 파일      목록 줄 `- [ID](...) 이름 — <상태>`의 상태 낱말
  STATUS         `- 진행 중:` (진행·막힘이면 `<ID> (<상태>)`, 아니면 `없음`. 함께 적힌 특수 작업은 남긴다, docket_job.py),
                 `## 막힌 것` (막힘이면 `- <ID>: <이유>`, 풀리면 그 줄을 빼고 비면 `- 없음`),
                 `- 검증대기:` (검증대기 카드 목록, 묶음 표시),
                 검증대기·완료이면 `- 다음 작업:`을 목록 순서에서 선행 작업이 끝난(완료 또는
                 검증대기) 첫 `대기` 카드로 (없으면 묶음 검증이나 단계 끝 안내).
                 최근 작업 표와 그 밖의 줄은 스킬이 쓴다.
  묶음 줄        `- 묶음 B1 (T-012, T-013): <느린 검증> — 대기`: 묶음의 카드가 모두 완료이면 완료,
                 아니면 대기 (conventions §6 묶음 검증).
진행으로 바꿀 때 STATUS `## 고칠 문서`에 `<ID> 전에`인 줄이 있으면 아무것도 고치지 않고 멈춘다 (conventions §9).
종료 코드 0 = 고침, 3 = 문서를 먼저 고쳐야 함, 1 = 고칠 수 없음 (카드를 못 찾음 등), 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_job import join_run, split_run  # noqa: E402
from docket_paths import load_marker, Layout, marker_path, must_revise  # noqa: E402
from docket_time import stamp_card  # noqa: E402

STATES = ("대기", "진행", "검증대기", "완료", "막힘")
USAGE = "사용법: docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [막힘 이유] [--root 폴더]"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def in_code(lines):
    """줄마다 코드 블록 안인지."""
    out, inside = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            out.append(True)
            inside = not inside
            continue
        out.append(inside)
    return out


def phase_files(root, lay):
    found = []
    for g in lay.phases:
        for p in sorted(glob.glob(os.path.join(root, g))):
            r = os.path.relpath(p, root).replace("\\", "/")
            if lay.is_phase(r) and r not in found:
                found.append(r)
    return found


def list_lines(root, lay, phase):
    """단계 파일 목록 줄: [(줄 번호, ID, 이름, 상태 낱말, 상태 낱말 위치)]."""
    # 상태 낱말은 마지막 — 뒤 (이름에 —가 있어도 됨)
    rx = re.compile(r"^- \[(" + lay.task_pattern + r")\]\(([^)\s]+)\)\s*(.*)\s—\s*([^\s,(—]+)[^—]*$")
    lines = read(os.path.join(root, phase)).splitlines()
    out = []
    for n, (line, code) in enumerate(zip(lines, in_code(lines))):
        m = None if code else rx.match(line)
        if m:
            out.append((n, m.group(1), m.group(3), m.group(4), m.span(4)))
    return out


def batch_lines(root, lay, phase):
    """묶음 줄: [(줄 번호, 묶음 ID, [작업 ID], 상태 낱말, 상태 낱말 위치)]."""
    rx = re.compile(r"^- 묶음 (B\d+) \(([^)]*)\):.*\s—\s*([^\s,(—]+)[^—]*$")
    lines = read(os.path.join(root, phase)).splitlines()
    out = []
    for n, (line, code) in enumerate(zip(lines, in_code(lines))):
        m = None if code else rx.match(line)
        if m:
            out.append((n, m.group(1), lay.task_re.findall(m.group(2)), m.group(3), m.span(3)))
    return out


def card_field(text, name):
    m = re.search(r"^- " + re.escape(name) + r":(.*)$", text, flags=re.M)
    return m.group(1).strip() if m else None


def card_state(root, lay, phase, tid):
    path = os.path.join(root, lay.card_dir(phase) + tid + ".md")
    if not os.path.isfile(path):
        return None
    st = card_field(read(path), "상태") or ""
    return re.split(r"[\s(]", st, 1)[0]


def next_task(root, lay, phases):
    """목록 순서에서 선행 작업이 모두 완료(또는 검증대기)인 첫 대기 카드. 없으면 (None, 남은 대기 수)."""
    done, waiting = set(), []
    for ph in phases:
        for _, tid, name, _, _ in list_lines(root, lay, ph):
            st = card_state(root, lay, ph, tid)
            if st in ("완료", "검증대기"):
                done.add(tid)
            elif st == "대기":
                waiting.append((ph, tid, name))
    for ph, tid, name in waiting:
        pre = card_field(read(os.path.join(root, lay.card_dir(ph) + tid + ".md")), "선행 작업") or ""
        need = [i for i in lay.task_re.findall(pre) if i != tid]
        if all(i in done for i in need):
            return f"{tid} {name} (/docket:next)", len(waiting)
    return None, len(waiting)


def pending(root, lay, phases):
    """검증대기 카드: [(작업 ID, 묶음 ID 또는 None)]."""
    out = []
    for ph in phases:
        where = {t: bid for _, bid, ids, _, _ in batch_lines(root, lay, ph) for t in ids}
        for _, tid, _, _, _ in list_lines(root, lay, ph):
            if card_state(root, lay, ph, tid) == "검증대기":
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


def main(argv):
    args = list(argv[1:])
    root = os.environ.get("CLAUDE_PROJECT_DIR") or "."
    if "--root" in args:
        i = args.index("--root")
        if i + 1 >= len(args):
            print(USAGE, file=sys.stderr)
            return 2
        root = args[i + 1]
        del args[i:i + 2]
    if len(args) < 2 or args[1] not in STATES:
        print(USAGE, file=sys.stderr)
        return 2
    tid, state = args[0], args[1]
    reason = " ".join(args[2:]).strip()
    if state == "막힘" and not reason:
        print("Docket card: 막힘에는 한 문장 이유가 필요합니다.", file=sys.stderr)
        return 2
    root = os.path.abspath(root)
    if not marker_path(root):
        print("Docket card: Docket 저장소가 아닙니다 (docs/.docket.json 없음).", file=sys.stderr)
        return 2
    lay = Layout(load_marker(root))
    if not re.fullmatch(lay.task_pattern, tid):
        print(f"Docket card: '{tid}'는 이 저장소의 작업 ID 형식이 아닙니다.", file=sys.stderr)
        return 1

    phases = phase_files(root, lay)
    hit = None
    for ph in phases:
        for n, lid, _, _, span in list_lines(root, lay, ph):
            if lid == tid:
                hit = (ph, n, span)
    if not hit:
        print(f"Docket card: 단계 파일 목록에서 {tid}를 찾지 못했습니다. 옛 형식 작업이면 /docket:plan {tid}로 카드로 바꾸세요.", file=sys.stderr)
        return 1
    phase, n, (a, b) = hit
    card_rel = lay.card_dir(phase) + tid + ".md"
    card_path = os.path.join(root, card_rel)
    if not os.path.isfile(card_path):
        print(f"Docket card: 카드 파일 {card_rel}이 없습니다.", file=sys.stderr)
        return 1
    text = read(card_path)
    if not re.search(r"^- 상태:", text, flags=re.M):
        print(f"Docket card: {card_rel}에 '- 상태:' 줄이 없습니다.", file=sys.stderr)
        return 1

    spath = os.path.join(root, lay.paths["status"])
    if state == "진행" and card_state(root, lay, phase, tid) != "진행" and os.path.isfile(spath):
        must = must_revise(read(spath), tid)
        if must:
            print(f"Docket card: {tid} 전에 고칠 문서가 {len(must)}건 있어 시작하지 않았습니다. 아무것도 바꾸지 않았습니다.", file=sys.stderr)
            for x in must:
                print("- " + x, file=sys.stderr)
            print("개정하고 그 줄을 지우거나, 이 작업과 관계없으면 이유를 적어 '다음 개정 때'로 바꾼 뒤 다시 하세요.", file=sys.stderr)
            return 3

    word = f"막힘({reason})" if state == "막힘" else state
    old = card_state(root, lay, phase, tid)
    text = re.sub(r"^- 상태:.*$", lambda m: "- 상태: " + word, text, count=1, flags=re.M)
    text, spent = stamp_card(text, old, state, root, tid)
    write(card_path, text)
    ppath = os.path.join(root, phase)
    plines = read(ppath).split("\n")
    plines[n] = plines[n][:a] + state + plines[n][b:]
    write(ppath, "\n".join(plines))
    changed = [f"{card_rel}: 상태 {word}", f"{phase}: 목록 줄 — {state}"]
    if spent:
        changed.insert(1, f"{card_rel}: {spent}")
    notes = []

    # 묶음 줄: 묶음의 카드가 모두 완료이면 완료, 아니면 대기
    for bn, bid, ids, bst, (x, y) in batch_lines(root, lay, phase):
        if tid not in ids:
            continue
        states = [card_state(root, lay, phase, i) for i in ids]
        want = "완료" if all(st == "완료" for st in states) else "대기"
        if want != bst:
            plines = read(ppath).split("\n")
            plines[bn] = plines[bn][:x] + want + plines[bn][y:]
            write(ppath, "\n".join(plines))
            changed.append(f"{phase}: 묶음 {bid} — {want}")
        if state == "검증대기" and all(st in ("검증대기", "완료") for st in states):
            notes.append(f"묶음 {bid}의 카드({', '.join(ids)})가 모두 커밋됨 → /docket:verify {bid}")

    waiting = pending(root, lay, phases)
    limit = (load_marker(root).get("limits") or {}).get("pendingVerify", 5)
    if state == "검증대기" and isinstance(limit, int) and len(waiting) >= limit:
        notes.append(f"검증대기 카드가 {len(waiting)}개 (기준 {limit}) → 다음 작업 전에 /docket:verify")
    if os.path.isfile(spath):
        slines = read(spath).split("\n")
        was = next((x[len("- 진행 중:"):] for x in slines if x.startswith("- 진행 중:")), "")
        # 이 작업을 시작하면 그 앞의 문서 개정은 끝난 것이다
        jobs = [j for j in split_run(was)[1] if not (state == "진행" and j == ("문서 개정", f"{tid} 전"))]
        prog = join_run([f"{tid} ({state})"] if state in ("진행", "막힘") else [], jobs)
        if set_line(slines, "- 진행 중:", prog):
            changed.append(f"STATUS: 진행 중 {prog}")
        else:
            notes.append("STATUS에 '- 진행 중:' 줄이 없어 고치지 않음")
        listed = any(re.match(r"^- " + re.escape(tid) + r"(?![A-Za-z0-9])", line) for line in slines)
        if state == "막힘" or listed:
            if set_blocked(slines, tid, reason if state == "막힘" else None):
                changed.append("STATUS: 막힌 것 " + (f"{tid} 넣음" if state == "막힘" else f"{tid} 뺌"))
            elif state == "막힘":
                notes.append("STATUS에 '## 막힌 것' 절이 없어 고치지 않음")
        wtext = ", ".join(t + (f" (묶음 {b})" if b else "") for t, b in waiting) or "없음"
        if any(line.startswith("- 검증대기:") for line in slines) or waiting:
            if set_line(slines, "- 검증대기:", wtext, after="- 다음 작업:"):
                changed.append(f"STATUS: 검증대기 {wtext}")
        if state in ("완료", "검증대기"):
            nxt, left = next_task(root, lay, phases)
            if nxt is None:
                end = os.path.basename(phase)[:-3]
                nxt = (f"없음 — 남은 대기 카드 {left}개의 선행 작업이 끝나지 않음" if left
                       else f"{end} 작업 끝 → /docket:verify (검증대기 {len(waiting)}개) 뒤 /docket:phase-end" if waiting
                       else f"{end} 작업 끝 → /docket:phase-end")
            if set_line(slines, "- 다음 작업:", nxt):
                changed.append(f"STATUS: 다음 작업 {nxt}")
                first = nxt.split(" ", 1)[0]
                must = must_revise("\n".join(slines), first)
                if must:
                    notes.append(f"{first} 전에 고칠 문서 {len(must)}건 → /docket:next가 개정부터 함")
            else:
                notes.append("STATUS에 '- 다음 작업:' 줄이 없어 고치지 않음")
        write(spath, "\n".join(slines))
    else:
        notes.append(f"STATUS 파일 {lay.paths['status']}이 없어 고치지 않음")

    print(f"Docket card: {tid} → {word}")
    for c in changed:
        print("- " + c)
    for x in notes:
        print("- 참고: " + x)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
