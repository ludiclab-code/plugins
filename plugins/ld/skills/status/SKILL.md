---
name: status
description: Show where an LD project stands - stage, task in progress or blocked, next task, phase progress, open questions and assumptions, risks, recent work - and the next thing to do. Read-only. Use when the user asks "지금 어디까지 했지?", "현황", "다음에 뭐 해?", "/ld:status".
---

# LD status

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

This skill only reads. It never edits files or commits.

1. If `docs/.ld.json` does not exist, say only: "이 저장소는 LD를 쓰지 않습니다. `/ld:kickoff` 또는 `/ld:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md` and `docs/.ld.json` (paths, conventions §2). If the stage is a development phase, also read the current phase file's card headers and their `상태` lines only (Grep `^### ` and `^- 상태:`; in an adopted project also the checklist lines `^- \[[ xX]\]`), not whole cards. Named tracks in `paths.phases` (e.g. `phase-track.md`) get one line each: open / total.
3. Run `git status --short` and `git log --oneline -5`.
4. Report, compactly:
   - 단계, 진행 중 / 막힘 (with reason), 다음 작업;
   - phase progress: `완료 n / 전체 m`, cards marked `다시 볼 것`;
   - open `Q-` and unconfirmed `[가정]` that block something (from STATUS 미정 사항), risks;
   - the last few finished tasks (from STATUS 최근 작업);
   - uncommitted changes, if any, and whether they look like a task in progress.
5. Check consistency and point out mismatches without fixing them: STATUS says `진행` but the card says otherwise (or the reverse); the next task's 선행 작업 not `완료`; a recent `T-` commit whose card is not `완료`; uncommitted changes while STATUS says nothing is in progress.
6. End with the one next step, as a command: e.g. `/ld:next` (next task), `/ld:next T-012` (resume), `/ld:revise` (blocked on a document), `/ld:plan` (cards to re-check or next phase), `/ld:phase-end` (all cards done), or the stage skill (`/ld:prd`, `/ld:tech-stack`, `/ld:spec`, `/ld:plan`).
