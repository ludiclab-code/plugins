---
name: phase-end
description: Close a development phase of a Docket project - full document review, structure review, a short retrospective, moving lasting constraints into specs or the checklist, archiving the phase file with its card files, replaced ADRs, old history rows and processed feedback without breaking links, raising document status, and a DOC commit. Use when every card of the phase is done, when /docket:next or /docket:status suggests it, or when the user says "단계 정리", "단계 끝", "/docket:phase-end".
argument-hint: "[단계 번호 (선택)]"
---

# Docket phase-end

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §4, §11 and §12.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`, `docs/.docket.json` (paths, conventions §2), `plan/roadmap.md` if it exists, and the phase file (from the argument or STATUS, among `paths.phases`) with the states of its card files (`plan/phase-N/*.md`, conventions §6; the card file is the source, the list line must agree). A named track (`phase-track.md`) closes the same way when the user asks. In an adopted project, checklist lines count too: `- [x]` is 완료, `- [ ]` is 대기.
3. If STATUS `진행 중` names a special job (conventions §6):
   - `단계 정리 (단계 N)` (or a track's name): this skill was interrupted. The phase or track to close is the one in the parentheses; it wins over the `단계` line and over item 2, since that line may already name the next phase. Its phase file and cards may already be under `archive/plan/`. Resume it: `git status`, `git diff HEAD` and the log show what is already done (carried cards, document fixes, moved constraints, files under `archive/`, the log entry). Say in one line what is done and where you go on, do not repeat finished steps or ask settled questions again, and re-check items 4-6 only for what is still open. These uncommitted changes are expected.
   - Another job: say which, and ask whether to finish it or drop it first.
4. `git status --short` must be clean (all task commits made). If not, stop and say what is uncommitted.
5. Every card must be `완료`. If some are `검증대기`, stop and recommend `/docket:verify` first (a phase is not closed on unverified work). Do not close a phase with a `진행` or `막힘` card. If some are `대기`, list them and ask: finish them first (`/docket:next`), or carry them to the next phase (item 8).
6. `고칠 문서` in STATUS (conventions §9): if lines are left, recommend `/docket:revise 고칠 문서` before closing the phase, so the document review reads corrected documents. Go on if the user prefers to keep them.
7. Mark the start before the first edit: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 시작 "단계 N"` (conventions §6, special jobs; for a named track its name). Exit code 3: another special job is named, as in item 3. The Docket board shows the job from this line until step 6.
8. Carried cards move unchanged (same IDs, `상태: 대기`): `git mv` each card file into `plan/phase-(N+1)/`, and move its list line into `plan/phase-(N+1).md` under `## 넘겨받은 작업 (단계 N)` with the link fixed; create that file from the phase template as `상태: 초안` if it does not exist (`/docket:plan` completes it later), and remove the lines from phase N with a history row.

If the user drops the closing on the way, take back the edits as they choose, then run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 끝`.

## 1. Document review

Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root first. Then run the Docket doc reviewer agent (`docket:doc-reviewer`) in a fresh context with stage `단계 끝` and the pre-check output: the documents this phase changed (Grep the phase's task IDs in history rows and the log), the phase file and its card files, `review-guide.md`, `checklist.md`, and earlier deferred findings. Show the findings; the user chooses what to fix. Fixes to approved documents follow the `revise` rules (revision, history row with reason `단계 N 정리`), without a separate `문서개정` mark: they belong to this job. Deferred findings get a reason. If no reviewer is available, say so.

## 2. Structure review

Recommend running `/docket:restructure` now (agent `docket:structure-reviewer`) and let the user decide; it produces 정리 cards for the next phase and `plan/debt.md` entries. Run it after this skill's commit, as its own `DOC:` commit. If the user declines or the reviewer is not available, record that the structure review was skipped. Do not refactor code in this skill.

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

1. Phase file and card files (conventions §12): add the log link to each list line, `- [T-012](phase-N/T-012.md) <이름> — 완료, [일지](../../log/YYYY-MM.md)` (the log path relative to the archived location), keep the header, goal, readiness table and history, set `상태: 확정`. Then `git mv plan/phase-N.md archive/plan/phase-N.md` and `git mv plan/phase-N archive/plan/phase-N` (the whole card folder; the list links still resolve, and in the card files only relative links change, item 6). In `plan/roadmap.md` set the phase row's 상태 to `완료` and its 계획 link to the archived file (conventions §6, Phase list). If the row is missing, add it; if the file is missing, recommend `/docket:adopt` after this commit, which builds it from all phase files. A phase file that still holds old card bodies (`### T-012 …`) is first split into card files as in the `plan` skill (step 2, "Old layout").
2. Replaced ADRs (`상태: 대체됨 → ADR-NNNN`): move to `archive/decisions/`. Only the status line was ever changed; keep the file otherwise as is.
3. History rows: for every document with more than `limits.changelogRows` (default 5) rows, move the oldest to the archive changelog file named in conventions §4 with a link line under the table (as in `revise`).
4. Processed feedback (`상태: 처리됨`): move to `archive/feedback/`.
5. Checklist items now enforced by a tool: move to `archive/checklist.md` with the tool named.
6. Fix every link that pointed to a moved file: Grep the old paths (file names) across `docs/`, `CLAUDE.md` and `README.md`, and rewrite them relative to each linking file. Links inside archived files are fixed too, card files included (each moved one level deeper: `../spec/` becomes `../../spec/`, and in a card file `../../spec/` becomes `../../../spec/`); the list links `phase-N/<ID>.md` stay as they are.
7. Check all relative Markdown links under `docs/` (and in `CLAUDE.md`) resolve to existing files. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` (it checks links and the rest of the mechanical rules); if it cannot run, check with Glob. Report the result as evidence (number of links checked, broken: 0). Do not finish with broken links.

## 6. Status and records

1. Documents reviewed in step 1 and approved stay or become `확정`; documents still `검토됨` or `초안` are listed for the user.
2. Append to `log/YYYY-MM.md` an entry `## 단계 N 정리 — YYYY-MM-DD` with: 문서 리뷰 (R-n, fixed / deferred with reasons), 구조 점검 (run / skipped), 회고 (the three parts), 옮긴 제약, archive (what moved), 링크 검사 (evidence), 다음 단계.
3. Update `docs/STATUS.md`: 단계 `단계 N 완료 → 다음은 단계 N+1 계획`, 다음 작업 `/docket:plan` (단계 N+1), 최근 결정. Leave 진행 중 as it is until the commit. If this was the last phase in the roadmap, say so and suggest what comes next (release, feedback round).
4. List the files (including moves) and propose the commit `DOC: 단계 N 정리` with exactly those. Only after the user says yes: run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 단계정리 끝` (it sets 진행 중 back to `없음`), then commit. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/docket:plan` for phase N+1 (and `/docket:restructure` first if they chose to run it).
