"""Docket 특수 작업(문서 개정, 구조 점검, 묶음 검증)이 진행 중임을 STATUS에 적고 지운다.

사용법: sh <plugin>/scripts/docket.sh job <문서개정|구조점검|묶음검증> <시작 [대상]|끝> [--root 저장소]

작업 카드가 아니므로 카드 파일이 없고, 상태는 STATUS `- 진행 중:` 줄에만 적는다 (conventions §6).
  - 진행 중: 문서 개정 (T-014 전)
  - 진행 중: T-012 (막힘) · 문서 개정 (T-012 전)      작업 카드의 상태와 함께 있을 수 있다
같은 종류를 다시 시작하면 대상만 바꾼다(이어서 하기). 다른 종류가 진행 중이면 아무것도 고치지 않는다.
종료 코드 0 = 고침(또는 고칠 것 없음), 3 = 다른 특수 작업이 진행 중, 1 = 고칠 수 없음, 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_paths import load_marker, Layout, marker_path, report_problems  # noqa: E402

KINDS = ("문서 개정", "구조 점검", "묶음 검증")
KIND_RE = re.compile(r"^(" + "|".join(KINDS) + r")(?:\s*\(([^)]*)\))?$")
PREFIX = "- 진행 중:"
USAGE = "사용법: docket.sh job <문서개정|구조점검|묶음검증> <시작 [대상]|끝> [--root 폴더]"


def split_run(value):
    """`진행 중` 값을 (작업 카드 쪽 [글], 특수 작업 [(종류, 대상)])으로 나눈다."""
    rest, jobs = [], []
    for part in (x.strip() for x in value.split(" · ")):
        m = KIND_RE.match(part)
        if m:
            jobs.append((m.group(1), (m.group(2) or "").strip()))
        elif part and part != "없음" and not part.startswith("{{"):
            rest.append(part)
    return rest, jobs


def join_run(rest, jobs):
    return " · ".join(list(rest) + [k + (f" ({t})" if t else "") for k, t in jobs]) or "없음"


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
    kind = next((k for k in KINDS if args and k.replace(" ", "") == args[0].replace(" ", "")), None)
    if not kind or len(args) < 2 or args[1] not in ("시작", "끝"):
        print(USAGE, file=sys.stderr)
        return 2
    root = os.path.abspath(root)
    if not marker_path(root):
        print("Docket job: Docket 저장소가 아닙니다 (docs/.docket.json 없음).", file=sys.stderr)
        return 2
    if report_problems(root, "Docket job"):
        return 1
    rel = Layout(load_marker(root)).paths["status"]
    path = os.path.join(root, rel)
    if not os.path.isfile(path):
        print(f"Docket job: STATUS 파일 {rel}이 없습니다.", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    m = re.search(r"^" + re.escape(PREFIX) + r"([^\r\n]*)", text, flags=re.M)
    if not m:
        print(f"Docket job: {rel}에 '{PREFIX}' 줄이 없습니다.", file=sys.stderr)
        return 1
    rest, jobs = split_run(m.group(1))
    if args[1] == "시작":
        other = [j for j in jobs if j[0] != kind]
        if other:
            print(f"Docket job: {join_run([], other)}이(가) 진행 중이라 시작하지 않았습니다. 먼저 마치거나, 그만둘 것이면 끝으로 바꾸세요.", file=sys.stderr)
            return 3
        target = re.sub(r"\s+", " ", re.sub(r"[()·]", " ", " ".join(args[2:]))).strip()
        jobs = [(kind, target or next((t for _, t in jobs), ""))]
    else:
        jobs = [j for j in jobs if j[0] != kind]
    value = join_run(rest, jobs)
    if value != m.group(1).strip():
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text[:m.start()] + PREFIX + " " + value + text[m.end():])
    print(f"Docket job: STATUS 진행 중 {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
