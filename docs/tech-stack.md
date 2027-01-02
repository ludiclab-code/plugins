# Docket 플러그인 기술 스택

- 리비전: 1.19   - 상태: 확정   - 최근 개정: 2027-01-02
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
| 로컬 보드 앱 | Rust, Tauri 2, WebView2 (Windows만) | `apps/docket-board/Cargo.lock` | 아티팩트 권한 없이 같은 보드를 열고, 허용 범위를 화면 밖에서 검사한다 | [ADR-0002](decisions/0002-local-board-app.md) |
| 로컬 보드 앱의 릴리스 | GitHub Actions(`.github/workflows/docket-board.yml`), 라이선스 고지는 `cargo-about` | 워크플로에 적힌 버전 | 소스와 결과를 잇고, 고지를 `Cargo.lock`에서 만들어 빠지지 않게 한다 | [ADR-0002](decisions/0002-local-board-app.md) |
| 시험 | Python `unittest` | 해당 없음 | 표준 라이브러리만 쓴다 | 기록 없음 |

새 라이브러리나 외부 서비스는 대안 비교를 ADR에 남긴 뒤 이 표에 넣는다.

## 개발 환경

- Claude Code, Git, Python 3.8 이상. 전체 시험은 Windows의 3.8.10(0.10.0의 코드, 2027-01-02)과 3.12에서 통과했고, 3.9~3.11은 따로 돌리지 않았다. Windows에서는 Git Bash의 `sh`가 PATH에 있어야 한다.
- 전체 테스트에는 Node.js도 필요하다 (보드 시험). 시안 이미지(`docket.sh shot`)는 Edge, Chrome, Chromium 중 하나로 찍는다. 보드 화면 도구(`board_view.py`)도 같은 브라우저를 쓴다. 모두 없으면 시안 이미지와 보드 화면의 시험은 건너뛴다.
- 로컬 보드 앱을 고칠 때만: Rust(MSVC)와 Visual Studio C++ 빌드 도구(C++ x64 도구, Windows 11 SDK). `cargo`가 PATH에 있어야 한다.

## 명령

플러그인은 빌드 과정이 없다. 저장소 맨 위에서 실행한다.

| 할 일 | 명령 |
| --- | --- |
| 형식 검사 | `claude plugin validate .` 와 `claude plugin validate plugins/docket` |
| 실행 | `claude --plugin-dir plugins/docket` [가정] 이 명령으로 연 세션을 확인한 기록이 없음. 터미널에서 직접 실행해 확인 |
| 전체 테스트 | `python tools/docket-test/test_hooks.py -j 8` (코어 16개인 PC에서 보통 2~4분, 다른 작업이 많으면 더 걸린다. 시간 제한은 10분으로 잡는다. 시험마다 프로세스를 나눠 한 번에 여덟 개까지 돌린다. 코어가 적거나 여유 메모리가 8GB보다 적으면 수를 줄인다. 예: `-j 6`. 맥 확인처럼 모든 호출을 실행기로 보려면 환경 변수 `DOCKET_TEST_SH=sh`를 준다). `-j` 없이 돌리면 하나씩 돌아 더 오래 걸린다 |
| 시험 일부 | 위 명령 뒤에 클래스나 시험 이름 (예: `python tools/docket-test/test_hooks.py Launcher`) |
| 링크 검사 | `python tools/docket-test/check_links.py .` (`docs/`, `CLAUDE.md`, 맨 위 README와 플러그인, 앱의 README) |
| 앱 시험 | `cargo test --manifest-path apps/docket-board/Cargo.toml` (처음에는 6분쯤, 그 뒤에는 바뀐 만큼만) |
| 앱 빌드 | `cargo build --release --manifest-path apps/docket-board/Cargo.toml` (처음에는 7분쯤. 결과는 `apps/docket-board/target/release/docket-board.exe`) |
| 앱의 라이선스 고지 | `apps/docket-board/`에서 `cargo about generate --locked --fail about.hbs -o <출력.txt>` (`cargo install cargo-about --version 0.9.3 --features cli --locked`로 받음. `about.toml`에 없는 라이선스가 있으면 실패) |
| 저장소의 보드를 앱에서 열기 | 디버그 빌드(`cargo build`)에서 환경 변수 `DOCKET_BOARD`에 `plugins/docket/board/index.html`의 전체 경로를 넣고 실행 ([앱의 README](../apps/docket-board/README.md)의 "실제 앱에서 확인하기") |
| 보드 화면 찍기 | `python tools/docket-test/board_view.py shot <저장소> <출력.png> [--tab 목록] [--card T-001] [--press <버튼 글자>] [--scroll 600]` (Edge, Chrome, Chromium 중 하나가 필요. 버튼이 보내려던 명령은 적기만 하고 실행하지 않는다) |
| 보드를 고치기 전후 비교 | `python tools/docket-test/board_view.py compare <저장소> <이전 index.html> <이후 index.html> [--out <폴더>]` (같으면 종료 코드 0, 다르거나 화면에 오류가 나면 1, 확인하지 못하면 2) |
| 문서 사전 점검 | `sh plugins/docket/scripts/docket.sh precheck` |
| 스킬 시험 (Claude 사용량이 듦) | `python tools/docket-test/run_turns.py <대본.txt> <연습 저장소> <결과.txt>` (대본은 `tools/docket-test/scripts/`) |
| `adopt` 시험용 저장소 만들기 | `python tools/docket-test/make_adopt_fixture.py <새 폴더>` |
| 통합 시험 (느림, Claude 사용량이 듦) | `sh tools/docket-test/run_e2e.sh <연습 저장소 폴더> <결과 폴더>` [가정] 도입할 때 실행하지 않음 |

## 외부 서비스와 비용·한도

- 배포: GitHub 저장소 `ludiclab-code/plugins` (마켓플레이스 `ludiclab`). `plugin.json`의 `version`을 올려야 설치된 쪽에 변경이 전달된다. `board/index.html`의 `VERSION`과 플러그인 README의 상태 줄 두 곳(한국어, 영어)도 같은 값으로 맞춘다 (`BoardVersion` 시험이 확인)
- 로컬 보드 앱의 배포: 같은 저장소의 GitHub 릴리스. `docket-board-v*` 태그를 올리면 초안이 만들어지고 사용자가 공개한다. D-013: 로컬 앱과 아티팩트 보드는 항상 플러그인과 같은 버전을 쓴다. 플러그인 버전을 올릴 때 `Cargo.toml`, `Cargo.lock`, `tauri.conf.json`도 올리고(`BoardVersion` 시험이 확인), 앱의 릴리스를 공개한 뒤 `main`을 푸시하고, `/docket:board`로 아티팩트 보드를 업데이트한다. 앱이 바뀌지 않았어도 한다. ADR-0002의 결정 7 가운데 앱의 버전을 따로 올린다는 부분을 이것으로 바꾼다 (사용자 결정 2026-12-29) ([앱의 README](../apps/docket-board/README.md)의 "릴리스")
- 보드가 내려받는 것: jsDelivr의 xterm.js와 addon-fit, Google Fonts의 Noto Sans KR

## 라이선스

- CC BY-ND 4.0. 템플릿과 만든 문서에는 추가 허락이 있다 ([플러그인 README](../plugins/docket/README.md))

## 미정 사항

- 없음

## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
| 1.15 | 2027-01-01 | 전체 테스트의 시간을 고침 | 단계 7 정리 |
| 1.16 | 2027-01-02 | 전체 시험의 시간을 지금에 맞춤 | T-078 |
| 1.17 | 2027-01-02 | 보드 화면 찍기에 `--scroll` | T-085 |
| 1.18 | 2027-01-02 | 시험한 Python 버전 | T-086 |
| 1.19 | 2027-01-02 | Python 3.8로 시험한 코드의 버전 | 단계 8 정리 |

이전 이력: [tech-stack.changelog.md](archive/changelog/tech-stack.changelog.md)
