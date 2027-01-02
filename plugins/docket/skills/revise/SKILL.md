---
name: revise
description: Revise an approved document of a Docket project (PRD, tech stack, architecture, spec, plan, review guide, overview) with user approval - bump the revision, add a history row with the reason ID, archive old history rows, find the task cards and documents the change affects and mark them, and commit as DOC. Use when a confirmed document must change, after /docket:decide replaced an ADR, when /docket:next stopped as blocked, or when the user says "문서 고쳐줘", "스펙 개정", "/docket:revise".
argument-hint: "[문서와 바꿀 내용, 막힌 작업 ID, 또는 고칠 문서 (선택)]"
---

# Docket revise

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §4 (revisions), §9 (when documents change) and §10 (approval).

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`. When `진행 중` names `문서 개정 (시험 속도)`, that revision belongs to `/docket:speed`: read `../speed/SKILL.md` and follow it from its step 0.3 instead. Note a task in `진행` or `막힘`: a revision that unblocks it is expected; a revision that changes what a `진행` task is doing needs the user's explicit yes.
3. `git status --short`: if there are uncommitted changes outside the documents to revise (e.g. a task in progress), say so. The `DOC:` commit will contain only this revision's files; do not touch or discard the other changes.

4. Called from `prd`, `tech-stack` or `spec` (their document is already `확정`): follow steps 0-5 here with the user's request; the calling skill adds only what is special to its document. These rules hold:
   - From `tech-stack` and `spec`: a choice that needs an ADR is settled with the user, and its ADR is written with the procedure in `../decide/SKILL.md` (steps 1-3) after the start mark of step 1.5 and before the document is edited. The ADR and its index row are files of this revision: same approval, same `DOC:` commit.
   - The user's choices go into a new section of that stage's interview record (`docs/interview/<stage>.md`, conventions §15), in the same commit.
   - STATUS keeps its 단계 and 다음 작업.

## 1. What changes and why

1. Take the request from the argument, the user, the list `## 고칠 문서` in STATUS (conventions §9), or the reason a task is `막힘`. Ask if unclear: which document, what change, why.
   - Argument `고칠 문서`, or no argument while that list has lines: settle the whole list in this run, unless the user named only some lines. Do not offer a smaller selection.
     - Show the lines in two groups: 작업 전에 꼭 (`<ID> 전에`) and 나중에.
     - Lines that need a choice first: ask all the choices together, once, each with a recommendation and its effect. "그대로 두기" settles a line too: record it as a `D-` and remove the line.
     - Leave a line only when it cannot be settled now (it waits for a measurement or for a card that is not built yet), it needs an ADR (`/docket:decide`), or the user says to leave it.
     - A line that is a question and not a revision moves to `미정 사항` as a `Q-` if the user does not answer it now.
     - One approval covers all the changes. Put a +1.0 change in its own commit after the others, in the same run.
   - A task ID: that card's `막힘` reason (or its `다시 볼 것`) is the request.
   - An older STATUS may keep such lines under another heading that names `/docket:revise` (e.g. `## 후속 작업 (…)`). Use them the same way, and in this commit move the document lines under `## 고칠 문서` in the standard form. Lines that are not document changes stay where they are.
2. Every revision has a reason ID: a task (`T-`), decision (`ADR-`, `D-`), feedback (`FB-`), assumption checked (`A-`) or question answered (`Q-`). If there is none yet, record a `D-NNN` (small decision) with the user's reason, numbered per conventions §3.
3. Classify:
   - typo or wording only: fix it, no revision, no history row; still show the change;
   - content change: +0.1;
   - scope or structure change (requirements added or removed, dependency rules, data model, phase goals): +1.0, and the doc reviewer runs before approval;
   - against an adopted ADR: not here. Write a new ADR first with `/docket:decide`, then revise (called from `tech-stack` or `spec`: step 0.4).
4. Read only what you need: the sections to change, and what cites them.

5. Mark the start before the first edit: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 문서개정 시작 "<대상>"` (conventions §6, special jobs). The target is `<ID> 전` when called from `next`, `고칠 문서` for the list, else the document or task (`spec/storage.md`, `T-012`). Keep the lines of `고칠 문서` as they are until step 5: the list empties with the approval, not with the draft.

## 2. Draft the change

1. Edit the document(s). When one decision changes several documents (e.g. an ADR replacement touching tech stack, architecture, a spec and the review guide), revise them together in this one run, each with its own revision bump and history row naming the same reason ID.
2. Keep `근거` lines current (e.g. cite the new ADR instead of the replaced one).
3. When a document's text is done, run once for it, from the repository root: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" rev <문서> '<바뀐 내용>' '<이유 ID>'`, with `--major` for a +1.0 change (conventions §4). It bumps the header, adds the history row and moves old rows to the archive changelog. Do not make these edits yourself, except when it cannot run (exit code 127). One bump per document per revision run: a later correction in the same run uses the same reason ID, and the command joins it to the row.
4. Specs hold the current what and how; the why goes to the ADR or `D-` entry, not into the spec.

## 3. Impact

1. Find what relied on the changed parts: Grep the changed IDs and section names (`REQ-004`, `spec/storage.md §저장`, the replaced ADR) in `plan/`, other specs, `review-guide.md`, `checklist.md`, `CLAUDE.md`.
2. Task cards: for each `대기` or `막힘` card whose 근거, 읽을 것, 완료 기준 or 바뀔 파일 depend on the change, add the line `- 다시 볼 것: <무엇이 바뀌었나> (DOC YYYY-MM-DD)` under the fields of its card file (`plan/phase-N/<ID>.md`, conventions §6). The phase file's list line does not change. Do not rewrite cards here; `/docket:plan <ID>` or the next `/docket:next` re-checks them. `완료` cards are not changed; if finished code no longer matches the revised document, say so and propose a new card (via `/docket:plan`).
3. Other documents that now contradict the change and were not part of the request: list them and ask whether to include them in this revision.

## 4. Review and approval

1. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). For a +1.0 revision, or when the user asks, run the Docket doc reviewer agent (`docket:doc-reviewer`) in a fresh context with the changed documents, stage `개정`, the diff, and earlier deferred findings. Show the findings; the user chooses what to fix; deferred findings get a reason (recorded as `Q-`/`D-` in the document). If no reviewer is available, say so.
2. Show the change (a short diff summary per document: sections, old → new), the revision bumps, and the impact list.
3. Ask: "이대로 개정할까요?" Only an explicit yes given after the user has seen the change counts. A document stays `확정` after an approved revision; without approval, revert your edits or leave them uncommitted as the user chooses, and when the user drops the revision run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 문서개정 끝`.

## 5. Finish

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` and fix what it reports in the changed documents (placeholders, links including the new archive/changelog link, headers). If it cannot run, check those by hand.
2. Update `docs/STATUS.md`: remove the settled lines from `고칠 문서`, put the remaining ones in the form of conventions §9 (is it really `<ID> 전에`?), 최근 결정 (one line with the reason ID), 미정 사항 (questions answered or opened). For a content change run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" time 문서개정` and keep its two lines for the log entry (if it cannot tell the time, leave them out). Then mark the end: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 문서개정 끝`. For a content change also append to `log/YYYY-MM.md` a short entry `## 문서 개정 — YYYY-MM-DD`: `- 고친 것:` (one line per document, old → new revision), `- 이유:` (the reason IDs), `- 계기:` (`T-014 전`, `고칠 문서`, or `사용자 요청`), `- 남긴 것:` (lines left and why, or `없음`), and the two time lines.
3. List the files and propose the commit `DOC: <요약> (<이유 ID>)` with exactly the revision's files (STATUS and the log entry included). When the revision is for a `막힘` task, the uncommitted marks of that block (`상태` in the card file, its list line in the phase file, STATUS) go into this commit too, since they share files with the revision; the task's code and tests stay out. Commit only after the user says yes. Do not push.
4. If a `막힘` task is now unblocked, say so. Only if the user wants to resume it now, and after the commit, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> 진행` (card file, list line and STATUS together; these edits belong to the task's commit); otherwise leave it for `/docket:next`.
5. Tell the user what comes next: resume the blocked task with `/docket:next`, re-check marked cards with `/docket:plan <ID>`, or nothing. If lines are left in `고칠 문서`, list each with why it was left and when it is due, and say plainly whether any of them stops the next card (`다음 작업을 막는 것은 없습니다` when none does).
