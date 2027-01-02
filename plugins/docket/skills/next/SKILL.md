---
name: next
description: Do one development task of a Docket project from start to commit - read the card and only what it lists, replan, implement within the card's files, verify with evidence, get a fresh-context code review, update documents and the log, then commit after approval and stop, or go on through the phase's cards when the user chose that pace (단계 이어서). Use when the user says "다음 작업", "작업 진행", "T-012 진행해줘", "단계 끝까지 진행해줘", "/docket:next".
argument-hint: "[작업 ID (선택, 없으면 STATUS의 다음 작업)] [하나만 | 단계 끝까지 (선택)] [문서 모두 | 꼭 고칠 문서만 (선택)]"
---

# Docket next

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §5-§11, §14, §17 and §18. The log entry format is `../../templates/docs/log/entry.md`; the checklist template is `../../templates/docs/checklist.md`.

Settings (user options):
- Approval strictness: `${user_config.approvalStrictness}`
- Suggest clearing context after a task: `${user_config.suggestClear}`
- New session per task: `${user_config.sessionPerTask}`
- Briefing before every task: `${user_config.briefing}`

One task = one commit = one log entry, always, and only one task is `진행` at a time.

Pace (conventions §18), settled in step 0.5 from the phase file's `진행 방식` and the argument:
- `카드마다` (default): one task per run. Never start a second one.
- `단계 이어서`: steps 0-6 for one card, then the next card, with the changes named in "Going on through the phase" below. Where a step says to ask about findings, candidates or the commit, that section says what to do instead.

## 0. Readiness and lock

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read layer 1 only: `CLAUDE.md`, `docs/STATUS.md`, `docs/.docket.json` (paths, `taskPrefix`, `taskPattern`, limits). Resolve every path below through it (conventions §2): the phase files are `paths.phases` (each card is a file in the folder named after its phase file, `plan/phase-N/<ID>.md`), the log `paths.log`, the checklist `paths.checklist`.
3. Lock: if STATUS shows a task `진행` (or `막힘`), that task comes first. Say which, and ask whether to continue it or, for `막힘`, whether the blocking reason is resolved. Do not start another task. If STATUS `진행 중` names a special job (문서 개정, 구조 점검, 묶음 검증, 단계 정리; conventions §6), it was interrupted: `문서 개정 (<this ID> 전)` is resumed in "Revise first" with its draft; for another one say which and ask whether to finish it first. If STATUS lists `검증대기` tasks at or above `limits.pendingVerify` (default 5), recommend `/docket:verify` first; continue only if the user says so.
4. Working tree: run `git status --short`. If there are changes that do not belong to the task being resumed, stop and ask the user what to do with them (commit separately, stash, or keep). Exception: mockup files, their folder's README and `시안` lines left as a draft are not a reason to stop when the picked card is the one they belong to; "Mockup first" goes on from them. The review and the commit must contain only this task's changes. Never discard changes yourself.
5. Pick the task: the argument, else STATUS 다음 작업. Find its card: Grep the phase files for the list line `[<ID>]`, then read only that card file (`<phase folder>/<ID>.md`), not the other cards. If the card body is still inside the phase file (`### <ID> …`, the old layout), say so, offer `/docket:plan` to move the cards into card files, and stop. If the ID is an older checklist line or section of an adopted project (`- [ ] **P3-31 …**`, conventions §6), it is not a card yet: say so, offer `/docket:plan <ID>` to convert it, and stop. Check:
   - the card's phase file is `상태: 확정` (else conventions §10 with the approval strictness above: `경고` → warn and ask "그래도 진행할까요?", `막음` → stop);
   - the card is `대기` and every `선행 작업` is `완료` or `검증대기` (for `검증대기`, say that this card builds on work whose slow verification is still pending);
   - the card has 근거, 완료 기준, 검증 방법, 바뀔 파일, 읽을 것. A small-change card (fast path) needs only 상태, 목표, 완료 기준, 바뀔 파일.
   - `고칠 문서` in STATUS (conventions §9; an older STATUS may hold such lines under a heading that names `/docket:revise`) has no must line, `<this ID> 전에`. If it has one, do "Revise first" below once the other checks pass. A missing revision is never skipped on request: the card starts after the revision or after the line is moved to later with a reason.
   - the card has no `시안` line that says `필요` or `초안` (conventions §16). If it has one, do "Mockup first" below, after "Revise first" when both apply. A card without a `시안` line needs nothing here; do not suggest one.
   If a check fails, say what is missing and stop (offer `/docket:plan <ID>` to fix the card).
   Then settle the pace: read `진행 방식` and `멈출 곳` in the phase file (missing: `카드마다`). The argument, or the user's words, wins: `하나만` means this one card with the questions of `카드마다`; `단계 끝까지` is the user's choice of `단계 이어서`, so write the line with today's date and `사용자` into the phase file (it goes into this task's commit). If the project's `CLAUDE.md` contradicts it, conventions §18 says what to do. For `단계 이어서`, say in one or two lines which cards this run covers, that local commits are made without asking and nothing is pushed, and where it will stop.
6. Take the lock: run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> 진행` from the repository root. It sets `상태: 진행` in the card file, `— 진행` on its list line and STATUS `진행 중: <ID> (진행)` together (conventions §6). Exit code 3 means the card is locked, and the message says by what: a must line of `고칠 문서` (go to "Revise first") or a mockup that is not approved ("시안이 확정되지 않아": go to "Mockup first"). Never edit the state by hand to get past it. If it stops because of a wrong value in `.docket.json`, follow conventions §6: no edit by hand, wait for the user. If it reports another problem (a missing list line or card file, a state it cannot read), correct what it names and run it again; ask when the right correction is not clear. Only if it cannot run (no `sh` or Python 3, exit code 127), make the same three edits by hand. These edits are part of this task's commit.

### Revise first

A must line in `고칠 문서` names this card (conventions §9). Settle it in this run, before the lock in step 0.6:

1. Check the line against the card: open the named section and the card's 근거, 읽을 것, 완료 기준. If the card would not come out wrong without the change, move the line to later (`다음 개정 때 (<ID>에서 내림: <이유>)`), tell the user in one line, and go on to step 0.6. The STATUS edit goes into this task's commit.
2. Otherwise read `../revise/SKILL.md` and follow its steps 1-5 for the lines chosen here, with `<ID> 전` as the target of its start mark (`docket.sh job 문서개정 시작 "<ID> 전"`) and the end mark before the `DOC:` commit. Choices the text needs from the user are asked together, with a recommendation.
   - Argument `문서 모두`: the whole list, as `/docket:revise 고칠 문서` does. Argument `꼭 고칠 문서만`: this card's must lines only.
   - Neither, and other lines are left in the list: take the whole list when it is short and simple (up to about 5 lines, none needs a +1.0 revision, an ADR or a longer discussion), so the user approves once instead of coming back. Otherwise take the must lines only. Say in one line which you took, why, and that the user can choose the other.
   - A line that turns out to need a +1.0 revision, an ADR or a measurement does not hold up the card unless it is this card's must line: leave it in the list and say so.
3. Show the change (with the whole list: this card's must lines first, then the others) and ask once: "이대로 개정해 커밋하고 <ID>를 시작할까요?" If the user wants only the must lines after all, take back the other edits and keep their lines. That yes covers the revision, its `DOC:` commit (this revision's files only, no push) and the start of the card, so do not ask for the commit again. Then take the lock and go on; read the revised sections in step 1 from the files. When the card also waits for a mockup, leave the start out of the question, commit the revision, and go on to "Mockup first".
4. Without a yes, do not start the card. When the user drops the revision, take back the edits and mark the end. Say what stays open and stop.
5. When the must revision is large (+1.0, or it needs an ADR), do not go on in this run: finish the revision and its commit (an ADR first needs `/docket:decide`), then stop with the clear hint for `/docket:next <ID>`.

A `막힘` card being resumed goes the same way; its uncommitted work stays out of the `DOC:` commit.

### Mockup first

The card has a `시안` line that says `필요` or `초안` (conventions §16). Settle it in this run, before the lock in step 0.6:

1. Say in one line that the mockup comes first and that the user can also start without one. If the user chooses that, remove the card's `필요` and `초안` lines (part of this task's commit) and go on to step 0.6.
2. Read `../ui/SKILL.md` and follow its step 1 for this card. Compare a `초안` with the card's 목표 and 완료 기준 first: when it still fits, show it as it is; when the card changed since, change the mockup and render it again before showing it. When later cards of the phase are `필요` or `초안` too, offer to settle them in the same stop; the user may leave them for later. Drafts made for them go into the commit of step 3 as `초안`, so the tree is clean.
3. Ask once, with the images shown: "이 시안으로 확정해 커밋하고 <ID>를 시작할까요?" List with it the additions to `spec/ui.md`, or the summary of the new document, that step 1 of `ui` proposes; the user may leave them out. That yes covers the approval, the `DOC:` commit (the mockup files, the `시안` lines and the accepted UI spec change only, no push) and the start of the card. Changes the user asks for are made and shown again before the question is repeated.
4. After the yes, set the lines to `확정`, commit, take the lock and go on.
5. Without a yes, do not start the card. Say what is drafted and not committed, and offer to commit the draft (`DOC: 시안 초안 — <ID>`) so the next run starts from a clean tree. Stop.

A `막힘` card being resumed goes the same way; its uncommitted work stays out of the `DOC:` commit. For a card that is already `진행` (its approved mockup was changed on the way), ask only for the approval: the mockup files belong to the task's commit, and there is no `DOC:` commit.

## 1. Read (layer 2) and replan

1. Read the sections listed in `읽을 것` (by `§`, not whole documents), the card's `근거` IDs as needed, and the checklist items (`docs/checklist.md`) whose tags or path patterns overlap `바뀔 파일`. Do not read other documents unless a judgment needs them (layer 3), and search rather than read whole (layer 4). If the card has a `시안` line, open the PNG itself and look at it; if it disagrees with the card or the UI spec, list the differences and ask which is right (conventions §16).
2. Replan before writing code:
   - Take what earlier tasks handed forward: the card's `앞 작업 메모` lines, and the log entries that name this task ID (their `다음 작업에 영향` lines). Grep for deferred review findings that name these files. Apply what still holds.
   - If a premise changed (an earlier task changed an interface, a spec section, an ADR), fix the card and the spec first when the change is inside this task's scope (conventions §9), and tell the user. If it is outside the scope or changes an approved decision, go to "Blocking" below.
   - Look for existing code that already does part of this (Grep names, similar functions). Reuse it.
   - Check that the feature fits the current structure and the architecture's dependency rules. If it only fits with a workaround (special-case branch, temporary adapter, duplicated logic), do not force it: go to "Blocking" and propose a `정리` task before this one.
3. If the card does not say something the work needs, ask; do not guess.
4. Replan report: before writing code, show the user a short `재계획 결과`, one line per check, each with what was looked at and what came of it. "바꿀 것 없음" is a valid result but must name what was checked (e.g. `앞 작업에서 받은 것: 메모 0건, 일지에서 T-014 언급 0건 → 바꿀 것 없음`). Checks: 앞 작업에서 받은 것, 보류된 리뷰 지적, 전제 변화 (interfaces, spec sections, ADRs the card relies on), 재사용할 코드, 구조 적합. If a check changed the card or a spec, say what changed. End it with one or two sentences on what you will do. Then continue without waiting, unless a check leads to "Blocking" or step 1.5 applies. The same lines go into the log entry's `재계획`.
5. Briefing (conventions §6, 정할 것): when the card has `정할 것` with open items, or the briefing option above is `true`, do not write code yet. In the same message as the replan report, show what you will do in a few lines and each open choice with your recommendation first, the alternatives and one line on the effect of each. Drop a choice the replan already settled and say so. Then ask once and wait: with choices, for the choices (AskUserQuestion when available, so the user can answer `권장대로`); with none, "이대로 시작할까요?". An answer that changes the card's goal, done criterion or files is written to the card before coding (a change to an approved document goes to "Blocking"). Replace the card's `정할 것` line with `- 정한 것: (1) <안> …`.

## 2. Implement

- Change only files listed in `바뀔 파일`, plus side files as conventions §6 defines them (tests of the changed code, callers that must follow, registration lines): add each to the card's 바뀔 파일, tell the user in one line, and go on. Any other file means "Blocking", unless the user approves adding it to the card now.
- Document first: if implementing makes a spec detail concrete or different and that document is in `바뀔 것 같은 문서`, edit the spec first (revision +0.1, one history row whose 이유 is the task ID), then the code.
- If a file in 바뀔 파일 has changes you did not make (seen in step 0.4 or now), do not overwrite them; ask.
- Follow `CLAUDE.md` code rules and the review guide's 주요 위험. Write the tests together with the code, and while working run only the tests of what changed (conventions §17), with the quick command of `CLAUDE.md` or `tech-stack.md` when there is one. When it reuses a build, a server or data, do the check written with it first, and prepare again when what it reuses is not from the current code.
- A test, build or device script you write or change follows conventions §17 (test and build tools). One that §17 keeps goes into the repository as a side file of this card. Its command goes into the command table when `tech-stack.md` is in `바뀔 것 같은 문서`, else as a `다음 개정 때` line into `고칠 문서` (conventions §9).

## 3. Verify with evidence

0. Fast or full (conventions §6, verification batches): the card's `검증 방법` is the fast check, always run. Its `느린 검증` (a full build, flashing, a device check) is deferred when the card is in a batch line of its phase file, or when the user asked for it ("빌드는 나중에 묶어서"); it is run now when the card has no batch and no such request, or when the user asked ("이번 작업은 바로 빌드까지 해줘"). Say which applies before running anything.
1. Run exactly what the card's `검증 방법` says (and its `느린 검증` unless deferred), plus the project's lint command from `CLAUDE.md` if the card does not include it. The project's full test suite waits for step 4.7, unless it takes under about a minute or the change is risky (conventions §17). Run independent slow checks at the same time, and say in one line when a slow one starts. If a listed command does not work on this OS (e.g. a PowerShell-only command on macOS), run the equivalent and record both.
2. Record for each command: the command, exit code, key result (e.g. "12 passed"), verdict `PASS`/`FAIL`.
3. On `FAIL`, fix and run again; the evidence is from the final run. Never claim `완료` without evidence.
4. A manual check (screen, device, another OS) that you cannot do: ask the user to do it and give the exact steps; their reported result is the evidence, marked as reported by the user.
5. Check each item of `완료 기준` against the evidence; name any item not shown. List what the change touches but this run did not cover (another OS or version, real data, a screen you could not see) with the reason: it goes into the log entry's `확인하지 않음` (conventions §8) and is named to the user in step 6.2. When the slow check is deferred, mark the items only it can show as `묶음 검증에서 확인`; they are not failures.
6. Compare with the mockup, only when the card has a `시안` line that says `확정` (conventions §16). For each such screen: capture the built screen, make the comparison image as in step 2 of `../ui/SKILL.md`, open it and list the differences.
   - Fix the code where it should match the mockup, and capture again.
   - Differences you would rather keep or settle by changing the mockup: show the image and ask once for all of them, in both paces. When the mockup changes, change it and get it approved again here (step 1 of `../ui/SKILL.md`), then compare again, all before the review.
   - A screen you cannot capture: ask the user for a picture (step 3.4). Without a comparison the card is not `완료` unless the user accepts it.
   - Only the deferred slow check shows the screen: add `시안 비교 (conventions §16)` to the card's `느린 검증` and say that the comparison waits for it.
   - If a later fix (step 4.5) changes the screen, capture and compare it again.

## 4. Code review (fresh context)

1. Confirm with `git status --short` that only this task's files changed (plus the card and STATUS edits).
2. Call the Docket code reviewer agent (`docket:code-reviewer`) in a fresh context. Give it: the card (ID and card file path), the changed files and the diff (`git diff` plus new untracked files), for a new or changed test, build or device script the lines of conventions §17 about such tools, the verification evidence (say that the full suite runs after the review if it has not run yet; for a card with a `확정` mockup, the comparison images and how each difference was settled, or that the user accepted going without), the side files added, the spec sections and ADRs from 근거/읽을 것, and earlier deferred findings for these files with their reasons. If no reviewer agent is available, say that the review was skipped and why.
3. While it runs: start the reviewer in the background when the agent tool allows it, and meanwhile do the parts of step 5 that do not depend on the review: forward impact (5.2), spec sync (5.3), the log entry draft with 리뷰 left open (5.6), and the `D-`/`A-`/`Q-` and backlog candidates (5.5, collect only). Do not touch code or tests while the reviewer runs. If it cannot run in the background, run it first and do these afterwards.
4. Check, then one decision: when the review is back, first look at each finding's `file:line` yourself and mark it `맞음`, `틀림` or `불확실` with what you saw (conventions §11). Show all of them; recommend no fix for a `틀림` one, with the reason. Then ask the user once for both the findings to fix and the candidates to record (conventions §11). Prefill a recommendation for each: fix, or defer with a proposed reason; record or not. With a question tool (AskUserQuestion), put the findings in one question (options such as `권장대로`, `모두 수정`, `직접 고름`, with the recommendation spelled out in the first option) and the candidates in another (multi-select); without one, send one message with numbered items and a recommendation each, so the user can answer `권장대로` or by number. Never fix findings on your own (in `카드마다`). If there are no findings and no candidates, skip this step and say so.
5. Fix the chosen ones, then run the card's fast check and the tests of what the fixes changed (new evidence). Re-review only if the fixes were large, at most 2 times (conventions §11); say which you did. If the fixes change what later cards need, update the forward impact from step 4.3.
6. A deferred finding needs a reason; the recommended option proposes one. If the user defers without a reason, ask for it. An empty or token reason ("나중에") is not a deferral; say so and ask again. Record finding and reason in the log entry. A `틀림` finding needs no deferral reason: log it as `틀림: <본 것>`.
7. Final check: run the project's full test suite once on the final code, before step 5.1, with its own command and from a fresh preparation (build again; not the quick command). Only when the card's deferred `느린 검증` names the full suite (the user's choice, conventions §17), leave it to the batch and say so. Skip it only if it already passed and no code or test changed since. On `FAIL`, fix, run the affected tests, then the full suite again; a large fix goes back to step 4.2 within the review limit. This is the evidence for the log.

## 5. Documents and log

1. Card: if a `시안` line still says `필요` or `초안`, get the mockup approved first (conventions §16). Then run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> 완료`, or `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> 검증대기` when the slow check was deferred (or edit by hand as in step 0.6). It sets the card file and its list line, STATUS 진행 중 to `없음`, the STATUS `검증대기` line, and 다음 작업 to the next `대기` card on the list whose 선행 작업 are done or `검증대기` (or the end of the phase). Check its output: it says when this was the last card of a batch or when `검증대기` tasks reached the limit. When it says that one full run took more than 5 minutes or the same test command ran more than 5 times, and no earlier log entry of this phase has such a line, write `/docket:speed 권함 (<값>)` under 배운 것 of this log entry; step 6.3 tells the user. For a deferred card the log entry's 검증 gets the line `느린 검증: 묶음 <B1> 대기` (or `느린 검증: 대기 (사용자 요청)`). If the done criterion had to change, it changed with the user's yes and is noted in the log.
2. Forward impact (뒤 작업 영향): list what this task produced or changed that later work depends on: interfaces, file locations, data formats, spec sections, assumptions confirmed or broken, and things deliberately left undone. Then check every `대기` or `막힘` card on the phase file's list (and on any track phase file that is open) whose 근거, 읽을 것, 바뀔 파일 or 완료 기준 touches them. For each affected card, one of:
   - its fields no longer hold (interface, file, criterion): update the card file now (phase file revision +0.1, history row with this task ID);
   - it needs to know something but its fields still hold: add the line `- 앞 작업 메모: <내용> (<this ID>)` to the card file; `next` reads it at replan;
   - the change needs a decision: add `- 다시 볼 것: <이유> (<this ID>)` to the card file.
   Impact on work that has no card yet (a later phase) goes only into the log entry, starting with `단계 이후:`; `/docket:plan` reads these when it writes that phase. Show the user a `뒤 작업 영향` summary: each affected card with what was done in one line, then `확인한 카드: <ID 범위 또는 개수>, 영향 없음: <나머지>`. If nothing is affected, say so with the range checked.
3. Spec sync: specs touched in scope already have their revision and history row; check that spec and code agree.
4. Checklist: if a review finding repeats one recorded before (Grep the log and the checklist for the same meaning), add an item to `docs/checklist.md` (create it from the template if missing) with tags and path pattern, e.g. `- [storage, src/todo/storage.py] 데이터 파일은 원자적 저장 함수로만 쓴다 (출처: T-004 R-1)`.
5. Candidates: collect at most 3 `D-`/`A-`/`Q-` candidates that came up (a small decision made, an assumption confirmed or new, a question); the user decides on them together with the review findings in step 4.4, never in the same message as the commit question (an answer to one gets lost). Record only those the user accepts, in the documents they belong to (IDs per conventions §3). Also collect work worth doing later that you noticed and did not do (not structure findings, not what an existing card covers): propose each as a backlog row (항목, 출처 `<this ID> 일지`, 미룬 이유, 다시 볼 때) in the same question, and write the accepted rows now (conventions §6, Backlog). Skip this when nothing worth recording happened.
6. Log entry: append to `log/YYYY-MM.md` (create it if missing) from the template: 한 일, 재계획 (the step 1 report lines), 검증 (evidence lines), 확인하지 않음 (from step 3.5, or `없음`), 결정 (with who decided, conventions §8), 가정·질문, 개정한 문서 (with revision changes), 리뷰 (R-n: fixed, deferred with reasons; mark structure findings `[구조]`), 배운 것, 다음 작업에 영향 (card IDs with what was done and the range checked, `단계 이후:` lines; never a bare "없음"). No commit hash.
7. STATUS: 진행 중 and 다음 작업 were set in step 5.1 (by hand if the command could not run: 진행 중 `없음`, 다음 작업 = the next `대기` card on the phase file's list whose 선행 작업 are done, or `단계 N 작업 끝 → /docket:phase-end`); add this task to 최근 작업 (keep the newest 5 rows; older ones are in the log), update 막힌 것, 미정 사항, 최근 결정, and `고칠 문서` when an approved document outside this card needs a change later (conventions §9: `다음 개정 때` unless a named card would come out wrong; a choice still to be made goes to 미정 사항).

## 6. Commit and stop

1. List the files in this commit: code, tests, documents changed by the task, the card file, the phase file (list line, and revision if later cards changed), the comparison images and their folder's README if any, the backlog and docs map if a row was added, STATUS, the log.
2. Name in one line what was not checked, if anything. Propose the message `<ID>: <요약>` (e.g. `T-012: 로그인 화면 기본 틀`), following any commit prefix rule in `CLAUDE.md`. Commit only after the user says yes (`단계 이어서`: the choice of that pace is the yes). Do not push.
3. `단계 이어서`: go to "Going on through the phase". Otherwise stop. Do not start the next task. Then, in one or two lines:
   - if suggest-clearing is `true`: give the clear hint (conventions §14) for `/docket:next`, which reads STATUS and the next card only;
   - if new-session-per-task is `true`: instead suggest opening a new session named `<next ID> <이름>` for the next task;
   - structure check: count the tasks completed since the last structure review (the newest log heading `## 구조 점검 — YYYY-MM-DD`; other mentions of 구조 점검 do not count); if it reaches `limits.structureReviewEvery` (default 8), or the reviewer reported a second `[구조]` finding in the same area, recommend `/docket:restructure`. When every card of the phase is `완료`, recommend only `/docket:phase-end`: it asks about the review itself;
   - slow tests: if this log entry has the line `/docket:speed 권함` (step 5.1), recommend `/docket:speed` in one line with that number, also when something else below is the next step. Never start it yourself;
   - verification batch: if the card command said this was the last card of a batch, or that `검증대기` tasks reached the limit, recommend `/docket:verify <B1>` before the next card;
   - if every card of the phase is `완료`, recommend `/docket:phase-end`; if some are still `검증대기`, recommend `/docket:verify` first.

## Going on through the phase

Only when the pace is `단계 이어서`. The stops and what needs no question are listed in conventions §18; this is how the steps change.

- Step 1.5: the briefing is shown without waiting. An open `정할 것` is a stop.
- Step 4.4: no question. Check each finding as always, show the table, fix the `맞음` ones (a fix outside the card's files is "Blocking"), log the rest with reasons. Look further into an `불확실` one until it is `맞음` or `틀림`; if it stays open and is `차단` or `높음`, stop.
- Step 5.5: do not ask; write the candidates into the log entry's `확인 받을 후보:` line.
- Step 6: commit exactly this task's files without asking, then report the card in two or three lines: result, evidence, commit, anything not checked. No clear hint, no new-session hint.

Before each next card:

1. Take a new message from the user into account first.
2. Check the stops, `<ID> 뒤` and `<ID> 전` in `멈출 곳` included. For a finished batch or a full `검증대기`, follow stop 7.
3. `git status --short` is clean and STATUS shows 진행 중 `없음`.
4. Start again at step 0.3 with the 다음 작업 of STATUS, as if in a new session: read the phase file's pace lines, the card and its 읽을 것 from the files, not from memory of this conversation. After the conversation was compacted, read this skill's rules and `docs/STATUS.md` again too.

The structure check and the slow-test line of step 6.3 do not stop the run; name them in the final report.

When the run stops: say why in the first sentence, then the finished cards (one line each), what was not checked, the candidates to confirm (one question, recommendation first; write the accepted ones where they belong), and the one thing you need from the user or the next command. Give the clear hint when the next step does not need this conversation.

## Blocking

When the work cannot continue inside the card (a file outside 바뀔 파일 that is not a side file, a change to an approved document or decision, a structure that only fits with a workaround, missing information the user cannot answer now):

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> 막힘 <한 문장 이유>` (by hand only when it cannot run, step 0.6): the card file gets `상태: 막힘(<이유>)`, its list line `— 막힘`, STATUS 진행 중 `<ID> (막힘)` and the reason under 막힌 것.
2. If an approved document has to change, add its line to `고칠 문서` in STATUS (`… — <ID> 막힘, <ID> 전에: <틀어지는 것>`). Stop and explain what needs to change and why, and the options (revise the card with `/docket:plan <ID>`, revise a document with `/docket:revise <ID>`, record a decision with `/docket:decide`, add a `정리` task first).
3. Leave the uncommitted work as it is; tell the user what is uncommitted. Do not commit a half-done task.
