---
name: plan
description: Plan development of a Docket project. Splits the work into phases (plan/roadmap.md) and writes the current phase's task cards (plan/phase-N.md lists them, one card file each in plan/phase-N/), each one checkable result, one session, one commit, with basis, observable done criterion, verification command, files to change and what to read; checks readiness before asking for approval. Use after the specs are approved, at the start of each phase, or when the user says "개발 계획", "작업 나누기", "다음 단계 계획", "/docket:plan".
argument-hint: "[단계 번호 또는 고칠 작업 ID (선택)]"
---

# Docket plan

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §5 (read layers), §6 (tasks), §16 (mockups) and §18 (pace of a phase). Templates: `../../templates/docs/plan/roadmap.md`, `../../templates/docs/plan/phase.md` (phase file), `../../templates/docs/plan/card.md` (one card file per task, conventions §6).

## 0. Readiness check

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Resolve paths from `.docket.json` `paths` (`plan`, `spec`, `prd`, `techStack`, `decisions`), else the defaults (`docs/plan/`, `docs/spec/`, `docs/prd.md`, `docs/tech-stack.md`, `docs/decisions/`). Read `docs/STATUS.md`, the PRD, `tech-stack.md`, `spec/architecture.md` and the ADR index. Read component specs only for the parts you plan now.
3. `spec/architecture.md` must be `상태: 확정`. If not, follow conventions §10 (approval strictness setting, now `${user_config.approvalStrictness}`; warn and ask "그래도 진행할까요?"; `막음`: stop).
4. Consistency check before planning: if a confirmed document cites an ADR whose status is `대체됨`, or the ADR index lists an ADR that a confirmed spec contradicts, the documents are out of date. List them and recommend `/docket:revise` first; treat it like an unapproved stage (conventions §10). Planning on stale specs produces wrong cards.
5. If a task is `진행` in STATUS, say so; planning does not touch that card unless the user asks.
6. What to do:
   - No `plan/roadmap.md`: write the roadmap, then phase 1 (steps 1-3). If phase files already exist (an adopted project), recommend `/docket:adopt` first: it builds the phase list from them (conventions §6, Phase list).
   - Roadmap exists and the current phase has no phase file, or only a `상태: 초안` file that `phase-end` or `restructure` started (sections `## 넘겨받은 작업 (단계 N)`, `## 구조 점검 작업 (YYYY-MM-DD)`), or the user names a phase: plan that phase (steps 2-3).
   - A task ID as argument: revise that card only (step 4).
   - The current phase still has open cards and no argument: show its progress and ask what to change; do not plan the next phase before `phase-end`.
   - The current phase file still holds card bodies (`### T-001 …` with field lines, the old layout that conventions §6 no longer supports): move them out first (step 2, "Old layout"), even when nothing else changes.

## 1. Roadmap

Propose phases from the PRD's release scope and the architecture. Each phase has one goal and an observable done criterion (what a user or program can see when the phase is done). Phase 1 is the smallest end-to-end slice that runs; first-release REQs are covered by the end of the planned phases. Usually 2-4 phases; do not detail later phases now, only goal and done criterion.

Show the proposed phases as one draft and ask what to change (conventions §15), with your recommendation and one line on the effect of each alternative split. Record the answers of steps 1-3 in `docs/interview/plan.md`, one section per planned phase (conventions §15), and mark the stage as started in STATUS with the first save. Save `plan/roadmap.md` from the template, `상태: 초안`, every phase row `대기` (conventions §6, Phase list). A phase the user adds later gets its row here before its phase file is written.

## 2. Phase cards

Write `plan/phase-N.md` from the phase template and one card file per task, `plan/phase-N/<ID>.md`, from the card template (conventions §6). The phase file's `## 작업` lists the cards in working order, one line each: `- [T-001](phase-N/T-001.md) <이름> — 대기`. The card file holds the fields; its `상태` and the list line's state word always change together. If a draft file already exists, keep its cards and IDs: move their list lines into `## 작업` in the order you propose (re-check each card file against the current documents like any card), fill the goal, done criterion and readiness check, and drop the draft section headings. Task IDs use `taskPrefix` from `.docket.json` (default `T-`); the next number is the highest found anywhere under `docs/` (including `archive/`) + 1 (conventions §3).

Splitting rules (conventions §6):

- One result per task: something that can be checked at once. Split when a card has two results that are checked separately or could be shipped separately, not because it is big. Every card costs a review, a log entry and an approval, so do not cut finer than that.
- Merge small neighbours: consecutive small cards that change the same files and pass by the same check become one card. Keep apart `기능` and `정리` (conventions §13), and a risky part that should be proven first.
- Fits in one session: implement, verify, review and update documents. Code and its tests go in the same task.
- Checkable: the done criterion is an observable result, reusing the PRD acceptance wording (exact output text, exit codes) where a REQ applies. "Tests exist" or "works well" is not a done criterion.
- Size S / M / L is information, not a reason to split. An L card stays whole when it gives one result and fits one session; split it when it does not. In the summary, say in one line why each L card is one card.
- The first task of phase 1 usually sets up the skeleton so the build and test commands from `tech-stack.md` actually run.
- A card that makes or changes a test, build or device tool to which the rules of conventions §17 apply (slow, or uses a device) takes them into its 완료 기준 (only what applies), and the command table into 바뀔 것 같은 문서.
- Order follows the architecture's dependency rules (lower layers first) and NFR risk (verify risky assumptions early). `선행 작업` names real dependencies only.
- Kind `기능` changes behavior; `정리` restructures without behavior change and needs tests that pass before and after.
- Verification batches (conventions §6), when the project's full check is slow (a long build, flashing, a device or hardware check; see `tech-stack.md` and the test strategy). Plan them together with splitting and order:
  - split so that what a fast check (host tests, lint, quick compile) can show is apart from what only the slow check shows; a card whose done criterion can only be seen on the device says so in its `느린 검증`;
  - merge small cards first (above), then group consecutive cards that share the same slow check into a batch of at most `limits.pendingVerify` (default 5), and put the batch line right after its last card: `- 묶음 B1 (T-012, T-013, T-014): <느린 검증 절차> — 대기`; write the procedure so one run checks all its cards (e.g. one build and flash, then a combined device checklist);
  - risky cards (unconfirmed `[가정]`, a new hardware path, an NFR risk) are not hidden inside a batch: alone (no batch, verified fully) or first in a batch;
  - end a batch before a card that relies on an earlier card's behavior being proven by the slow check;
  - avoid two cards of one batch changing the same file, so a failure points to one card;
  - a project whose full check is fast needs no batches; say so and leave them out.

Old layout: a phase file that still holds card bodies (`### T-001 …`) is converted without changing any card's content. For each body, write `plan/phase-N/<ID>.md` with `# <ID> <이름>` and the field lines exactly as they were (including `다시 볼 것` and notes), except relative links, which are rewritten for the card file's folder one level deeper (`../spec/x.md` → `../../spec/x.md`, `#절` → `../phase-N.md#절`), and replace the body with its list line carrying the same state word. Keep the order. This is a structure change of the phase file: bump +1.0 with a history row `카드 파일로 나눔` (reason: conventions §6), and show the user the list before writing. Check the result with the pre-check (no `[작업 카드]` problems).

Before writing the cards, Grep the log for `단계 이후:` lines in `다음 작업에 영향` that earlier tasks left for this phase, and use them (as card content or an `앞 작업 메모` line). Say which ones you used.

Read `plan/backlog.md` too, if it exists. Show the rows that fit this phase's goal or whose 다시 볼 때 has come, with a recommendation for each (넣기 / 그대로 두기), and let the user pick. A picked row becomes a card (its 출처 goes into 근거) and is removed from the backlog when the plan is approved. Work the user leaves out of this phase while planning goes into the backlog as conventions §6 (Backlog) says (template `../../templates/docs/plan/backlog.md`, 이유 `계획 — 단계 N`), not only into chat.

Every card has all template fields:

- `근거`: REQ/NFR IDs and spec sections (`spec/storage.md §3`), ADR IDs where they constrain the work.
- `목표` and `완료 기준` say what must be true, with a number where there is one (time, size, count). Do not prescribe how to implement it; constraints come from the spec and ADRs in `근거`.
- `검증 방법`: the commands from `tech-stack.md` (or a manual check procedure when no command can show it), plus what output means pass. This is the fast check, run every time.
- `느린 검증`: the slow check that may wait for the batch (full build, flash, device check), or `없음`.
- `바뀔 파일`: concrete paths that follow the architecture's directory layout. Only these files may change during the task.
- `읽을 것`: the minimum the implementer needs: spec sections by `§`, ADRs, review-guide only if relevant. Not whole documents when a section suffices. This list is what `next` reads, so it must be enough.
- `바뀔 것 같은 문서`: documents the task will likely refine in scope (e.g. a spec section). A component marked `[미정] 해당 작업 때 작성` in the architecture gets its spec written in the first task that touches it; list it here.
- `정할 것` (optional): a choice only the user can make that is better made right before the task, in the form of conventions §6. Ask what can be settled now instead of leaving it. Without one, leave the line out. In the summary (step 3), name the cards that have it.

## 3. Readiness check and approval

1. Fill the phase file's 준비 점검: a REQ/NFR → task table for everything this phase covers, then tick each item only when true:
   - every 필수 REQ in this phase's scope has a task;
   - every card file has 근거, 완료 기준, 검증 방법, 바뀔 파일, 읽을 것, and every card file is on the list with the same state;
   - no important `Q-` is open (list any that are, and whether they block);
   - if there are batches: each has a slow-check procedure, no risky card sits inside a batch after its first card, and no card in a batch relies on an earlier card's slow-check result (show the batches in the summary).
   Untrue items are shown to the user with a proposed fix, not ticked.
2. Show a summary (conventions §15): the file links, the phases in one line each (if the roadmap is new), the cards as a compact list (ID, 이름, 크기, 선행 작업) with the batch lines in place, readiness items that are not true, and open `Q-` items. Show full cards only if the user asks.
3. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). If a Docket doc reviewer agent is available (`docket:doc-reviewer`), run it on the plan files with the PRD and architecture in a fresh context and show its findings (conventions §11). The user chooses what to fix; record deferred findings with reasons. If none is available, say that the review was skipped.
4. Pace (conventions §18). Ask for it together with the approval in step 5, never as a separate stop. Give the two choices with a recommendation for this phase and its reason in one line:
   - `카드마다`: stops after every card for the findings and the commit. Recommend it when many cards need the user's eye or choices, or when the user has given no sign of wanting fewer stops.
   - `단계 이어서`: goes through the cards without asking, local commits included, no push. Review findings it has confirmed (`맞음`) are fixed without asking, too; say this when you offer it. Recommend it when the cards can be checked by commands and the open choices are settled, or when the user asked for fewer interruptions. Say that it uses more tokens in one conversation and that a mistake in an early card shows later.
   - With `단계 이어서`, propose `멈출 곳` too: after the risky cards (they come first, step 2) and before actions the user may want to see. Show the open `정할 것` of all cards and ask for them now, so the run does not stop for them. If the project's `CLAUDE.md` says every commit needs approval, show the line and the change it needs (the wording of `../../templates/CLAUDE.md`).
   An earlier phase's pace is only the recommendation for the next one; ask again for each phase.
   Mockups (conventions §16), only when the phase has cards that make or change a screen the user sees: list those cards with a recommendation for each and its reason in a few words (a new screen or a changed layout: 시안 먼저; a changed text, color or number: 없이), and ask which get a mockup first. It is one question for the whole phase, asked together with the approval. Without such a card, do not mention mockups.
5. Ask: "이 계획으로 확정할까요?" With a question tool (AskUserQuestion), put the approval, the pace and, when it applies, the mockups in one call as separate questions. Without one, show the pace and the mockup cards as numbered choices above this closing question and say what holds if the answer does not name them: `카드마다`, and no mockups. Only an explicit yes given after the user has seen this draft counts. Write `진행 방식` (with today's date and `사용자`) and `멈출 곳` into the phase file as answered; a yes that does not name a pace means `카드마다`. Write `- 시안: 필요` into each card chosen for a mockup, and nothing into the others. Then set roadmap and phase file to `상태: 확정` with revision, date and `근거`, and in the roadmap's row of this phase set 계획 to the link and 상태 to `진행`.

## 4. Revising a card

For a task still in an adopted project's older form, a checklist line or a section in the phase file (conventions §6): convert it into a card file `<phase folder>/<ID>.md` and replace its line or section with the list line (same position), keeping its ID and every fact in its lines (its done condition becomes 완료 기준, its dependencies 선행 작업, notes such as 재정비 lines go under 목표 or 완료 기준 where they belong, and anything that fits no field into a short `- 메모:` line). Fill missing fields from the documents it names and ask about what you cannot find. Show the card and ask "이 카드로 바꿀까요?" before writing; the other lines of the phase file stay as they are.

For a single card: change only its card file as asked (or split it into `a`/`b` cards that keep the original ID as prefix: two new card files, the old file removed, its list line replaced by two), keep the other cards, bump the phase file's revision with a history row naming the reason. To merge `대기` cards: keep the first ID, combine the fields into its card file, remove the other card files and list lines, and point every reference to a removed ID (`선행 작업`, batch lines, notes, the REQ table) to the kept one; add the line `- 합친 작업: <removed IDs>` to the kept card (the pre-check then still knows them, and the numbers are not used again), and name them in the phase file's history row. Show the merged card and ask before writing. When the card is new or its screen changed (a split counts only for a part whose screen changed), ask once in the same question whether this card gets a mockup first (conventions §16); if the changed screen already has one, ask whether it must change too, and if so set its lines to `초안` in every unfinished card that links the same file, and add `- 시안: 필요` for a screen that has none yet (§16). A card that is `진행` is changed only with the user's explicit yes. Cards marked `다시 볼 것` by `revise` are re-checked against the changed documents here.

## 5. Finish

1. Check that no `{{` placeholder remains (phase file and card files) and that every `읽을 것` and `근거` reference resolves to an existing file and section.
2. Update `docs/STATUS.md`: 단계 `개발 단계 N`, 진행 중 `없음`, 다음 작업 `<첫 작업 ID> <이름> (/docket:next)`, 미정 사항, 최근 결정.
3. Add rows for `plan/roadmap.md` and `plan/phase-N.md` to the docs map `docs/README.md` if missing.
4. List the files changed and propose the commit `DOC: 계획 — 단계 N` (or `DOC: 계획 개정 — <작업 ID>`) with exactly those files (the phase file, its card files, the roadmap, the backlog if it changed, the interview record, STATUS, the docs map). Commit only after the user says yes. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/docket:next` starts the first task, and in a `단계 이어서` phase goes on through the cards. When cards are marked `시안: 필요`, recommend `/docket:ui 단계 N` first: it makes and approves all of them in one go, while `/docket:next` stops at each such card.
