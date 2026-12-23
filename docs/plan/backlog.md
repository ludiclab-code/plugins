# 백로그

- 리비전: 1.0   - 상태: 확정   - 최근 개정: 2026-12-24
- 근거: [architecture.md](../spec/architecture.md) Q-008, [STATUS.md](../docket/STATUS.md) 위험
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함

아직 어느 단계에도 넣지 않은 기능과 개선을 모은다. 작업 ID는 붙이지 않는다. 단계를 계획할 때(`/docket:plan`) 이 목록을 보고, 고른 항목은 작업 카드로 만든 뒤 지운다. 구조 문제는 `debt.md`에 둔다.

| 항목 | 내용 | 출처 | 미룬 이유 | 다시 볼 때 |
| --- | --- | --- | --- | --- |
| 여러 프로젝트를 담는 저장소 지원 | 프로젝트가 여럿일 때 `.docket.json`의 위치와 작업 ID 접두어를 정한다 | [architecture.md](../spec/architecture.md) Q-008 | 지금은 저장소 전체를 프로젝트 하나로 다룬다 | 이 저장소에 두 번째 플러그인을 넣을 때 |
| 맥 확인 | [mac-check.md](../docket/mac-check.md)의 10개 항목을 맥에서 해 보고 결과를 적는다 | [STATUS.md](../docket/STATUS.md) 위험 | Windows에서만 써 봤다 | 맥을 쓸 수 있을 때 |
| Node.js가 없을 때의 보드 시험 | `test_hooks.py`의 `BoardNext`와 `BoardSteps`도 `BoardPicks`처럼 Node.js가 없으면 건너뛴다 (지금은 실패함) | Docket 도입 문서 리뷰 R-3 (2026-12-24) | 도입에서는 코드를 고치지 않음 | 다음 단계를 계획할 때 |

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 1.0 | 2026-12-24 | 처음 작성 | Docket 도입 |
