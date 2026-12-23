# Docket — 문서 주도 개발

"새 프로젝트를 시작할 거야"라고 하면 인터뷰로 개요를 잡고, 기획·기술 스택·설계·개발 계획 문서를 차례로 만든 뒤, 작업 하나씩 개발하는 흐름을 이끄는 Claude Code 플러그인이다. 개발하면서 문서는 리비전을 올려 가며 고치고, 결정과 경과는 모두 저장소의 `docs/`에 남는다.

> **상태: 0.5.1, 개인 사용 시작.** 스킬 16개, 에이전트 3개, 훅 3개가 있다. 훅은 Windows(Git Bash)에서만 실제로 돌려 봤다. 만드는 순서와 설계는 저장소의 [`docs/docket/plan.md`](../../docs/docket/plan.md)에 있다.

## 설치

GitHub에서:

```
claude plugin marketplace add ludiclab-code/plugins
claude plugin install docket@ludiclab
```

이 저장소를 받아 둔 PC에서 로컬로만 쓸 때:

```
claude plugin marketplace add C:\development\plugins
claude plugin install docket@ludiclab
```

user 범위로 한 번 설치하면 된다. 이 체계를 쓰지 않는 폴더에서는 아무것도 하지 않는다. 로컬 폴더에서 설치하면 Claude Code가 그 폴더(`plugins/docket/`)를 직접 읽는다. 고친 내용은 다음 세션 시작이나 `/reload-plugins` 때 바로 적용되며 update 명령은 필요 없다. 사용자 옵션은 `/plugin configure docket@ludiclab`에서 바꾼다.

## 옛 이름(LD)에서 옮기기

0.3.2까지 이름은 LD(`ld@ludiclab`, `/ld:…`)였다. 새 이름으로 설치한 뒤 옛 것을 지운다: `claude plugin install docket@ludiclab`, `claude plugin uninstall ld@ludiclab`. 옵션을 바꿔 썼다면 다시 설정한다.

프로젝트는 그대로 두어도 된다. 옛 표시 파일 `docs/.ld.json`도 읽는다. 문서의 이름까지 바꾸려면 작업 사이에 그 프로젝트에서 `/docket:adopt`를 실행한다.

## 훅

`docs/.docket.json`이 있는 저장소에서만 동작한다. `sh`(Windows는 Git Bash)와 Python 3(표준 라이브러리만)이 필요하며, 없으면 건너뛴다.

| 훅 | 시점 | 동작 |
| --- | --- | --- |
| 현황 불러오기 | 세션 시작 | `docs/STATUS.md`를 컨텍스트에 넣는다 |
| 비밀 정보 보호 | 파일 편집 전 | `.env`, 키·인증서 파일(`.pem`, `.key`, `.p12` 등), `.ssh/` 편집을 막는다 |
| 문서 누락 알림 | `git commit` 전 | 작업 커밋(`T-012`, 또는 `.docket.json`의 `taskPattern`)에 코드만 있고 문서나 일지가 없으면 경고만 한다 (옵션 `docMissingWarning`) |

카드 상태 바꾸기: `sh scripts/docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [이유]` — 카드 파일, 단계 파일 목록 줄과 묶음 줄, STATUS(진행 중, 막힌 것, 검증대기, 다음 작업)를 함께 고친다. `/docket:next`가 쓴다.

시안 이미지: `sh scripts/docket.sh shot <시안.html> [출력.png] [--size WxH]`, 전후 비교 `sh scripts/docket.sh shot compare <이전.png> <이후.png> <출력.png>` — Edge·Chrome·Chromium 헤드리스로 찍는다 (`DOCKET_BROWSER`로 지정 가능). `/docket:ui`가 쓴다.

문서 사전 점검: `sh scripts/docket.sh precheck [저장소]` — 머리말, 자리표시, 깨진 링크, 줄 수, 중복·정의 없는 ID, 작업 카드(카드 파일 필드, 단계 파일 목록과 카드 파일의 짝·상태). 문서 리뷰 전에 스킬이 돌린다.

## 쓰는 법

- 새 프로젝트: `/docket:kickoff` 또는 "새 프로젝트를 시작할 거야" → `/docket:prd` → `/docket:tech-stack` → `/docket:spec` → `/docket:plan`
- 이미 진행 중인 저장소: `/docket:adopt` — 문서 위치와 작업 ID는 그대로 두고 `docs/.docket.json`으로 연결한다 (`paths`, `phases`, `records`, `taskPattern`)
- 개발: `/docket:next`로 작업 하나를 커밋까지 진행하고, 커밋 뒤 `/clear`
- 작업 카드는 카드마다 파일 하나다: 단계 파일 `docs/plan/phase-1.md`에는 목표·준비 점검·카드 목록(ID, 이름, 상태, 링크)만 두고, 카드 본문은 `docs/plan/phase-1/T-001.md`에 둔다. 상태의 원본은 카드 파일이다. 0.2.x처럼 단계 파일 안에 카드 본문(`### T-001`)이 있으면 `/docket:plan`이 카드 파일로 옮긴다
- 작업 카드는 크기가 아니라 "한 번에 확인할 수 있는 결과 하나"로 나눈다. 같은 파일과 같은 검증을 쓰는 작은 카드는 합친다. 이미 만든 `대기` 카드도 `/docket:plan`에 "T-012와 T-013을 합쳐줘"라고 하면 합친다
- 검증은 구현 중에는 바뀐 부분만, 전체 테스트는 커밋 전에 한 번만 돌린다. 위험한 변경은 예외다. 리뷰 지적은 코드를 확인해 `맞음`/`틀림`/`불확실`을 붙여 보여 주고, 재리뷰는 2회까지만 한다
- 사용자가 골라야 할 것이 남은 카드는 `정할 것` 줄에 권장안과 함께 적는다. `/docket:next`는 이런 카드에서 코드를 쓰기 전에 브리핑하고 답을 기다린다. 모든 작업에서 그렇게 하려면 옵션 `briefing`을 켠다
- 일지에는 검증 증거와 함께 `확인하지 않음`(보지 못한 환경·입력과 이유)을 적는다
- 아직 단계에 넣지 않은 기능은 `docs/plan/backlog.md`에 모으고, `/docket:plan`이 단계를 계획할 때 본다. 작업 중 발견한 일은 `/docket:next`가 리뷰 지적과 함께 물어보고, 고른 것만 적는다
- 결정 `/docket:decide`, 문서 개정 `/docket:revise`, 피드백 `/docket:feedback`, 현황 `/docket:status`, 찾기 `/docket:find`, 단계 정리 `/docket:phase-end`, 구조 점검 `/docket:restructure`
- 묶음 검증 `/docket:verify` — 빌드·플래시·기기 확인처럼 느린 검증이 오래 걸리는 프로젝트용. 작은 카드는 빠른 검증·리뷰·커밋까지 하고 `검증대기`로 두었다가, 계획 때 정한 묶음(`- 묶음 B1 (T-012, T-013): … — 대기`)이 다 커밋되면 한 번에 빌드해 확인하고 `완료`로 바꾼다. "이번 작업은 바로 빌드까지 해줘", "빌드는 나중에 묶어서"로 카드마다 바꿀 수 있다.
- UI 시안 `/docket:ui` — 요청할 때만 쓴다. "이번 작업은 시안을 먼저 만들어줘", "이전과 이후 시안 비교해줘"처럼 말하면 단계별 폴더 `docs/ui/phase-N/`에 HTML 시안과 PNG(`docket.sh shot`, Edge·Chrome 헤드리스)를 만들고, 전후 비교 이미지와 UI 스펙(`SCR-NNN`)도 만든다. 다른 단계에 자동으로 끼어들지 않는다.

문서와 출력은 한국어다.

`docket:doc-reviewer`는 비용을 줄이려고 `sonnet` 모델로 시험 중이다. 리뷰 품질이 떨어지면 되돌린다 (`agents/doc-reviewer.md`의 `model` 줄 삭제).

## 라이선스

Copyright (c) 2026 ludiclab-code. [CC BY-ND 4.0](LICENSE) (저작자표시-변경금지 4.0 국제).

- 상업적 이용을 포함해 자유롭게 쓸 수 있고, 출처를 밝히면 원본 그대로 다시 배포할 수 있다.
- 고친 버전을 배포하거나 공유할 수 없다.
- 추가 허락: `templates/`의 파일은 자기 프로젝트에 복사해 고치고 공유해도 된다. Docket을 써서 만든 프로젝트 문서에는 이 라이선스의 제한을 적용하지 않는다.

정확한 조건은 [LICENSE](LICENSE)를 따른다.
