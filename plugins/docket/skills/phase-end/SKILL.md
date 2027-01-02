---
name: phase-end
description: Close a development phase of a Docket project - asks about a structure review first, then full document review, a short retrospective, moving lasting constraints into specs or the checklist, archiving the phase file with its card files, replaced ADRs, old history rows and processed feedback without breaking links, raising document status, and a DOC commit. Use when every card of the phase is done, when /docket:next or /docket:status suggests it, or when the user says "단계 정리", "단계 끝", "/docket:phase-end".
argument-hint: "[단계 번호 (선택)]"
---

# Docket phase-end

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §4, §11 and §12.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`, `docs/.docket.json` (paths, conventions §2), `plan/roadmap.md` if it exists, and the phase file (from the argument or STATUS, among `paths.phases`) with the states of its card files (`plan/phase-N/*.md`, conventions §6; the card file is the source, the list line must agree). A named track (`phase-track.md`) closes the same way when the user asks. In an adopted project, checklist lines count too: `- [x]` is 완료, `- [ ]` is 대기.
3. If STATUS `진행 중` names a special job (conventions §6):
   - `단계 정리 (단계 N)` (or a track's name): this skill was interrupted. The phase or track to close is the one in the parentheses; it wins over the `단계` line and over item 2, since that line may already name the next phase. Its phase file and cards may already be under `archive/plan/`. Resume it: `git status`, `git diff HEAD` and the log show what is already done (carried cards, document fixes, moved constraints, files under `archive/`, and the log entry of step 1, which holds the findings, the answers and the retrospective). The entry shows what was decided, not what was done: check each fix and accepted proposal it names against the diff, and do the missing ones first. Say in one line what is done and where you go on, do not repeat finished steps or ask settled questions again, and re-check items 4-6 only for what is still open. Item 7 was settled before the mark: do not ask it again; without a review entry in the log and without a 구조 점검 line in this job's own entry, record the review as skipped (`이유를 알 수 없음` when the reason is not known). These uncommitted changes are expected.
   - Another job: say which, and ask whether to finish it or drop it first.
4. `git status --short` must be clean (all task commits made). If not, stop and say what is uncommitted.
5. Every card must be `완료`. If some are `검증대기`, stop and recommend `/docket:verify` first (a phase is not closed on unverified work). Do not close a phase with a `진행` or `막힘` card. If some are `대기`, list them and ask: finish them first (`/docket:next`), or carry them to the next phase (item 9). Cards a structure review made in this phase (named in its log entry, item 7) are finished first (conventions §13): they are never carried, also when the user asks for it. Say why in one line and offer the two ways that are left: finish the card, or drop it.
   - To drop a card the user no longer wants: remove its card file and list line, name its ID and the reason in the phase file's history row, and move the finding to `plan/debt.md` (a 기능 보완 card: to `plan/backlog.md`). Grep the ID first: correct `선행 작업` of the cards that stay, links to the card file, `→ <ID>` in `plan/debt.md` and a number of cards in 완료 기준; when a card that stays relies on this one (e.g. its tests), tell the user before dropping it.
   - No other card made by the review is left: drop it after item 8 and go on closing.
   - Other cards made by the review are still `대기`: this phase is not closed now. Do not mark the start and carry nothing. Drop the card the user named, set 다음 작업 in STATUS to the next card, propose the commit `DOC: <ID> 빼기` with these files, and stop with `/docket:next` as the next step, with the clear hint (conventions §14).
6. `고칠 문서` in STATUS (conventions §9): if lines are left, recommend `/docket:revise 고칠 문서` before closing the phase, so the document review reads corrected documents. Go on if the user prefers to keep them.
7. Structure review, before anything is closed, so that its cards land in this phase (conventions §13). Look at the log after its newest heading `## 구조 점검 — YYYY-MM-DD` (other mentions of 구조 점검 do not count):
   - No task finished since that entry, or only cards which that entry names as made by the review (정리 작업, 기능 보완; `T-012a` split from such a card counts as that card, and so does a card whose `합친 작업` and own ID are all such cards), and no second `[구조]` finding in the same area was logged since: the review is up to date. Say so in one line, do not ask, and go on.
   - Otherwise (also when there is no such entry): recommend `/docket:restructure` before closing, with the number of tasks finished since, and ask once: review first, or close without it. An answer already in the user's message counts.
   - The user wants the review: stop here, with nothing changed. Say that its cards go into this phase, and that `/docket:phase-end` closes the phase once they are done; when `대기` cards were to be carried (item 5), that this is asked again then. For a named track, name it as the phase the cards belong to. Next step: `/docket:restructure`, with the clear hint (conventions §14).
   - The user skips it, or there is no reviewer agent or nothing to review (no code, no `spec/architecture.md`): go on, and record it as skipped with the reason (step 6.2).
8. Mark the start before the first edit: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 시작 "단계 N"` (conventions §6, special jobs; for a named track its name). Exit code 3: another special job is named, as in item 3. The Docket board shows the job from this line until step 6.
9. Carried cards move unchanged (same IDs, `상태: 대기`): `git mv` each card file into `plan/phase-(N+1)/`, and move its list line into `plan/phase-(N+1).md` under `## 넘겨받은 작업 (단계 N)` with the link fixed; create that file from the phase template as `상태: 초안` if it does not exist (`/docket:plan` completes it later), and remove the lines from phase N with a history row.

If the user drops the closing on the way, take back the edits as they choose and always remove the log entry step 1 started (the phase is not closed; propose a `DOC:` commit for edits they keep), then run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 끝`.

## 1. Document review

Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root first. Then run the Docket doc reviewer agent (`docket:doc-reviewer`) in a fresh context with stage `단계 끝` and the pre-check output: the documents this phase changed (Grep the phase's task IDs in history rows and the log), the phase file and its card files, `review-guide.md`, `checklist.md`, and earlier deferred findings. Show the findings; the user chooses what to fix. Fixes to approved documents follow the `revise` rules (revision, history row with reason `단계 N 정리`), without a separate `문서개정` mark: they belong to this job. Deferred findings get a reason. If no reviewer is available, say so.

Start the log entry as soon as the user has answered (with nothing to ask, right after you have said so), before you edit any document: write `## 단계 N 정리 — YYYY-MM-DD` (step 6.2) with the findings (R-n, one line each, with what was decided and why), the 구조 점검 line, and the retrospective with its accepted proposals as soon as step 3 settles it. An interrupted closing is resumed from this entry; what is only in the conversation is lost. Step 6.2 completes it.

## 2. Structure review

Settled before the start (step 0.7). Do not run or recommend it here or after the commit: this phase is being closed, so new cards could no longer go into it. Do not refactor code in this skill.

## 3. Retrospective

Ask the user for anything they want to add, then write a short retrospective (a few lines each): 잘된 것, 문제, 다음 단계에서 바꿀 것. Base it on the log of this phase (verification failures, `확인하지 않음` lines still open, review findings that repeated, blocked tasks, estimates that were off). List the `확인하지 않음` items that still matter and propose for each a card in the next phase or a `plan/backlog.md` row. Write the accepted rows as conventions §6 (Backlog) says (template `../../templates/docs/plan/backlog.md`, 출처 `단계 N 정리`). For each "바꿀 것", propose where it goes (a checklist item, a change to how cards are written, a `Q-`) and apply only what the user accepts.

## 4. Move lasting constraints

Before anything moves to `archive/`, read what will move and find rules that still apply after this phase:

- finished card files: done criteria or notes that define behavior later tasks must keep (e.g. an output format, a file location);
- replaced ADRs: consequences that the replacing ADR does not cover;
- processed feedback: agreed behaviors;
- checklist items now enforced by a tool (linter rule, test, hook): confirm the tool really enforces them.

Move each such rule into the spec section or checklist item where it belongs (with the usual revision and history row). List what you moved.

## 5. Archive

`archive/` mirrors the `docs/` structure. Use `git mv` so history follows the files.

1. Phase file and card files (conventions §12), with a command. `<N>` is the phase number, or a track's name.
   - Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" archive <N>` first: it only shows what would change, and names what stands in the way (`보관할 수 없음`). Settle that first: a phase file that still holds card bodies (`### T-012 …`) is split into card files as in the `plan` skill (step 2, "Old layout"); a missing row in `plan/roadmap.md` is added; if the file itself is missing, write it from its template with one row per phase, archived ones included (conventions §6, Phase list).
   - Record the closing in the phase file's history while it is still in place: `docket.sh rev <phase file> '일지 링크를 더하고 보관' '단계 N 정리'`. When it refuses because the file has no 리비전 or no history table, say so and go on without a row.
   - Then run `archive <N> --apply`. It adds the log link to each list line, sets `상태: 확정`, moves the phase file and its card folder to `archive/plan/` and stages the move, sets the row in `plan/roadmap.md` to `완료` with the new link, and fixes the relative links inside the moved files and every link to them. When writing or moving fails it puts everything back; when only staging fails, it names the `git add` command to run.
   - Do by hand what it names and leaves: old paths written as text or in code, tasks without a log entry. In the docs map `docs/README.md` the link is already right; change the description to say that the phase is finished.
   - Only if the command cannot run (no `sh` or Python 3, exit code 127), do the same by hand: `git mv` the phase file and the folder, then item 6.
2. Replaced ADRs (`상태: 대체됨 → ADR-NNNN`): move to `archive/decisions/`. Only the status line was ever changed; keep the file otherwise as is.
3. History rows: for every document with more than `limits.changelogRows` (default 5) rows, move the oldest to the archive changelog file named in conventions §4 with a link line under the table. `docket.sh rev` does this together with a new revision; for a document that gets none now, move the rows by hand.
4. Processed feedback (`상태: 처리됨`): move to `archive/feedback/`.
5. Checklist items now enforced by a tool: move to `archive/checklist.md` with the tool named.
6. Fix the links to the files moved in items 2, 4 and 5 (item 1's command has done its own): Grep the old paths (file names) across `docs/`, `CLAUDE.md` and `README.md`, and rewrite them relative to each linking file. Links inside the moved files are fixed too, since they are one level deeper now: `../spec/` becomes `../../spec/`.
7. Check all relative Markdown links under `docs/` (and in `CLAUDE.md`) resolve to existing files. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` (it checks links and the rest of the mechanical rules); if it cannot run, check with Glob. Report the result as evidence (number of links checked, broken: 0). Do not finish with broken links.

## 6. Status and records

1. Documents reviewed in step 1 and approved stay or become `확정`; documents still `검토됨` or `초안` are listed for the user.
2. Complete the entry `## 단계 N 정리 — YYYY-MM-DD` in `log/YYYY-MM.md` that step 1 started (append it if it is not there; never a second one, so an entry started in last month's file is completed there): 문서 리뷰 (R-n, fixed / deferred with reasons), 구조 점검 (the date of the review and its cards, or skipped with the reason), 회고 (the three parts), 옮긴 제약, archive (what moved), 링크 검사 (evidence), 다음 단계, and the two lines that `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" time 단계정리` prints (걸린 시간, 시간 나눔; leave them out if it cannot tell the time).
3. Update `docs/STATUS.md`: 단계 `단계 N 완료 → 다음은 단계 N+1 계획`, 다음 작업 `/docket:plan` (단계 N+1), 최근 결정. Leave 진행 중 as it is until the commit. If this was the last phase in the roadmap, say so and suggest what comes next (release, feedback round). For a named track while a numbered phase is open: 단계 and 다음 작업 stay with that phase; only remove the track from 단계 if it is named there, and add 최근 결정.
4. List the files (including moves) and propose the commit `DOC: 단계 N 정리` with exactly those. Only after the user says yes: run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 끝` (it sets 진행 중 back to `없음`), then commit. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/docket:plan` for phase N+1, or after a named track the 다음 작업 of STATUS.
