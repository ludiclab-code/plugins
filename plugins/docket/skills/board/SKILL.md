---
name: board
description: Set up or update the Docket board (Docket 보드), a desktop app that shows the task cards of several Docket projects like an issue tracker and runs Docket commands from the cards. Creates it as a Claude artifact from the file shipped with this plugin, replaces an existing one with the shipped version, or on Windows points to the separate local app, and explains how to start. Use only when the user asks - "보드 만들어줘", "Docket 보드 설치", "보드 업데이트", "작업 카드를 화면으로 보고 싶어", "로컬 보드 앱", "/docket:board".
argument-hint: "[update | 로컬 앱 (선택)]"
---

# Docket board

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

The board is one file, `../../board/index.html` (relative to this skill's folder). It is published unchanged as an artifact in the user's own account, private to them, and installed from the Claude desktop app. On Windows there is a second way: the local app, a separate download that opens the same board file from the installed plugin without an artifact. It works from any folder: this skill does not need a Docket project, and it never edits project files or commits.

## 1. Check

1. Find the tools that publish artifacts and declare what a page may use (search the deferred tools for "artifact" if they are not loaded). Without them, say that artifacts cannot be made in this session and that a Claude Code session in the Claude desktop app signed in to a claude.ai account can make one. On Windows, go on to section 5 in the same reply; elsewhere, stop.
2. If the user already named the local app: on Windows go to section 5. Elsewhere say that it is for Windows only, ask whether to use the artifact instead, and wait; publish nothing without that yes.
3. List the user's own artifacts and look for one titled `Docket 보드`. If there are several, ask which one. Never touch an artifact that belongs to someone else. If there is one, go to section 3.
4. No board yet, on Windows, and the user has not named a way: show the two ways in this short table, ask once which one, and wait. Read no board file and publish nothing before the answer. The artifact is section 2, the local app section 5. When the user already named the artifact, or on another OS, go to section 2 without asking.

   | | 아티팩트 (권장) | 로컬 앱 |
   | --- | --- | --- |
   | 받는 곳 | Claude가 내 계정에 비공개로 만듦 | GitHub 릴리스에서 exe 하나를 직접 받음 |
   | 필요한 것 | Claude 데스크톱 앱, 전체 접근 권한 허용 | Windows 11. 전체 접근 권한은 필요 없고 프로젝트마다 Windows 창으로 확인함 |
   | 보드 업데이트 | `/docket:board`를 다시 실행 | 플러그인을 업데이트하면 새 보드를 쓸지 물음 |

   Recommend the artifact, and the local app when full access is not allowed on that PC (for example by the organization) or the user does not want to allow it. Both show the same board, and using both is fine.

Before publishing in section 2 or 3, follow the guidance the artifact tools give and read the whole board file. Do not change it, not even to fix or restyle something.

## 2. Create an artifact (no board yet)

1. Publish the file from disk as `index.html`: title `Docket 보드`, icon `Tasks`. If the tool can only take the text, send the file's exact content.
2. Declare the capability `desktop` with empty settings: `{"desktop": {}}`. Without it the page cannot be installed as an app that reads folders. Read the declaration back and check that `desktop` is in it.
3. Give the link and go to section 4.

## 3. Update (a board exists)

1. Compare the live page with the shipped file. If they are the same, say it is up to date and stop.
2. Otherwise tell the user, then ask once and wait for the answer:
   - the board app reloads and asks for permission again, and Claude Code work running inside the board stops, so finish or pause it first;
   - if they changed their board themselves, those changes are replaced. Offer to keep it and make a new one instead.
3. After a yes, publish the file as a new version of that artifact. Keep its title and sharing. Read the declaration; if `desktop` is missing, add it and keep the others.
4. Say that the installed app opens the new version by itself: no reinstall.

## 4. Tell the user how to start (artifact)

1. Claude 데스크톱 앱에서 아티팩트를 열고 `앱으로 설치`를 누른다 (버튼이 없으면 페이지 메뉴의 "앱으로 설치" / "Install as app").
2. 설치한 앱에서 `폴더 고르기`를 누르고 전체 접근 권한을 허용한다. The user does this themselves: never approve the permission for them. Say why it is needed: the board reads the project documents and opens Claude Code in the project folder.
3. Docket을 쓰는 프로젝트 폴더를 고른다. 더 열려면 `프로젝트 추가`.
4. 카드에서 일을 시키려면 그 PC에 Claude Code와 이 플러그인이 있어야 한다.

Say that the rest is in the README section "Docket 보드", and stop. Do not install the app, open folders or start tasks for the user.

## 5. Local app (Windows only)

Give these steps with the addresses, then stop. The user does all of it: do not download, check or run the app for them, and do not change Windows security settings.

1. https://github.com/ludiclab-code/plugins/releases 에서 이름이 `docket-board-v`로 시작하는 가장 새로운 릴리스의 `docket-board.exe`를 받는다. 설치 과정은 없다.
2. PowerShell을 받은 폴더에서 열고 `Get-FileHash docket-board.exe`의 값이 릴리스 설명의 SHA-256과 같은지 본다 (대소문자는 달라도 된다).
3. 실행한다. 서명이 없어 Windows가 경고할 수 있다. 2번의 값이 같을 때만 `추가 정보` → `실행`을 누른다.
4. 설치된 플러그인의 보드를 쓸지 묻는 창에 답한다.
5. `폴더 고르기`로 Docket을 쓰는 프로젝트 폴더를 고르고, 그 폴더를 열지 묻는 창에 답한다.

Say that Claude Code and this plugin must be on that PC, and that the rest, including how to remove the app, is in https://github.com/ludiclab-code/plugins/blob/main/apps/docket-board/README.md. If the user already uses the local app and asked for an update: the board follows the plugin. They run `claude plugin marketplace update ludiclab` and then `claude plugin update docket@ludiclab`, and close and reopen the app, which then asks whether to use the new board. A new app is downloaded only when the board asks for it.
