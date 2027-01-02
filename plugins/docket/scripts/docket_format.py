"""Docket 문서 형식 읽기: 작업·묶음·시안 상태값, 문서 머리말의 상태와 리비전, 변경 이력, 카드 필드, 시안 줄, 목록 줄, 묶음 줄, 옛 형식의 작업, 단계 목록, 명령 표, 코드 거르기, 링크, STATUS의 고칠 문서와 진행 중 값.

docket_card.py, docket_precheck.py, docket_job.py, docket_time.py, docket_relocate.py, docket_rev.py, docket_archive.py가 함께 쓴다 (ADR-0001). 글을 받아
값을 돌려주며, 파일을 읽거나 쓰지 않는다. lay는 docket_paths.py의 Layout이다. 형식은 conventions §4, §6, §9, §16에 있다. 표준 라이브러리만 쓴다.
"""
import os
import re
from urllib.parse import unquote

CARD_STATES = ("대기", "진행", "검증대기", "완료", "막힘")
DONE_STATES = ("완료", "검증대기")  # 뒤 작업을 시작해도 되는 상태
BATCH_STATES = ("대기", "완료")
MOCKUP_STATES = ("필요", "초안", "확정")
OPEN_MOCKUPS = ("필요", "초안")  # 카드를 시작할 수 없는 시안 상태

JOBS = ("문서 개정", "구조 점검", "묶음 검증", "단계 정리")
STAMPS = ("시작", "다시 시작", "멈춘 때", "끝", "걸린 시간", "시간 나눔", "쉰 때")  # 카드의 시간 필드. 카드에 적는 순서다
JOB_RE = re.compile(r"^(" + "|".join(JOBS) + r")(?:\s*\(([^)]*)\))?$")
RUN = "- 진행 중:"

INLINE = re.compile(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")


# 코드 거르기

def in_code(lines):
    """줄마다 코드 블록 안인지 (Markdown 규칙). 닫지 않은 블록은 끝까지 코드이고, 한 줄로 여닫은 ```x```는 블록이 아니다."""
    out, fence = [], 0  # 여는 줄의 백틱 수
    for line in lines:
        m = re.match(r"\s*(`{3,})([^`]*)$", line)
        out.append(bool(fence or m))
        if fence and m and len(m.group(1)) >= fence and not m.group(2).strip():
            fence = 0
        elif not fence and m:
            fence = len(m.group(1))
    return out


def plain_lines(text):
    """코드 블록 밖의 줄: [(줄 번호, 줄)]. 줄 안의 코드 표시는 그대로 둔다."""
    lines = text.split("\n")
    return [(n, line) for n, (line, code) in enumerate(zip(lines, in_code(lines))) if not code]


def code_spans(text):
    """코드 블록과 줄 안의 코드의 자리: [(시작, 끝)]."""
    out, at, lines = [], 0, text.split("\n")
    for line, code in zip(lines, in_code(lines)):
        out += [(at, at + len(line))] if code else [(at + m.start(), at + m.end()) for m in INLINE.finditer(line)]
        at += len(line) + 1
    return out


def strip_code(text):
    """코드 블록과 줄 안의 코드를 지운 글. 줄 수는 그대로다."""
    out, at = [], 0
    for a, b in code_spans(text):
        out.append(text[at:a])
        at = b
    return "".join(out) + text[at:]


# 링크

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REWRITE = re.compile(r"(\]\()([^)\s]+)(\))")  # 링크의 주소만 고쳐 쓸 때 (map_links). LINK와 달리 글은 보지 않는다. 글에 `]`가 들었거나 앞이 코드라 잘렸어도 고친다


def link_path(target):
    """링크가 가리키는 파일의 상대 경로. 밖의 주소와 같은 문서의 절이면 None.

    `#절`을 떼고 `%20`, `%25`를 푸는 것은 보드의 inside와 같다 (conventions §16). inside는 저장소 밖(`/`, `C:/`)과 잘못된 `%`를 열지 않지만,
    여기서는 경로로 돌려준다: 글자 하나 뒤의 콜론은 주소가 아니라 드라이브로 보고, UTF-8로 풀 수 없는 글은 풀지 않는다."""
    path = target.split("#")[0]
    if not path or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]+:", path):
        return None
    try:
        return unquote(path, errors="strict")
    except UnicodeDecodeError:
        return path


def link_text(path, was):
    """링크 was를 고쳐 쓸 때 새 경로 path를 적을 글. 링크를 끊거나 다르게 읽히는 글자를 `%`로 적는다.

    was에 그대로 적혀 있던 글자는 두어야 한다: `a_(1).md`는 정상 링크이고, REWRITE는 첫 `)` 앞까지만 준다."""
    old = was.split("#")[0]
    keep = {c for c in "()<>?" if c in old} | ({"%"} if link_path(was) == old and link_path(path) == path else set())  # 풀 것이 없는 `%`는 글자 그대로다
    return re.sub(r"[%#?()<>:\s\x00-\x1f]", lambda m: m.group() if m.group() in keep else "".join(f"%{b:02X}" for b in m.group().encode("utf-8")), path)


def map_links(text, change):
    """코드 밖에 있는 링크의 주소를 change(주소)의 답으로 바꾼 글. 코드 안의 [x](y)는 링크가 아니다."""
    def put(m):
        return m.group(1) + change(m.group(2)) + m.group(3)

    out, at = [], 0
    for a, b in code_spans(text):
        out += [REWRITE.sub(put, text[at:a]), text[a:b]]
        at = b
    return "".join(out) + REWRITE.sub(put, text[at:])


def link_target(doc, target):
    """doc의 링크가 가리키는 저장소 기준 경로. 밖의 주소와 같은 문서의 절이면 None."""
    path = link_path(target)
    return None if path is None else os.path.normpath(os.path.join(os.path.dirname(doc), path)).replace("\\", "/")


def moved_link(target, old, new, moved=lambda path: None):
    """문서가 old에서 new로 옮겨 갈 때 같은 곳을 가리키는 링크 주소. 경로는 모두 저장소 기준이다.

    moved(경로)는 링크가 가리키는 파일이나 폴더의 새 자리이고, 옮기지 않으면 None. 고칠 것이 없거나 저장소 밖의 주소면 그대로 준다."""
    path = link_path(target)
    if path is None or re.match(r"/|[a-zA-Z]:", path):
        return target
    full = link_target(old, target)
    to = moved(full) or full
    if to == full and os.path.dirname(old) == os.path.dirname(new):  # 돌아가는 모양의 링크도 적힌 그대로 둔다
        return target
    to = os.path.relpath(to, os.path.dirname(new) or ".").replace("\\", "/")
    if to == os.path.normpath(path).replace("\\", "/"):
        return target
    _, sharp, anchor = target.partition("#")
    return link_text(to + ("/" if path.endswith("/") else ""), target) + sharp + anchor


# 문서 머리말

def doc_state(text):
    """문서 머리말의 상태 (conventions §4): `초안`, `확정`, `대체됨 → ADR-0002`. 앞의 여덟 줄에서 첫 절 앞까지만 찾고, 없으면 None."""
    head = re.split(r"^#{2,}\s", "\n".join(text.splitlines()[:8]), maxsplit=1, flags=re.M)[0]  # 옛 형식 작업(`### T-020`)의 상태를 읽지 않게
    m = re.search(r"- 상태: ([^\s]+(?: → \S+)?)", head)
    return m.group(1) if m else None


def revision_head(text):
    """문서 머리말의 리비전: ((1, 3), 그 줄 번호, `최근 개정` 줄 번호). 날짜까지 둘 다 읽을 수 없으면 None. 찾는 범위는 doc_state와 같다."""
    rev = day = None
    for n, line in plain_lines(text):
        if n >= 8 or re.match(r"#{2,}\s", line):
            break
        m = re.search(r"- 리비전: (\d+)\.(\d+)(?![\w.])", line)
        if m and not rev:
            rev = (int(m.group(1)), int(m.group(2))), n
        if day is None and re.search(r"최근 개정: \d{4}-\d{2}-\d{2}(?!\d)", line):
            day = n
    return (*rev, day) if rev and day is not None else None


HISTORY_ROW = re.compile(r"^\|\s*\d+\.\d+\s*\|")  # 변경 이력의 줄. 지난 일의 기록이라 글로 적힌 경로를 고치지 않는다


def table_cells(line):
    """표 한 줄의 칸. `\\|`는 칸을 나누지 않는다."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", re.sub(r"(?<!\\)\|$", "", line.strip())[1:])]


def history(text):
    """`## 변경 이력`의 표 (conventions §4): ([(줄 번호, (1, 3), [칸 넷])], 표의 마지막 줄 번호, `이전 이력` 줄 번호 또는 None, 그 링크 또는 None).

    절이 하나가 아니거나, 칸이 다른 줄이나 표에서 떨어진 줄이 있으면 None. 줄이 아직 없는 표는 빈 목록이다."""
    plain = plain_lines(text)
    at = [i for i, (_, line) in enumerate(plain) if re.match(r"## 변경 이력(\s|$)", line)]
    if len(at) != 1:
        return None
    sec = plain[at[0] + 1:]
    sec = sec[:next((i for i, (_, line) in enumerate(sec) if re.match(r"#{1,2}\s", line)), len(sec))]
    top = next((i for i, (_, line) in enumerate(sec) if line.startswith("|")), None)
    if top is None or table_cells(sec[top][1]) != ["리비전", "날짜", "바뀐 내용", "이유"]:
        return None
    table = []
    for n, line in sec[top:]:
        if not line.startswith("|"):
            break
        table.append((n, table_cells(line)))
    rest = [line for n, line in sec[top + len(table):] if line.lstrip().startswith("|")]  # 앞에 공백이 있거나 빈 줄로 떨어진 이력 줄
    if rest or len(table) < 2 or not all(re.fullmatch(r":?-+:?", c) for c in table[1][1]):
        return None
    rows = []
    for n, cells in table[2:]:
        m = re.fullmatch(r"(\d+)\.(\d+)", cells[0])
        if not m or len(cells) != 4:
            return None
        rows.append((n, (int(m.group(1)), int(m.group(2))), cells))
    older = next(((n, line) for n, line in sec[top:] if line.startswith("이전 이력:")), (None, ""))
    link = LINK.search(older[1])
    return rows, table[-1][0], older[0], link.group(1) if link else None


def cell_spans(line):
    """표 한 줄의 칸마다 앞뒤 공백을 뺀 (시작, 끝). 나누는 기준은 table_cells와 같다: `\\|`가 아닌 `|`는 줄 안의 코드에 있어도 칸을 나누고, 줄 끝의 `|`는 없어도 된다."""
    bars = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
    if bars and line[bars[-1] + 1:].strip():
        bars.append(len(line))
    return [(b - len(line[a + 1:b].lstrip()), a + 1 + len(line[a + 1:b].rstrip()) if line[a + 1:b].strip() else b) for a, b in zip(bars, bars[1:])]


def phase_rows(text):
    """단계 목록의 `## 단계` 표 (conventions §6): ([칸 이름], [(줄 번호, [칸마다 (시작, 끝)])]). 절이나 줄이 없으면 None.

    자리는 그 줄의 글에서 센다."""
    out, on = [], False
    for n, line in plain_lines(text):
        if line.startswith("## "):
            on = not out and re.match(r"## 단계\s*$", line) is not None
        elif on and line.startswith("|"):
            out.append((n, line))
    if len(out) < 3:
        return None
    return [out[0][1][a:b] for a, b in cell_spans(out[0][1])], [(n, cell_spans(line)) for n, line in out[2:]]


def command_rows(text):
    """기술 스택 문서에서 `명령` 칸이 있는 표의 줄: [(첫 칸의 글, [명령])]. 명령은 칸에 든 줄 안의 코드이고, 코드가 없으면 칸의 글이다. `\\|`는 명령의 `|`다."""
    out, at, rows, count = [], None, 0, 0
    for _, line in plain_lines(text):
        if not line.startswith("|"):
            at = None
            continue
        cells = [line[a:b].replace("\\|", "|") for a, b in cell_spans(line)]
        if at is None:
            at, rows = cells.index("명령") if "명령" in cells[1:] else -1, 0
            count = len(cells)
            continue
        rows += 1
        if at > 0 and rows > 1 and at < len(cells) and (len(cells) <= count or at == count - 1):  # 칸이 밀렸으면 명령 칸이 마지막일 때만 믿는다
            out.append((cells[0], [m.group().strip("`").strip() for m in INLINE.finditer(cells[at])] or [cells[at].strip("` ")]))  # 칸이 밀려 여는 표시만 남은 코드
    return out


# 카드 파일

def field_items(text):
    """`- 필드: 값` 줄 모두: [(필드, 값)]. 값이 비어 있고 아래에 들여 쓴 줄이 이어지면 그것을 값으로 본다.

    콜론 앞에 공백이 있으면 필드가 아니다 (고쳐 쓰는 쪽이 `- 상태:`를 찾으므로 같은 모양만 읽는다). 코드 블록 안의 줄도 읽는다."""
    out, lines = [], text.split("\n")
    for n, line in enumerate(lines):
        m = re.match(r"^- ([^:]*[^:\s]):(.*)$", line)
        if not m:
            continue
        value = m.group(2).strip()
        if not value:
            more = []
            for nxt in lines[n + 1:]:
                if not nxt.strip() or not nxt.startswith((" ", "\t")):
                    break
                more.append(nxt.strip())
            value = " ".join(more)
        out.append((m.group(1).strip(), value))
    return out


def card_fields(text):
    """카드의 {필드: 값}. 두 번 적은 필드는 첫 줄을 쓴다."""
    out = {}
    for name, value in field_items(text):
        out.setdefault(name, value)
    return out


def card_field(text, name):
    """카드 필드 하나의 값. 없으면 None."""
    return card_fields(text).get(name)


def state_word(value):
    """`상태` 값의 첫 낱말: `막힘(이유)` → 막힘."""
    return re.split(r"[\s(]", value or "", maxsplit=1)[0]


def is_done(value):
    return (value or "").startswith(DONE_STATES)


def merged_ids(lay, text):
    """합쳐서 없어진 카드: 남은 카드의 `- 합친 작업: T-013, T-014`."""
    return lay.task_re.findall(card_field(text, "합친 작업") or "")


def mockups(text):
    """카드의 `- 시안:` 줄 모두 (conventions §16): [(화면, 링크, 상태)]. 값 아래에 들여 쓴 줄은 줄마다 하나로 읽는다.

    `필요`는 화면과 링크가 빈 글이다. 한 줄에 링크가 여럿이면 링크마다 다음 링크 앞까지에서 상태를 읽는다. 상태를 적지 않은 옛 줄은 상태가 빈 글이고, 알 수 없는 말은 그대로 돌려준다.
    보드의 mockups와 같은 기준이다."""
    out, more = [], False
    for _, line in plain_lines(text):
        m = re.match(r"^- 시안:(.*)$", line)
        if m:
            value = m.group(1).strip()
            more = not value
        elif more and line.strip() and line[0] in " \t":
            value = re.sub(r"^-\s+", "", line.strip())
        else:
            more = False
            continue
        if not value or value.startswith("{{") or re.match(r"없음(?![가-힣])", value):
            continue
        links = list(re.finditer(r"\[([^\]]*)\]\(([^)\s]+)\)", value))
        for link, end in zip(links, [x.start() for x in links[1:]] + [len(value)]):
            words = re.findall(r"(?:[—–]|\s-\s)\s*([^\s,(—–]+)", value[link.end():end])
            out.append((link.group(1), link.group(2), next((w for w in words if w in MOCKUP_STATES), words[0] if words else "")))
        if not links:
            out.append(("", "", "필요" if re.match(r"필요(?![가-힣]|\s*없)", value) else value))
    return out


def open_mockups(text):
    """확정되지 않아 카드를 시작할 수 없게 하는 시안."""
    return [m for m in mockups(text) if m[2] in OPEN_MOCKUPS]


# 단계 파일

def list_item(lay, line):
    """목록 줄 `- [ID](링크) 이름 — 상태`: (ID, 링크, 이름, 상태 낱말, 상태 낱말 위치). 목록 줄이 아니면 None.

    상태 낱말은 마지막 — 뒤에 있다 (이름에 —가 있어도 됨). 상태를 읽을 수 없으면 낱말은 빈 글, 위치는 None."""
    m = re.match(r"^- \[(" + lay.task_pattern + r")\]\(([^)\s]+)\)(.*)$", line)
    if not m:
        return None
    st = re.match(r"(.*)—\s*([^\s,(—]+)[^—]*$", m.group(3))
    if not st:
        return m.group(1), m.group(2), m.group(3).strip(), "", None
    return m.group(1), m.group(2), st.group(1).strip(), st.group(2), (m.start(3) + st.start(2), m.start(3) + st.end(2))


def batch_item(lay, line):
    """묶음 줄 `- 묶음 B1 (ID, ID): 느린 검증 — 상태`: (묶음 ID, [작업 ID], 느린 검증, 상태 낱말, 상태 낱말 위치). 형식이 틀리면 None."""
    m = re.match(r"^- 묶음 (B\d+) \(([^)]*)\):\s*(.*?)\s*—\s*([^\s,(—]+)[^—]*$", line)
    return (m.group(1), lay.task_re.findall(m.group(2)), m.group(3), m.group(4), m.span(4)) if m else None


def list_lines(lay, text):
    """상태가 있는 목록 줄: [(줄 번호, ID, 이름, 상태 낱말, 상태 낱말 위치)]."""
    items = [(n, list_item(lay, line)) for n, line in plain_lines(text)]
    return [(n, i[0], i[2], i[3], i[4]) for n, i in items if i and i[4]]


def batch_lines(lay, text):
    """묶음 줄: [(줄 번호, 묶음 ID, [작업 ID], 상태 낱말, 상태 낱말 위치)]."""
    items = [(n, batch_item(lay, line)) for n, line in plain_lines(text)]
    return [(n, i[0], i[1], i[3], i[4]) for n, i in items if i]


# 옛 형식의 작업 (conventions §6)

def heading_task(lay, line):
    """`# T-001 이름` 제목 줄: (# 개수, ID). 아니면 None. 카드 파일의 첫 줄은 #이 하나, 단계 파일 안 옛 카드는 둘에서 넷."""
    m = re.match(r"^(#{1,4})\s+(" + lay.task_pattern + r")(?![A-Za-z0-9])", line)
    return (len(m.group(1)), m.group(2)) if m else None


def checkbox_task(lay, line):
    """`- [ ] **P2-07 제목**` 줄: (ID, 표시했는지). 아니면 None."""
    m = re.match(r"^\s*- \[([ xX])\]\s+\**(" + lay.task_pattern + r")(?![A-Za-z0-9])", line)
    return (m.group(2), m.group(1) != " ") if m else None


def archived_task(lay, line):
    """보관된 단계의 `- T-001 이름 — 완료` 줄: ID. 아니면 None."""
    m = re.match(r"^- (" + lay.task_pattern + r")\s.*— 완료", line)
    return m.group(1) if m else None


def phase_tasks(lay, texts):
    """단계 파일들에 적힌 작업: {작업 ID: 끝났는지}. 목록 줄은 상태를 카드에서 읽어야 하므로 끝나지 않은 것으로 둔다."""
    out = {}
    for text in texts:
        sec = None
        for _, line in plain_lines(text):
            b, h, i = checkbox_task(lay, line), heading_task(lay, line), list_item(lay, line)
            old = h[1] if h and h[0] > 1 else None
            if line.startswith("#"):
                sec = old
            if b:
                out[b[0]] = b[1]
            elif old or i:
                out.setdefault(old or i[0], False)
            elif sec and is_done(card_field(line, "상태")):
                out[sec] = True
    return out


# STATUS

def must_revise(status_text, task_id):
    """STATUS `## 고칠 문서`에서 `<작업 ID> 전에`인 줄 (conventions §9). 옛 STATUS는 제목에 /docket:revise가 있는 절."""
    secs, name = {}, None
    for _, line in plain_lines(status_text):
        if line.startswith("## "):
            name = line[3:].strip()
            secs.setdefault(name, [])
        elif name and line.startswith("- "):
            secs[name].append(line[2:].strip())
    key = next((k for k in secs if k.startswith("고칠 문서")), None) or next((k for k in secs if "/docket:revise" in k), None)
    rx = re.compile(r"(?<![A-Za-z0-9-])" + re.escape(task_id) + r"\s*전에")
    return [x for x in secs.get(key, []) if rx.search(x)]


def split_run(value):
    """`진행 중` 값을 (작업 카드 쪽 [글], 특수 작업 [(종류, 대상)])으로 나눈다."""
    rest, jobs = [], []
    for part in (x.strip() for x in value.split(" · ")):
        m = JOB_RE.match(part)
        if m:
            jobs.append((m.group(1), (m.group(2) or "").strip()))
        elif part and part != "없음" and not part.startswith("{{"):
            rest.append(part)
    return rest, jobs


def join_run(rest, jobs):
    return " · ".join(list(rest) + [k + (f" ({t})" if t else "") for k, t in jobs]) or "없음"
