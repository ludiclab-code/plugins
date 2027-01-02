---
name: speed
description: Make slow tests and builds of a Docket project faster - measure where the time goes, find the cause, show the ways with their effect and drawback, and write the one the user picks into the project's documents and cards. Never removes tests or weakens checks. Use only when the user asks or after /docket:next recommended it - "테스트가 너무 오래 걸려", "빌드가 느려", "시험 시간 줄이기", "빌드 최적화", "/docket:speed".
argument-hint: "[단계 번호나 시험 이름 (선택)]"
---

# Docket speed

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §6 (verification batches), §9 and §17.

The same things are checked as before, only sooner. Never propose to delete, skip or loosen a test, to lower how often a check repeats on purpose, or to test fewer environments. This skill edits documents and cards only; a change to a test tool, a script or a setting becomes a task card.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md`, `tech-stack.md` (`paths.techStack`) and the commands in `CLAUDE.md`. Run `git status --short`.
3. STATUS `진행 중` names a `문서 개정 (시험 속도)`: this skill was interrupted. Its `D-` entry (step 4.2) holds the choice: go on at step 4 with what the uncommitted changes do not show yet, and do not ask the choice again. Without that entry nothing was settled: show the ways again from step 3.
4. Anything else in `진행 중` (a task, also `막힘`, or a special job), or uncommitted changes: measure and show only (steps 1-3 without the question). Say at the start that writing waits until that work is committed, and end with: run `/docket:speed` again after the commit.

## 1. Measure

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" time [단계]` from the repository root (the phase the argument names, else the current one; the one before too when the current one has few finished cards). It gives the time by kind, the longest cards, and the test commands that cost most with how often they ran. Keep its `참고` lines: they name what was not measured and the time the PC slept.
2. Look inside the slowest command, by reading first: the package scripts, the test settings, the scripts it calls. Separate the preparation (build, server, data, flashing) from the tests themselves. Use timings already printed in logs.
3. Say what could not be measured: no times on the cards, no transcripts on this PC, a test command that is not in the command table of `tech-stack.md`, or no timing for a part. When the numbers are not enough to tell the cause, name the one command you want to run, what it will show and about how long it takes, and ask before running it: always when there is no record of earlier runs, or when it touches a device or an outside service. With a record that says it takes under a minute, run it without asking. Without a run, mark the cause `[가정]`.

## 2. Cause

Name each cause with its place (`file:line`) and its share of the time, measured or `[가정]`. Look for: the same preparation repeated in every run; everything run when one part changed; tests in a row that could run together; one check that takes most of the time; a fixed wait; the same command repeated many times within one task (is it a slow search for an error?); a PC that went to sleep. When the time is mostly not in tests or builds, say so and stop; do not look for something to speed up.

## 3. Ways

Show the ways that fit the causes found, each with the effect (minutes per run or per task, from step 1), the drawback, and what would change. Put your recommendation first. Leave out the ways that do not fit and do not list them.

| Way | Fits when | Mind |
| --- | --- | --- |
| Quick command that reuses the preparation (build, server) | preparation is a large part of a run | needs a check that it was made from the current code; used while working only |
| Choose the tests that match the change (name, file, tag) | the tool can choose, the whole run is long | what to run for which folder must be written down |
| Run more at once | tests are independent, CPU and memory are free | never for tests that share one device, port, database or folder |
| Take one long check out of the quick run | one check takes most of the time | it always stays in the full run before the commit |
| Keep the PC awake during long runs | sleep showed in the record | the user changes the setting; say where |
| Leave the full run to the batch verification (conventions §6) | the full run stays long after the other ways | an error shows up later and may come from several cards; only when the user picks it |
| Change the test tool or its settings | the tool cannot do one of the above, or the preparation itself is slow | becomes a task card (step 4.4) |

Ask once, for all of them: "어느 방법으로 할까요?" with the recommended set as the first choice. Nothing is changed before the answer. When the user picks none, change nothing and stop.

## 4. Write down the choice

1. Try a chosen command before writing it: run it once as it will be written, and a second time when it claims to reuse something. A command that does not work, or that the tool does not offer yet, is not written down: it becomes a card (item 4).
2. Follow `../revise/SKILL.md` from its step 1.2, as one revision: target of the start mark `시험 속도`, the reason a new `D-NNN`. Right after the mark, as the first edit, write the `D-` entry with every way the user picked. Items 3 and 4 belong to the same edits. The question in item 5 replaces the questions of `revise`; its step 5 (STATUS, log entry, end mark) comes after the yes and before the commit. A new command alone is no reason for `다시 볼 것` on a card; mark one only when its 검증 방법 no longer holds. What goes where:
   - `tech-stack.md`, command table: the quick command in the row `시험 일부` (a second one in a row whose name also holds `일부`), the full run in the row `테스트`. Keep these words, and `일부` outside parentheses: `docket.sh time` recognizes the commands by them. A quick command that differs from the full one only by an option is still counted as a full run there when no test is named; tell the user so. Under the table, the note `- 빠른 시험:` with what is reused, how to see that it was made from the current code and what to do when it was not, which tests belong to which change, and how many may run together.
   - `CLAUDE.md`, 명령: the same commands and the check in one line. Change a line under 검증 범위 only when it contradicts the choice.
   - The `D-` entry in `tech-stack.md`: the decision, with the measured times.
3. Full run left to the batch: for every `대기` card of the open phase and of open tracks, the full run moves from `검증 방법` to `느린 검증` (the quick command stays in `검증 방법`), and batch lines are added. Show this list with the document changes. Write them by the rules of `../plan/SKILL.md` (batches in step 2, a changed card in step 4). Cards that are not `대기` stay as they are. Add `- 전체 시험: 묶음 검증에서 (D-NNN)` under the table: cards written later follow it (conventions §6). Without an open phase this line is all there is to write.
4. Change to the tool: a card by the rules of `../plan/SKILL.md` (step 2), with the measured time and the wanted one in 완료 기준, and "같은 시험이 모두 돈다". It goes into the phase STATUS names, before the cards that would gain from it unless the user wants it elsewhere; when it is now the first `대기` card, 다음 작업 in STATUS names it. Without an open phase it becomes a row in `plan/backlog.md` (conventions §6).
5. Show the change per document, the list of files, and ask once: "이대로 개정해 커밋할까요?" Only after the yes, commit `DOC: 시험 속도 (D-NNN)` with exactly these files. Do not push.

## 5. Finish

Say in a few lines what `/docket:next` does from now on (the quick command while working, the full run from a fresh preparation before the commit, or where it was moved), what stays slow and why, and what the user has to set themselves. Next step: `/docket:next`, with the clear hint (conventions §14).
