# Docket 플러그인 아키텍처

- 리비전: 2.9   - 상태: 확정   - 최근 개정: 2026-12-26
- 근거: [overview.md](../docket/overview.md), [tech-stack.md](../tech-stack.md), 보관한 [제작 계획](../archive/docket/plan.md) 6~8절·11절, [ADR-0001](../decisions/0001-format-reading-module.md), `plugins/docket/`의 코드(0.9.5)
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함

이 문서는 플러그인이 지금 어떻게 짜여 있는지만 적는다. Docket을 쓰는 프로젝트가 따르는 규칙(문서 형식, ID, 작업 카드, 커밋, 리뷰, 상태값)은 [conventions.md](../../plugins/docket/reference/conventions.md)가 원본이며 여기에 되풀이하지 않는다. 사용법은 [플러그인 README](../../plugins/docket/README.md)에 있다.

## 구성도

```mermaid
flowchart LR
  U[사용자] -->|명령| S[스킬 17개]
  U -->|보드 버튼·입력| B[보드]
  B -->|Claude Code 실행| S
  S -->|따름| C[conventions.md]
  S -->|채움| T[템플릿]
  S -->|리뷰 맡김| A[에이전트 3개]
  S -->|실행| R[docket.sh]
  H[훅 3개] -->|실행| R
  R --> P[Python 스크립트]
  S -->|읽고 씀| D[(프로젝트의 docs/)]
  P -->|읽고 씀| D
  B -->|읽기만| D
```

## 구성요소와 책임

아래 위치는 `plugins/docket/` 기준이다. 구성요소별 스펙 문서는 아직 없다.

| 구성요소 | 위치 | 책임 |
| --- | --- | --- |
| 매니페스트 | `.claude-plugin/plugin.json` | 이름, 버전, 사용자 옵션 5개 |
| 스킬 | `skills/<이름>/SKILL.md` | 사용자가 부르는 일 하나의 절차 (아래 표) |
| 에이전트 | `agents/` | 새 컨텍스트에서 하는 읽기 전용 리뷰. `doc-reviewer`, `code-reviewer`, `structure-reviewer` |
| 공통 규칙 | `reference/conventions.md` | 스킬과 에이전트가 따르는 규칙의 원본 |
| 템플릿 | `templates/` | 프로젝트에 만들 문서의 틀, 분야별 리뷰 기준 시작 템플릿 6종 |
| 훅 | `hooks/hooks.json` | 세션 시작 때 현황 전달, 비밀 정보 파일 편집 막기, 일지가 빠진 작업 커밋 경고 |
| 실행기 | `scripts/docket.sh` | Python 3.8 이상을 찾아 스크립트를 실행 |
| 스크립트 | `scripts/docket_*.py` | 기계적으로 할 수 있는 점검과 수정 (아래 표) |
| 보드 | `board/index.html` | 여러 프로젝트의 카드를 보이고 Claude Code에 일을 시키는 데스크톱 앱. 파일 하나 |

### 스킬

| 묶음 | 스킬 |
| --- | --- |
| 시작 | `kickoff` (새 프로젝트), `adopt` (이미 있는 프로젝트) |
| 문서 단계 | `prd`, `tech-stack`, `spec`, `plan` |
| 개발 | `ui` (시안 만들기와 확정), `next` (작업 하나), `verify` (묶음 검증), `phase-end` (단계 정리) |
| 문서와 구조 고치기 | `decide` (ADR), `revise` (문서 개정), `feedback`, `restructure` (구조 점검) |
| 찾기 (읽기만) | `status`, `find` |
| 요청할 때만 | `board` (보드 만들기와 업데이트) |

리뷰어를 부르는 스킬은 다음과 같다.

- `doc-reviewer`: `adopt`, `kickoff`, `phase-end`, `plan`, `prd`, `revise`, `spec`, `tech-stack`
- `code-reviewer`: `next`, `verify`
- `structure-reviewer`: `restructure` (`phase-end`는 직접 부르지 않고 `/docket:restructure`를 권한다)

### 스크립트

모두 `docket.sh <명령>`으로 부른다. 자세한 사용법은 각 파일의 머리말에 있다.

| 명령 | 파일 | 하는 일 |
| --- | --- | --- |
| `hook` | `docket_hooks.py` | 훅 3개의 동작 |
| `precheck` | `docket_precheck.py` | 문서 사전 점검 (고치지 않음) |
| `card` | `docket_card.py` | 카드, 단계 파일의 카드 목록과 묶음 줄, STATUS의 작업 상태를 함께 바꿈 |
| `job` | `docket_job.py` | 특수 작업의 시작과 끝을 STATUS에 적음 |
| `relocate` | `docket_relocate.py` | 단계 문서를 표준 위치로 옮기고 링크를 고침 |
| `shot` | `docket_shot.py` | 시안 이미지와 비교 이미지 |
| (직접 부르지 않음) | `docket_paths.py` | `.docket.json` 읽기, 문서 위치와 작업 ID 규칙, 명령이 저장소를 여는 절차(`open_repo`: 저장소인지와 설정값을 확인하고 종료 코드를 정함) |
| (직접 부르지 않음) | `docket_format.py` | 작업·묶음·시안 상태값과 문서 형식 읽기 (카드 필드, 시안 줄, 목록 줄, 묶음 줄, 옛 형식의 작업, 합친 작업, 코드 거르기, STATUS의 `고칠 문서`와 `진행 중`). 글을 받아 값을 돌려주며 파일을 읽거나 쓰지 않음 |
| (직접 부르지 않음) | `docket_time.py` | 카드의 시작·끝 시각과 걸린 시간 |

## 의존 규칙

- **플러그인은 자기 폴더 안의 파일만 쓴다.** 설치하면 `plugins/docket/`만 복사된다. 이 저장소의 `docs/`와 `tools/`를 참조하면 안 된다. README의 링크는 예외다.
- **설치 폴더에 상태를 쓰지 않는다.** 설치 폴더는 업데이트할 때 바뀐다. PC마다 다른 값은 `CLAUDE_PLUGIN_DATA`, 프로젝트의 값은 그 프로젝트의 `docs/`에 둔다.
- **규칙은 `conventions.md` 한 곳에 적는다.** 스킬은 가리키기만 한다. 둘이 다르면 `conventions.md`가 맞다.
- **스킬과 훅은 `docket.sh`를 거쳐 스크립트를 부른다.** `docket_*.py`를 직접 부르지 않는다.
- **스크립트에서 문서 위치와 작업 ID는 `docket_paths.py`로만, 작업·묶음·시안 상태값과 위 표에 적은 문서 형식은 `docket_format.py`로만 푼다.** 이 둘은 여러 스크립트가 함께 쓴다. 저장소의 문서를 다루는 명령은 `open_repo`로 저장소를 연다. `docket_card.py`는 `docket_time.py`도 쓴다. 그 밖의 스크립트끼리는 부르지 않는다.
- **에이전트는 고치지 않는다.** 도구는 Read, Grep, Glob뿐이다.
- **작업 구현을 서브에이전트에 맡기지 않는다.** 서브에이전트는 작업 중에 사용자에게 묻거나 승인을 받을 수 없다.
- **보드는 프로젝트 파일을 고치지 않는다.** 새로 시작할 때 빈 폴더를 만드는 것만 예외다. 파일은 보드가 연 Claude Code가 고친다.
- **보드는 Claude가 권한 명령을 적힌 그대로만 보낸다.** `고칠 곳:`처럼 더 쓸 말이 남은 명령은 버튼으로 만들지 않는다.
- **보드는 스크립트를 쓰지 않고 문서를 직접 읽는다.** 그래서 위치와 형식을 푸는 코드가 스크립트(`docket_paths.py`, `docket_format.py`)와 보드에 한 벌씩 있다. 문서 형식, 상태값, 절 제목, `.docket.json`의 값을 바꾸면 `conventions.md`, 템플릿, 스크립트, 보드를 같은 작업에서 고친다.

## 데이터 흐름

- **상태의 원본은 프로젝트의 `docs/`다.** 세션, 보드, 훅은 모두 이 파일에서 상태를 읽는다. 대화에만 있는 상태는 두지 않는다.
- **표시 파일 `docs/.docket.json`:** 훅과 스킬은 이 파일이 있을 때만 동작한다. `kickoff`, `adopt`, `board`는 예외다. 기계가 읽는 값(문서 위치, 작업 ID 규칙, 기준값)만 둔다. 옛 이름 `docs/.ld.json`도 읽는다. 형식은 conventions §2에 있다. `docket` 값은 체계 버전이며, 플러그인이 형식을 바꾸면 이 값으로 옮길 필요를 판단한다.
- **세션 시작:** 훅이 STATUS를 Claude의 컨텍스트로 넘긴다.
- **작업:** `next`가 카드와 카드의 `읽을 것`을 읽고, 코드와 문서와 일지를 한 커밋에 넣는다.
- **보드의 시안 그림:** 카드의 `시안` 줄이 가리키는 파일과 그 옆의 비교 이미지(conventions §16)를 읽기만 한다. 링크를 따라간 자리까지 프로젝트 폴더 안인 10MB 이하의 그림만 읽고, 파일의 시각이 바뀌면 다시 읽는다. 보드의 시안 코드는 한 절에 모아 둔다.
- **보드의 링크:** 본문의 링크와 시안 자리의 링크는 같은 확장자 목록과 같은 경로 풀이로 연다. 프로젝트 폴더 밖의 파일은 열지 않는다.
- **걸린 시간과 보드의 진행 표시:** 이 PC에 남은 Claude Code 대화 기록을 읽어 계산한다.
- **사용자 옵션:** Claude Code의 사용자 설정에 저장된다. 스킬은 `${user_config.*}`로, 훅은 환경 변수 `CLAUDE_PLUGIN_OPTION_*`로 받는다.

## 디렉터리 구조

```
plugins/                     저장소 루트 = 마켓플레이스 ludiclab
├── .claude-plugin/          marketplace.json (플러그인 목록)
├── plugins/docket/          배포되는 플러그인 (위의 구성요소)
├── docs/                    개발 문서 (배포되지 않음, 지도는 docs/README.md)
└── tools/docket-test/       시험 도구 (배포되지 않음)
```

## 오류, 로깅, 보안 원칙

- **훅은 고장 나도 사용자의 일을 막지 않는다.** Python이 없거나 입력이 잘못되면 넘어간다. 일부러 막는 것은 비밀 정보 파일 편집뿐이다.
- **`.docket.json`의 잘못된 값은 이유를 알린다.** 훅은 기본값으로 읽고 계속한다. 명령은 JSON을 읽을 수 없거나, `paths`가 객체가 아니거나, `taskPrefix`·`taskPattern`을 쓸 수 없으면 아무것도 바꾸지 않고 멈춘다. 스크립트가 읽는 그 밖의 값은 알리고 기본값으로 읽는다.
- **UTF-8이 아닌 문서는 파일 이름과 함께 알린다.** 글은 `docket_paths.py`의 `read_text`로 읽는다. 세션 시작 훅은 STATUS를 읽지 못했다고 알리고 0으로 끝난다. `precheck`는 그 문서만 빼고 점검한다. 고치는 명령(`card`, `job`, `relocate`)은 쓰기 전에 모두 읽으므로 아무것도 바꾸지 않고 1로 끝난다. 다만 `card`는 단계 목록에 없는 카드를 읽지 못하면 끝나지 않은 작업으로 보고 계속한다.
- **훅만 믿지 않는다.** 훅이 돌지 않는 환경이 있으므로 스킬도 STATUS를 직접 읽는다.
- **스크립트는 종료 코드로 결과를 알린다.** 실패하면 이유를 한국어로 적는다. 127은 Python 3을 찾지 못해 실행하지 못했다는 뜻이다. 3은 `card`(먼저 고칠 문서가 있거나 시안이 확정되지 않음)와 `job`(다른 특수 작업이 진행 중)이 일부러 멈췄다는 뜻으로만 쓴다. 훅은 Python이 없어도 0으로 끝난다.
- **`card`는 바꿀 글을 모두 구한 뒤 한 곳(`Files.save`)에서 한꺼번에 쓴다.** 구하는 도중에 멈추면 아무것도 바뀌지 않는다. 쓰는 도중에 실패하면 일부 파일만 바뀔 수 있다 ([backlog.md](../plan/backlog.md)).
- **옮기기는 먼저 보여 준다.** `relocate`는 `--apply`가 있을 때만 바꾸며, 커밋하지 않은 변경이 있으면 멈춘다.
- **비밀 값은 다루지 않는다.** 사용자가 직접 넣게 한다.
- **로컬 세션만 지원한다.** 클라우드 세션과 Projects(베타)는 대상이 아니다.

## 테스트 전략

명령은 [tech-stack.md](../tech-stack.md)에 있다.

| 종류 | 도구 | 확인하는 것 | 언제 |
| --- | --- | --- | --- |
| 자동 시험 | `test_hooks.py` 하나로 모두 돈다. 대상별 파일은 `test_hooks.py`(훅·실행기), `test_docs.py`(점검·옮기기·시안), `test_cards.py`(카드·특수 작업), `test_board.py`(보드), 공용 준비는 `base.py`. `-j N`을 주면 시험마다 프로세스를 하나씩 써서 동시에 돌리므로, 시험은 서로의 파일이나 순서에 기대지 않는다 | 훅, 실행기, 스크립트, 보드의 일부 함수, 버전이 서로 같은지 | 작업마다 커밋 전 |
| 링크 검사 | `check_links.py` | 문서의 상대 링크 | 작업마다 커밋 전 |
| 스킬 시험 | `run_turns.py`와 `scripts/`의 대본, `make_adopt_fixture.py` | 연습 저장소에서 스킬이 끝까지 도는지 | 그 스킬을 크게 바꿨을 때 |
| 통합 시험 | `run_e2e.sh` | `kickoff`부터 단계 1 정리까지 | 흐름을 크게 바꿨을 때 |
| 손으로 확인 | 연습 프로젝트를 연 보드 | 화면과 버튼 | 보드를 바꿨을 때 |

## 미정 사항

- Q-008 여러 프로젝트를 담는 저장소를 어떻게 지원할까? `.docket.json`을 프로젝트마다 둘지, 작업 ID 접두어를 나눌지 정해야 한다. 지금은 저장소 하나를 프로젝트 하나로 보며, 이 저장소에 두 번째 플러그인을 넣을 때 정한다.

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 2.5 | 2026-12-24 | 데이터 흐름에 보드가 시안 그림을 읽는 방법을 더함 | T-041 |
| 2.6 | 2026-12-24 | 보드의 링크와 권한 명령, 시안 코드의 규칙을 끝난 카드에서 옮겨 적음 (T-041, T-043) | 단계 3 정리 |
| 2.7 | 2026-12-26 | 시험을 동시에 돌리는 방식과 시험이 지킬 것을 적음 | T-032 |
| 2.8 | 2026-12-26 | 저장소를 여는 절차를 `docket_paths.py`의 `open_repo`에 모은 것을 적음 | T-044 |
| 2.9 | 2026-12-26 | UTF-8이 아닌 문서를 만났을 때의 원칙을 더함 | T-033 |

이전 이력: [spec-architecture.changelog.md](../archive/changelog/spec-architecture.changelog.md)
