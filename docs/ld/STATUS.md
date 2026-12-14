# LD 현황

- 단계: 개발 (플러그인 제작). 작업 목록은 [plan.md](plan.md) 10절
- 진행 중: 없음
- 다음 작업: T-010 `revise`, `feedback`, `status`, `phase-end`, `find`

## 최근 작업

| 작업 | 요약 | 일지 |
| --- | --- | --- |
| T-009 | `next` 스킬(작업 하나를 커밋까지), 사용자 옵션 3개 | [log/2026-12.md](log/2026-12.md) |
| T-008 | 에이전트 `doc-reviewer`, `code-reviewer` | [log/2026-12.md](log/2026-12.md) |
| T-007 | `plan` 스킬(로드맵, 단계 작업 카드, 준비 점검), 카드 형식 검사 도구 | [log/2026-12.md](log/2026-12.md) |
| T-006 | `spec`(아키텍처 → 구성요소 스펙), `decide`(ADR 작성·대체) 스킬 | [log/2026-12.md](log/2026-12.md) |
| T-005 | review-guide 문서 템플릿과 분야별 시작 템플릿 6종, `tech-stack` 연결 | [log/2026-12.md](log/2026-12.md) |
| T-004 | `prd`, `tech-stack` 스킬, 한 턴씩 무인 시험 도구 `tools/ld-test/` | [log/2026-12.md](log/2026-12.md) |
| T-003 | `kickoff` 스킬: 인터뷰 8항목 → 개요 확정 → 문서 뼈대·CLAUDE.md 생성 | [log/2026-12.md](log/2026-12.md) |
| T-002 | 공통 규칙 `conventions.md`, 문서 템플릿 16개 | [log/2026-12.md](log/2026-12.md) |
| T-001 | 저장소 뼈대, plugin.json, 마켓플레이스 등록, 개요·계획 문서 | [log/2026-12.md](log/2026-12.md) |

## 미정 사항

- 여러 프로젝트를 담는 저장소 지원 ([plan.md](plan.md) 11절). LD가 이 저장소를 직접 관리하게 될 때 정한다.
- 라이선스. 공식 디렉터리에 낼 때만 필요하다 (`claude plugin validate`가 알림).

## 위험

- 문서 누락 알림 옵션은 훅과 함께 T-011에서 넣는다.
- plan.md가 300줄 기준을 넘는다. 작업 계획을 나눌 때 함께 나눈다.

## 최근 결정

- 2026-12-14: 상태값은 한국어로 쓴다 (초안/검토됨/확정, 대기/진행/완료/막힘, 제안/채택/대체됨). plan.md 4.5절 1.1.
- 2026-12-14: 여러 플러그인을 담는 저장소 `ludiclab-code/plugins`, 마켓플레이스 이름 `ludiclab`. LD는 `plugins/ld/`, 개발 문서는 `docs/ld/`.
