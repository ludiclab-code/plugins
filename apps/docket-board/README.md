# Docket Board (Windows)

<details name="lang">
<summary><b>English</b></summary>

Opens the board page that ships with the Docket plugin as a standalone Windows app instead of a Claude artifact app. The board's HTML is shown unchanged; this app only provides what the board needs from the computer: reading files, git, a terminal and notifications.

## Download

Download `docket-board.exe` from the newest `docket-board-v…` release on the [releases page](https://github.com/ludiclab-code/plugins/releases). To update, download it again and replace the old file. Your approvals and project list stay.

To check that the file is the one that was released, compare this with the SHA-256 in the release notes (upper or lower case does not matter):

```powershell
Get-FileHash docket-board.exe
```

The exe is not signed, so Windows may warn you the first time. If the SHA-256 matches, choose `More info` and then `Run anyway`.

## Run

Run `docket-board.exe`. There is no installer, and you can move that one file anywhere. If you [build](#build) it yourself, it is `target\release\docket-board.exe`.

You need:

- Windows 11 and WebView2 (included in Windows 11)
- Claude Code and the Docket plugin, newer than 0.9.7. Boards up to 0.9.7 do not open, and the app asks you to update the plugin
- Git (shows uncommitted work and the number of changed files) and Python 3 (used by Docket's hooks). The board tells you when one is missing
- Internet (fonts come from Google Fonts, the terminal from jsdelivr. Offline, default fonts are used, and the terminal and running commands do not work)

The first run asks two things.

1. **Whether to use the board page:** it shows the version and content checksum of the installed plugin's board. It asks again when a plugin update changes the board. If you answer No, the app uses the board you approved before and asks again next time.
2. **Whether to open a folder as a project:** asked once, and remembered, each time you add a project or start in a new folder.

If you remove the plugin, the app opens its copy of the last board you approved. Without a copy it shows how to install the plugin.

For how to use the board, see "Docket Board" in the [Docket plugin README](../../plugins/docket/README.md).

## Build

The source is in `apps/docket-board/` of [`ludiclab-code/plugins`](https://github.com/ludiclab-code/plugins). Installing the plugin does not download it.

You need Rust (MSVC) and the Visual Studio C++ build tools with a Windows SDK. Node.js is not needed. Run in this folder:

```powershell
cargo test
cargo build --release
```

The first build takes several minutes and the `target` folder can grow to a few GB. Close the app before building, or the exe cannot be replaced.

## Check in the real app

Build a separate test app with another identifier so that it does not mix with the one you use. Its data folder and single-instance check are separate too. In Git Bash:

```bash
TAURI_CONFIG='{"identifier":"local.docket-board-test"}' cargo build --target-dir target/debug-test
WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9378 target/debug-test/debug/docket-board.exe
```

- Open this repository's board instead of the installed plugin's: set `DOCKET_BOARD` to the full path of `plugins/docket/board/index.html`. Only debug builds look at it; you still approve the page.
- Run code in the page or take a picture (needs Node.js 22; with 20.10 or later add `--experimental-websocket` after `node`): `node tools/cdp.mjs 9378 --shot out.png 'return document.title'`
- Read and answer the Windows confirmation: `powershell -ExecutionPolicy Bypass -File tools/dialog.ps1 <pid> read|yes|no`
- When you start it from inside Claude Code, remove the `CLAUDE*` and `ANTHROPIC*` environment variables.
- Tests that let Claude Code change something belong in a throwaway sample project.

## Release

The app always has the same version as the plugin, so every new plugin version gets an app release, even when the app itself did not change.

1. Set the version in `Cargo.toml` and `tauri.conf.json` to the plugin version (`plugins/docket/.claude-plugin/plugin.json`), run `cargo test` (it updates `Cargo.lock`) and commit.
2. Push the tag `docket-board-v<version>`. [The workflow](../../.github/workflows/docket-board.yml) tests and builds the app and makes a **draft** release with the exe, its SHA-256 and the license notices. It stops if the tag and the versions differ.
3. Download the exe from the draft, start it, and publish the release on GitHub. Push the new plugin version to `main` after that.

If the workflow stops while making the license notices, a library came in with a license that is not in [about.toml](about.toml). Read its terms before you add it. If it says that a copyright line is empty, tell `about.toml` which file of that library to read.

## What it allows

Everything is checked in Rust ([src/policy.rs](src/policy.rs)).

| Feature | Allowed |
| --- | --- |
| Reading files | `.md`, pictures (png, jpg, webp, gif) and `docs/.docket.json` (`.ld.json`) of open projects, those projects' Claude Code transcripts, and plan documents in `~/.claude/plans`. Up to 10 MB per file; only the end of a larger transcript is read. Links are judged by their real location |
| Claude Code settings | The page cannot read them. The app looks in `settings.json` in `~/.claude` and `settings.json` or `settings.local.json` in open projects, and answers only whether the Docket plugin is enabled |
| Browsing folders | Outside open projects, only the names of subfolders. Network paths (`\\server`) are refused |
| git | Only `diff HEAD`, `diff HEAD --numstat`, `ls-files --others` and `rev-parse HEAD`, with arguments the app sets. Only the `.md` parts of a diff reach the page |
| Running programs | Only opening Claude Code with `--resume` or `--session-id`. The page sends a conversation ID, never a program or command text. To see whether Python 3 is installed, the app runs a fixed check with the Python on PATH |
| Opening files | `.md`, pictures and `.html` (`.htm`) of open projects |
| Opening links | `https` addresses the board opens in a new window. They open in the default browser |
| Writing or deleting files | Only creating one empty folder through `새 폴더에서 시작하기` (start in a new folder), confirmed in a Windows dialog |

- It opens no network port.
- Only the scripts that were in the board and the terminal files whose hashes are written in the board can run.
- **Claude Code itself, once started, is not restricted by this app.** What it does follows Claude Code's own permission checks.
- If a repository's settings define git filters (LFS and others), `git diff` may run them.

## Differences from the artifact app

- Instead of a permission prompt, you get the board approval and project confirmations.
- If you answer No to a project confirmation, the board says that you chose not to open it ("이 앱에서 열기로 하지 않은 폴더"). To open it again, press `이동` (go) and choose the folder.
- F5 and Ctrl+R are blocked, because reloading the page would end a running Claude Code.

## What it stores

| Location | Contents |
| --- | --- |
| `%APPDATA%\local.docket-board` | Copies of approved boards, the list of open projects, window size, icon |
| `%LOCALAPPDATA%\local.docket-board` | What the page remembers (selected tab, conversation IDs and so on) |
| `HKCU\Software\Classes\AppUserModelId\local.docket-board` | The app name shown in notifications |

If you move only the exe to another PC, the approved board, the project list and Claude Code conversations do not come along. You approve again there.

To withdraw all project approvals, close the app and delete `%APPDATA%\local.docket-board\config.json`. To remove the app, delete the exe and the three places above.

## Structure

| File | Role |
| --- | --- |
| `src/policy.rs` | Decides what is allowed, with tests |
| `src/board.rs` | Finding and approving the board, content security policy (CSP) |
| `src/run.rs` | Running git, checking installed programs, reading the end of transcripts, the Claude Code terminal |
| `src/main.rs` | Window, commands, confirmations, notifications |
| `src/bridge.js` | The `window.docketHost` the board looks for: the app's side of the connection layer (연결 층) in the board |
| `src/guide.html` | Shown when there is no board, or the board is too old |
| `tools/` | Scripts for checking the running app |

[ADR-0002](../../docs/decisions/0002-local-board-app.md) (Korean) explains why this app exists and what was decided.

The names, arguments and answers of the connection layer are described in a comment in `plugins/docket/board/index.html`. Change the board and this app together; `python tools/docket-test/test_hooks.py` checks that they match. When a newer board needs more than this app has, the board asks you to update the app. A new internet address in the board does not work until this app allows it.

The board file belongs to the Docket plugin and is licensed under CC BY-ND 4.0. The app opens the board of the installed plugin; neither the app folder nor the exe contains it.

## License

The app's source is licensed under [CC BY-ND 4.0](../../LICENSE), like this repository. The libraries built into it keep their own licenses, listed in `third-party-licenses.txt` and `rust-library-licenses.html` of each release.

</details>

<details name="lang" open>
<summary><b>한국어</b></summary>

Docket 플러그인에 들어 있는 보드 화면을 Claude 아티팩트 앱 대신 독립된 Windows 앱으로 엽니다. 보드 HTML은 고치지 않고 그대로 띄우며, 보드가 쓰는 파일 읽기, git, 터미널, 알림 기능만 이 앱이 대신 제공합니다.

## 받기

[릴리스](https://github.com/ludiclab-code/plugins/releases)에서 가장 새로운 `docket-board-v…`의 `docket-board.exe`를 받습니다. 업데이트할 때는 다시 받아 전의 파일과 바꿉니다. 승인한 것과 프로젝트 목록은 그대로 남습니다.

릴리스에 올린 그 파일인지 확인하려면 아래 결과를 릴리스 설명의 SHA-256과 비교합니다. 대소문자는 달라도 됩니다.

```powershell
Get-FileHash docket-board.exe
```

exe에 서명이 없어 처음 켤 때 Windows가 경고할 수 있습니다. SHA-256이 같으면 `추가 정보`를 누르고 `실행`을 누릅니다.

## 실행

`docket-board.exe`를 실행합니다. 설치 과정이 없고, 이 파일 하나만 옮겨도 됩니다. 직접 [빌드](#빌드)했으면 `target\release\docket-board.exe`입니다.

필요한 것:

- Windows 11과 WebView2 (Windows 11에는 들어 있음)
- Claude Code와 0.9.7보다 새로운 Docket 플러그인. 0.9.7까지의 보드는 열지 않고 플러그인을 업데이트하라고 알려 줌
- Git (커밋 여부와 바뀐 파일 수 표시에 씀), Python 3 (Docket 훅에 씀). 없으면 보드가 알려 줌
- 인터넷 (글꼴은 Google Fonts, 터미널은 jsdelivr에서 받음. 오프라인에서는 기본 글꼴로 나오고 터미널과 명령 실행이 안 됨)

처음 실행하면 두 가지를 묻습니다.

1. **보드 화면을 쓸지:** 설치된 플러그인의 보드 버전과 내용 확인값을 보여 줍니다. 플러그인이 업데이트되어 보드 내용이 바뀌면 다시 묻습니다. `아니요`를 누르면 전에 승인한 보드를 쓰고, 다음 실행 때 다시 묻습니다.
2. **폴더를 프로젝트로 열지:** 프로젝트를 추가하거나 새 폴더에서 시작할 때마다 한 번 묻고 기억합니다.

플러그인을 지워도 마지막으로 승인한 보드의 사본으로 열립니다. 사본도 없으면 설치 안내가 나옵니다.

보드 사용법은 [Docket 플러그인 README](../../plugins/docket/README.md)의 "Docket 보드"를 보세요.

## 빌드

앱의 소스는 [`ludiclab-code/plugins`](https://github.com/ludiclab-code/plugins)의 `apps/docket-board/`에 있습니다. 플러그인을 설치해도 따라오지 않습니다.

Rust(MSVC)와 Visual Studio C++ 빌드 도구(Windows SDK 포함)가 필요합니다. Node.js는 필요 없습니다. 이 폴더에서 실행합니다.

```powershell
cargo test
cargo build --release
```

처음 빌드는 몇 분 걸리고 `target` 폴더가 수 GB까지 커집니다. 쓰는 앱이 켜져 있으면 exe를 덮어쓰지 못하므로 끄고 빌드하세요.

## 실제 앱에서 확인하기

쓰는 앱과 섞이지 않게 식별자가 다른 시험용 앱을 따로 빌드합니다. 데이터 폴더와 중복 실행 확인도 따로 됩니다. Git Bash 기준:

```bash
TAURI_CONFIG='{"identifier":"local.docket-board-test"}' cargo build --target-dir target/debug-test
WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9378 target/debug-test/debug/docket-board.exe
```

- 설치한 플러그인 대신 이 저장소의 보드를 열기: 환경 변수 `DOCKET_BOARD`에 `plugins/docket/board/index.html`의 전체 경로를 넣습니다. 디버그 빌드에서만 되고, 보드 승인은 똑같이 받습니다.
- 화면에서 코드를 실행하거나 찍기 (Node.js 22 필요. 20.10부터는 `node` 뒤에 `--experimental-websocket`을 붙임): `node tools/cdp.mjs 9378 --shot out.png 'return document.title'`
- Windows 확인 창을 읽고 누르기: `powershell -ExecutionPolicy Bypass -File tools/dialog.ps1 <pid> read|yes|no`
- Claude Code 안에서 켤 때는 `CLAUDE*`, `ANTHROPIC*` 환경 변수를 빼고 실행합니다.
- Claude Code가 무언가를 고치게 하는 시험은 버려도 되는 샘플 프로젝트에서 합니다.

## 릴리스

앱의 버전은 항상 플러그인과 같습니다. 그래서 앱이 바뀌지 않았어도 플러그인 버전을 올릴 때마다 앱을 릴리스합니다.

1. `Cargo.toml`과 `tauri.conf.json`의 버전을 플러그인 버전(`plugins/docket/.claude-plugin/plugin.json`)으로 맞추고 `cargo test`를 돌린 뒤(`Cargo.lock`도 바뀜) 커밋합니다.
2. `docket-board-v<버전>` 태그를 올립니다. [워크플로](../../.github/workflows/docket-board.yml)가 시험하고 빌드해 exe, SHA-256, 라이선스 고지가 든 릴리스 **초안**을 만듭니다. 태그와 버전이 다르면 멈춥니다.
3. 초안에서 exe를 받아 켜 보고 GitHub에서 공개합니다. 그 뒤에 새 플러그인 버전을 `main`에 푸시합니다.

라이선스 고지를 만들다 멈추면 [about.toml](about.toml)에 없는 라이선스의 라이브러리가 들어온 것입니다. 조건을 읽고 나서 더합니다. 저작권 표시가 비어 있다고 멈추면 그 라이브러리의 어느 파일을 읽을지 `about.toml`에 적습니다.

## 허용 범위

모두 Rust 쪽([src/policy.rs](src/policy.rs))에서 검사합니다.

| 기능 | 허용하는 것 |
| --- | --- |
| 파일 읽기 | 연 프로젝트의 `.md`, 그림(png, jpg, webp, gif), `docs/.docket.json`(`.ld.json`), 그 프로젝트의 Claude Code 대화 기록, `~/.claude/plans`의 계획 문서. 한 파일에 10MB까지이고, 더 큰 대화 기록은 끝부분만 읽음. 링크는 실제 위치로 판단함 |
| Claude Code 설정 | 화면에서는 읽을 수 없음. 앱이 `~/.claude`의 `settings.json`과 연 프로젝트의 `settings.json`, `settings.local.json`을 보고 Docket 플러그인을 켰는지만 답함 |
| 폴더 보기 | 연 프로젝트 밖에서는 하위 폴더 이름만. 네트워크 경로(`\\서버`)는 거절 |
| git | `diff HEAD`, `diff HEAD --numstat`, `ls-files --others`, `rev-parse HEAD`만. 인자는 앱이 정함. diff 내용은 `.md` 부분만 화면으로 보냄 |
| 실행 | Claude Code를 `--resume`이나 `--session-id`로 여는 것만. 화면은 대화 번호만 보내고, 실행할 프로그램이나 명령의 글은 보내지 않음. Python 3이 있는지는 PATH의 Python으로 정해진 확인만 실행해 봄 |
| 파일 열기 | 연 프로젝트의 `.md`, 그림, `.html`(`.htm`) |
| 링크 열기 | 보드가 새 창으로 여는 `https` 주소. 기본 브라우저로 염 |
| 파일 쓰기·지우기 | `새 폴더에서 시작하기`로 빈 폴더 하나를 만드는 것만. Windows 창으로 확인받음 |

- 네트워크 포트를 열지 않습니다.
- 보드에 원래 들어 있던 스크립트와, 보드에 적힌 해시와 내용이 같은 터미널 파일만 실행됩니다.
- **앱이 띄운 Claude Code 자체는 제한하지 않습니다.** Claude Code가 하는 일은 Claude Code의 권한 확인을 따릅니다.
- 저장소 설정에 git 필터(LFS 등)가 있으면 `git diff`가 그 필터를 실행할 수 있습니다.

## 원래 아티팩트 앱과 다른 점

- 권한 창 대신 보드 승인 창과 프로젝트 확인 창이 나옵니다.
- 프로젝트 확인 창에서 `아니요`를 누르면 보드에는 "이 앱에서 열기로 하지 않은 폴더"라고 나옵니다. 다시 열려면 `이동`을 누른 뒤 폴더를 고르세요.
- F5와 Ctrl+R은 막았습니다. 화면을 새로 고치면 돌던 Claude Code가 끝나기 때문입니다.

## 저장하는 것

| 위치 | 내용 |
| --- | --- |
| `%APPDATA%\local.docket-board` | 승인한 보드의 사본, 연 프로젝트 목록, 창 크기, 아이콘 |
| `%LOCALAPPDATA%\local.docket-board` | 화면이 기억하는 값(고른 탭, 대화 번호 등) |
| `HKCU\Software\Classes\AppUserModelId\local.docket-board` | 알림에 나올 앱 이름 |

exe만 다른 PC로 옮기면 승인한 보드와 프로젝트 목록, Claude Code 대화는 따라가지 않습니다. 그 PC에서 다시 승인합니다.

프로젝트 허용을 모두 취소하려면 앱을 끄고 `%APPDATA%\local.docket-board\config.json`을 지웁니다. 앱을 없애려면 exe와 위 세 곳을 지웁니다.

## 구조

| 파일 | 역할 |
| --- | --- |
| `src/policy.rs` | 허용 여부 검사와 시험 |
| `src/board.rs` | 보드 찾기, 승인, 콘텐츠 보안 정책(CSP) |
| `src/run.rs` | git 실행, 설치 확인, 기록 끝 읽기, Claude Code 터미널 |
| `src/main.rs` | 창, 명령 연결, 확인 창, 알림 |
| `src/bridge.js` | 보드가 찾는 `window.docketHost`. 보드의 연결 층을 앱에서 구현한 것 |
| `src/guide.html` | 보드가 없거나 오래되었을 때의 안내 |
| `tools/` | 실행 중인 앱을 확인할 때 쓰는 스크립트 |

이 앱을 따로 만든 이유와 정한 것은 [ADR-0002](../../docs/decisions/0002-local-board-app.md)에 있습니다.

연결 층의 이름, 받는 값, 답은 `plugins/docket/board/index.html`의 주석에 적혀 있습니다. 보드와 이 앱은 함께 고치고, 서로 맞는지는 `python tools/docket-test/test_hooks.py`가 확인합니다. 새 보드가 이 앱에 없는 기능을 쓰면 보드가 앱을 업데이트하라고 알려 줍니다. 보드가 다른 인터넷 주소를 쓰기 시작하면 이 앱에서 허용할 때까지 동작하지 않습니다.

보드 파일은 Docket 플러그인의 것이며 CC BY-ND 4.0입니다. 앱은 설치된 플러그인의 보드를 열며, 앱 폴더와 실행 파일에는 보드를 넣지 않습니다.

## 라이선스

앱의 소스는 이 저장소와 같은 [CC BY-ND 4.0](../../LICENSE)입니다. 함께 빌드되는 라이브러리는 각자의 라이선스를 따르며, 릴리스마다 `third-party-licenses.txt`와 `rust-library-licenses.html`에 적혀 있습니다.

</details>
