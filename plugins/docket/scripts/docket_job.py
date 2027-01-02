"""Docket 특수 작업(문서 개정, 구조 점검, 묶음 검증, 단계 정리)이 진행 중임을 STATUS에 적고 지운다.

사용법: sh <plugin>/scripts/docket.sh job <문서개정|구조점검|묶음검증|단계정리> <시작 [대상]|끝> [--root 저장소]

작업 카드가 아니므로 카드 파일이 없고, 상태는 STATUS `- 진행 중:` 줄에만 적는다 (conventions §6).
  - 진행 중: 문서 개정 (T-014 전)
  - 진행 중: T-012 (막힘) · 문서 개정 (T-012 전)      작업 카드의 상태와 함께 있을 수 있다
같은 종류를 다시 시작하면 대상만 바꾼다(이어서 하기). 다른 종류가 진행 중이면 아무것도 고치지 않는다.
종료 코드 0 = 고침(또는 고칠 것 없음), 3 = 다른 특수 작업이 진행 중, 1 = 고칠 수 없음 (STATUS가 없거나 쓸 수 없음 등. 문서는 전과 같다), 2 = Docket 저장소가 아님 또는 사용법 오류.
표준 라이브러리만 쓴다.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import JOBS, RUN, join_run, split_run  # noqa: E402
from docket_files import CannotWrite, NotUtf8, open_repo, read_text, stop_not_utf8, take_root, write_files  # noqa: E402

USAGE = "사용법: docket.sh job <문서개정|구조점검|묶음검증|단계정리> <시작 [대상]|끝> [--root 폴더]"


def main(argv):
    args = list(argv[1:])
    root = take_root(args)
    kind = next((k for k in JOBS if args and k.replace(" ", "") == args[0].replace(" ", "")), None)
    if root is None or not kind or len(args) < 2 or args[1] not in ("시작", "끝"):
        print(USAGE, file=sys.stderr)
        return 2
    root, lay, code = open_repo(root, "Docket job")
    if code:
        return code
    rel = lay.paths["status"]
    if not os.path.isfile(os.path.join(root, rel)):
        print(f"Docket job: STATUS 파일 {rel}이 없습니다.", file=sys.stderr)
        return 1
    try:
        text = read_text(root, rel, newline="")
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket job")
    m = re.search(r"^" + re.escape(RUN) + r"([^\r\n]*)", text, flags=re.M)
    if not m:
        print(f"Docket job: {rel}에 '{RUN}' 줄이 없습니다.", file=sys.stderr)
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
        try:
            write_files(root, {rel: (text[:m.start()] + RUN + " " + value + text[m.end():]).encode("utf-8")})
        except CannotWrite as e:
            print(f"Docket job: {e}", file=sys.stderr)
            return 1
    print(f"Docket job: STATUS 진행 중 {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
