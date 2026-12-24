"""작업 카드의 시작·끝 시각과 걸린 시간 (conventions §6). docket_card.py가 상태를 바꿀 때 부른다.

카드 파일의 `- 상태:` 줄 아래에 적는다:
  - 시작: 2026-12-23 21:50          처음 진행이 된 때
  - 다시 시작: 2026-12-24 09:10     막힘이나 완료 뒤에 다시 진행이 된 때 (끝나면 지움)
  - 끝: 2026-12-23 22:43            완료나 검증대기가 된 때
  - 걸린 시간: 41분 (답 기다림 12분 제외)
걸린 시간은 이 PC의 Claude Code 대화 기록에서 Claude가 일한 구간만 더한다. 사용자의 말이나 고른 답을 기다린
구간과 대화가 없던 구간은 뺀다. 권한 승인을 기다린 시간은 기록으로 가릴 수 없어 들어간다. 대화 기록을
찾지 못하면 시작부터 끝까지를 그대로 적고 `(답 기다림 포함)`이라고 쓴다. 어림값이다.
"""
import glob
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import DONE_STATES, card_field  # noqa: E402

FORMAT = "%Y-%m-%d %H:%M"


def _stamp(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _transcripts(root):
    base = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
    dirs = {os.path.join(base, re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root)))}
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if sid and re.fullmatch(r"[\w-]+", sid):
        dirs.update(os.path.dirname(p) for p in glob.glob(os.path.join(base, "*", sid + ".jsonl")))
    return [p for d in dirs for p in glob.glob(os.path.join(glob.escape(d), "*.jsonl"))]


def _spans(path):
    """대화 하나에서 Claude가 일한 구간들. 사람의 말이나 질문의 답 바로 앞은 기다린 시간이라 뺀다."""
    spans, prev, asked = [], None, set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"timestamp"' not in line or ('"user"' not in line and '"assistant"' not in line):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("type") not in ("user", "assistant") or d.get("isSidechain"):
                continue
            at = _stamp(d.get("timestamp"))
            if at is None:
                continue
            content = (d.get("message") or {}).get("content")
            blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
            waited = False
            if d["type"] == "assistant":
                asked.update(b.get("id") for b in blocks if b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion")
            elif any(b.get("type") == "tool_result" for b in blocks):
                waited = any(b.get("tool_use_id") in asked for b in blocks)
            else:  # 뒤에서 돌던 일이 끝났다는 알림이나 스킬 본문은 사람의 말이 아니다
                waited = not d.get("isMeta") and d.get("promptSource") != "system" and (d.get("origin") or {}).get("kind") in (None, "human")
            if prev is not None and at > prev and not waited:
                spans.append((prev, at))
            prev = max(at, prev or at)
    return spans


def worked(root, tid, start, end):
    """start~end 사이에 이 작업을 다룬 대화들이 일한 초. 대화 기록이 없으면 None."""
    spans = []
    for p in _transcripts(root):
        try:
            if os.path.getmtime(p) < start:
                continue
            with open(p, encoding="utf-8", errors="replace") as f:
                if not any(tid in line for line in f):
                    continue
            spans += [(max(a, start), min(b, end)) for a, b in _spans(p) if b > start and a < end]
        except OSError:
            continue
    if not spans:
        return None
    total, last = 0, start
    for a, b in sorted(spans):  # 겹친 구간은 한 번만 센다
        if b > last:
            total += b - max(a, last)
            last = b
    return total


def _minutes(text):
    m = re.match(r"\s*(?:(\d+)시간)?\s*(?:(\d+)분)?", text)
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def _show(n):
    return f"{n // 60}시간" + (f" {n % 60}분" if n % 60 else "") if n >= 60 else f"{n}분"


def stamp_card(text, old, new, root, tid, now=None):
    """카드 본문에 시각을 적어 돌려준다: (본문, 바뀐 것 한 줄 또는 None)."""
    if (old == "진행") == (new == "진행"):
        return text, None
    now = now or datetime.now()

    v = {k: card_field(text, k) or "" for k in ("시작", "다시 시작", "끝", "걸린 시간")}
    if new == "진행":
        v["다시 시작" if v["시작"] else "시작"] = now.strftime(FORMAT)
        v["끝"] = ""
        msg = "시작 " + now.strftime("%H:%M")
    else:
        try:
            start = datetime.strptime(v["다시 시작"] or v["시작"], FORMAT)
        except ValueError:
            return text, None  # 시작을 적지 않은 카드 (이 기능이 생기기 전에 시작함)
        a, b = start.timestamp(), max(now.timestamp(), start.timestamp())
        w = worked(root, tid, a, b)
        prev = v["걸린 시간"]
        spent = _minutes(prev) + round((b - a if w is None else w) / 60)
        wait = re.search(r"답 기다림 ([^)]*?) 제외", prev)
        wait = (_minutes(wait.group(1)) if wait else 0) + (0 if w is None else round((b - a - w) / 60))
        note = " (답 기다림 포함)" if w is None or "포함" in prev else f" (답 기다림 {_show(wait)} 제외)" if wait else ""
        v["걸린 시간"] = _show(max(spent, 1)) + note
        v["다시 시작"] = ""
        if new in DONE_STATES:
            v["끝"] = now.strftime(FORMAT)
        msg = "걸린 시간 " + v["걸린 시간"]
    text = re.sub(r"^- (?:시작|다시 시작|끝|걸린 시간):.*\n?", "", text, flags=re.M)
    add = "".join(f"\n- {k}: {x}" for k, x in v.items() if x)
    return re.sub(r"^- 상태:.*$", lambda m: m.group(0) + add, text, count=1, flags=re.M), msg
