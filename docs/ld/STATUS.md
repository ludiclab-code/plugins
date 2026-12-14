# LD 현황

- 단계: 개발 (플러그인 제작). 작업 목록은 [plan.md](plan.md) 10절
- 진행 중: 없음
- 다음 작업: T-013b 프로젝트 A 복사본에 적용 — 프로젝트 A Phase 3 완료 뒤 (그전에는 대기)

## 최근 작업

| 작업 | 요약 | 일지 |
| --- | --- | --- |
| 플러그인 폴더 읽기 허용 | 사용자 설정에 `Read(//c/development/plugins/plugins/ld/**)` 허용 규칙 추가, 새 세션에서 묻지 않고 읽는 것 확인 | [log/2026-12.md](log/2026-12.md) |
| 0.2.0 로컬 설치 | README·버전 정리, 로컬 마켓플레이스 `ludiclab`(C:\development\plugins) 등록, `ld@ludiclab` 사용자 범위 설치 | [log/2026-12.md](log/2026-12.md) |
| T-013a | `adopt` 스킬, `.ld.json`의 `phases`·`records`·`taskPattern`, 스크립트(`ld_paths.py`)·스킬이 이를 따름, 시험용 기존 프로젝트 생성기 | [log/2026-12.md](log/2026-12.md) |
| T-012 | 통합 시험: 빈 저장소에서 kickoff부터 단계 1 정리·구조 점검까지, 잠금·막힘 시험, 단계 2 계획 이어받기 | [log/2026-12.md](log/2026-12.md) |
| T-014 | 에이전트 `structure-reviewer`, `restructure` 스킬(정리 카드와 구조 부채 목록) | [log/2026-12.md](log/2026-12.md) |
| T-011 | 훅 3개(현황 불러오기, 비밀 정보 보호, 문서 누락 알림), 실행기 `ld.sh`, 문서 사전 점검 스크립트, 옵션 `docMissingWarning` | [log/2026-12.md](log/2026-12.md) |
| T-010 | `revise`, `feedback`, `status`, `find`, `phase-end` 스킬, 피드백 템플릿, 링크 검사 도구 | [log/2026-12.md](log/2026-12.md) |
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

- 훅은 Windows(Git Bash의 `sh`, `dash`)에서만 실제로 돌려 봤다. macOS·Linux 실기기 확인은 아직이다.
- Git Bash가 없는 Windows에서는 훅이 PowerShell로 실행되어 `sh`를 못 찾고 오류로 넘어갈 것으로 본다 (막지는 않음, 시험하지 않음).
- plan.md가 300줄 기준을 넘는다. 작업 계획을 나눌 때 함께 나눈다.

## 최근 결정

- 2026-12-14: 설치한 LD 플러그인 폴더는 사용자 설정(`~/.claude/settings.json`)의 읽기 허용 규칙으로 모든 프로젝트에서 묻지 않고 읽는다. 쓰기는 허용하지 않는다 (사용자 결정).
- 2026-12-14: GitHub에 올리지 않고 이 PC의 로컬 마켓플레이스로 설치해 다른 새 프로젝트에서 먼저 써 본다. 프로젝트 A 적용(T-013b)은 나중에 (사용자 결정).
- 2026-12-14: T-013을 T-013a(`adopt` 구현)와 T-013b(프로젝트 A 복사본 적용, Phase 3 완료 뒤)로 나눔. 원본 프로젝트 A 적용은 복사본 검토 뒤 사용자가 정함 ([plan.md](plan.md) 1.2).
- 2026-12-14: 상태값은 한국어로 쓴다 (초안/검토됨/확정, 대기/진행/완료/막힘, 제안/채택/대체됨). plan.md 4.5절 1.1.
- 2026-12-14: 여러 플러그인을 담는 저장소 `ludiclab-code/plugins`, 마켓플레이스 이름 `ludiclab`. LD는 `plugins/ld/`, 개발 문서는 `docs/ld/`.
