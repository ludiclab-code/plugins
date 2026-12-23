---
name: decide
description: Record a big decision of a Docket project as an ADR. Lays out the background from the project documents, compares at least two alternatives, recommends one, lets the user choose, writes docs/decisions/NNNN-<title>.md and updates the ADR index; replaces an earlier ADR instead of editing it. Use any time a hard-to-reverse choice comes up, or when the user says "결정 기록", "ADR 작성", "이걸로 정하자", "/docket:decide".
argument-hint: "[정할 것 (선택)]"
---

# Docket decide

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Its rules apply throughout. Templates: `../../templates/docs/decisions/adr.md`, `../../templates/docs/decisions/README.md`.

This skill is also the procedure other Docket skills follow when they write an ADR (`tech-stack`, `spec`). When called from another skill's flow, skip step 0.1-0.2 and the separate commit in step 4; the calling skill commits.

## 0. Readiness check

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Resolve `paths.decisions` (default `docs/decisions/`). Read `docs/STATUS.md` and the ADR index `decisions/README.md`.
3. If a task is `진행` in STATUS and this decision changes an approved document or goes against an ADR, conventions §9 applies: the task should be `막힘` first. Say so and ask whether to set it to `막힘` before continuing.

## 1. Frame the decision

1. Take the topic from the argument or ask: "어떤 것을 정하려고 하나요?" One question.
2. Decide whether it is big enough for an ADR: hard to reverse, shapes the structure, adds a dependency or external service, or changes an approved decision. If it is small (easy to reverse, local to one task), say so and recommend recording it as `D-NNN` in the document it changes and in the log instead; ask which the user wants.
3. Find related ADRs in the index (and open only those). If an adopted ADR already covers this topic, this is a replacement: say which ADR and that it will become `대체됨`.
4. Read only the documents that bear on the decision (the PRD's REQ/NFR, the overview's constraints and principles, `tech-stack.md`, the architecture). Write the background in 3-6 lines: what forces the decision, which REQ/NFR/constraints apply, what is uncertain.

## 2. Alternatives and recommendation

1. List at least two real alternatives (for a dependency, include "표준 라이브러리만 사용" or "직접 구현" when it is a real option). For each: strengths, weaknesses, and how it fits the constraints. For libraries and services also license and maintenance status, and version.
2. Do not state facts from memory as certain. Check versions, licenses and limits where you can (installed tools, registries, official docs). What cannot be checked is marked `[가정]` with how to confirm it. If the comparison needs real research, say so and offer to write `research/<topic>.md` first.
3. Recommend one, with the reason tied to the documents (which REQ/NFR/constraint decides it), and the cost the project accepts.
4. Show the comparison table and recommendation and ask the user to choose. Only the user's explicit choice counts. The user may also choose to leave it as `제안` (not decided yet); then record an open `Q-NNN` that points to the ADR.

## 3. Write the ADR

1. Number: highest ADR number found in `decisions/` and `archive/decisions/` + 1, four digits. File `decisions/NNNN-<kebab-case-english-title>.md`; cite it as `ADR-NNNN`.
2. Fill the template: title in Korean, `상태: 채택` (or `제안`), date, 관련 (REQ/NFR, documents, the ADR it replaces), 배경, 결정, 대안과 버린 이유 table, 결과 (좋아지는 것, 감수하는 것, 바뀌는 문서와 작업). Remove the template's guidance line. No `{{` placeholder may remain.
3. Index: add a row to `decisions/README.md` for an adopted ADR. Do not list `제안` ADRs as adopted; mention them in STATUS 미정 사항 instead.
4. An ADR that was never committed (`git log --oneline -- <file>` prints nothing) is not replaced: rewrite it under its number (conventions §4).
5. Replacement of a committed ADR: in the old ADR change only the status line to `대체됨 → ADR-NNNN` (an ADR is never otherwise edited), and remove its row from the index. It moves to `archive/decisions/` at the end of the phase, not now.
6. Follow-through: list the documents and task cards the decision affects (from 결과). Do not edit approved documents here; add the ones that need a change to `고칠 문서` in STATUS (conventions §9) and tell the user which they are (or, when called from `tech-stack`/`spec`, let that skill update its own document).

## 4. Finish

1. Update `docs/STATUS.md` 최근 결정: `YYYY-MM-DD: <한 줄> ([ADR-NNNN](decisions/NNNN-....md))`.
2. List the files changed and propose the commit `DOC: ADR-NNNN <제목>` with exactly those files. Commit only after the user says yes. Do not push.
3. Name any document that now needs `/docket:revise 고칠 문서`.
