"""Docket 문서 형식 읽기: 작업·묶음 상태값, 카드 필드, 목록 줄, 묶음 줄, 옛 형식의 작업, 코드 거르기, STATUS의 고칠 문서와 진행 중 값.

docket_card.py, docket_precheck.py, docket_job.py, docket_time.py, docket_relocate.py가 함께 쓴다 (ADR-0001). 글을 받아
값을 돌려주며, 파일을 읽거나 쓰지 않는다. lay는 docket_paths.py의 Layout이다. 형식은 conventions §6과 §9에 있다. 표준 라이브러리만 쓴다.

card와 precheck가 다르게 읽는 것이 있어 함수가 둘씩 있다. T-026에서 하나로 맞춘다:
  코드 거르기  in_code (card)     strip_code (precheck)     CODE (relocate, strip_code와 같은 기준)
  카드 필드    card_field (card)  card_fields (precheck)
  목록 줄      list_lines (card)  list_item (precheck)      phase_tasks의 item (상태를 못 읽는 줄도 작업으로 셈)
  묶음 줄      batch_lines (card) batch_item (precheck)
"""
import re

CARD_STATES = ("대기", "진행", "검증대기", "완료", "막힘")
DONE_STATES = ("완료", "검증대기")  # 뒤 작업을 시작해도 되는 상태
BATCH_STATES = ("대기", "완료")

JOBS = ("문서 개정", "구조 점검", "묶음 검증")
JOB_RE = re.compile(r"^(" + "|".join(JOBS) + r")(?:\s*\(([^)]*)\))?$")
RUN = "- 진행 중:"

CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)


# 코드 거르기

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


def strip_code(text):
    """코드 블록과 줄 안의 코드를 지운 글. 줄 수는 그대로다."""
    text = re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


# 카드 파일

def card_field(text, name):
    """`- 이름: 값` 줄의 값. 없으면 None."""
    m = re.search(r"^- " + re.escape(name) + r":(.*)$", text, flags=re.M)
    return m.group(1).strip() if m else None


def card_fields(card):
    """카드의 `- 필드: 값` 줄을 읽는다. 값이 비어 있고 아래에 들여 쓴 줄이 이어지면 그것을 값으로 본다."""
    fields = {}
    lines = card.splitlines()
    for n, line in enumerate(lines):
        m = re.match(r"^- ([^:\n]+):(.*)$", line)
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
        fields[m.group(1).strip()] = value
    return fields


def state_word(value):
    """`상태` 값의 첫 낱말: `막힘(이유)` → 막힘."""
    return re.split(r"[\s(]", value or "", maxsplit=1)[0]


def is_done(value):
    return (value or "").startswith(DONE_STATES)


def merged_ids(lay, text):
    """합쳐서 없어진 카드: 남은 카드의 `- 합친 작업: T-013, T-014`."""
    return lay.task_re.findall(card_field(text, "합친 작업") or "")


# 단계 파일

def list_lines(lay, text):
    """목록 줄: [(줄 번호, ID, 이름, 상태 낱말, 상태 낱말 위치)]."""
    # 상태 낱말은 마지막 — 뒤 (이름에 —가 있어도 됨)
    rx = re.compile(r"^- \[(" + lay.task_pattern + r")\]\(([^)\s]+)\)\s*(.*)\s—\s*([^\s,(—]+)[^—]*$")
    lines = text.splitlines()
    out = []
    for n, (line, code) in enumerate(zip(lines, in_code(lines))):
        m = None if code else rx.match(line)
        if m:
            out.append((n, m.group(1), m.group(3), m.group(4), m.span(4)))
    return out


def list_item(lay, line):
    """목록 줄 하나: (ID, 링크, 상태 낱말 또는 빈 글). 목록 줄이 아니면 None."""
    m = re.match(r"^- \[(" + lay.task_pattern + r")\]\(([^)\s]+)\)(.*)$", line)
    if not m:
        return None
    st = re.search(r"—\s*([^\s,(—]+)[^—]*$", m.group(3))  # 마지막 — 뒤 (이름에 —가 있어도 됨)
    return m.group(1), m.group(2), st.group(1) if st else ""


def batch_lines(lay, text):
    """묶음 줄: [(줄 번호, 묶음 ID, [작업 ID], 상태 낱말, 상태 낱말 위치)]."""
    rx = re.compile(r"^- 묶음 (B\d+) \(([^)]*)\):.*\s—\s*([^\s,(—]+)[^—]*$")
    lines = text.splitlines()
    out = []
    for n, (line, code) in enumerate(zip(lines, in_code(lines))):
        m = None if code else rx.match(line)
        if m:
            out.append((n, m.group(1), lay.task_re.findall(m.group(2)), m.group(3), m.span(3)))
    return out


def batch_item(lay, line):
    """묶음 줄 하나: (묶음 ID, [작업 ID], 느린 검증, 상태 낱말). 형식이 틀리면 None."""
    m = re.match(r"^- 묶음 (B\d+) \(([^)]*)\):\s*(.*?)\s*—\s*([^\s,(—]+)[^—]*$", line)
    return (m.group(1), lay.task_re.findall(m.group(2)), m.group(3), m.group(4)) if m else None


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
    item = re.compile(r"^- \[(" + lay.task_pattern + r")\]\(")
    for text in texts:
        lines, sec = text.splitlines(), None
        for line, code in zip(lines, in_code(lines)):
            if code:
                continue
            b, h, i = checkbox_task(lay, line), heading_task(lay, line), item.match(line)
            old = h[1] if h and h[0] > 1 else None
            if line.startswith("#"):
                sec = old
            if b:
                out[b[0]] = b[1]
            elif old or i:
                out.setdefault(old or i.group(1), False)
            elif sec and is_done(card_field(line, "상태")):
                out[sec] = True
    return out


# STATUS

def must_revise(status_text, task_id):
    """STATUS `## 고칠 문서`에서 `<작업 ID> 전에`인 줄 (conventions §9). 옛 STATUS는 제목에 /docket:revise가 있는 절."""
    secs, name = {}, None
    lines = status_text.splitlines()
    for line, code in zip(lines, in_code(lines)):
        if code:
            continue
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
