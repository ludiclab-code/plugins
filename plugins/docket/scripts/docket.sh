#!/bin/sh
# Docket 실행기: Python 3을 찾아 이 폴더의 스크립트를 돌린다 (표준 라이브러리만 씀).
#   sh docket.sh hook <session-start|guard-secrets|commit-start|doc-missing>   훅 (docs/.docket.json이 없는 폴더에서는 아무것도 안 함)
#   sh docket.sh precheck [저장소 폴더]                            문서 사전 점검
#   sh docket.sh card <작업 ID> <상태> [막힘 이유] [--root 폴더]    카드·목록·묶음 줄·STATUS 상태를 함께 바꿈 (대기|진행|검증대기|완료|막힘)
#   sh docket.sh job <문서개정|구조점검|묶음검증|단계정리> <시작 [대상]|끝> [--root 폴더]  특수 작업이 진행 중임을 STATUS에 적고 지움
#   sh docket.sh rev <문서> '<바뀐 내용>' '<이유 ID>' [--major] [--root 폴더]  문서의 리비전, 날짜, 변경 이력, 이력 보관을 맞춤
#   sh docket.sh archive <단계 번호나 트랙 이름> [--apply] [--root 폴더]  끝난 단계를 archive/plan/으로 옮기고 링크와 단계 목록을 고침
#   sh docket.sh time [단계 번호나 트랙 이름 | 특수 작업의 종류] [--root 폴더]  카드나 지금 하는 특수 작업의 시간이 어디에 들었는지 보임
#   sh docket.sh relocate [저장소 폴더] [--apply]                  단계 문서와 카드를 표준 위치(docs/plan/)로 옮기고 링크를 고침
#   sh docket.sh shot <시안.html> [출력.png] [--size WxH]           시안 이미지 (<http(s)://주소> <출력.png>로 구현 화면, compare로 두 그림을 나란히: 시안과 구현, 이전과 이후)
# 종료 코드 127 = Python 3을 찾지 못해 실행하지 못함 (훅은 0). 그 밖의 코드는 각 스크립트의 것이고,
# 3은 card(먼저 고칠 문서가 있거나 시안이 확정되지 않음)와 job(다른 특수 작업이 진행 중)만 쓴다.
# 실행기는 python3 → python → py -3 순서로 찾고, 실제로 Python 3이 도는지 확인한다
# (Windows의 Microsoft Store 안내용 가짜 python3/python은 여기서 걸러진다).
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mode=$1
[ $# -gt 0 ] && shift

if [ "$mode" = hook ]; then
  root=${CLAUDE_PROJECT_DIR:-$PWD}
  # .ld.json은 옛 이름(ld)의 표시 파일
  [ -f "$root/docs/.docket.json" ] || [ -f "$root/docs/.ld.json" ] || exit 0
  # doc-missing은 명령이 끝날 때마다 불린다. commit-start가 적어 둔 커밋이 없으면 Python을 띄우지 않고 끝낸다.
  if [ "$1" = doc-missing ]; then
    for f in "${CLAUDE_PLUGIN_DATA:-/nonexistent}"/commits/*; do break; done
    [ -e "$f" ] || exit 0
  fi
fi

works() {
  # shellcheck disable=SC2086
  $1 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1
}

cache=${CLAUDE_PLUGIN_DATA:+$CLAUDE_PLUGIN_DATA/python}

saved_python() {
  [ -n "$cache" ] && [ -f "$cache" ] || return 1
  c=$(cat "$cache")
  command -v "${c%% *}" >/dev/null 2>&1 && echo "$c"
}

find_python() {
  for c in python3 python "py -3"; do
    first=${c%% *}
    command -v "$first" >/dev/null 2>&1 || continue
    if works "$c"; then
      if [ -n "$cache" ]; then mkdir -p "$CLAUDE_PLUGIN_DATA" 2>/dev/null && echo "$c" > "$cache"; fi
      echo "$c"
      return 0
    fi
  done
  return 1
}

no_python() {
  case "$mode" in
    hook)
      # 세션 시작 때만 한 줄 알리고, 나머지 훅은 조용히 넘어간다.
      [ "$1" = session-start ] && echo "Docket: Python 3을 찾지 못해 Docket 훅이 동작하지 않습니다. 현황은 STATUS.md를 직접 읽으세요 (위치는 docs/.docket.json의 paths.status, 없으면 docs/STATUS.md)."
      exit 0 ;;
    *)
      echo "Docket: Python 3을 찾지 못했습니다 (python3, python, py -3)." >&2
      exit 127 ;;
  esac
}

run() {
  case "$mode" in
    hook) $py "$here/docket_hooks.py" "$@" ;;
    precheck) $py "$here/docket_precheck.py" "$@" ;;
    card) $py "$here/docket_card.py" "$@" ;;
    job) $py "$here/docket_job.py" "$@" ;;
    rev) $py "$here/docket_rev.py" "$@" ;;
    archive) $py "$here/docket_archive.py" "$@" ;;
    time) $py "$here/docket_time.py" "$@" ;;
    relocate) $py "$here/docket_relocate.py" "$@" ;;
    shot) $py "$here/docket_shot.py" "$@" ;;
    *) echo "사용법: sh docket.sh hook <이름> | precheck [폴더] | card <작업 ID> <상태> [이유] [--root 폴더] | job <종류> <시작 [대상]|끝> [--root 폴더] | rev <문서> <바뀐 내용> <이유 ID> [--major] [--root 폴더] | archive <단계 번호나 트랙 이름> [--apply] [--root 폴더] | time [단계 | 특수 작업의 종류] [--root 폴더] | relocate [폴더] [--apply] | shot <시안.html> [출력.png] | shot <주소> <출력.png> | shot compare <이전.png> <이후.png> <출력.png>" >&2; exit 2 ;;
  esac
}

export PYTHONIOENCODING=utf-8
py=$(saved_python)
saved=$py
[ -n "$py" ] || py=$(find_python) || no_python "$@"
run "$@"
code=$?
# 저장해 둔 Python은 빨리 시작하려고 확인하지 않고 쓴다. 실패했을 때만 확인해서, 돌지 않는 Python이면
# (스크립트가 시작되지 않았으므로) 다시 찾아 실행한다. 스크립트가 돌려준 코드는 그대로 전한다.
if [ $code -ne 0 ] && [ -n "$saved" ] && ! works "$saved"; then
  py=$(find_python) || no_python "$@"
  run "$@"
  code=$?
fi
exit $code
