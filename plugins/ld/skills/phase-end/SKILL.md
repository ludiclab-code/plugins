---
name: phase-end
description: Close a development phase of an LD project - full document review, structure review, a short retrospective, moving lasting constraints into specs or the checklist, archiving finished cards, the phase file, replaced ADRs, old history rows and processed feedback without breaking links, raising document status, and a DOC commit. Use when every card of the phase is done, when /ld:next or /ld:status suggests it, or when the user says "단계 정리", "단계 끝", "/ld:phase-end".
argument-hint: "[단계 번호 (선택)]"
---

# LD phase-end

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §4, §11 and §12.

## 0. Readiness

1. If `docs/.ld.json` does not exist, say only: "이 저장소는 LD를 쓰지 않습니다. `/ld:kickoff` 또는 `/ld:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`, `docs/.ld.json` (paths, conventions §2), `plan/roadmap.md` if it exists, and the phase file (from the argument or STATUS, among `paths.phases`). A named track (`phase-track.md`) closes the same way when the user asks. In an adopted project, checklist lines count too: `- [x]` is 완료, `- [ ]` is 대기.
3. Every card must be `완료`. If some are `대기`, list them and ask: finish them first (`/ld:next`), or carry them to the next phase. Carried cards move unchanged (same IDs, `상태: 대기`) into `plan/phase-(N+1).md` under `## 넘겨받은 작업 (단계 N)`; create that file from the phase template as `상태: 초안` if it does not exist (`/ld:plan` completes it later), and remove them from phase N with a history row. Do not close a phase with a `진행` or `막힘` card.
4. `git status --short` must be clean (all task commits made). If not, stop and say what is uncommitted.

## 1. Document review

Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/ld.sh" precheck` from the repository root first. Then run the LD doc reviewer agent (`ld:doc-reviewer`) in a fresh context with stage `단계 끝` and the pre-check output: the documents this phase changed (Grep the phase's task IDs in history rows and the log), the phase file, `review-guide.md`, `checklist.md`, and earlier deferred findings. Show the findings; the user chooses what to fix. Fixes to approved documents follow the `revise` rules (revision, history row with reason `단계 N 정리`). Deferred findings get a reason. If no reviewer is available, say so.

## 2. Structure review

Recommend running `/ld:restructure` now (agent `ld:structure-reviewer`) and let the user decide; it produces 정리 cards for the next phase and `plan/debt.md` entries. Run it after this skill's commit, as its own `DOC:` commit. If the user declines or the reviewer is not available, record that the structure review was skipped. Do not refactor code in this skill.

## 3. Retrospective

Ask the user for anything they want to add, then write a short retrospective (a few lines each): 잘된 것, 문제, 다음 단계에서 바꿀 것. Base it on the log of this phase (verification failures, review findings that repeated, blocked tasks, estimates that were off). For each "바꿀 것", propose where it goes (a checklist item, a change to how cards are written, a `Q-`) and apply only what the user accepts.

## 4. Move lasting constraints

Before anything moves to `archive/`, read what will move and find rules that still apply after this phase:

- finished cards: done criteria or notes that define behavior later tasks must keep (e.g. an output format, a file location);
- replaced ADRs: consequences that the replacing ADR does not cover;
- processed feedback: agreed behaviors;
- checklist items now enforced by a tool (linter rule, test, hook): confirm the tool really enforces them.

Move each such rule into the spec section or checklist item where it belongs (with the usual revision and history row). List what you moved.

## 5. Archive

`archive/` mirrors the `docs/` structure. Use `git mv` so history follows the files.

1. Phase file: shrink each finished card to one line `- T-012 <이름> — 완료, [일지](../../log/YYYY-MM.md)` (paths relative to the file's new location), keep the header, goal, readiness table and history, set `상태: 확정`, then move it to `archive/plan/phase-N.md`. In `plan/roadmap.md` set the phase row's 상태 to `완료` and its 계획 link to the archived file.
2. Replaced ADRs (`상태: 대체됨 → ADR-NNNN`): move to `archive/decisions/`. Only the status line was ever changed; keep the file otherwise as is.
3. History rows: for every document with more than `limits.changelogRows` (default 5) rows, move the oldest to the archive changelog file named in conventions §4 with a link line under the table (as in `revise`).
4. Processed feedback (`상태: 처리됨`): move to `archive/feedback/`.
5. Checklist items now enforced by a tool: move to `archive/checklist.md` with the tool named.
6. Fix every link that pointed to a moved file: Grep the old paths (file names) across `docs/`, `CLAUDE.md` and `README.md`, and rewrite them relative to each linking file. Links inside archived files are fixed too.
7. Check all relative Markdown links under `docs/` (and in `CLAUDE.md`) resolve to existing files. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/ld.sh" precheck` (it checks links and the rest of the mechanical rules); if it cannot run, check with Glob. Report the result as evidence (number of links checked, broken: 0). Do not finish with broken links.

## 6. Status and records

1. Documents reviewed in step 1 and approved stay or become `확정`; documents still `검토됨` or `초안` are listed for the user.
2. Append to `log/YYYY-MM.md` an entry `## 단계 N 정리 — YYYY-MM-DD` with: 문서 리뷰 (R-n, fixed / deferred with reasons), 구조 점검 (run / skipped), 회고 (the three parts), 옮긴 제약, archive (what moved), 링크 검사 (evidence), 다음 단계.
3. Update `docs/STATUS.md`: 단계 `단계 N 완료 → 다음은 단계 N+1 계획`, 진행 중 `없음`, 다음 작업 `/ld:plan` (단계 N+1), 최근 결정. If this was the last phase in the roadmap, say so and suggest what comes next (release, feedback round).
4. List the files (including moves) and propose the commit `DOC: 단계 N 정리` with exactly those. Commit only after the user says yes. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/ld:plan` for phase N+1 (and `/ld:restructure` first if they chose to run it).
