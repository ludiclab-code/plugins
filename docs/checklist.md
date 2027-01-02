# Docket 플러그인 점검표

- 리비전: 1.21   - 상태: 확정   - 최근 개정: 2027-01-02
- 근거: [일지 2026-12](docket/log/2026-12.md)
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함

코드를 쓰기 전에, 작업의 바뀔 파일과 태그가 겹치는 항목만 읽는다. 리뷰에서 같은 지적이 반복되면 항목을 더한다. 도구가 자동으로 잡게 된 항목은 archive로 옮긴다.

## 문서

- [docs, docs/*] 코드 위치는 줄 번호 대신 함수나 절 이름으로 적는다. 줄 번호는 금방 틀린다 (출처: T-027 R-3, T-030 R-2, 단계 2 정리)
- [README, plugins/docket/README.md, README.md] 한국어가 원본이다. 영어 부분도 같은 커밋에서 함께 고친다 (출처: 일지 0.8.2, 0.8.3)
- [README, plugins/docket/README.md] 로컬 앱이 읽는 범위나 업데이트 방법을 줄여 적을 때는 앱 README의 "허용 범위"와 플러그인 업데이트 명령 두 줄에 맞춰 본다 (출처: T-072 R-1, R-3)
- [skills, plugins/docket/skills/*, plugins/docket/templates/docs/plan/card.md] 카드를 쓰는 규칙을 바꾸면 카드를 만드는 스킬을 모두 본다: `plan`, `feedback`, `restructure` (출처: T-039)

## 형식 읽기

- [format, plugins/docket/scripts/*] 읽는 정규식을 넓히면 같은 줄을 고쳐 쓰는 정규식도 같은 모양을 받는지 본다 (출처: T-026 R-1)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 정해진 형식에서 조금 벗어난 줄(링크 두 개, 하이픈, 상태 뒤의 설명)이 조용히 통과하지 않는지 시험 표에 넣는다 (출처: T-038 R-1)
- [format, plugins/docket/scripts/*] 링크나 줄을 다시 쓸 때는 원래 그대로 적혀 있던 글자, 풀 수 없는 글자, 새로 들어온 글자를 나누어 시험한다 (출처: T-052 R-1, R-2, R-6)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 보드와 스크립트가 함께 읽는 설정값은 빈 배열·객체와 객체가 아닌 값도 공용 표(`MARKERS`)에 넣는다. Python과 JS의 참·거짓이 다르다 (출처: T-054 R-1, R-2)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 다음 작업이나 지금 단계를 고르는 기준을 바꾸면, STATUS의 `단계` 줄에 파일 이름이 없을 때와 카드를 막 끝내 다음 카드를 기다리는 때도 보드와 `card`의 답을 견준다. 사례는 공용 표(`NEXT_PHASES`)에 넣는다 (출처: T-074 R-2, T-064 R-1)
- [format, plugins/docket/scripts/*] 명령을 멈추는 조건을 더하면, 전에 되던 저장소가 멈추지 않는지도 시험한다. `is_archived_phase`는 보관 폴더 전체에서 이름만 보므로 든 폴더도 함께 본다 (출처: T-075 R-1)
- [format, plugins/docket/scripts/*] 두 벌의 코드를 하나로 모을 때는 한쪽에만 있던 "고치지 않는 조건"이 남는지, 고칠 것이 없는 입력으로 시험한다 (출처: T-089 R-1)
- [format, plugins/docket/scripts/*] 대화 기록처럼 밖에서 온 JSON을 읽는 코드는 깨진 줄뿐 아니라 JSON은 맞고 모양이 다른 줄로도 시험한다 (출처: T-081 R-2)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 목록인 설정값(`paths.phases`, `records`)은 한 항목이 다른 항목의 판단을 바꾸지 않는지, 둘 이상 적은 사례를 공용 표에 넣는다 (출처: T-083 R-2)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 단계 파일을 가리는 기준을 바꾸면 보드의 `readProject`도 보고, 설정값이 보관 폴더에도 맞는 사례를 공용 표에 넣는다 (출처: T-090 R-1, R-2)
- [format, plugins/docket/scripts/*, plugins/docket/board/*] 표의 줄을 읽거나 고치는 코드는 줄 끝의 `|`가 없는 줄과 칸이 밀린 줄도 공용 표에 넣어 시험한다 (출처: T-091 R-1)

## 보드

- [board, plugins/docket/board/*] 연습 화면에서 본 것과 설치한 앱에서 본 것을 나누어 적는다. 앱에서 보지 않았으면 일지의 `확인하지 않음`에 남긴다 (출처: 일지 0.9.0, 0.9.1)
- [board, plugins/docket/board/*] 여러 문장이 이어진 줄에 `//` 주석을 넣을 때는 뒤의 코드가 주석에 들어가지 않았는지 본다. 되풀이된 실수라 자동으로 찾는 시험을 만든다([백로그](plan/backlog.md)) (출처: T-046 R-1, T-085 R-1)
- [board, plugins/docket/board/*] 대화 기록의 자리를 기억할 때는 `uuid`가 든 줄을 쓴다. 다른 줄은 되풀이될 수 있다 (출처: T-049 R-1)
- [board, plugins/docket/board/*] 되풀이되는 코드를 모은 뒤에는 옛 식을 부정형과 순서를 바꾼 모양까지 찾아 본다 (출처: T-047 R-1, R-2)
- [board, plugins/docket/board/*] 특수 작업의 종류를 더하면 `running`에서 종류 이름으로 가르는 조건도 본다 (출처: T-036 R-1)
- [board, plugins/docket/board/*] 보드를 바꾼 카드가 3개쯤 쌓이면 단계 중간에도 보드 업데이트를 사용자에게 묻고, 설치한 앱에서 본다 (출처: 단계 4 정리)
- [board, plugins/docket/board/*] 연결 층의 주석을 고칠 때는 콜백이 받는 값, 글자로 비교하는 값, 상대 경로의 기준을 보드가 쓰는 곳에서 확인한다 (출처: T-069 R-1, R-2)
- [board, plugins/docket/board/*] 화면에 고정된 부분을 더하거나 바꾸면 키보드 초점이 가려지지 않는지를 카드, 문서 안의 링크, 단계 목록에서, 맨 위와 내린 뒤에 모두 본다 (출처: T-085 R-2, R-3)

## 시험

- [test, tools/docket-test/*] 동작을 고정하는 시험은 확인하려는 조건을 빼면 실패하는지 본다 (출처: T-024 R-3, R-4, R-7)
- [test, tools/docket-test/*] 새 시험 파일은 `test_hooks.py` 맨 아래의 `FILES` 목록에 넣는다. 넣지 않으면 돌지 않아도 전체 시험이 통과한다 (출처: T-028, 단계 2 정리)
- [test, tools/docket-test/scripts/*] 스킬 시험에서는 결과뿐 아니라 답에 적힌 우회도 읽는다. Claude가 도구의 결함을 피해 가면 결과만 맞게 나온다 (출처: T-042)
- [test, tools/docket-test/*] `card`로 시각이나 걸린 시간을 남기는 시험은 `CLAUDE_CONFIG_DIR`과 `CLAUDE_CODE_SESSION_ID`를 떼어 놓는다 (출처: T-035 R-1)
- [test, plugins/docket/scripts/*, tools/docket-test/*] 쓰기를 되돌리는 코드는 git이 무시하는 파일, 링크로 둔 문서, 되돌리기까지 실패한 경우를 시험한다 (출처: T-053 R-1, R-2, R-8)
- [test, plugins/docket/scripts/*] 실패 뒤에 정리하는 코드는 이번 실행이 실제로 만든 것만 지우는지, 그 자리에 이미 파일이 있는 경우로 시험한다 (출처: T-079 R-1)
- [test, tools/docket-test/*] "전과 같다"를 비교하는 시험은 비교하는 값이 비어 있지 않은지도 본다 (출처: T-053)
- [test, plugins/docket/board/*, tools/docket-test/*] 화면의 상태를 흉내 낼 때는 실제로 그 상태일 때 이미 적혀 있는 일지와 문서도 함께 넣는다 (출처: T-056 R-2)
- [test, plugins/docket/scripts/*] git 명령이 실패한 것과 결과가 비어 있는 것을 같은 값으로 다루지 않는지 본다 (출처: T-058 R-1)
- [test, tools/docket-test/*] 가짜로 답하는 도구는 모르는 요청을 받으면 조용히 넘기지 말고 오류로 알린다 (출처: T-059 R-1)
- [test, tools/docket-test/*] 시험의 준비를 빠른 길로 바꿀 때는 원래 길만 확인하던 것(`cwd`, 환경 변수, 인자)이 남는지와, `-j`가 있을 때와 없을 때 같은 길을 지나는지 본다 (출처: T-078 R-1, R-2)
- [test, tools/docket-test/*] 두 구현을 맞춰 보는 시험은 종류만이 아니라 값, 순서, 상한, 오류 이름이 어긋나도 실패하는지 본다 (출처: T-070 R-2)
- [test, tools/docket-test/*] 소스를 정규식으로 읽어 견주는 시험은, 항목을 다른 모양(따옴표 있는 키, 작은따옴표, 뒤에 붙인 조건)으로 더해도 실패하는지 본다 (출처: T-076 R-1, R-2)
- [test, plugins/docket/scripts/*] 끝났는지 확인하고 진행하는 명령은, 확인할 대상을 하나도 찾지 못한 경우와 읽지 못해 건너뛴 줄이 "모두 끝남"으로 통과하지 않는지 시험한다 (출처: T-080 R-2, R-3)
- [test, plugins/docket/scripts/*] 여러 일을 차례로 하는 명령은 마지막 일(`git add`)이 실패한 뒤 다시 불렀을 때의 답도 시험한다 (출처: T-080 R-1)
- [test, plugins/docket/scripts/*, tools/docket-test/*] 문제를 연습 저장소에서 재현할 때는 만든 설정이 실제로 읽혔는지(예: `Layout`의 값) 먼저 본다 (출처: 7차 구조 점검 R-1, 단계 8 정리)
- [board, test, plugins/docket/board/*, tools/docket-test/*] 카드의 상태로 고르는 조건을 바꾸면, 커밋을 기다리는 카드(`state`는 `진행`, `commit`에 새 상태)도 시험한다 (출처: T-084 R-1)
- [skills, plugins/docket/skills/*] 카드가 `완료`가 되는 길을 더하거나 바꾸면, 멈춘 뒤 새 대화에서 다시 실행한 경우도 본다 (출처: T-060 R-1)
- [skills, plugins/docket/skills/*] 준비 단계에 질문을 더하면, 중단된 뒤 이어서 할 때와 단계 사이, 이름 붙은 트랙에서 어떻게 되는지도 적는다 (출처: T-073 R-1~R-3)
- [skills, plugins/docket/skills/*] 기록을 일의 중간에 먼저 쓰게 하면, 그만둘 때, 기록만 있고 일은 안 끝났을 때, 물을 것이 없을 때도 적는다 (출처: T-087 R-1, R-2, R-4)
- [skills, plugins/docket/skills/*] 문서에 새 줄 형식을 더하면 그 줄을 읽는 스킬이나 규칙도 같은 작업에서 적는다 (출처: T-082 R-2)

## 로컬 보드 앱

- [release, apps/docket-board/about.*] 라이선스 고지는 라이브러리 수만 보지 말고 저작권 표시가 실제로 들어 있는지도 본다 (출처: T-071 R-1)
- [release, .github/workflows/*] 워크플로의 권한은 릴리스를 쓰는 것만 주고, 다른 곳의 액션은 커밋 해시로 고정하며, 릴리스는 초안으로만 만든다 (출처: T-071, 단계 6 정리)
- [app, apps/docket-board/src/*] 연결 층에 기능을 더하면 앱이 받아 주는 경우와 거절하는 경우를 `policy.rs`의 시험에 함께 넣는다 (출처: T-070, 단계 6 정리)
- [app, apps/docket-board/tauri.conf.json] 앱의 식별자 `local.docket-board`는 바꾸지 않는다. 바꾸면 쓰던 사람의 승인과 프로젝트 목록이 사라진다 (출처: T-067, 단계 6 정리)

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 1.17 | 2027-01-02 | 시험 항목 1개 추가 | T-079 |
| 1.18 | 2027-01-02 | 형식 읽기 항목 3개, 시험 항목 3개, 스킬 항목 2개 추가 | T-080~T-084, T-087, T-089 |
| 1.19 | 2027-01-02 | 보드 항목 1개 추가, 1개 보탬 | T-085 |
| 1.20 | 2027-01-02 | 형식 읽기 항목 2개 추가 | T-090, T-091 |
| 1.21 | 2027-01-02 | 시험 항목 1개 추가 | 단계 8 정리 |

이전 이력: [checklist.changelog.md](archive/changelog/checklist.changelog.md)
