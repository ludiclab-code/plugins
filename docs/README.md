# Docket 플러그인 문서 지도

- 리비전: 1.13   - 상태: 확정   - 최근 개정: 2027-01-01
- 근거: [overview.md](docket/overview.md), [architecture.md](spec/architecture.md)
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함

이 저장소는 Docket 플러그인을 Docket 방식으로 관리한다. 먼저 [STATUS.md](docket/STATUS.md)를 읽는다. 문서 위치는 [.docket.json](.docket.json)에 적혀 있다.

| 문서 | 내용 |
| --- | --- |
| [docket/STATUS.md](docket/STATUS.md) | 지금 단계, 진행 중 작업, 다음 작업 |
| [docket/overview.md](docket/overview.md) | 한 줄 정의, 문제, 핵심 기능, 범위, 원칙, 성공 기준 |
| [spec/architecture.md](spec/architecture.md) | 구성요소, 의존 규칙, 데이터 흐름, 테스트 전략 |
| [conventions.md](../plugins/docket/reference/conventions.md) | Docket 규칙의 원본 (플러그인에 들어 있음, 영어) |
| [tech-stack.md](tech-stack.md) | 기술 선택과 명령 |
| [decisions/README.md](decisions/README.md) | 채택된 ADR 목록 |
| [plan/roadmap.md](plan/roadmap.md) | 단계 목록 |
| [plan/backlog.md](plan/backlog.md) | 아직 단계에 넣지 않은 일 |
| [plan/debt.md](plan/debt.md) | 구조 점검에서 미룬 지적 |
| [archive/plan/phase-1.md](archive/plan/phase-1.md) | 끝난 단계 1의 작업 목록 |
| [archive/plan/phase-2.md](archive/plan/phase-2.md) | 끝난 단계 2의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/plan/phase-3.md](archive/plan/phase-3.md) | 끝난 단계 3의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/plan/phase-4.md](archive/plan/phase-4.md) | 끝난 단계 4의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/plan/phase-5.md](archive/plan/phase-5.md) | 끝난 단계 5의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/plan/phase-6.md](archive/plan/phase-6.md) | 끝난 단계 6의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/plan/phase-7.md](archive/plan/phase-7.md) | 끝난 단계 7의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [plan/phase-8.md](plan/phase-8.md) | 단계 8의 작업 목록. 카드는 같은 이름의 폴더에 있다 |
| [archive/docket/plan.md](archive/docket/plan.md) | 제작 계획 (보관). 설계 배경, 처음의 작업 표, 참고한 플러그인 |
| [interview/plan.md](interview/plan.md) | 계획을 정하며 묻고 답한 것의 요약 |
| [docket/log/](docket/log/) | 작업마다 일지 항목 하나 |
| [checklist.md](checklist.md) | 겪고 배운 점검 항목 |
| [review-guide.md](review-guide.md) | 이 프로젝트의 리뷰 관점 |
| [docket/mac-check.md](docket/mac-check.md) | 맥에서 확인할 것 (기록) |
| [docket/README.md](docket/README.md) | Docket 도입 전의 문서 지도 (기록) |

## 표기

- ID: REQ-001, NFR-001, ADR-0001, T-001, D-001, Q-001, A-001, FB-001, R-1
- 커밋: `docket: T-016 요약`, 문서만 바꾸면 `docket: DOC: 요약`, 저장소 공통 변경은 `repo: 요약`
- [가정] 아직 확인 안 됨, [미정] 아직 안 정함

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 1.9 | 2026-12-27 | 단계 6 초안 추가, 단계 5의 위치를 보관으로 바꿈 | 구조 점검 2026-12-27 5차, 단계 5 정리 |
| 1.10 | 2026-12-28 | 단계 7 초안 추가 | 계획 — 단계 6 |
| 1.11 | 2026-12-29 | 단계 6의 위치를 보관으로 바꿈 | 단계 6 정리 |
| 1.12 | 2027-01-01 | 단계 7의 위치를 보관으로 바꿈 | 단계 7 정리 |
| 1.13 | 2027-01-01 | 단계 8 추가 | 계획 — 단계 8 |

이전 이력: [README.changelog.md](archive/changelog/README.changelog.md)
