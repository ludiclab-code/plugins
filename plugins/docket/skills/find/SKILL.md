---
name: find
description: Find an earlier decision, reason or history in a Docket project and answer with links to the sources - searches decisions (ADR, D-), specs, the log, commit history, the archive, and chat transcripts last. Read-only. Use when the user asks "~를 어떻게 하기로 했지?", "왜 이렇게 했지?", "언제 바뀌었지?", "/docket:find".
argument-hint: "<찾을 내용>"
---

# Docket find

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

This skill only reads. It never edits files or commits. Search; do not read whole documents when a search answers the question (conventions §5, layers 3-4).

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/.docket.json` and resolve the locations below through `paths` (conventions §2). Take the question from the argument or ask for it. Turn it into search terms: IDs if given (`REQ-004`, `T-012`, `ADR-0003`), key nouns in Korean and the English names used in code and paths.
3. Search in this order and stop once the answer is clear and current:
   1. Decisions: `decisions/README.md` (adopted ADRs), then the ADR files; `D-` entries (Grep `D-[0-9]+` with the terms across `docs/`).
   2. Specs: `spec/` (current what and how).
   3. Log: `log/` entries (what was done, verification, deferred review findings, "다음 작업에 영향").
   4. Interview records: `interview/<stage>.md` (what was asked, the reason given, candidates not taken, explanations; conventions §15). For "왜" questions about the overview, PRD, stack or plan, look here before the log.
   5. Commit history: `git log --oneline --grep <ID or term>` and, for when a line changed, `git log -S <term> --oneline -- <file>`.
   6. Archive: `archive/` (finished phase files with their card folders `archive/plan/phase-N/<ID>.md`, replaced ADRs, old history rows, processed feedback) and the `paths.records` of an adopted project (finished-task records, research, test reports).
   7. Chat transcripts, last resort and only if the above found nothing: tell the user the documents do not record it, and ask before searching local session transcripts.
4. Check that the answer is current: a newer ADR may replace an older one (`대체됨 → ADR-NNNN`), a later revision may change a spec. Follow the chain to the latest and say if it changed over time (old → new, with dates and reason IDs).
5. Answer in a few lines: the answer, then the sources as links with sections or IDs (`[ADR-0006](docs/decisions/0006-....md)`, `docs/spec/storage.md §저장`, `T-004` log entry, commit `abc1234`). Quote at most a short phrase from a source. Say how sure you are when sources disagree or only the log mentions it.
6. If nothing is recorded, say so plainly and suggest recording it (`/docket:decide` for a decision, `/docket:revise` to add it to a spec).
