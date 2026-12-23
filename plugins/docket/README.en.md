# Docket — document-driven development

[한국어](README.md) | **English**

Docket is a Claude Code plugin. Say "I want to start a new project" and it interviews you for an overview, writes the product, tech stack, design and plan documents in order, and then leads development one task at a time. Documents are revised as you go, and every decision and its history stays in the repository's `docs/`.

> **Language:** Docket's skills, documents and screens are in Korean. This page keeps the Korean labels you will see on screen and in files, with their meaning in English.

> **Status: 0.8.2, in personal use.** It has 17 skills, 3 agents, 3 hooks and a desktop app, Docket Board. It is used on Windows. It is built to run on macOS too, but **has not yet been tried on a real Mac**. The design and build order are in [`docs/docket/plan.md`](../../docs/docket/plan.md) (Korean).

## Requirements

| Program | Used for | Without it |
| --- | --- | --- |
| [Claude Code](https://code.claude.com/docs/en/setup) | All skills, and handing work to Claude from the board | The board can only show documents and cards |
| Git | Commits, and showing cards that still need a commit. On Windows, hooks run with the `sh` in Git for Windows | No commits, and on Windows no hooks |
| Python 3 | Hooks, document checks and changing card states (standard library only) | Hooks are skipped silently, and skills do the scripts' work themselves |
| Claude desktop app | Creating and installing Docket Board | Use Docket in Claude Code without the board |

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
| `/docket:phase-end` | Close and archive a phase |
| `/docket:feedback` | Record and handle feedback |
| `/docket:status` | Where the project stands and what to do next |
| `/docket:find` | Find an earlier decision and its reason |
| `/docket:ui` | UI mockups, only when you ask |
| `/docket:board` | Create or update Docket Board |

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
| Missing documents | Before `git commit` | Only warns when a task commit (`T-012`, or `taskPattern` in `.docket.json`) has code but no document or log change (option `docMissingWarning`) |

The skills also run these scripts. The arguments are Korean words.

- **Change a card's state:** `sh scripts/docket.sh card <task ID> <대기|진행|검증대기|완료|막힘> [reason]` (waiting, in progress, awaiting verification, done, blocked). It updates the card file, its line in the phase file, the batch line and STATUS together. Used by `/docket:next`.
- **Mark a special job:** `sh scripts/docket.sh job <문서개정|구조점검|묶음검증> <시작 [target]|끝>` (document revision, structure review, batch verification; start, end). It writes and removes the job on the `진행 중` (in progress) line of STATUS, for example `문서 개정 (T-014 전)`. These jobs are not task cards, so they have no card file or number; one log entry remains when they end.
- **Mockup images:** `sh scripts/docket.sh shot <mockup.html> [out.png] [--size WxH]`, and for before and after, `sh scripts/docket.sh shot compare <before.png> <after.png> <out.png>`. It uses headless Edge, Chrome or Chromium (set `DOCKET_BROWSER` to choose). Used by `/docket:ui`.
- **Check documents:** `sh scripts/docket.sh precheck [repository]`. It checks headers, placeholders, broken links, length, duplicate or undefined IDs, the phase list and the task cards. Skills run it before a document review.
- **Move phase files:** `sh scripts/docket.sh relocate [repository] [--apply]`. It moves phase files and cards to `docs/plan/` and `docs/archive/plan/` and fixes links and `.docket.json`. Without `--apply` it only shows what it would do, and it never commits. Used by `/docket:adopt`.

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
  - Even then it stops before anything irreversible, when an approved document must change, when the same check keeps failing, when a choice is left open, and when a person has to check something. You can add stopping points: `- 멈출 곳: 기기에 올리기 전, T-003 뒤` (stop before flashing the device, after T-003).
  - To change it midway: `/docket:next 하나만` (just one), `/docket:next 단계 끝까지` (to the end of the phase), or say so.
- **Task cards** are split by "one result you can check at once", not by size. Small cards that share files and checks are merged. You can ask `/docket:plan` to merge cards that are still waiting.
- **Files:** each card is one file. The phase file `docs/plan/phase-1.md` holds the goal, the readiness check and the card list; the card itself is `docs/plan/phase-1/T-001.md` and is the source of truth for its state. If cards are still inside the phase file, as in 0.2.x, `/docket:plan` moves them out.
- **Verification:** only the changed part while coding, and the full test suite once before the commit, except for risky changes. Each review finding is checked against the code and marked right, wrong or unsure. There are at most two re-reviews.
- **Open choices:** a card that needs your choice lists it under `정할 것` with a recommendation. `/docket:next` briefs you and waits before writing code. Turn on the `briefing` option to do this for every task.
- **Time:** cards record start, end and time taken by themselves. Time spent waiting for your answer is left out. It is an estimate from this computer's Claude Code transcripts, and time spent waiting for permission prompts is included because it cannot be told apart. Cards started before this feature existed have no times.

**Documents to fix**

They are collected one per line under `고칠 문서` in `STATUS.md`, in two kinds.

- **Must fix first** (`… T-014 전에: …`): used only when the task would come out wrong otherwise. The task cannot start while the line is there. `/docket:next` shows the revision and, once you approve, commits it separately and goes on to the task. If the line turns out not to matter, it is moved to "later" with a reason. When the rest of the list is short and simple, the later ones are fixed together. To decide yourself, use `/docket:next T-014 문서 모두` (all documents) or `/docket:next T-014 꼭 고칠 문서만` (only the required ones).
- **Later** (`… 다음 개정 때`): does not block tasks. `/docket:revise 고칠 문서` fixes the whole list at once and asks any open questions with it.

**Batch verification** (`/docket:verify`)

This is for projects where checks such as builds, flashing or device tests are slow. Small cards go through quick checks, review and commit, then wait as `검증대기`. When every card of a batch set at planning time (`- 묶음 B1 (T-012, T-013): … — 대기`) is committed, it builds once, checks them all and marks them done. You can also say per card "build this one right away" or "leave the build for the batch".

**UI mockups** (`/docket:ui`)

Used only when you ask, for example "make a mockup first for this task" or "compare the mockups before and after". It writes HTML mockups and PNGs to `docs/ui/phase-N/`, and can make before and after images and a UI spec (`SCR-NNN`). It never joins other stages by itself.

**What is recorded**

- `docs/interview/<stage>.md`: a summary of each stage's questions and answers, with the reasons, the options not chosen and where each answer went. It is saved with the draft after every answer. The conversation itself is not saved, and later tasks do not read this file. For a past stage with no record, ask for it when you start the next stage; it is summarized from the conversations left on this computer.
- `docs/plan/roadmap.md`: one table of all phases, with the state `대기` (waiting), `진행` (in progress), `보류 (reason)` (on hold) or `완료` (done). Files of finished phases are in `docs/archive/plan/`.
- `docs/plan/backlog.md`: features not in a phase yet. `/docket:plan` looks here when it plans a phase. `/docket:next` asks about work it discovers and writes down only what you choose.
- The log holds evidence for each verification and `확인하지 않음`: what was not checked, and why.

`docket:doc-reviewer` runs on the `sonnet` model as a trial to lower cost. If review quality drops, this will be reverted (delete the `model` line in `agents/doc-reviewer.md`).

## Docket Board

Docket Board (`Docket 보드`) shows task cards and status like an issue tracker. You can see several projects in one place and hand work to Claude Code with the buttons on a card. Docket works fine without it.

The board is a Claude artifact that you install on your computer as an app from the Claude desktop app. Its file ([`board/index.html`](board/index.html)) has shipped with the plugin since 0.6.0, and the artifact is created in your own account, private to you.

### First use

1. Run `/docket:board` in Claude Code in the Claude desktop app, from any folder. Claude creates the board artifact and gives you a link.
2. Open the artifact in the Claude desktop app and press `앱으로 설치` (install as app). If there is no button, choose "Install as app" in the page's menu.
3. Open the installed app, press `폴더 고르기` (choose folder) and allow full access. The board needs it to read documents and open Claude Code. Allow notifications too if you want to be told when an answer is needed.
4. Choose the folder of a project that uses Docket. To open more, press `프로젝트 추가` (add project) on the left. The board remembers the folders.

To hand over work from a card, Claude Code and this plugin must be on that computer. If they are not, the board tells you the first time you try.

- Without Claude Code or the plugin, it shows the install commands for that computer (Windows or macOS), each with a `복사` (copy) button. Run them yourself, then press `다시 확인하고 보내기` (check again and send) and your message is sent. If the board cannot find something you do have, press `그래도 열기` (open anyway).
- If you are not logged in, it points you to the `터미널` (terminal) tab to log in.
- Without Git or Python 3 it does not stop you. It says so in one line above the input box, and `자세히` (details) shows how to install them.

You can also choose a `docs` folder on the web without installing the app and read it once, but there is no automatic refresh and you cannot run commands.

### Starting a new project from the board

You can go from kickoff to the first task cards without opening a terminal.

1. In `프로젝트 추가`, go into a folder and press `지금 폴더에서 Docket 시작하기` (start Docket in this folder), or type a name at the bottom to create a new folder.
2. Describe what you want to build in one line and press `킥오프 시작하기` (start kickoff). In a folder that already has code, `Docket 도입하기` (adopt Docket) comes first.
3. For a folder you open for the first time, Claude Code asks whether you trust it. Decide for yourself: `이 폴더를 믿고 열기` (trust and open) or `열지 않기` (do not open).
4. Answer the questions shown above the input box. Overview, requirements, tech stack, design and plan appear in order, and confirming one enables the next. For finished stages, `문서 보기` shows the document and `문답 보기` the questions and answers.
5. When the plan is confirmed, the task cards appear there.

### If you used 0.5.1 or earlier

Update the plugin as described under [Install](#install), then follow the steps above. Project documents need no change. `/docket:board` appears after you restart Claude Code or run `/reload-plugins`.

### Updating the board

Updating the plugin does not change a board you already made. After updating the plugin, run `/docket:board` again and it replaces the same artifact with the new version. You do not need to reinstall the app, but it asks for permission again and any work running in the board is cut off. Update when nothing is running.

### Screens

| Tab | Contents |
| --- | --- |
| `보드` (board) | Task cards in columns by state: waiting, in progress, blocked, awaiting verification, done. Click a card for its text and log |
| `목록` (list) | A table of tasks by phase |
| `현황` (status) | The contents of `STATUS.md`. Long notes about the current phase appear as `단계 메모` |
| `문서` (documents) | Overview, PRD, specs, decisions, roadmap, review guide and each stage's questions and answers, by category. Long documents have a table of contents, and links to other documents open inside the app. Read only |
| `피드백` (feedback) | Recorded feedback and its state |
| `터미널` (terminal) | That project's Claude Code screen. You rarely need it |

- The phase list is on the left of the board and list tabs, grouped into in progress, waiting, on hold, backlog and done. Choose a phase to see its cards, or its goal and done criteria if it has no cards yet. In a narrow window it moves above the cards. If there is no list, a `단계 목록 맞추기` (build the phase list) button appears.
- The screen changes within seconds when documents change.
- A finished task does not move to done until it is committed. It stays in the in-progress column marked `커밋만 남음` (only the commit is left), and verified tasks stay there in their batch card.
- Document revision (pink), structure review (purple) and batch verification (orange) appear as **special cards** with an icon. They are not tasks, so they do not count toward totals or progress.
  - When due, revision and structure review appear at the top of the waiting column, and batch verification in the awaiting-verification column.
  - Once started, the card moves to the in-progress column. `응답 대기 중` is added while Claude waits for your answer. A batch card takes its task cards along.
  - When finished, a thin dated line stays in the done column. Click it for the result in the log.
  - If the work was interrupted, for example because the app was closed, a dashed card offers `이어서 하기` (continue).
- A batch card is orange when it is time to verify, pale while it still has to wait, and green in the in-progress column when only the commit is left.
- When documents must be fixed before the next task, a revision card appears at the top of the waiting column, the task shows `개정 먼저` (revise first), and the start button becomes `문서 고치고 시작` (fix documents and start). If there are also later ones, you get two buttons, for example "fix only 1 and start" and "fix all 3 and start". Either way, one approval carries on into the task. Documents that can wait are folded into one line.
- Cards in progress show when they started, and finished cards show the time taken. The list tab has a column for it too.
- The summary at the top shows the current phase's pace and stopping points.

### Handing over work

Each project has its own Claude Code conversation, and work goes on while you look at another project.

- **Buttons:** click a card and choose `이 카드만` (this card only) or `단계 끝까지` (to the end of the phase), or press one of the buttons for fixing documents, batch verification, structure review or `커밋하기` (commit). They run at once. Committing never pushes. `피드백` only fills the input box so you can finish the text.
- **Blocked cards:** click one for buttons to revise a document, make a decision, fix the card or continue.
- **Suggested commands:** if Claude's answer ends by suggesting a command such as `/docket:revise`, it also appears as a button.
- **Input box:** type a command or anything you want to say at the bottom and press Enter.
- **Answering:** Claude's answers and questions appear above the input box. Yes-or-no questions and questions with options (1·2·3, 가·나·다, A·B·C) get answer buttons, plus Claude Code's own suggestion if there is one. Type any other answer. When several things are asked at once, they appear one at a time, and you review your answers before sending.
- **Checking a plan:** when Claude Code shows a plan and waits, you see the whole plan with buttons to start, write changes or close it.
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
- It has been used only on Windows. The list of things to check on a Mac is in [`docs/docket/mac-check.md`](../../docs/docket/mac-check.md) (Korean).
- On a Mac, macOS may ask for permission the first time you open Documents, Desktop or an external disk.

## License

Copyright (c) 2026 LudicLab-code. [CC BY-ND 4.0](LICENSE) (Attribution-NoDerivatives 4.0 International).

- You may use it freely, including commercially, and redistribute it unchanged with credit.
- You may not distribute or share modified versions.
- Additional permission: you may copy the files in `templates/` into your own projects, change them and share them. This license's limits do not apply to project documents you make with Docket.

The exact terms are in [LICENSE](LICENSE).
