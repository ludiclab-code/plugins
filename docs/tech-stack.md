# Docket 플러그인 기술 스택

- 리비전: 1.6   - 상태: 확정   - 최근 개정: 2026-12-26
- 근거: [제작 계획](archive/docket/plan.md) 6.3절·8.4절, [README.md](../README.md) 개발 중 시험, `plugins/docket/`의 코드
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함

## 선택

| 분야 | 선택 | 버전 | 이유 | 결정 |
| --- | --- | --- | --- | --- |
| 형식 | Claude Code 플러그인 (스킬, 에이전트, 훅) | 해당 없음 | 배포와 설치를 Claude Code가 맡는다 | [제작 계획](archive/docket/plan.md) 6절 |
| 훅·점검 스크립트 | Python, 표준 라이브러리만 | 3.8 이상 | 사용자가 따로 설치할 패키지가 없다 | [제작 계획](archive/docket/plan.md) 6.3절 |
| 실행기 | POSIX `sh` (`scripts/docket.sh`) | 해당 없음 | Windows(Git Bash), macOS, Linux에서 같은 명령을 쓴다 | [제작 계획](archive/docket/plan.md) 6.3절 |
| 보드 | HTML 파일 하나 (`board/index.html`) | 해당 없음 | 설치 의존성이 없다 | [제작 계획](archive/docket/plan.md) 이력 1.7 |
| 보드의 터미널 | xterm.js와 addon-fit (jsDelivr, 무결성 값으로 확인) | 5.5.0, 0.10.0 | 기록 없음 | 기록 없음 |
| 시험 | Python `unittest` | 해당 없음 | 표준 라이브러리만 쓴다 | 기록 없음 |

새 라이브러리나 외부 서비스는 대안 비교를 ADR에 남긴 뒤 이 표에 넣는다.

## 개발 환경

- Claude Code, Git, Python 3.8 이상. Windows에서는 Git Bash의 `sh`가 PATH에 있어야 한다.
- 전체 테스트에는 Node.js도 필요하다 (보드 시험). 시안 이미지(`docket.sh shot`)는 Edge, Chrome, Chromium 중 하나로 찍는다. 모두 없으면 시안 이미지 시험은 건너뛴다.

## 명령

빌드 과정은 없다. 저장소 맨 위에서 실행한다.

| 할 일 | 명령 |
| --- | --- |
| 형식 검사 | `claude plugin validate .` 와 `claude plugin validate plugins/docket` |
| 실행 | `claude --plugin-dir plugins/docket` [가정] 이 명령으로 연 세션을 확인한 기록이 없음. 터미널에서 직접 실행해 확인 |
| 전체 테스트 | `python tools/docket-test/test_hooks.py -j 4` (1~2분. 시험마다 프로세스를 나눠 한 번에 네 개까지 돌린다). `-j` 없이 돌리면 하나씩 약 3~4분 |
| 시험 일부 | 위 명령 뒤에 클래스나 시험 이름 (예: `python tools/docket-test/test_hooks.py Launcher`) |
| 링크 검사 | `python tools/docket-test/check_links.py .` (`docs/`, `CLAUDE.md`, 맨 위 README와 플러그인 README) |
| 문서 사전 점검 | `sh plugins/docket/scripts/docket.sh precheck` |
| 스킬 시험 (Claude 사용량이 듦) | `python tools/docket-test/run_turns.py <대본.txt> <연습 저장소> <결과.txt>` (대본은 `tools/docket-test/scripts/`) |
| `adopt` 시험용 저장소 만들기 | `python tools/docket-test/make_adopt_fixture.py <새 폴더>` |
| 통합 시험 (느림, Claude 사용량이 듦) | `sh tools/docket-test/run_e2e.sh <연습 저장소 폴더> <결과 폴더>` [가정] 도입할 때 실행하지 않음 |

## 외부 서비스와 비용·한도

- 배포: GitHub 저장소 `ludiclab-code/plugins` (마켓플레이스 `ludiclab`). `plugin.json`의 `version`을 올려야 설치된 쪽에 변경이 전달된다. `board/index.html`의 `VERSION`과 플러그인 README의 상태 줄 두 곳(한국어, 영어)도 같은 값으로 맞춘다 (`BoardVersion` 시험이 확인)
- 보드가 내려받는 것: jsDelivr의 xterm.js와 addon-fit, Google Fonts의 Noto Sans KR

## 라이선스

- CC BY-ND 4.0. 템플릿과 만든 문서에는 추가 허락이 있다 ([플러그인 README](../plugins/docket/README.md))

## 미정 사항

- 없음

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 1.2 | 2026-12-24 | 전체 테스트 시간을 실제에 맞춤, 버전을 올릴 곳에 플러그인 README 두 곳을 더함 | 구조 점검 2026-12-24 2차 R-10 |
| 1.3 | 2026-12-24 | 형식 검사를 확인해 [가정]을 지움 | 단계 2 정리 |
| 1.4 | 2026-12-24 | 시안 이미지에 브라우저가 필요하다고 적음 | 단계 3 정리 |
| 1.5 | 2026-12-26 | 시험을 동시에 돌리는 방법과 일부만 돌리는 방법을 적음 | T-032 |
| 1.6 | 2026-12-26 | 링크 검사가 보는 파일을 적음 | T-045 |

이전 이력: [tech-stack.changelog.md](archive/changelog/tech-stack.changelog.md)
