---
name: feedback
description: Record feedback on a Docket project (from using it, testing, or other people) as feedback/FB-NNN, propose how to handle it (new task card, ADR, document revision, or defer with a reason), carry out the chosen handling, and commit as DOC. Use when the user shares an opinion, a problem found in use, or a request, or says "피드백", "써 보니", "이거 불편해", "/docket:feedback".
argument-hint: "[피드백 내용 (선택)]"
---

# Docket feedback

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Template: `../../templates/docs/feedback/item.md`.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`. Feedback is recorded at any time; if a task is `진행`, the feedback does not change that task unless the user says so.

## 1. Record

1. Take the feedback from the argument or ask for it, plus its source (who, where: own use, a test, another person) if not obvious. One question at a time.
2. Restate it in one or two sentences and confirm you understood it. Keep the user's words in 내용; do not soften or expand them.
3. Find what it relates to: Grep the REQs, spec sections and tasks it touches. Check earlier feedback (`feedback/`, `archive/feedback/`) for the same point; if one exists, link it and say so.
4. Write `feedback/FB-NNN-<kebab-case-english-title>.md` from the template (`상태: 열림`, date, 출처, 관련, 내용). Number per conventions §3 (search `docs/` including `archive/`).

## 2. Propose handling

Propose one of these, with your recommendation first and one line on the effect of each:

- **작업:** the code should change within the current requirements and design (a bug, a missed case, a wording fix). → a task card.
- **문서 개정:** a requirement, acceptance criterion or spec detail should change. → `revise` first, then a task if code must follow.
- **ADR:** a decision should change (technology, structure, a principle-level rule). → `decide` first.
- **보류:** not now. Needs a real reason (e.g. out of the release scope, conflicts with a principle, waits for a measurement). "나중에" alone is not a reason. When it is work to do in a later phase, it also gets a backlog row (step 3).

If it contradicts an absolute principle in the overview or `CLAUDE.md`, say so first; that change needs an ADR and a revised overview, not a task.

## 3. Carry it out

- **작업:** write a card file in the current phase's card folder `plan/phase-N/<ID>.md` and its list line in `plan/phase-N.md` (or the next phase's if the user wants it later, or a row in `plan/backlog.md` instead of a card if that phase has no file yet, conventions §6) following the card rules in conventions §6 and the `plan` skill: all fields, 근거 including `FB-NNN`, observable done criterion, 바뀔 파일, 읽을 것. Small fixes may use the short card (상태, 목표, 완료 기준, 바뀔 파일). When a card is added, bump the phase file's revision with a history row (이유 `FB-NNN`). Ask where it goes in the order.
- **문서 개정 / ADR:** do not edit approved documents here. Tell the user to run `/docket:revise` or `/docket:decide` next (they will cite `FB-NNN`), add a document change to `고칠 문서` in STATUS (conventions §9), and leave the feedback `열림` with the planned step in 처리 방법.
- **보류:** write the reason in 처리 방법; set `상태: 처리됨`. If the work is still wanted later, add a row to `plan/backlog.md` as conventions §6 (Backlog) says (template `../../templates/docs/plan/backlog.md`, 출처 `FB-NNN`) and name it in 처리 방법. Feedback that will not be done gets no row.

Fill 처리 방법 (방법, 결과). Set `상태: 처리됨` when the handling is complete (card or backlog row added, or deferred with a reason).

## 4. Finish

1. Update `docs/STATUS.md`: 최근 결정 (one line: `FB-NNN → T-NNN`, `→ 백로그` or `→ 보류: 이유`), 다음 작업 if the new card should come next and the user agreed.
2. Add a `feedback/` row to the docs map `docs/README.md` if missing.
3. List the files and propose the commit `DOC: 피드백 FB-NNN <요약>` with exactly those files. Commit only after the user says yes. Do not push.
4. Tell the user the next step (`/docket:next`, `/docket:revise`, `/docket:decide`, or nothing).
