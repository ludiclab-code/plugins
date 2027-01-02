# Docket

<details name="lang">
<summary><b>English</b></summary>

**Document-driven development**

Docket is a Claude Code plugin. Say "I want to start a new project" and it interviews you for an overview, writes the product, tech stack, design and plan documents in order, and then leads development one task at a time. Documents are revised as you go, and every decision and its history stays in the repository's `docs/`.

> **Language:** Docket's skills, documents and screens are in Korean. This page keeps the Korean labels you will see on screen and in files, with their meaning in English.

> **Status: 0.10.0, in personal use.** It has 18 skills, 3 agents, 3 hooks and a desktop app, Docket Board. It is used on Windows. On a Mac the board app has been installed and is in use, but **not everything has been checked there yet**. The design is in [`docs/spec/architecture.md`](../../docs/spec/architecture.md) (Korean).

## Requirements

| Program | Used for | Without it |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/setup) | All skills, and handing work to Claude from the board | The board can only show documents and cards |
| Git | Commits, and showing cards that still need a commit. On Windows, hooks run with the `sh` in Git for Windows | No commits, and on Windows no hooks |
| Python 3 | Hooks, document checks and changing card states (standard library only) | Hooks are skipped silently, and skills do the scripts' work themselves |
| Edge, Chrome or Chromium | Mockup images and comparing the built screen with its mockup | Mockups stay HTML files, and a card with an approved mockup is finished without the comparison only if you accept that |
| Claude desktop app | Creating and installing Docket Board | On Windows, use the [local app](#the-local-app-windows). Otherwise use Docket in Claude Code without the board |

## Install

1. Install Claude Code, unless you already have it.

   Windows (PowerShell):

   ```
   irm https://claude.ai/install.ps1 | iex
   ```

   macOS (Terminal):

   ```
   curl -fsSL https://claude.ai/install.sh | bash
   ```

2. Open a new terminal and run `claude` to log in. Claude Code is not available on the free plan.
3. Install the plugin.

   ```
   claude plugin marketplace add ludiclab-code/plugins
   claude plugin install docket@ludiclab
   ```

4. If your Mac has no Git or Python 3, install Apple's developer tools with `xcode-select --install`.

One install at user scope is enough. Docket does nothing in folders that do not use it. To get a new version:

```
claude plugin marketplace update ludiclab
claude plugin update docket@ludiclab
```

If you have a clone of this repository, you can install from it with `claude plugin marketplace add <path to the clone>`. Claude Code then reads that folder (`plugins/docket/`) directly, so changes apply at the next session start or `/reload-plugins`, with no update command.

## Skills

| Command | What it does |
| --- | --- |
| `/docket:kickoff` | Start a new project: write the overview by interview and create the `docs/` skeleton |
| `/docket:adopt` | Bring Docket into an existing project; also fixes the phase list and where phase files live |
| `/docket:prd` | Product requirements document (PRD) |
| `/docket:tech-stack` | Choose the tech stack |
| `/docket:spec` | Architecture and specs |
| `/docket:plan` | Split the work into phases and write task cards |
| `/docket:next` | Take one task from code to commit, or carry on to the end of the phase |
| `/docket:verify` | Batch verification: run slow builds and device checks once for several tasks |
| `/docket:revise` | Revise an approved document |
| `/docket:decide` | Record a big decision as an ADR |
| `/docket:restructure` | Structure review: find duplication and rule violations and turn them into cleanup cards |
| `/docket:phase-end` | Close and archive a phase. Asks about a structure review first; its cards are finished in the same phase |
| `/docket:feedback` | Record and handle feedback |
| `/docket:status` | Where the project stands and what to do next |
| `/docket:find` | Find an earlier decision and its reason |
| `/docket:ui` | UI mockups: make, change, approve |
| `/docket:speed` | Slow tests or builds: measure, find the cause, and write the way you pick into the project's documents |
| `/docket:board` | Create or update Docket Board, or get the Windows app |

## Options

Change these in `/plugin configure docket@ludiclab`.

| Option | Default | Meaning |
| --- | --- | --- |
| `approvalStrictness` | `경고` (warn) | When an earlier stage's document is not approved yet: warn and ask (`경고`), or refuse to go on (`막음`) |
| `suggestClear` | on | After a task's commit, suggest `/clear` before the next task |
| `sessionPerTask` | off | Suggest starting the next task in a new session instead of `/clear` (desktop app) |
| `briefing` | off | Show the plan and wait for your answer before writing code in every task. When off, only for cards with open choices (`정할 것`) |
| `docMissingWarning` | on | Warn when a task commit has no document or log change. It never blocks |

## Moving from the old name (LD)

Up to 0.3.2 the plugin was called LD (`ld@ludiclab`, `/ld:…`). Install the new one, then remove the old: `claude plugin install docket@ludiclab`, `claude plugin uninstall ld@ludiclab`. Set your options again if you had changed them.

You can leave projects as they are: the old marker file `docs/.ld.json` is still read. To rename things in the documents too, run `/docket:adopt` in that project between tasks.

## Hooks

Hooks work only in repositories that have `docs/.docket.json`. They need `sh` (Git Bash on Windows) and Python 3 (standard library only) and are skipped if either is missing.

| Hook | When | What it does |
| --- | --- | --- |
| Load status | Session start | Puts `docs/STATUS.md` into the context |
| Protect secrets | Before a file edit | Blocks edits to `.env`, key and certificate files (`.pem`, `.key`, `.p12` and so on) and `.ssh/` |
| Missing documents | After `git commit` | Looks at the commit that was made and only warns when a task commit (`T-012`, or `taskPattern` in `.docket.json`) has code but no document or log change (option `docMissingWarning`) |

The skills also run these scripts. The arguments are Korean words.

- **Change a card's state:** `sh scripts/docket.sh card <task ID> <대기|진행|검증대기|완료|막힘> [reason] [--root <repository>]` (waiting, in progress, awaiting verification, done, blocked). It updates the card file, its line in the phase file, the batch line and STATUS together. Used by `/docket:next`.
- **Mark a special job:** `sh scripts/docket.sh job <문서개정|구조점검|묶음검증|단계정리> <시작 [target]|끝> [--root <repository>]` (document revision, structure review, batch verification, closing a phase; start, end). It writes and removes the job on the `진행 중` (in progress) line of STATUS, for example `문서 개정 (T-014 전)`. These jobs are not task cards, so they have no card file or number; one log entry remains when they end.
- **Revise a document's record:** `sh scripts/docket.sh rev <document> '<what changed>' '<reason ID>' [--major] [--root <repository>]`. It raises the revision, sets the date, adds the change-history row and moves the oldest rows to `docs/archive/changelog/`. It does not touch the text or the approval state, and it never commits. Before the commit, the same reason is joined to its row instead of raising the revision again. Used by `/docket:revise`.
- **Archive a finished phase:** `sh scripts/docket.sh archive <phase number or track name> [--apply] [--root <repository>]`. It moves the phase file and its cards to `docs/archive/plan/`, adds the log links, marks the phase `완료` (done) in the phase list and fixes links. Without `--apply` it only shows what it would do, and it never commits. If a card is not done or a file is already at the destination, it changes nothing and says why. Used by `/docket:phase-end`.
- **See where the time went:** `sh scripts/docket.sh time [phase number or track name] [--root <repository>]`. It adds up the time of the cards by kind (all tests, some tests, build, review, other commands, thinking and writing) and names the longest cards and the test commands that took the most time. It reads the Claude Code transcripts on this PC and changes nothing. With `문서개정`, `구조점검`, `묶음검증` or `단계정리` it shows the time of that special job while it is running.
- **Mockup images:** `sh scripts/docket.sh shot <mockup.html> [out.png] [--size WxH]`, for a built screen `sh scripts/docket.sh shot <http(s)://address> <out.png> [--size WxH]`, and for two images side by side (mockup and built screen, or before and after), `sh scripts/docket.sh shot compare <before.png> <after.png> <out.png>`. It uses headless Edge, Chrome or Chromium (set `DOCKET_BROWSER` to choose). When it warns that an address refuses to be framed, the picture may be cut off: turn that header off on the development server, or use your own screenshot. Used by `/docket:ui`.
- **Check documents:** `sh scripts/docket.sh precheck [repository]`. It checks headers, placeholders, broken links, length, duplicate or undefined IDs, the phase list and the task cards. Skills run it before a document review.
- **Move phase files:** `sh scripts/docket.sh relocate [repository] [--apply]`. It moves phase files and cards to `docs/plan/` and `docs/archive/plan/` and fixes links and `.docket.json`. Without `--apply` it only shows what it would do, and it never commits. If a phase file cannot be given a standard name or place, it moves nothing, names the file and stops. Used by `/docket:adopt`.

## How to use it

**Starting**

- New project: `/docket:kickoff` → `/docket:prd` → `/docket:tech-stack` → `/docket:spec` → `/docket:plan`.
- Existing repository: `/docket:adopt`. It keeps your task IDs and documents and connects them through `docs/.docket.json` (`paths`, `records`, `taskPattern`). Only phase files and task cards move, to the standard place `docs/plan/`.
- If you already use Docket but phase files are elsewhere or there is no phase list, run `/docket:adopt` again between tasks. It shows what it will move and, after your approval, moves the files, fixes links and builds the list.

**Developing**

- `/docket:next` takes one task through to its commit. Run `/clear` after the commit.
- **Pace** (`진행 방식`): `/docket:plan` asks when it confirms a phase's cards and writes one line in the phase file. Without that line, the pace is `카드마다`.
  - `카드마다` (card by card): stop after each card and ask about review findings and the commit.
  - `단계 이어서` (through the phase): go through the phase's cards without asking. Each card is still verified, reviewed, committed and logged, and review findings that prove right are fixed at once. Choosing this approves the phase's local commits. It never pushes.
  - Even then it stops before anything irreversible, when an approved document must change, when the same check keeps failing, when a choice is left open, when a mockup needs your approval, and when a person has to check something. You can add stopping points: `- 멈출 곳: 기기에 올리기 전, T-003 뒤` (stop before flashing the device, after T-003).
  - To change it midway: `/docket:next 하나만` (just one), `/docket:next 단계 끝까지` (to the end of the phase), or say so.
- **Task cards** are split by "one result you can check at once", not by size. Small cards that share files and checks are merged. You can ask `/docket:plan` to merge cards that are still waiting.
- **Files:** each card is one file. The phase file `docs/plan/phase-1.md` holds the goal, the readiness check and the card list; the card itself is `docs/plan/phase-1/T-001.md` and is the source of truth for its state. If cards are still inside the phase file, as in 0.2.x, `/docket:plan` moves them out.
- **Verification:** only the changed part while coding, and the full test suite once before the commit, except for risky changes. Each review finding is checked against the code and marked right, wrong or unsure. There are at most two re-reviews.
- **Open choices:** a card that needs your choice lists it under `정할 것` with a recommendation. `/docket:next` briefs you and waits before writing code. Turn on the `briefing` option to do this for every task.
- **Time:** cards record start, end and time taken by themselves. Time spent waiting for your answer is left out. It is an estimate from this computer's Claude Code transcripts, and time spent waiting for permission prompts is included because it cannot be told apart. A `시간 나눔` line says how much of it went to tests, builds, review and the rest (kinds, times and counts only); tests and builds are recognized by the command table in `tech-stack.md`. Cards started before this feature existed have no times.

**Documents to fix**

They are collected one per line under `고칠 문서` in `STATUS.md`, in two kinds.

- **Must fix first** (`… T-014 전에: …`): used only when the task would come out wrong otherwise. The task cannot start while the line is there. `/docket:next` shows the revision and, once you approve, commits it separately and goes on to the task. If the line turns out not to matter, it is moved to "later" with a reason. When the rest of the list is short and simple, the later ones are fixed together. To decide yourself, use `/docket:next T-014 문서 모두` (all documents) or `/docket:next T-014 꼭 고칠 문서만` (only the required ones).
- **Later** (`… 다음 개정 때`): does not block tasks. `/docket:revise 고칠 문서` fixes the whole list at once and asks any open questions with it.

**Batch verification** (`/docket:verify`)

This is for projects where checks such as builds, flashing or device tests are slow. Small cards go through quick checks, review and commit, then wait as `검증대기`. When every card of a batch set at planning time (`- 묶음 B1 (T-012, T-013): … — 대기`) is committed, it builds once, checks them all and marks them done. You can also say per card "build this one right away" or "leave the build for the batch".

**Slow tests and builds** (`/docket:speed`)

It measures where the time goes from the times on the cards and this PC's transcripts, finds the cause (for example the app is built again for every single test), and shows the ways with their effect and drawback. You pick; it writes the command into `tech-stack.md` and `CLAUDE.md`, and `/docket:next` uses the quick command while working. The full suite still runs before each commit unless you choose to leave it to the batch. Changing the test tool itself becomes a task card. It never removes tests. `/docket:next` recommends it when one full run takes more than 5 minutes or the same test command ran more than 5 times.

**UI mockups** (`/docket:ui`)

When a phase has cards that make or change a screen, `/docket:plan` asks once which of them get a mockup first. Those cards are marked `시안: 필요` and do not start until you approve the mockup: `/docket:ui` (or `/docket:next`, when it reaches the card) writes HTML mockups and PNGs to `docs/ui/phase-N/`, changes what you point out, and marks them `확정` when you say so. `/docket:ui 단계 N` does a whole phase at once, and you can always say "start without a mockup". Cards without a screen, and cards you did not choose, work as before. You can also ask at any time, for example "make a mockup first for this task" or "compare the mockups before and after". After building, the screen is put next to the approved mockup in one image (`<screen>-compare-<ID>.png`); Claude fixes the code where it differs and asks you before keeping a difference or changing the mockup. Screens and design values that last go into a UI spec (`SCR-NNN`).

**What is recorded**

- `docs/interview/<stage>.md`: a summary of each stage's questions and answers, with the reasons, the options not chosen, where each answer went, and what was explained because you asked. It is saved with the draft after every answer. The conversation itself is not saved, and later tasks do not read this file. For a past stage with no record, ask for it when you start the next stage; it is summarized from the conversations left on this computer.
- `docs/plan/roadmap.md`: one table of all phases, with the state `대기` (waiting), `진행` (in progress), `보류 (reason)` (on hold) or `완료` (done). Files of finished phases are in `docs/archive/plan/`.
- `docs/plan/backlog.md`: features not in a phase yet. `/docket:plan` looks here when it plans a phase. `/docket:next` asks about work it discovers and writes down only what you choose.
- The log holds evidence for each verification and `확인하지 않음`: what was not checked, and why.

`docket:doc-reviewer` runs on the `sonnet` model as a trial to lower cost. If review quality drops, this will be reverted (delete the `model` line in `agents/doc-reviewer.md`).

## Docket Board

Docket Board (`Docket 보드`) shows task cards and status like an issue tracker. You can see several projects in one place and hand work to Claude Code with the buttons on a card. Docket works fine without it.

The board is a Claude artifact that you install on your computer as an app from the Claude desktop app. Its file ([`board/index.html`](board/index.html)) has shipped with the plugin since 0.6.0, and the artifact is created in your own account, private to you. On Windows you can use the [local app](#the-local-app-windows) instead, for example where full access is not allowed.

### First use

1. Run `/docket:board` in Claude Code in the Claude desktop app, from any folder. On Windows it first asks which way you want; choose the artifact. Claude creates the board artifact and gives you a link.
2. Open the artifact in the Claude desktop app and press `앱으로 설치` (install as app). If there is no button, choose "Install as app" in the page's menu.
3. Open the installed app, press `폴더 고르기` (choose folder) and allow full access. The board needs it to read documents and open Claude Code. Allow notifications too if you want to be told when an answer is needed.
4. Choose the folder of a project that uses Docket. To open more, press `프로젝트 추가` (add project) on the left. The board remembers the folders.

To hand over work from a card, Claude Code and this plugin must be on that computer. If they are not, the board tells you the first time you try.

- Without Claude Code or the plugin, it shows the install commands for that computer (Windows or macOS), each with a `복사` (copy) button. Run them yourself, then press `다시 확인하고 보내기` (check again and send) and your message is sent. If the board cannot find something you do have, press `그래도 열기` (open anyway).
- If you are not logged in, it points you to the `터미널` (terminal) tab to log in.
- Without Git or Python 3 it does not stop you. It says so in one line above the input box, and `자세히` (details) shows how to install them.

You can also choose a `docs` folder on the web without installing the app and read it once, but there is no automatic refresh and you cannot run commands.

### The local app (Windows)

It opens the same board, taken from the installed plugin, without an artifact. The screens and the way you hand over work are the same.

| | Artifact | Local app |
| --- | --- | --- |
| Where it comes from | Claude creates it in your account | You download one exe from GitHub |
| Permission | Full access, asked by Claude | A Windows dialog for each project. It mainly reads that project's documents, pictures and Claude Code conversations ([what it allows](https://github.com/ludiclab-code/plugins/blob/main/apps/docket-board/README.md)). Claude Code opened from it follows its own permission settings |
| Updating the board | Run `/docket:board` again | [Update the plugin](#install) and restart the app. It asks whether to use the new board |
| Runs on | Windows, macOS | Windows 11 |

1. Download `docket-board.exe` from the newest release named `docket-board-v…` on the [releases page](https://github.com/ludiclab-code/plugins/releases). There is no installer.
2. Open PowerShell in the download folder and compare `Get-FileHash docket-board.exe` with the SHA-256 in the release notes. Upper or lower case does not matter.
3. Start it. The exe is not signed, so Windows may warn you. Only if the SHA-256 matches, choose `More info` and then `Run anyway`.
4. Answer whether to use the installed plugin's board, press `폴더 고르기` (choose folder), and confirm the project folder.

Claude Code and this plugin, newer than 0.9.7, must be on that computer. With an older plugin, update it first. If a new board needs a newer app, the board tells you. To remove the app, delete the exe, the two folders and the one registry key listed in the [app's README](https://github.com/ludiclab-code/plugins/blob/main/apps/docket-board/README.md), which also says what the app is allowed to do.

### Starting a new project from the board

You can go from kickoff to the first task cards without opening a terminal.

1. In `프로젝트 추가`, go into a folder and press `지금 폴더에서 Docket 시작하기` (start Docket in this folder), or type a name at the bottom to create a new folder.
2. Describe what you want to build in one line and press `킥오프 시작하기` (start kickoff). In a folder that already has code, `Docket 도입하기` (adopt Docket) comes first.
3. For a folder you open for the first time, Claude Code asks whether you trust it. Decide for yourself: `이 폴더를 믿고 열기` (trust and open) or `열지 않기` (do not open).
4. Answer the questions shown above the input box. Overview, requirements, tech stack, design and plan appear in order, and confirming one enables the next. For finished stages, `문서 보기` shows the document and `문답 보기` the questions and answers.
5. When the plan is confirmed, the task cards appear there.

### If you used 0.5.1 or earlier

Update the plugin as described under [Install](#install), then follow the steps above. Project documents need no change. `/docket:board` appears after you restart Claude Code or run `/reload-plugins`. If automatic updates are on for the marketplace, you do not need the update commands.

### Updating the board

This is for the artifact; the [local app](#the-local-app-windows) follows the plugin. Updating the plugin does not change an artifact board you already made. After updating the plugin, run `/docket:board` again and it replaces the same artifact with the new version. You do not need to reinstall the app, but it asks for permission again and any work running in the board is cut off. Update when nothing is running.

### Screens

| Tab | Contents |
| --- | --- |
| `보드` (board) | Task cards in columns by state: waiting, in progress, blocked, awaiting verification, done. In the done column the latest finished task is on top, and in the awaiting-verification column the latest implemented one. Click a card for its text and log |
| `목록` (list) | A table of tasks by phase |
| `시안` (mockups) | The mockups of a phase, one per screen, with the cards that use them. Appears only when a card has a mockup |
| `현황` (status) | The contents of `STATUS.md`. Long notes about the current phase appear as `단계 메모` |
| `문서` (documents) | Overview, PRD, specs, decisions, roadmap, review guide and each stage's questions and answers, by category. Long documents have a table of contents, and links to other documents open inside the app, with `뒤로` (back) to return. Read only |
| `피드백` (feedback) | Recorded feedback and its state |
| `터미널` (terminal) | That project's Claude Code screen. You rarely need it |

- The phase list is on the left of the board, list and mockups tabs, grouped into in progress, waiting, on hold, backlog and done. Choose a phase to see its cards, or its goal and done criteria if it has no cards yet. In a narrow window it moves above the cards. It is read from `docs/plan/roadmap.md` and `backlog.md`; if there is no list, a `단계 목록 맞추기` (build the phase list) button appears.
- When you scroll down, the tabs stay at the top and the summary folds into one line: the current phase, the number done, and the task in progress or next. Scroll back to the top to unfold it. In a narrow window, the search box shows only at the top.
- Each project remembers the tab you last used in it.
- The screen changes within seconds when documents change.
- A card with a mockup shows it as an image, next to the comparison with the built screen when there is one. Click an image to see it large. A card marked `시안 필요` (mockup needed) has a `시안 만들기` (make) button; one marked `시안 확인` (to check) has `시안 확정하기` (approve) and `시안 고치기` (change), which puts the command into the input line so you can add what to change. Until the mockup is approved these take the place of the start buttons. Images over 10 MB and files outside the project folder are not shown.
- The task in progress becomes a large **work status card**. While nothing is in progress, that column stays narrow.
  - It shows the start time and elapsed time, the step it is at (`읽기` read, `구현` implement, `리뷰` review, `마무리` finish, `커밋` commit), what Claude is doing now, its last few actions, the number of files changed since the last commit, the done criteria, and what comes next.
  - Steps move only on clear signs: a changed file, the code review starting and ending, and the card waiting for its commit. There is no percentage or time estimate.
  - Everything is read from the documents, the Claude Code transcript and Git, so it uses no tokens. A narrow window shows only the steps and the current action.
- When a card changes state, it moves to its new column in a short animation. It does not animate if your system is set to reduce motion.
- A finished task does not move to done until it is committed. It stays in the in-progress column at the `커밋` step with a `커밋하기` (commit) button, and verified tasks stay there in their batch card.
- Document revision (pink), structure review (purple), batch verification (orange) and closing a phase (teal) appear as **special cards** with an icon. They are not tasks, so they do not count toward totals or progress.
  - When due, revision and structure review appear at the top of the waiting column, and batch verification in the awaiting-verification column. Closing a phase shows only while it runs; start it with the `단계 정리` button.
  - Once started, the card moves to the in-progress column. `응답 대기 중` is added while Claude waits for your answer. A batch card takes its task cards along.
  - When finished, a thin dated line stays in the done column (not for closing a phase, whose cards move to the archive). Click it for the result in the log.
  - If the work was interrupted, for example because the app was closed, a dashed card offers `이어서 하기` (continue).
- A batch card is orange when it is time to verify, pale while it still has to wait, and green in the in-progress column when only the commit is left.
- When documents must be fixed before the next task, a revision card appears at the top of the waiting column, the task shows `개정 먼저` (revise first), and the start button becomes `문서 고치고 시작` (fix documents and start). If there are also later ones, you get two buttons, for example "fix only 1 and start" and "fix all 3 and start". Either way, one approval carries on into the task. While the documents are being fixed, the task card shows `문서 고치는 중` (fixing documents). Documents that can wait are folded into one line that opens into a list; when nothing must be fixed first, it has a `모두 고치기` (fix all) button.
- Cards in progress show when they started, and finished cards show the time taken. The list tab has a column for it too.
- The summary at the top shows the current phase's pace and stopping points.

### Handing over work

Each project has its own Claude Code conversation, and work goes on while you look at another project.

- **Buttons:** click a card and choose `이 카드만` (this card only) or `단계 끝까지` (to the end of the phase), or press one of the buttons for fixing documents, batch verification, structure review or `커밋하기` (commit). They run at once. Committing never pushes. `피드백` only fills the input box so you can finish the text.
- **Blocked cards:** click one for buttons to revise a document, make a decision, fix the card or continue.
- **Suggested commands:** if Claude's answer ends by suggesting a command such as `/docket:revise`, it also appears as a button.
- **Input box:** type a command or anything you want to say at the bottom and press Enter.
- **Answering:** Claude's answers and questions appear above the input box. Yes-or-no questions and questions with options (1·2·3, 가·나·다, A·B·C) get answer buttons, plus Claude Code's own suggestion if there is one. Type any other answer. When several things are asked at once, they appear one at a time, and you review your answers before sending.
- **Checking a plan:** when Claude Code shows a plan and waits, you see the whole plan with buttons to start, write changes or close it. If you ask something about the plan, the answer comes first and the plan folds under `계획 보기` (show the plan).
- **Notifications:** if an answer is needed while you are in another window, you get one notification. Turn this off in the app's permissions or your computer's notification settings.
- **Stop and new conversation:** in the `터미널` tab. A stopped conversation can be continued.

Current work is shown on the card with moving dots and the elapsed time. When one request covers several tasks, the mark moves to the card being worked on.

| Mark | Meaning |
| --- | --- |
| `진행 중......` | Claude is working. One line says what it is doing |
| `뒤에서 진행 중......` | Waiting for a separate code review to finish |
| `응답 대기 중......` | Waiting for your answer |

Buttons that start new work are off while Claude is working or asking.

### Good to know

- The board itself does not change project files. The only thing it does directly is create an empty folder when you start in a new one. Files are changed by the Claude Code it opens, under that computer's Claude Code permission settings.
- Closing the board ends the Claude Code running in it. Open it again to continue the same conversation.
- A question written as text is marked as waiting, and notified, only when there is a question mark near the end of the answer.
- It is used mostly on Windows. On a Mac the board app installs and works, but not every item has been checked. The list is in [`docs/docket/mac-check.md`](../../docs/docket/mac-check.md) (Korean).
- On a Mac, macOS may ask for permission the first time you open Documents, Desktop or an external disk.

## License

Copyright (c) 2026 LudicLab-code. [CC BY-ND 4.0](LICENSE) (Attribution-NoDerivatives 4.0 International).

- You may use it freely, including commercially, and redistribute it unchanged with credit.
- You may not distribute or share modified versions.
- Additional permission: you may copy the files in `templates/` into your own projects, change them and share them. This license's limits do not apply to project documents you make with Docket.

The exact terms are in [LICENSE](LICENSE).

</details>

<details name="lang" open>
<summary><b>한국어</b></summary>

**문서 주도 개발**

"새 프로젝트를 시작할 거야"라고 하면 인터뷰로 개요를 잡고, 기획·기술 스택·설계·개발 계획 문서를 차례로 만든 뒤, 작업 하나씩 개발하는 흐름을 이끄는 Claude Code 플러그인이다. 개발하면서 문서는 리비전을 올려 가며 고치고, 결정과 경과는 모두 저장소의 `docs/`에 남는다.

> **상태: 0.10.0, 개인 사용 중.** 스킬 18개, 에이전트 3개, 훅 3개와 데스크톱 앱인 Docket 보드가 있다. Windows에서 쓰고 있다. 맥에서도 보드를 앱으로 설치해 쓰고 있지만 **아직 모든 것을 확인하지는 않았다**. 설계는 저장소의 [`docs/spec/architecture.md`](../../docs/spec/architecture.md)에 있다.

## 필요한 것

| 프로그램 | 쓰는 곳 | 없으면 |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/setup) | 모든 스킬, 보드에서 일 시키기 | 보드로 문서와 카드를 보는 것만 된다 |
| Git | 커밋, 커밋이 남은 카드 표시. Windows에서는 Git for Windows의 `sh`로 훅을 돌린다 | 커밋을 할 수 없고, Windows에서는 훅도 동작하지 않는다 |
| Python 3 | 훅과 문서 점검, 카드 상태 바꾸기 (표준 라이브러리만 쓴다) | 훅은 조용히 건너뛰고, 스킬은 스크립트가 하던 일을 직접 한다 |
| Edge, Chrome, Chromium 중 하나 | 시안 이미지 만들기, 구현 화면을 시안과 비교하기 | 시안은 HTML로만 남고, 시안을 확정한 카드는 비교 없이 끝내도 된다고 해야 완료된다 |
| Claude 데스크톱 앱 | Docket 보드를 만들고 설치할 때 | Windows에서는 [로컬 앱](#로컬-앱-windows)을 쓴다. 그 밖에는 보드 없이 Claude Code에서 쓴다 |

## 설치

1. Claude Code를 설치한다. 이미 있으면 건너뛴다.

   Windows (PowerShell):

   ```
   irm https://claude.ai/install.ps1 | iex
   ```

   맥 (터미널):

   ```
   curl -fsSL https://claude.ai/install.sh | bash
   ```

2. 터미널을 새로 열고 `claude`를 실행해 로그인한다. 무료 요금제로는 Claude Code를 쓸 수 없다.
3. 플러그인을 설치한다.

   ```
   claude plugin marketplace add ludiclab-code/plugins
   claude plugin install docket@ludiclab
   ```

4. 맥에 Git이나 Python 3이 없으면 `xcode-select --install`로 Apple 개발자 도구를 설치한다.

user 범위로 한 번 설치하면 된다. 이 체계를 쓰지 않는 폴더에서는 아무것도 하지 않는다. 새 버전은 이렇게 받는다:

```
claude plugin marketplace update ludiclab
claude plugin update docket@ludiclab
```

이 저장소를 받아 둔 PC에서는 `claude plugin marketplace add <저장소 경로>`로 로컬 폴더에서 설치할 수도 있다. 그러면 Claude Code가 그 폴더(`plugins/docket/`)를 직접 읽어, 고친 내용이 다음 세션 시작이나 `/reload-plugins` 때 바로 적용되고 update 명령은 필요 없다.

## 스킬

| 명령 | 하는 일 |
| --- | --- |
| `/docket:kickoff` | 새 프로젝트 시작. 인터뷰로 개요를 쓰고 `docs/` 뼈대를 만든다 |
| `/docket:adopt` | 이미 진행 중인 프로젝트에 도입. 단계 목록과 단계 문서 위치도 맞춘다 |
| `/docket:prd` | 기획 문서(PRD) |
| `/docket:tech-stack` | 기술 스택 고르기 |
| `/docket:spec` | 아키텍처와 스펙 |
| `/docket:plan` | 단계를 나누고 작업 카드를 만든다 |
| `/docket:next` | 작업 하나를 구현부터 커밋까지. 단계 끝까지 이어서 할 수도 있다 |
| `/docket:verify` | 묶음 검증. 느린 빌드·기기 확인을 모아서 한 번에 한다 |
| `/docket:revise` | 확정된 문서 개정 |
| `/docket:decide` | 큰 결정을 ADR로 기록 |
| `/docket:restructure` | 구조 점검. 중복과 규칙 위반을 찾아 정리 카드로 만든다 |
| `/docket:phase-end` | 단계 정리와 보관. 닫기 전에 구조 점검을 할지 묻고, 점검에서 나온 카드는 같은 단계에서 끝낸다 |
| `/docket:feedback` | 피드백 기록과 처리 |
| `/docket:status` | 현황과 다음 할 일 |
| `/docket:find` | 지난 결정과 이유 찾기 |
| `/docket:ui` | UI 시안 만들기, 고치기, 확정 |
| `/docket:speed` | 시험이나 빌드가 느릴 때 재고, 까닭을 찾고, 고른 방법을 프로젝트 문서에 적는다 |
| `/docket:board` | Docket 보드 만들기와 업데이트, Windows 앱 안내 |

## 옵션

`/plugin configure docket@ludiclab`에서 바꾼다.

| 옵션 | 기본값 | 뜻 |
| --- | --- | --- |
| `approvalStrictness` | `경고` | 이전 단계 문서가 확정되지 않았을 때 경고만 하고 물을지(`경고`), 진행하지 않을지(`막음`) |
| `suggestClear` | 켬 | 작업을 커밋한 뒤 `/clear`로 비우고 다음 작업을 시작하라고 권한다 |
| `sessionPerTask` | 끔 | `/clear` 대신 다음 작업을 새 세션에서 시작하자고 권한다 (데스크톱 앱) |
| `briefing` | 끔 | 모든 작업에서 코드를 쓰기 전에 할 일을 보이고 답을 기다린다. 끄면 카드에 `정할 것`이 있을 때만 |
| `docMissingWarning` | 켬 | 작업 커밋에 문서나 일지가 없으면 경고한다. 막지는 않는다 |

## 옛 이름(LD)에서 옮기기

0.3.2까지 이름은 LD(`ld@ludiclab`, `/ld:…`)였다. 새 이름으로 설치한 뒤 옛 것을 지운다: `claude plugin install docket@ludiclab`, `claude plugin uninstall ld@ludiclab`. 옵션을 바꿔 썼다면 다시 설정한다.

프로젝트는 그대로 두어도 된다. 옛 표시 파일 `docs/.ld.json`도 읽는다. 문서의 이름까지 바꾸려면 작업 사이에 그 프로젝트에서 `/docket:adopt`를 실행한다.

## 훅

`docs/.docket.json`이 있는 저장소에서만 동작한다. `sh`(Windows는 Git Bash)와 Python 3(표준 라이브러리만)이 필요하며, 없으면 건너뛴다.

| 훅 | 시점 | 동작 |
| --- | --- | --- |
| 현황 불러오기 | 세션 시작 | `docs/STATUS.md`를 컨텍스트에 넣는다 |
| 비밀 정보 보호 | 파일 편집 전 | `.env`, 키·인증서 파일(`.pem`, `.key`, `.p12` 등), `.ssh/` 편집을 막는다 |
| 문서 누락 알림 | `git commit` 뒤 | 만들어진 커밋을 보고, 작업 커밋(`T-012`, 또는 `.docket.json`의 `taskPattern`)에 코드만 있고 문서나 일지가 없으면 경고만 한다 (옵션 `docMissingWarning`) |

카드 상태 바꾸기: `sh scripts/docket.sh card <작업 ID> <대기|진행|검증대기|완료|막힘> [이유] [--root 저장소]` — 카드 파일, 단계 파일 목록 줄과 묶음 줄, STATUS(진행 중, 막힌 것, 검증대기, 다음 작업)를 함께 고친다. `/docket:next`가 쓴다.

특수 작업 적기: `sh scripts/docket.sh job <문서개정|구조점검|묶음검증|단계정리> <시작 [대상]|끝> [--root 저장소]` — 문서 개정, 구조 점검, 묶음 검증, 단계 정리가 진행 중임을 STATUS의 `진행 중` 줄에 적고 지운다(`문서 개정 (T-014 전)`). 작업 카드가 아니므로 카드 파일과 번호가 없고, 끝나면 일지에 기록 하나가 남는다. 각 스킬이 쓴다.

문서 개정 적기: `sh scripts/docket.sh rev <문서> '<바뀐 내용>' '<이유 ID>' [--major] [--root 저장소]` — 리비전을 올리고, 날짜를 바꾸고, 변경 이력 한 줄을 더하고, 오래된 줄을 `docs/archive/changelog/`로 옮긴다. 본문과 승인 상태는 바꾸지 않고 커밋하지 않는다. 커밋하기 전에 같은 이유로 다시 부르면 리비전을 또 올리지 않고 그 줄에 합친다. `/docket:revise`가 쓴다.

끝난 단계 보관하기: `sh scripts/docket.sh archive <단계 번호나 트랙 이름> [--apply] [--root 저장소]` — 단계 파일과 카드를 `docs/archive/plan/`으로 옮기고, 일지 링크를 붙이고, 단계 목록에 `완료`로 적고, 링크를 고친다. `--apply`가 없으면 보여 주기만 하고, 커밋은 하지 않는다. 끝나지 않은 카드가 있거나 옮길 자리에 파일이 있으면 아무것도 바꾸지 않고 이유를 알린다. `/docket:phase-end`가 쓴다.

시간이 어디에 들었는지 보기: `sh scripts/docket.sh time [단계 번호나 트랙 이름] [--root 저장소]` — 카드의 시간을 종류별(전체 시험, 일부 시험, 빌드, 리뷰, 그 밖의 명령, 생각하고 쓰기)로 모으고, 오래 걸린 카드와 시간이 많이 든 시험 명령을 보인다. 이 PC의 Claude Code 대화 기록을 읽기만 하고 아무것도 바꾸지 않는다. `문서개정`, `구조점검`, `묶음검증`, `단계정리`를 주면 지금 하는 그 작업에 걸린 시간을 보인다.

시안 이미지: `sh scripts/docket.sh shot <시안.html> [출력.png] [--size WxH]`, 구현한 화면 `sh scripts/docket.sh shot <http(s)://주소> <출력.png> [--size WxH]`, 두 이미지 비교(시안과 구현, 또는 전과 후) `sh scripts/docket.sh shot compare <이전.png> <이후.png> <출력.png>` — Edge·Chrome·Chromium 헤드리스로 찍는다 (`DOCKET_BROWSER`로 지정 가능). 주소가 틀 안에 넣는 것을 거부한다고 경고하면 그림이 잘렸을 수 있으니, 개발 서버에서 그 헤더를 끄거나 직접 찍은 스크린샷을 쓴다. `/docket:ui`가 쓴다.

문서 사전 점검: `sh scripts/docket.sh precheck [저장소]` — 머리말, 자리표시, 깨진 링크, 줄 수, 중복·정의 없는 ID, 단계 목록, 작업 카드(카드 파일 필드, 단계 파일 목록과 카드 파일의 짝·상태). 문서 리뷰 전에 스킬이 돌린다.

단계 문서 옮기기: `sh scripts/docket.sh relocate [저장소] [--apply]` — 단계 문서와 카드를 `docs/plan/`과 `docs/archive/plan/`으로 옮기고 링크와 `.docket.json`을 고친다. `--apply`가 없으면 보여 주기만 하고, 커밋은 하지 않는다. 표준 이름이나 자리로 바꿀 수 없는 단계 파일이 있으면 아무것도 옮기지 않고 그 파일을 알리며 멈춘다. `/docket:adopt`가 쓴다.

## 쓰는 법

- 새 프로젝트: `/docket:kickoff` 또는 "새 프로젝트를 시작할 거야" → `/docket:prd` → `/docket:tech-stack` → `/docket:spec` → `/docket:plan`
- 이미 진행 중인 저장소: `/docket:adopt` — 작업 ID와 문서는 그대로 두고 `docs/.docket.json`으로 연결한다 (`paths`, `records`, `taskPattern`). 단계 문서와 작업 카드만 표준 위치 `docs/plan/`으로 옮긴다
- 개발: `/docket:next`로 작업 하나를 커밋까지 진행하고, 커밋 뒤 `/clear`. 여러 작업을 이어서 하려면 아래 진행 방식을 고른다
- 진행 방식: `/docket:plan`이 단계의 카드를 확정할 때 묻고, 단계 파일에 `- 진행 방식: …` 한 줄로 적는다. 줄이 없으면 `카드마다`다
  - `카드마다`: 카드 하나를 끝낼 때마다 멈추고 리뷰 지적과 커밋을 묻는다
  - `단계 이어서`: 묻지 않고 그 단계의 카드를 이어서 진행한다. 카드마다 검증, 리뷰, 커밋, 일지는 그대로 하고, 확인해서 맞는 지적은 바로 고친다. 이 방식을 고르면 그 단계의 로컬 커밋을 승인한 것이 되며, 푸시는 하지 않는다
  - `단계 이어서`라도 되돌릴 수 없는 일을 하기 전, 확정된 문서를 바꿔야 할 때, 같은 검증이 계속 실패할 때, `정할 것`이 남았을 때, 시안을 확정받아야 할 때, 사람이 확인해야 할 때는 멈춘다. `- 멈출 곳: 기기에 올리기 전, T-003 뒤`처럼 멈출 곳을 더 정할 수 있다
  - 도중에 바꾸기: `/docket:next 하나만`, `/docket:next 단계 끝까지`, 또는 "카드마다로 바꿔줘"
- 고칠 문서는 `STATUS.md`의 `고칠 문서`에 한 줄씩 모으고 둘로 나눈다
  - 작업 전에 꼭(`… — 출처, T-014 전에: 틀어지는 것`): 고치지 않으면 그 작업이 틀리게 만들어질 때만 쓴다. 줄이 있는 동안 그 작업은 시작되지 않는다. `/docket:next`가 개정안을 보이고, 승인하면 개정을 따로 커밋한 뒤 이어서 시작한다. 확인해 보니 관계없으면 이유를 적고 나중으로 내린다. 남은 목록이 짧고 간단하면 나중 것까지 함께 고친다. 직접 정하려면 `/docket:next T-014 문서 모두`나 `/docket:next T-014 꼭 고칠 문서만`이라고 한다
  - 나중에(`… — 출처, 다음 개정 때`): 작업을 막지 않는다. `/docket:revise 고칠 문서`가 목록 전체를 한 번에 고치고, 정할 것도 함께 묻는다
- 킥오프, 기획, 기술 스택, 설계, 계획에서 묻고 답한 것은 `docs/interview/<단계>.md`에 요약으로 남는다: 물은 것, 정한 답, 이유와 고르지 않은 안, 반영된 곳, 물어봐서 설명한 것. 답할 때마다 초안과 함께 저장한다. 대화 원문은 저장하지 않으며, 이후 작업은 이 파일을 읽지 않는다. 기록이 없는 지난 단계는 다음 단계를 시작할 때 "지난 문답도 정리해줘"라고 하면 이 PC에 남은 대화에서 요약한다
- 단계 목록은 `docs/plan/roadmap.md` 표 하나다. 끝난 단계까지 한 줄씩 적고, 상태는 `대기`, `진행`, `보류 (이유)`, `완료`다. 끝난 단계의 문서와 카드는 `docs/archive/plan/`에 있다
- 이미 Docket을 쓰는데 단계 문서가 다른 곳에 있거나 단계 목록이 없으면 작업 사이에 `/docket:adopt`를 다시 실행한다. 옮길 것을 보여 주고, 승인하면 파일을 옮기고 링크를 고친 뒤 목록을 만든다
- 작업 카드는 카드마다 파일 하나다: 단계 파일 `docs/plan/phase-1.md`에는 목표·준비 점검·카드 목록(ID, 이름, 상태, 링크)만 두고, 카드 본문은 `docs/plan/phase-1/T-001.md`에 둔다. 상태의 원본은 카드 파일이다. 0.2.x처럼 단계 파일 안에 카드 본문(`### T-001`)이 있으면 `/docket:plan`이 카드 파일로 옮긴다
- 작업 카드는 크기가 아니라 "한 번에 확인할 수 있는 결과 하나"로 나눈다. 같은 파일과 같은 검증을 쓰는 작은 카드는 합친다. 이미 만든 `대기` 카드도 `/docket:plan`에 "T-012와 T-013을 합쳐줘"라고 하면 합친다
- 검증은 구현 중에는 바뀐 부분만, 전체 테스트는 커밋 전에 한 번만 돌린다. 위험한 변경은 예외다. 리뷰 지적은 코드를 확인해 `맞음`/`틀림`/`불확실`을 붙여 보여 주고, 재리뷰는 2회까지만 한다
- 사용자가 골라야 할 것이 남은 카드는 `정할 것` 줄에 권장안과 함께 적는다. `/docket:next`는 이런 카드에서 코드를 쓰기 전에 브리핑하고 답을 기다린다. 모든 작업에서 그렇게 하려면 옵션 `briefing`을 켠다
- 작업 카드에 시작과 끝 시각, 걸린 시간이 저절로 적힌다. 걸린 시간에서는 사용자의 답을 기다린 시간을 뺀다. 이 PC의 Claude Code 대화 기록으로 계산한 어림값이고, 권한 승인을 기다린 시간은 가려내지 못해 들어간다. 그 시간이 시험, 빌드, 리뷰 가운데 어디에 들었는지도 `시간 나눔` 줄에 적힌다(종류, 시간, 횟수만). 시험과 빌드는 `tech-stack.md`의 명령 표로 가려낸다. 이 기능이 생기기 전에 시작한 카드에는 적히지 않는다
- 일지에는 검증 증거와 함께 `확인하지 않음`(보지 못한 환경·입력과 이유)을 적는다
- 아직 단계에 넣지 않은 기능은 `docs/plan/backlog.md`에 모으고, `/docket:plan`이 단계를 계획할 때 본다. 작업 중 발견한 일은 `/docket:next`가 리뷰 지적과 함께 물어보고, 고른 것만 적는다
- 결정 `/docket:decide`, 문서 개정 `/docket:revise`, 피드백 `/docket:feedback`, 현황 `/docket:status`, 찾기 `/docket:find`, 단계 정리 `/docket:phase-end`, 구조 점검 `/docket:restructure`
- 묶음 검증 `/docket:verify` — 빌드·플래시·기기 확인처럼 느린 검증이 오래 걸리는 프로젝트용. 작은 카드는 빠른 검증·리뷰·커밋까지 하고 `검증대기`로 두었다가, 계획 때 정한 묶음(`- 묶음 B1 (T-012, T-013): … — 대기`)이 다 커밋되면 한 번에 빌드해 확인하고 `완료`로 바꾼다. "이번 작업은 바로 빌드까지 해줘", "빌드는 나중에 묶어서"로 카드마다 바꿀 수 있다.
- 느린 시험과 빌드 `/docket:speed` — 카드에 적힌 시간과 이 PC의 대화 기록으로 시간이 어디에 드는지 재고, 까닭(예: 시험 하나마다 앱을 새로 빌드)을 찾아 방법을 효과, 단점과 함께 보인다. 고른 명령을 `tech-stack.md`와 `CLAUDE.md`에 적으면 `/docket:next`가 고치는 동안 그 빠른 명령을 쓴다. 전체 시험은 묶음 검증으로 미루기로 고르지 않는 한 커밋 전에 그대로 돈다. 시험 도구를 고치는 일은 작업 카드로 만들고, 시험을 줄이지는 않는다. 전체 시험 한 번이 5분을 넘거나 같은 시험 명령을 다섯 번 넘게 돌리면 `/docket:next`가 권한다.
- UI 시안 `/docket:ui` — 화면을 만들거나 바꾸는 카드가 있으면 `/docket:plan`이 어떤 카드에 시안을 먼저 만들지 한 번 묻는다. 고른 카드는 `시안: 필요`로 적히고, 시안을 확정하기 전에는 시작되지 않는다. `/docket:ui`(또는 그 카드에 이른 `/docket:next`)가 `docs/ui/phase-N/`에 HTML 시안과 PNG(`docket.sh shot`, Edge·Chrome 헤드리스)를 만들고, 말한 곳을 고치고, 확정한다고 하면 `확정`으로 적는다. `/docket:ui 단계 N`은 단계의 시안을 한 번에 하고, "시안 없이 하자"고 하면 바로 시작한다. 화면이 없는 카드와 고르지 않은 카드는 전과 같다. "이번 작업은 시안을 먼저 만들어줘", "이전과 이후 시안 비교해줘"처럼 언제든 말해도 된다. 구현한 뒤에는 화면을 확정한 시안과 나란히 놓은 이미지(`<화면>-compare-<ID>.png`)를 만들어 비교한다. 다른 곳은 코드를 고치고, 차이를 그대로 두거나 시안을 고칠 때는 먼저 묻는다. 오래 가는 화면과 디자인 값은 UI 스펙(`SCR-NNN`)에 모은다.

문서와 출력은 한국어다.

작업 카드를 화면으로 보고 버튼으로 진행하려면 [Docket 보드](#docket-보드)를 쓴다 (`/docket:board`).

`docket:doc-reviewer`는 비용을 줄이려고 `sonnet` 모델로 시험 중이다. 리뷰 품질이 떨어지면 되돌린다 (`agents/doc-reviewer.md`의 `model` 줄 삭제).

## Docket 보드

작업 카드와 현황을 이슈 트래커처럼 보여 주는 화면이다. 여러 프로젝트를 한곳에서 보고, 카드의 버튼으로 Claude Code에 일을 시킨다. 없어도 Docket을 쓰는 데 지장은 없다.

보드는 Claude 아티팩트이며 Claude 데스크톱 앱에서 이 컴퓨터에 앱으로 설치해 쓴다. 파일([`board/index.html`](board/index.html))은 0.6.0부터 플러그인에 들어 있고, 아티팩트는 사용자 자신의 계정에 비공개로 만들어진다. Windows에서는 대신 [로컬 앱](#로컬-앱-windows)을 쓸 수 있다. 전체 접근 권한을 쓸 수 없는 PC가 그런 경우다.

### 처음 쓰기

1. Claude 데스크톱 앱의 Claude Code에서 `/docket:board`를 실행한다. 어느 폴더에서든 된다. Windows에서는 어느 쪽으로 할지 먼저 묻는데, 아티팩트를 고른다. Claude가 보드 아티팩트를 만들고 링크를 준다.
2. Claude 데스크톱 앱에서 그 아티팩트를 열고 `앱으로 설치`를 누른다. 버튼이 없으면 페이지 메뉴의 "앱으로 설치"(Install as app)를 고른다.
3. 설치한 앱을 열고 `폴더 고르기`를 누른 뒤 전체 접근 권한을 허용한다. 문서를 읽고 Claude Code를 여는 데 필요하다. 알림도 허용하면 답이 필요할 때 알려 준다.
4. Docket을 쓰는 프로젝트 폴더를 고른다. 더 열려면 왼쪽의 `프로젝트 추가`를 누른다. 고른 폴더는 기억한다. 새 프로젝트는 아래처럼 보드에서 시작한다.

카드에서 일을 시키려면 Claude Code와 이 플러그인이 그 컴퓨터에 있어야 한다. 없으면 처음 시킬 때 보드가 알려 준다.

- Claude Code나 플러그인이 없으면 그 컴퓨터(Windows, 맥)에 맞는 설치 명령을 `복사` 버튼과 함께 보인다. 설치는 직접 하고 `다시 확인하고 보내기`를 누르면 보내려던 말을 이어서 보낸다. 있는데도 찾지 못하면 `그래도 열기`를 누른다.
- 로그인하지 않은 컴퓨터면 `터미널` 탭에서 로그인하라고 안내한다.
- Git이나 Python 3이 없으면 막지 않고 입력창 위에 한 줄로 알린다. `자세히`에 설치 방법이 나온다.

앱으로 설치하지 않아도 웹에서 `docs` 폴더를 골라 한 번 읽어 볼 수는 있지만, 자동 갱신과 명령 실행은 되지 않는다.

### 로컬 앱 (Windows)

아티팩트 없이, 설치된 플러그인의 같은 보드를 연다. 화면과 일을 시키는 방법은 같다.

| | 아티팩트 | 로컬 앱 |
| --- | --- | --- |
| 받는 곳 | Claude가 내 계정에 만든다 | GitHub에서 exe 하나를 받는다 |
| 권한 | Claude가 전체 접근 권한을 묻는다 | 프로젝트마다 Windows 창으로 묻는다. 주로 그 프로젝트의 문서, 그림, Claude Code 대화를 읽는다 ([허용 범위](https://github.com/ludiclab-code/plugins/blob/main/apps/docket-board/README.md)). 앱이 연 Claude Code는 자기 권한 설정을 따른다 |
| 보드 업데이트 | `/docket:board`를 다시 실행한다 | [플러그인을 업데이트](#설치)하고 앱을 다시 켠다. 새 보드를 쓸지 앱이 묻는다 |
| 쓸 수 있는 곳 | Windows, 맥 | Windows 11 |

1. [릴리스](https://github.com/ludiclab-code/plugins/releases)에서 이름이 `docket-board-v…`인 가장 새로운 것의 `docket-board.exe`를 받는다. 설치 과정은 없다.
2. PowerShell을 받은 폴더에서 열고 `Get-FileHash docket-board.exe`의 값을 릴리스 설명의 SHA-256과 비교한다. 대소문자는 달라도 된다.
3. 실행한다. 서명이 없어 Windows가 경고할 수 있다. SHA-256이 같을 때만 `추가 정보`를 누르고 `실행`을 누른다.
4. 설치된 플러그인의 보드를 쓸지 답하고, `폴더 고르기`를 누른 뒤 그 프로젝트 폴더를 열지 답한다.

Claude Code와 0.9.7보다 새로운 이 플러그인이 그 컴퓨터에 있어야 한다. 그보다 오래된 플러그인이면 먼저 업데이트한다. 새 보드에 더 새로운 앱이 필요하면 보드가 알려 준다. 앱을 지우려면 exe와 [앱의 README](https://github.com/ludiclab-code/plugins/blob/main/apps/docket-board/README.md)에 적힌 폴더 두 개, 레지스트리 키 하나를 지운다. 앱이 할 수 있는 일도 거기에 있다.

### 새 프로젝트를 보드에서 시작하기

터미널을 열지 않고 킥오프부터 작업 카드가 생길 때까지 보드에서 진행할 수 있다.

1. `프로젝트 추가`에서 폴더로 들어가 `지금 폴더에서 Docket 시작하기`를 누르거나, 아래쪽에 이름을 적어 새 폴더를 만든다.
2. 무엇을 만들지 한 줄로 적고 `킥오프 시작하기`를 누른다. 이미 코드가 있는 폴더면 `Docket 도입하기`가 먼저 나온다.
3. 처음 여는 폴더면 Claude Code가 이 폴더를 믿는지 묻는다. 직접 판단해 `이 폴더를 믿고 열기`나 `열지 않기`를 고른다.
4. 입력창 위에 나오는 질문에 답한다. 개요, 기획, 기술 스택, 설계, 개발 계획이 차례로 보이고, 한 단계를 확정하면 다음 단계의 버튼이 켜진다. 끝난 단계는 `문서 보기`로 읽고, 어떻게 정했는지는 `문답 보기`로 다시 본다.
5. 개발 계획까지 마치면 그 자리에 작업 카드가 나온다.

### 0.5.1 이하를 쓰고 있었다면

플러그인을 먼저 업데이트한 뒤 위의 순서대로 하면 된다. 프로젝트 문서는 고칠 필요가 없다.

```
claude plugin marketplace update ludiclab
claude plugin update docket@ludiclab
```

Claude Code를 다시 시작하거나 `/reload-plugins`를 실행하면 `/docket:board`가 나온다. 마켓플레이스 자동 갱신을 켜 두었다면 이 명령은 필요 없다.

### 보드 업데이트

아티팩트로 만든 보드의 경우다. [로컬 앱](#로컬-앱-windows)은 플러그인을 따라간다. 플러그인을 업데이트해도 이미 만든 아티팩트 보드는 저절로 바뀌지 않는다. 플러그인을 업데이트한 뒤 `/docket:board`를 다시 실행하면 같은 아티팩트를 새 버전으로 바꾼다. 앱을 다시 설치할 필요는 없지만 권한을 다시 묻고, 보드에서 돌던 작업은 끊긴다. 작업이 없을 때 업데이트한다.

### 화면

| 탭 | 내용 |
| --- | --- |
| 보드 | 상태별 열(대기, 진행, 막힘, 검증대기, 완료)에 놓인 작업 카드. 완료 열은 최근에 끝난 작업이, 검증대기 열은 최근에 구현을 마친 작업이 위에 온다. 카드를 누르면 본문과 일지가 나온다 |
| 목록 | 단계별 작업 표 |
| 시안 | 단계의 시안을 화면마다 하나씩, 그 시안을 쓰는 카드와 함께 보여 준다. 시안이 있는 카드가 있을 때만 나온다 |
| 현황 | `STATUS.md`의 내용. 지금 단계에 길게 적은 글은 `단계 메모`로 나온다 |
| 문서 | 개요, PRD, 스펙, 결정 기록, 로드맵, 리뷰 기준 같은 프로젝트 문서와 `단계별 문답`을 분류해 보여 준다. 긴 문서는 `목차`로 이동하고, 다른 문서 링크는 앱 안에서 열리며 `뒤로`로 돌아온다. 읽기만 한다 |
| 피드백 | 기록한 피드백과 처리 상태 |
| 터미널 | 그 프로젝트의 Claude Code 화면. 평소에는 볼 필요가 없다 |

- 보드, 목록, 시안의 왼쪽에 단계 목록이 진행 중, 대기, 보류, 백로그, 완료로 나뉘어 나온다. 고르면 그 단계의 카드가 나오고, 아직 카드가 없는 단계는 목표와 완료 기준이 나온다. 창이 좁으면 카드 위로 올라간다. `docs/plan/roadmap.md`와 `backlog.md`를 읽으므로, 목록이 없으면 `단계 목록 맞추기` 버튼이 나온다.
- 문서가 바뀌면 몇 초 안에 화면도 바뀐다.
- 시안이 있는 카드를 열면 시안이 그림으로 나오고, 구현과 비교한 이미지가 있으면 함께 나온다. 그림을 누르면 크게 보인다. `시안 필요` 카드에는 `시안 만들기`, `시안 확인` 카드에는 `시안 확정하기`와 `시안 고치기` 버튼이 있다. `시안 고치기`는 명령을 입력창에 넣어 주므로 고칠 곳을 이어 적어 보낸다. 확정하기 전에는 시작 버튼 대신 이 버튼들이 나온다. 10MB가 넘는 그림과 프로젝트 폴더 밖의 파일은 보이지 않는다.
- 진행 중인 작업은 큰 **작업 현황 카드**로 나온다. 하는 일이 없으면 `진행` 열은 좁게 남는다.
  - 시작 시각과 지난 시간, 지금 단계(`읽기`, `구현`, `리뷰`, `마무리`, `커밋`), 지금 하는 일과 최근 한 일, 마지막 커밋 뒤 바뀐 파일 수, 완료 기준, 끝나면 할 일을 보여 준다.
  - 단계는 파일이 바뀜, 코드 리뷰의 시작과 끝, 커밋을 기다리는 카드처럼 확실한 신호로만 넘어간다. 진행률(%)이나 남은 시간은 보이지 않는다.
  - 문서, Claude Code의 대화 기록, Git에서 읽으므로 토큰을 쓰지 않는다. 좁은 창에서는 단계와 지금 하는 일만 보인다.
- 카드의 상태가 바뀌면 다른 열로 옮겨 가는 모습이 짧게 보인다. 컴퓨터 설정에서 움직임을 줄였으면 바로 바뀐다.
- 아래로 내려도 탭은 위에 남고, 요약은 한 줄(지금 단계, 끝난 수, 진행 중이거나 다음인 작업)로 접힌다. 맨 위로 올리면 요약이 다시 펼쳐진다. 창이 좁으면 찾기 칸은 맨 위로 올렸을 때 보인다.
- 화면 탭은 프로젝트마다 마지막에 고른 것을 따로 기억한다.
- 끝낸 작업은 커밋할 때까지 `완료`로 가지 않는다. 일반 작업은 `진행` 열에서 `커밋` 단계로 `커밋하기` 버튼과 함께, 검증한 작업은 `진행` 열의 묶음 카드에 남는다.
- 문서 개정(분홍), 구조 점검(보라), 묶음 검증(주황), 단계 정리(청록)는 아이콘이 붙은 **특수 카드**로 나온다. 작업이 아니므로 개수와 진행률에는 넣지 않는다.
  - 할 때가 되면 문서 개정과 구조 점검은 `대기` 열 맨 위에, 묶음 검증은 `검증대기` 열에 나온다. 단계 정리는 하는 동안에만 나오고, `단계 정리` 버튼으로 시작한다.
  - 시작하면 `진행` 열로 옮겨진다. Claude가 답을 기다리면 `응답 대기 중`이 붙는다. 묶음 검증은 검증하는 작업 카드를 품고 함께 옮겨진다.
  - 끝나면 `완료` 열에 날짜가 붙은 얇은 줄로 남는다(단계 정리는 카드가 보관되므로 남지 않는다). 누르면 일지에 적힌 결과가 나온다.
  - 앱을 닫는 등으로 도중에 멈추면 점선 카드에 `이어서 하기`가 나온다. 하던 데부터 이어서 한다.
- `검증대기` 열의 묶음 카드는 검증할 때가 되면 주황색, 아직 기다릴 것이면 연한 색이다. 검증을 마치고 커밋만 남으면 `진행` 열에 초록색으로 나온다.
- 다음 작업 전에 꼭 고칠 문서가 있으면 `대기` 열 맨 위에 문서 개정 카드가 나오고, 그 작업 카드에는 `개정 먼저`가 붙는다. 시작 버튼은 `문서 고치고 시작`으로 바뀐다. 나중에 고칠 것도 남아 있으면 `1건만 고치고 시작`과 `3건 모두 고치고 시작`처럼 두 버튼이 나오고, 어느 쪽이든 승인 한 번으로 작업까지 이어진다. 고치는 동안 작업 카드에는 `문서 고치는 중`이 붙는다. 나중에 해도 되는 것은 `나중에 고칠 문서 n건` 한 줄로 접혀 있고, 펴면 목록이 나온다. 꼭 고칠 것이 없을 때는 여기에 `모두 고치기`가 있다. `STATUS.md`의 `고칠 문서`를 읽는다.
- 진행 중인 카드에는 시작 시각이, 끝난 카드에는 걸린 시간이 나온다. 목록 탭에도 `걸린 시간` 칸이 있다.
- 지금 단계의 진행 방식과 멈출 곳이 위쪽 요약에 나온다.

### 일 시키기

프로젝트마다 Claude Code 대화를 하나씩 따로 쓴다. 다른 프로젝트를 보고 있어도 하던 일은 계속된다.

- **버튼:** 카드를 눌러 `이 카드만`이나 `단계 끝까지`를 고르거나, `문서 고치고 시작`, `묶음 검증하기`, `구조 점검하기`, `커밋하기`를 누르면 바로 실행된다. `커밋하기`는 푸시하지 않는다. `피드백`은 내용을 이어서 쓰도록 입력창만 채운다.
- **막힌 카드:** 카드를 누르면 `문서 개정`, `결정하기`, `카드 고치기`, `이어서 하기`가 나온다.
- **권한 명령:** Claude가 답 끝에 `/docket:revise` 같은 다음 명령을 권하면 그 명령이 버튼으로도 나온다.
- **입력창:** 맨 아래에 명령이나 하고 싶은 말을 쓰고 Enter를 누른다.
- **답하기:** Claude의 답과 질문은 입력창 위에 나온다. "…할까요?"처럼 답이 분명한 질문이나 선택지(1·2·3, 가·나·다, A·B·C)가 있는 질문에는 답 버튼이 나오고, Claude Code가 추천하는 답이 있으면 함께 보여 준다. 다른 답은 입력창에 쓴다. 한 번에 여러 가지를 묻거나 여러 개를 고르는 질문은 하나씩 나오며, 고르거나 직접 쓰고 `다음 질문`으로 넘어간 뒤 마지막에 답을 확인하고 보낸다.
- **계획 확인:** Claude Code가 계획을 먼저 보여 주고 시작을 기다리면, 계획 전문과 함께 `이대로 시작`, `고칠 점 쓰기`, `계획 닫기`가 나온다. 고칠 점은 입력창에 써서 보내면 계획을 고쳐 다시 보여 준다. 계획을 두고 물어보면 답이 먼저 나오고 계획은 `계획 보기`로 접힌다.
- **알림:** 다른 창을 보고 있을 때 답이 필요해지면 컴퓨터 알림을 한 번 보낸다. 끄려면 앱의 권한이나 컴퓨터의 알림 설정에서 끈다.
- **멈추기, 새 대화:** `터미널` 탭에 있다. 멈춘 대화는 이어서 열 수 있다.

지금 하는 일은 카드에 움직이는 점과 걸린 시간으로 나온다. 한 번 시켜 여러 작업을 잇달아 할 때는 진행 중인 카드로 표시가 옮겨 간다.

| 표시 | 뜻 |
| --- | --- |
| `진행 중......` | Claude가 일하는 중. 지금 하는 일을 한 줄로 함께 보여 준다 |
| `뒤에서 진행 중......` | 따로 맡긴 코드 리뷰가 끝나기를 기다리는 중 |
| `응답 대기 중......` | 사용자의 답을 기다리는 중 |

Claude가 일하거나 묻는 동안에는 새 일을 시작하는 버튼이 꺼진다.

### 알아 둘 점

- 보드 자체는 프로젝트 파일을 고치지 않는다. 직접 하는 일은 `새 폴더에서 시작하기`로 빈 폴더를 만드는 것뿐이다. 파일은 보드가 연 Claude Code가 고치며, 권한은 그 PC의 Claude Code 설정을 따른다.
- 보드를 닫으면 그 안에서 돌던 Claude Code도 끝난다. 다시 열면 같은 대화를 이어 갈 수 있다.
- 글로 묻는 질문은 답의 끝부분에 물음표가 있을 때만 `응답 대기 중`으로 표시하고 알린다.
- 주로 Windows에서 써 봤다. 맥에서는 보드 앱의 설치와 사용이 되는 것을 확인했고, 모든 항목을 본 것은 아니다. 확인할 것은 저장소의 [`docs/docket/mac-check.md`](../../docs/docket/mac-check.md)에 있다.
- 맥에서 문서, 데스크톱 폴더나 외장 디스크를 처음 열면 macOS가 접근을 허용할지 물을 수 있다.

## 라이선스

Copyright (c) 2026 LudicLab-code. [CC BY-ND 4.0](LICENSE) (저작자표시-변경금지 4.0 국제).

- 상업적 이용을 포함해 자유롭게 쓸 수 있고, 출처를 밝히면 원본 그대로 다시 배포할 수 있다.
- 고친 버전을 배포하거나 공유할 수 없다.
- 추가 허락: `templates/`의 파일은 자기 프로젝트에 복사해 고치고 공유해도 된다. Docket을 써서 만든 프로젝트 문서에는 이 라이선스의 제한을 적용하지 않는다.

정확한 조건은 [LICENSE](LICENSE)를 따른다.

</details>
