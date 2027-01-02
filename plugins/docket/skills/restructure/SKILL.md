---
name: restructure
description: Run a structure review of a Docket project's code against its architecture (duplication, dependency-rule violations, unused code, document drift, oversized modules), show the findings, turn the ones the user picks into cleanup (정리) task cards, and record the rest with reasons in the structure debt list plan/debt.md. Never changes code itself. Use when /docket:next or /docket:phase-end recommends it, every few tasks, when the code reviewer flags the same structural problem twice, or when the user says "구조 점검", "중복 정리", "리팩터링 계획", "/docket:restructure".
argument-hint: "[범위: 전체 또는 폴더 (선택)]"
---

# Docket restructure

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §6 (tasks), §11 (reviews) and §13 (structure upkeep). Templates: `../../templates/docs/plan/debt.md`, `../../templates/docs/plan/phase.md`.

This skill plans cleanup; it never edits code. Cleanup is done later by `/docket:next`, one card at a time, so each change has its own review, commit and log entry.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`. If a task is `진행`, say that the review will see unfinished code and recommend finishing or committing it first; continue only if the user says so.
3. If there is no code yet, or no `spec/architecture.md`, say there is nothing to check against yet and stop.

## 1. Scope

1. Find the last structure review: the newest log entry titled `## 구조 점검 — YYYY-MM-DD` (Grep `docs/log/`), and the commit it names.
2. Default scope: the whole source tree from the architecture's 디렉터리 구조. If the repository is large (more than about 150 source files) and there was an earlier review, use the areas changed since that commit (`git diff --stat <commit>..HEAD`) plus every location in `plan/debt.md`. The argument can narrow the scope to folders.
3. Collect for the reviewer: the architecture and component spec paths, `plan/debt.md` (if it exists), earlier `[구조]` findings (Grep `\[구조\]` in `docs/log/`), findings deferred earlier with reasons, and the current `HEAD` commit.
4. Debt paid by finished cleanup: if a debt row says `→ T-NNN` and that card is `완료`, note it; the row is removed in step 4.

5. Mark the start: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 구조점검 시작` (conventions §6, special jobs; add the folders as the target when the argument narrowed the scope).

## 2. Review

Run the Docket structure reviewer agent (`docket:structure-reviewer`) in a fresh context with the scope and the inputs above. If it is not available, say so, mark the end (`sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 구조점검 끝`) and stop; do not review structure in this session (conventions §11).

Show the report as it is (기존 부채, 지적, 요약). Then, for each finding, ask the user to choose, with your recommendation first:

- **정리 작업:** becomes a cleanup card now.
- **부채:** goes to `plan/debt.md`. Needs a real reason and a time to pay (a phase or a task). "나중에" alone is not a reason.
- **기능 보완:** the code falls short of a confirmed spec (`[스펙 미달]`, or any fix that changes behavior): a `기능` card written with the `plan` rules (근거 the spec section and the finding), not a cleanup card.
- **문서 개정:** the code is right and the document is behind (`[문서]` findings): a line in `고칠 문서` in STATUS (conventions §9), then `/docket:revise 고칠 문서`. Since the code is right, it is usually `다음 개정 때`; write `<ID> 전에: …` only when a coming card would be built wrong from the old text.
- **지적 아님:** the user disagrees; record the reason in the log entry so the next review shows it as `보류됨`.

Never offer 정리 작업 for a fix that changes behavior. Ask in one message listing all findings; accept answers such as "R-1, R-2는 정리, 나머지는 부채". If the user gives no reason for 부채, ask once.

## 3. Cleanup cards

For each finding chosen as 기능 보완, write a `기능` card the same way the `plan` skill does, placed like the cleanup cards below.

For each finding chosen as 정리 작업, write a card following the `plan` skill's card rules and conventions §6, with:

- `종류: 정리`; `목표`: the structural result in one sentence (no behavior change);
- `근거`: the finding (`구조 점검 YYYY-MM-DD R-n`), and the architecture rule or spec section it restores;
- `완료 기준`: an observable structural result (e.g. "`todos.py`에 `storage` import 없음 — `grep -n "import" src/todo/todos.py`") **and** "동작 변화 없음: 정리 전후 같은 테스트 명령이 통과" with the exact command from `tech-stack.md`;
- `검증 방법`: the test command before and after, and the grep/command for the structural result;
- `바뀔 파일`: the locations in the finding; `읽을 것`: the architecture section and the specs of the modules touched;
- `바뀔 것 같은 문서`: none, a spec, or the architecture (+ ADR) when the structure itself changes;
- `크기`: from the finding; split an `L` only when it holds results that are checked separately or does not fit one session (conventions §6).

Extra cards, before the cleanup card when needed:

- If the reviewer said "동작 고정 테스트 먼저", add a card that adds tests pinning current behavior (`종류: 정리`, done criterion: the new tests pass on the current code) and make it the cleanup card's `선행 작업`.
- If the fix changes the structure the architecture describes (module boundaries, dependency rules), the cleanup card's `선행 작업` includes an ADR via `/docket:decide` and an architecture revision via `/docket:revise`; say so in the card.

Where the cards go: the phase that was reviewed is the open phase STATUS `단계` names, or the track the user or `phase-end` named (ask when several are open and it is not clear).

Each card is a card file with a list line (conventions §6).

- That phase is not closed yet (its phase file is not under `archive/`), also when all its cards are `완료`: the cards always go into this phase (conventions §13), never into a later one, even if a draft of the next phase file exists. Write the card files into `plan/phase-N/` and add their list lines to the end of `## 작업` in `plan/phase-N.md`; when other cards are still `대기`, ask where in the order (by default before the next feature task that touches the same files). Where the phase's 완료 기준 or its row in `plan/roadmap.md` names the number of cards, correct it. Update `선행 작업` in the card files of later cards that must wait for the cleanup.
- Between phases (the last phase was already closed, and the next has no phase file or only a `상태: 초안` one): a closed phase is not opened again. Tell the user, in the message that lists the findings, that the cards go into the next phase for this reason. Write the card files into `plan/phase-(N+1)/` and their list lines into `plan/phase-(N+1).md` under `## 구조 점검 작업 (YYYY-MM-DD)` (cleanup and 기능 보완 cards alike); create that file from the phase template as `상태: 초안` if missing (`/docket:plan` completes it).

Number cards per conventions §3 (search all of `docs/` including `archive/`). Bump the phase file's revision with a history row (이유 `구조 점검 YYYY-MM-DD`).

## 4. Debt list

1. If `plan/debt.md` does not exist and there is at least one 부채, create it from the template (with `근거` linking the architecture).
2. Add one row per 부채 finding: `R-n (YYYY-MM-DD 점검)`, 문제, 위치 (`file:line`), 영향, 갚을 시점, 보류 이유.
3. For a debt row that became a cleanup card now, write `→ T-NNN` in 갚을 시점. Remove rows the reviewer reported as 갚음 or whose `→ T-NNN` card is `완료`; list the removed rows in the log entry.
4. Bump the revision and add a history row (이유 `구조 점검 YYYY-MM-DD`). Add `plan/debt.md` to the docs map `docs/README.md` if missing.

## 5. Records and commit

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` and fix what it reports in the files you changed (card fields, links, IDs). If it cannot run, check the cards by hand.
2. Append to `log/YYYY-MM.md` an entry `## 구조 점검 — YYYY-MM-DD` with: 범위 (whole or changed areas, base commit, current `HEAD`), 결과 (R-n with severity and tag), 정리 작업 (R-n → T-NNN, every new card ID, the added test cards too; `/docket:phase-end` reads them), 기능 보완 (R-n → T-NNN), 부채 (R-n → debt.md), 문서 개정 (R-n → `/docket:revise`), 지적 아님 (R-n with the user's reason), 갚은 부채, and the two lines that `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" time 구조점검` prints (걸린 시간, 시간 나눔; leave them out if it cannot tell the time). `/docket:next` counts tasks since this entry.
3. Update `docs/STATUS.md`: `고칠 문서` (the 문서 개정 findings), 최근 결정 (one line), 다음 작업 (the first new card when no other card of the phase is `대기`; otherwise a new card only if the user agreed that it comes first; `phase-N 작업 끝 → /docket:phase-end` when all cards were `완료` and the review made none; between phases it stays `/docket:plan` (단계 N+1), since a draft phase is not started), 위험 if a `차단` or `높음` finding became debt. Then mark the end: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job 구조점검 끝`.
4. Show the files and propose the commit `DOC: 구조 점검 (정리 T-NNN…, 부채 n건)` with exactly those files. Commit only after the user says yes. Do not push.
5. Tell the user the next step: `/docket:next` (the next card, which may be a cleanup card; when these are the last cards of the phase, add that `/docket:phase-end` closes it after them), `/docket:phase-end` when the phase has no card left, `/docket:plan` between phases, `/docket:revise 고칠 문서` for 문서 개정 findings, or `/docket:decide` if a cleanup needs an ADR first. In a `단계 이어서` phase, say that `/docket:next` also does and commits the new cards without asking (`하나만` for one at a time).
