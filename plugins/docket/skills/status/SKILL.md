---
name: status
description: Show where a Docket project stands - stage, task in progress or blocked, next task, phase progress, open questions and assumptions, risks, recent work - and the next thing to do. Read-only. Use when the user asks "지금 어디까지 했지?", "현황", "다음에 뭐 해?", "/docket:status".
---

# Docket status

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

This skill only reads. It never edits files or commits.

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md` and `docs/.docket.json` (paths, conventions §2). If the stage is a development phase, count the cards from their card files (conventions §6), not whole cards: Grep `^- 상태:` and `^- 다시 볼 것:` in the current phase's card folder (`plan/phase-N/*.md`), and the list lines `^- \[` of the phase file for the order and names (in an adopted project also the checklist lines `^- \[[ xX]\]`). A card body still inside the phase file (`^### `) is the old layout: report it and suggest `/docket:plan`. Named tracks in `paths.phases` (e.g. `phase-track.md`) get one line each: open / total.
3. Run `git status --short` and `git log --oneline -5`.
4. Report, compactly:
   - 단계, 진행 중 / 막힘 (with reason; a special job such as `문서 개정 (T-014 전)` or `단계 정리 (단계 4)`, conventions §6, with the command that resumes it), 다음 작업;
   - 진행 방식 and 멈출 곳 of the current phase (its phase file, conventions §18; no line means `카드마다`);
   - phase progress: `완료 n / 전체 m` (from the card files), `검증대기` cards with their batch (from the batch lines `- 묶음 B1 (…): … — 대기`), cards marked `다시 볼 것`;
   - `고칠 문서` lines (conventions §9) in two groups: 작업 전에 꼭 (`<ID> 전에`, with the card each one locks) and 나중에 (the count, and the lines in short);
   - open `Q-` and unconfirmed `[가정]` that block something (from STATUS 미정 사항), risks;
   - the last few finished tasks (from STATUS 최근 작업);
   - uncommitted changes, if any, and whether they look like a task in progress.
5. Check consistency and point out mismatches without fixing them: a list line whose state differs from its card file (the card file is the source), a card file missing from the list or the reverse; STATUS says `진행` but the card says otherwise (or the reverse); the next task's 선행 작업 neither `완료` nor `검증대기`; a batch line `완료` while one of its cards is not (or the reverse); STATUS `검증대기` not matching the card files; a recent `T-` commit whose card is neither `완료` nor `검증대기`; uncommitted changes while STATUS says nothing is in progress.
6. End with the one next step, as a command: e.g. `/docket:next` (next task; in a `단계 이어서` phase it goes on through the cards), `/docket:next T-012` (resume), `/docket:revise` (blocked on a document, or several `고칠 문서` lines to settle at once; a line that locks the next task needs no separate step, `/docket:next` revises first; `/docket:next <ID> 문서 모두` settles the whole list with it), `/docket:plan` (cards to re-check or next phase), `/docket:verify` (a batch is fully committed, or `검증대기` reached the limit), `/docket:phase-end` (all cards done), or the stage skill (`/docket:prd`, `/docket:tech-stack`, `/docket:spec`, `/docket:plan`).
