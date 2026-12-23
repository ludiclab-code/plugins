#!/bin/sh
# 통합 시험: 빈 저장소에서 kickoff부터 단계 1 정리까지. 단계마다 새 세션(/clear와 같음).
# 사용: sh tools/docket-test/run_e2e.sh <연습 저장소 폴더> <결과 폴더>
set -u
T=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
R=$1; OUT=$2
mkdir -p "$OUT"
WIDE="Read,Write,Edit,Glob,Grep,Bash,PowerShell"
run() { # 이름, 대본. 모든 단계가 넓은 도구를 쓴다(실제 사용자는 권한 요청을 승인하므로).
  echo "== $1 $(date +%H:%M:%S)"
  python -I "$T/run_turns.py" "$T/scripts/$2" "$R" "$OUT/$1.txt" --tools "$WIDE" >/dev/null
  echo "   rc=$? HEAD=$(git -C "$R" log --oneline -1) dirty=$(git -C "$R" status --short | wc -l)"
}
run 1-kickoff e2e-1-kickoff.txt
run 2-prd e2e-2-prd.txt
run 3-tech-stack e2e-3-tech-stack.txt
run 4-spec e2e-4-spec.txt
run 5-plan e2e-5-plan.txt
n=0
while [ $n -lt 5 ]; do
  n=$((n+1))
  if grep -q "phase-end" "$R/docs/STATUS.md" 2>/dev/null; then break; fi
  run "6-next-$n" e2e-6-next.txt
done
run 7-phase-end e2e-7-phase-end.txt
run 8-restructure e2e-8-restructure.txt
# 잠금·막힘 시험은 이 저장소의 앞선 커밋을 복사해 따로 돌린다 (docs/docket/log 참고): e2e-lock.txt, e2e-block.txt
echo "== done $(date +%H:%M:%S)"
git -C "$R" log --oneline
