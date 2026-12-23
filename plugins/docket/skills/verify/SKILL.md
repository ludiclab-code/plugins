---
name: verify
description: Run the slow verification of a Docket project once for a batch of committed tasks (묶음 검증) - a full build, flashing, a device or hardware check - check each task's done criterion against the result, set the passing tasks from 검증대기 to 완료, record one log entry and commit as DOC; on failure find the task that caused it and fix it with a separate commit. Use when /docket:next says a batch is ready, when 검증대기 tasks pile up, or when the user says "묶음 검증", "모아서 빌드해줘", "검증대기 확인", "/docket:verify".
argument-hint: "[묶음 ID (예: B1) 또는 작업 ID들 (선택, 없으면 검증대기 전부)]"
---

# Docket verify

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §6 (verification batches), §8, §11 and §17. The card command is `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card` (run from the repository root).

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md` (its `- 검증대기:` line) and `.docket.json`. If a task is `진행`, say so and stop: finish or block it first (`/docket:next`), so the batch is checked on committed work only.
3. `git status --short` must be clean. If not, stop and say what is uncommitted. (STATUS already names `묶음 검증`: an interrupted run, resume it, conventions §6 special jobs.)
4. Scope: the argument (a batch ID such as `B1` in the current phase, or task IDs), else every `검증대기` task. Grep the phase files for the batch line (`- 묶음 B1 (…): <느린 검증> — 대기`) and the list lines; read only the card files in scope (their 완료 기준, 검증 방법, 느린 검증, 바뀔 파일). A task in scope that is not `검증대기` is left out with a note. If nothing is `검증대기`, say so and stop.

5. Inside a `단계 이어서` run of `next` (conventions §18): when every card passes on commands alone, record and commit steps 4.1-4.4 without asking and return to `next`. A failure, an item only a person can check, or a stop place ends the run: go on below and ask as written. Run on its own, this skill always asks.
6. Mark the start: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 묶음검증 시작 <B1 또는 작업 ID들>` (conventions §6, special jobs).

## 1. One slow run

1. Build one plan: the slow verification of the batch line, or each card's `느린 검증`; when cards name the same procedure, run it once. Map each card's done-criterion items to what the run will show.
2. Commands (build, flash, a test on hardware): run them once, in the background when long, and keep the full output. Say in one line what is starting. Run commands that do not depend on each other at the same time, unless they share a device, a port, a build folder or data. Record command, exit code, key result.
3. Checks only a person can do (a screen on the device, hardware behavior): give the user one combined checklist for all cards in scope, grouped by card, each item an observable result taken from the card's done criterion, with the steps to get there (e.g. one flash, then the screens in order). The user's reported result is the evidence, marked as reported by the user.

## 2. Judge each card

For each card: `PASS` only when every done-criterion item is shown by the run or the user's report; otherwise `FAIL` with which item failed, or `미확인` with what was not shown. Show a compact table: 작업, 결과, 근거 (one line).

## 3. Failures

1. Find the cause: read the error and the failing item, compare with each card's 바뀔 파일 and its commit (`git log --grep <ID>`, `git show --stat`). If two cards could be the cause, say so; offer to build at the earlier commit to separate them (`git stash` is not needed: the tree is clean; use a temporary worktree, never reset the branch).
2. Show the cause and the options; the user chooses:
   - fix it now: change only the card's 바뀔 파일 and side files (conventions §6; other files need the user's yes and a card update), run the card's fast verification, get a fresh-context review (`docket:code-reviewer`, conventions §11: check each finding first, one decision), run the full test suite once on the final code (conventions §17), and commit `<ID> 고침: <요약>` after the user says yes, with a short log entry `## <ID> 고침 — YYYY-MM-DD` (한 일, 검증, 리뷰) in the same commit; then run the slow verification again for the failing cards (and for cards whose files the fix touched);
   - leave it: the card stays `검증대기` with the failure written in the log entry; or set it `막힘` with a one-sentence reason (`docket.sh card <ID> 막힘 <이유>`);
   - a new card for the fix (`/docket:plan`), when the fix is not small.
3. Never revert or rewrite earlier commits.

## 4. Record and commit

1. For each `PASS` card: `docket.sh card <ID> 완료`. The command also sets the batch line to `완료` once all its cards are `완료`, updates STATUS (`검증대기`, 다음 작업) and reports it; check its output.
2. Append to `log/YYYY-MM.md` one entry:
   ```
   ## 묶음 검증 <단계> <B1 또는 작업 범위> — YYYY-MM-DD

   - 대상: T-012, T-013, T-014
   - 검증: `<명령>` · 종료 코드 0 · <결과> · PASS (사용자 확인 항목은 "사용자 보고"로)
   - 결과: T-012 PASS, T-013 PASS (고침 커밋 뒤), T-014 미확인: <이유>
   - 확인하지 않음: <이번에 보지 못한 환경·입력과 이유, 없으면 없음>
   - 고침: T-013 고침 — <요약> (리뷰 R-1 수정)
   - 다음 작업에 영향: <없음 — 확인 범위, 또는 카드와 할 일>
   ```
3. STATUS: add one 최근 작업 row for the batch (keep the newest 5), and 막힌 것 if a card was blocked. Then mark the end: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 묶음검증 끝`.
4. List the files (card files, phase file, STATUS, log) and propose `DOC: 묶음 검증 <단계> <B1> (<작업 범위>)`. Commit only after the user says yes. Do not push. A `고침` commit was made separately in step 3.

## 5. Finish

Say which cards became `완료`, which remain `검증대기` or `막힘` and why, and the next step: `/docket:next` for the next card, or `/docket:phase-end` when every card of the phase is `완료`. Give the clear hint (conventions §14).
