---
name: board
description: Set up or update the Docket board (Docket 보드), a desktop app made from a Claude artifact that shows the task cards of several Docket projects like an issue tracker and runs Docket commands from the cards. Creates the artifact from the file shipped with this plugin, or replaces an existing board with the shipped version, and explains how to install it. Use only when the user asks - "보드 만들어줘", "Docket 보드 설치", "보드 업데이트", "작업 카드를 화면으로 보고 싶어", "/docket:board".
argument-hint: "[update (선택)]"
---

# Docket board

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

The board is one file, `../../board/index.html` (relative to this skill's folder). It is published unchanged as an artifact in the user's own account, private to them, and installed from the Claude desktop app. It works from any folder: this skill does not need a Docket project, and it never edits project files or commits.

## 1. Check

1. Find the tools that publish artifacts and declare what a page may use (search the deferred tools for "artifact" if they are not loaded). Without them, say that artifacts cannot be made in this session, suggest a Claude Code session in the Claude desktop app signed in to a claude.ai account, and stop.
2. Follow the guidance those tools give before publishing, and read the whole board file. Do not change it, not even to fix or restyle something.
3. List the user's own artifacts and look for one titled `Docket 보드`. If there are several, ask which one. Never touch an artifact that belongs to someone else.

## 2. Create (no board yet)

1. Publish the file from disk as `index.html`: title `Docket 보드`, icon `Tasks`. If the tool can only take the text, send the file's exact content.
2. Declare the capability `desktop` with empty settings: `{"desktop": {}}`. Without it the page cannot be installed as an app that reads folders. Read the declaration back and check that `desktop` is in it.
3. Give the link and go to step 4.

## 3. Update (a board exists)

1. Compare the live page with the shipped file. If they are the same, say it is up to date and stop.
2. Otherwise tell the user, then ask once and wait for the answer:
   - the board app reloads and asks for permission again, and Claude Code work running inside the board stops, so finish or pause it first;
   - if they changed their board themselves, those changes are replaced. Offer to keep it and make a new one instead.
3. After a yes, publish the file as a new version of that artifact. Keep its title and sharing. Read the declaration; if `desktop` is missing, add it and keep the others.
4. Say that the installed app opens the new version by itself: no reinstall.

## 4. Tell the user how to start

1. Claude 데스크톱 앱에서 아티팩트를 열고 `앱으로 설치`를 누른다 (버튼이 없으면 페이지 메뉴의 "앱으로 설치" / "Install as app").
2. 설치한 앱에서 `폴더 고르기`를 누르고 전체 접근 권한을 허용한다. The user does this themselves: never approve the permission for them. Say why it is needed: the board reads the project documents and opens Claude Code in the project folder.
3. Docket을 쓰는 프로젝트 폴더를 고른다. 더 열려면 `프로젝트 추가`.
4. 카드에서 일을 시키려면 그 PC에 Claude Code와 이 플러그인이 있어야 한다.

Say that the rest is in the README section "Docket 보드", and stop. Do not install the app, open folders or start tasks for the user.
