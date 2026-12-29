---
name: adopt
description: Bring an existing project under Docket, keeping its documents where they are except phase files and task cards, which move to docs/plan/. Find the docs, task lists, IDs, skills, agents and hooks already there, map them to Docket document kinds in docs/.docket.json, add what is missing (STATUS, phase list, log, review-guide, tech-stack, docs map), add headers and change history, and propose cleaning up overlapping project skills. In a project that already uses Docket it moves phase files and cards to docs/plan/ and builds or repairs the phase list (plan/roadmap.md). Use when the user says "기존 프로젝트에 Docket 적용", "Docket 도입", "adopt", "단계 목록 맞추기", "단계 문서 위치 맞추기", or wants Docket in a repository that already has code and documents.
argument-hint: "(없음)"
---

# Docket adopt

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §2 (`.docket.json`, `paths`, `phases`, `records`, `taskPattern`), §3, §4 and §6. Templates are in `../../templates/`.

Adopt keeps the project's documents where they are, with their IDs and content. The one exception is the plan: phase files, card folders, the phase list, `debt.md` and `backlog.md` have one fixed place, `docs/plan/` (finished phases `docs/archive/plan/`), and are moved there with the user's yes (step 2, item 4). It adds Docket's form around them. It never edits code, never renames or renumbers IDs, never rewrites old history ("리비전 1.0 = Docket 적용 시점, 이전 이력은 git"), and never deletes a file the user did not pick.

## 0. Readiness

1. If `docs/.docket.json` exists, Docket is already active. Say so and show the stage from STATUS. Then check the plan as in "Aligning the plan" below; if it needs nothing, stop. If only the older `docs/.ld.json` exists, the project uses this plugin under its old name (LD): do the name change in "Moving from the old name" below, then the same plan check, and stop.
2. Check that this is a git repository (`git rev-parse --show-toplevel`). If not, stop: Docket needs git, and adopt relies on it to keep the old history.
3. Run `git status --short`. If there are uncommitted changes, stop and ask the user to commit or finish them first (adopt must be its own commit, and work in progress may be a task the new STATUS has to name).
4. If there is no code and almost no documents, say that `/docket:kickoff` fits better and ask whether to continue.

## 1. Inventory (read only)

Collect, without changing anything:

- Documents: every `.md` under `docs/` (and `README.md`, `CLAUDE.md` at the root) with line count, its first 8 lines (title, date, status line), and what it is by content: overview, PRD (requirements), tech stack, architecture, component specs, decisions (ADR folder and their status words), task lists (phase files, named tracks such as a real-device or release track), finished-task records, checklist, feedback, backlog (work set aside for later), research, test reports, folder index files.
- Task IDs: Grep the task lists for ID-like tokens (`[A-Z][A-Z0-9]*-[A-Z]?[0-9]+[a-z0-9]*`). Group them by shape (`P3-16a`, `P3-F3a`, `TRK-01`, `T-012`), count each shape, and note the task line form (headings, checklist lines `- [ ] **ID 제목**`, tables) and which are open.
- Current state: the active phase, open and blocked tasks, the next task, uncommitted plans, as the task lists and recent commits (`git log --oneline -15`) show them.
- Commands: build, test, lint and run commands from `CLAUDE.md`, `README.md`, scripts folders and package files.
- Project tooling under `.claude/`: skills, agents, hooks and the hook entries in `.claude/settings.json`; git hooks (`git config core.hooksPath`, `.git/hooks`). For each, one line on what it does. Note problems that will bite Docket work, without fixing them: a hook command with a relative script path (fails once the shell's working folder changes; `"$CLAUDE_PROJECT_DIR"/...` fixes it), a git hook folder that exists but is not installed.
- Rules that live only inside tooling: review points inside a reviewer agent, workflow steps inside an implement-style skill (build after each change, device check before done, review rules). These must survive any cleanup.

Keep this as notes; show only the summary in step 2.

## 2. Mapping proposal

Show one compact proposal, then ask once:

1. Document mapping table: Docket kind → existing path, or `새로 작성`, or `없음 (나중 단계에서)`. Defaults that already match need no entry.
2. Records (`paths.records`): finished-task records, research, test reports, folder index files and other documents Docket will search but not manage.
3. Phase files and which one is current; named tracks listed separately. Docket keeps each card as a file in the folder named after its phase file (`docs/plan/phase-3.md` → `docs/plan/phase-3/P3-31.md`, conventions §6); say that this folder will hold converted and new cards. Existing task lines and sections stay as they are.
4. Phase list and phase file places (conventions §6, Phase list):
   - the list is `roadmap.md` in the plan folder. Show the rows you would write: every phase the inventory found, finished ones and named tracks included, each with its link and state. Take the state from what the documents say (the current phase `진행`; finished or archived `완료`; waiting for a condition or run only when needed `보류 (<조건>)`; planned and numbered `대기`) and mark the ones you are unsure of for the user. An idea nobody decided to start becomes a `plan/backlog.md` row that links its file;
   - an existing roadmap under another name or place is moved there with `git mv` and brought to the template's columns, keeping its other text. A phase list in another document (a folder README, STATUS, the PRD) is replaced by a link to the roadmap;
   - places: `docs/plan/phase-N.md` with its cards in `docs/plan/phase-N/`, named tracks `docs/plan/phase-<name>.md`, finished phases the same under `docs/archive/plan/`. If the project's differ, say how many files move and that a script moves them and fixes the links (step 3).
5. Task IDs: the proposed `taskPrefix` (the most common prefix) and `taskPattern`, with the count it matches and every ID shape it does not match. Do not stop at a pattern that misses real IDs. The pattern keeps the limits of conventions §2 (`(?: )` for groups, no leading flag).
6. Document status: for documents the project has been working from (the PRD, specs, plans actually used for implementation), recommend `확정`, since that is how they were used; drafts that were never acted on stay `초안`. One line per document whose status you would set.
7. Missing documents adopt will create: `docs/STATUS.md`, `plan/roadmap.md`, `docs/log/`, `docs/README.md` (docs map), `review-guide.md`, `tech-stack.md` (commands, from step 1), the ADR index (`decisions/README.md`) if the ADR folder has none, `checklist.md` if there is none, and `overview.md` from `CLAUDE.md` and the PRD (recommended; the user may skip it). If the project keeps a backlog, its files stay as records and `plan/backlog.md` (in the docs map too) gets one row per open item with a link to it.
8. Known content issues adopt will not fix (documents over `limits.docLines`, broken links, contradictions you noticed): they become lines in `고칠 문서` in STATUS (conventions §9, `/docket:revise`), not edits now. Open tasks written as sections inside a phase file (`### P3-31 …`) are older-form tasks like checklist lines: the pre-check reports them as `단계 파일 안 카드 본문`, and each is converted to a card file with `/docket:plan <ID>` before it is worked on.

Ask: "이 짝짓기로 적용할까요? 바꿀 것이 있으면 말씀해 주세요." Apply corrections and show only the changed rows before going on.

## 3. Write `.docket.json`

Write `docs/.docket.json` from the template with: `paths` (only non-default entries, plus `records`; where the plan now lies elsewhere, `plan` and `phases` too, for the move below), `taskPrefix`, `taskPattern` if needed, default `limits`. Check the pattern with a quick Grep over the phase files: every task line's ID must match, and it keeps the limits of conventions §2. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` once now to see the starting point; if it names a wrong value in `docs/.docket.json`, whether it stops or reads the default, correct it before going on and show the user a changed value they had approved.

If the plan lies elsewhere, move it now, before anything else is written: commit `.docket.json` first with the user's yes (`DOC: Docket 연결`, the move needs a clean tree), then do steps 2-4 of "Aligning the plan".

## 4. Create the missing documents

From the templates, filled from what the inventory found, never with invented facts (mark unknowns `[미정]` or `[가정]` with how to check):

- `STATUS.md`: 단계 (the current phase), 진행 중 (an open task in progress, else 없음), 다음 작업 (the next open task), 막힌 것, 미정 사항 and 위험 from the documents, the content issues from step 2 as `고칠 문서` lines, 최근 결정 `YYYY-MM-DD: Docket 도입`. 최근 작업: the last few finished tasks with a link to where they are recorded (records, not the log, which starts now).
- `plan/roadmap.md`: the rows agreed in step 2. 목표 and 완료 기준 come from the phase files in one line each; write `기록 없음` for a finished phase that states none. 
- `log/YYYY-MM.md`: the first entry is written in step 7.
- `review-guide.md`: from the template, moving the project's review points out of its reviewer agent and `CLAUDE.md` (link, do not duplicate `CLAUDE.md`'s absolute principles).
- `tech-stack.md`: the commands found (build, test, flash, lint) and links to the ADRs that chose the stack. Every command is copied as written; mark ones you could not confirm as `[가정]`.
- `overview.md` (if chosen), `README.md` (docs map listing every mapped document by its real path), the ADR index, `checklist.md` (if none).

New documents start `리비전: 1.0`, `상태: 초안`, until the user confirms them in step 6.

## 5. Headers and history on existing documents

For each mapped document of kind doc or phase (not records, ADRs, feedback items or the log):

1. Add right under the title: `- 리비전: 1.0   - 상태: <상태 from step 2>   - 최근 개정: <today>`. If the document already has a status line, replace it with this one and keep the old wording at the end as `(이전 표기: …)`. Keep its other header lines (작성일, 근거, 표기) as they are.
2. Append `## 변경 이력 (최근 5줄)` with one row: `1.0 | <today> | Docket 적용: 머리말과 이력 추가 (이전 이력은 git) | Docket 도입`.
3. Change nothing else in the body.

ADRs: only check that the status line starts with `제안`, `채택` or `대체됨`. If one uses another word, ask how to map it and change only that word (a format change, recorded in the log). Feedback items: add `- 상태: 열림` or `처리됨` if missing, as the item's content shows.

## 6. Overlapping tooling, review, approval

1. Overlap list, one line each with a recommendation:
   - project skills and agents that Docket replaces (PRD, spec, ADR, planning, implement, feedback skills; doc and code reviewer agents): `Docket으로 대체 (삭제)`, after moving any project-specific rule they hold (step 1) into `CLAUDE.md`, `review-guide.md`, `tech-stack.md` or `checklist.md`; say where each rule went;
   - project-specific tools (build, flash, debug, device test, research): `유지`;
   - project hooks: `유지`. Where a project hook overlaps a Docket hook (both block secret files), both stay; two blocks do no harm, and the project's rules are often stricter;
   - assistant memory notes about the old workflow, if the user mentions them: suggest which ones Docket now covers.
   The user picks per item. Delete only what they pick, after the moved rules are in place.
2. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` and fix every format problem adopt caused (headers, links in new documents, IDs the pattern misses). Content problems that existed before adopt stay listed as follow-ups.
3. Run the Docket doc reviewer agent (`docket:doc-reviewer`) in a fresh context on the new documents (STATUS, docs map, review-guide, tech-stack, overview) with stage `도입` and the precheck output. Show findings; the user chooses what to fix (conventions §11).
4. Show the result: files created, files with new headers, `.docket.json`, tooling changes, follow-ups. Ask: "이 내용으로 Docket 도입을 확정할까요?" On yes, set the new documents to `상태: 확정` (the overview and review-guide only if the user approved their content).

## 7. Records and commit

1. `CLAUDE.md`: propose a short Docket section (this project uses Docket; read `docs/STATUS.md` first; tasks with `/docket:next`, one task = one commit = one log entry; the commit line of `../../templates/CLAUDE.md` with the `진행 방식` rule, conventions §18; task IDs follow `taskPattern`; the 검증 범위 lines of `../../templates/CLAUDE.md`, unless the project already has its own rule on how much to test) and add it only with the user's yes. Do not change its other content.
2. Log entry `## Docket 도입 — YYYY-MM-DD` in `log/YYYY-MM.md`: 범위 (HEAD commit adopted), 짝짓기 (the mapping in short), 만든 문서, 옮긴 단계 파일, 머리말을 단 문서, 도구 정리 (deleted, kept, where moved rules went), 남은 문제 (follow-ups), 다음 작업.
3. List all changed files and propose the commit `DOC: Docket 도입` with exactly those files. Commit only after the user says yes. Do not push.
4. Pace: a phase without a `진행 방식` line runs `카드마다` (conventions §18). If the project already has its own rule for going on without asking (in `CLAUDE.md` or in what the user says), show it and offer to move it into the current phase file as `진행 방식` and `멈출 곳`, replacing the old rule; only the user's yes makes it `단계 이어서`.
5. Next step: `/docket:status` to check the state, then `/docket:next`. A next task still in the old checklist form is converted to a Docket card first (`/docket:plan <ID>`, conventions §6).

## Aligning the plan

For a project already on Docket whose phase files, cards or phase list are not in the standard place. The script does the moving; do not move files or rewrite links by hand, except the renames of item 2.

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" relocate` from the repository root (it only shows) and the pre-check, and look for a phase list kept in another document (step 2, item 4). If nothing moves, the pre-check has no `[단계 목록]` line and there is no second list, handle a pace rule kept outside the phase file as in step 7, item 4, if there is one, then say `단계 문서와 단계 목록이 표준에 맞습니다.` and stop. Keep the pre-check output to compare.
2. If the script prints `옮길 수 없음` (uncommitted changes, a task `진행`, a file already in the way), show the reason and stop: this is done between tasks. For phase files whose name or place has no standard form (`표준 이름이나 자리로 바꿀 수 없는 단계 파일`), nothing was moved: propose a phase number or a track name for each, and for a document that is not a phase file a narrower `paths.phases` instead. Make these changes (a rename includes the card folder, the links and `paths.phases`) in a commit of their own only with the user's yes; then start again at item 1.
3. Show in a few lines what moves (old folder → new folder, counts), the files it leaves (`그대로 두는 파일`), and the code and settings that name an old path (`직접 확인`), with the rows of the phase list from step 2, item 4. Ask: "단계 문서를 docs/plan/으로 옮기고 단계 목록을 만들까요?"
4. On yes, run the script again with `--apply`. It moves the files (`phase9` becomes `phase-9`), fixes the links in all documents and the paths written in the documents that are read now, updates `.docket.json`, and stages the result without committing. Then:
   - fix the reported settings, scripts and skills that really use an old path; list code comments for the user instead of editing them;
   - a folder README left behind that only listed phases is removed with the user's yes; other files left (a checklist) stay mapped in `.docket.json`;
   - run the pre-check: nothing may be new compared with step 1.
5. Write `plan/roadmap.md` as in step 4 above, and `plan/backlog.md` rows for ideas nobody decided to start; add both to the docs map and replace a second list by a link. The pre-check must have no `[단계 목록]` line left. Set the roadmap to `상태: 확정`.
6. Log entry `## 단계 문서 표준 위치로 — YYYY-MM-DD` (옮긴 파일 수, 고친 링크 수, 사전 점검 전후, 단계 수) and propose `DOC: 단계 문서를 docs/plan/으로`. Commit only after the user says yes. Do not push.

## Moving from the old name (LD)

The plugin was called LD (`/ld:…`, `docs/.ld.json`) up to 0.3.2. The old marker still works, so this change is optional.

1. If a task is `진행` in STATUS or `git status --short` is not clean, say so and stop: rename between tasks.
2. Show what will change and ask "이름을 Docket으로 옮길까요?":
   - `git mv docs/.ld.json docs/.docket.json`, and its key `"ld"` becomes `"docket"`;
   - in documents that are read now (`CLAUDE.md`, `docs/README.md`, STATUS, the open phase files and cards, confirmed documents that name a command): `/ld:` → `/docket:`, `.ld.json` → `.docket.json`, `ld.sh` → `docket.sh`, the name LD → Docket. This is wording only: no revision bump, no history row (conventions §4);
   - not changed: the log, `archive/`, `records`, history rows, ADRs, and names that only look alike (branches, code).
3. On yes, make the changes, run the pre-check, and propose `DOC: 플러그인 이름 변경 LD → Docket`. Commit only after the user says yes. Do not push.
