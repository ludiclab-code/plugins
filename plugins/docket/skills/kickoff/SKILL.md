---
name: kickoff
description: Start a new project the Docket way. Interview the user (draft first, hard choices one at a time) to write the project overview, then create CLAUDE.md, docs/ skeleton, STATUS and docs/.docket.json. Use when the user says "새 프로젝트를 시작할 거야", "새 프로젝트 시작", "프로젝트 착수", "kickoff", or asks to begin a project from scratch with Docket.
argument-hint: "[프로젝트 한 줄 설명 (선택)]"
---

# Docket kickoff

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Its rules apply throughout. Templates are in `../../templates/`.

## 0. Readiness check

1. If `docs/.docket.json` (or the older `docs/.ld.json`) already exists, this project has been started. Say so in one line, show the stage from `docs/STATUS.md`, and stop.
2. If `docs/overview.md` exists with `상태: 초안` and there is no `docs/.docket.json`, an earlier interview was cut off. Say so, show which sections are filled, and resume at the first section that still holds a `{{...}}` placeholder. Do not ask again what is already answered.
3. Check that the current folder is a git repository (`git rev-parse --show-toplevel`). If not, ask whether to run `git init` here. Do not run it without a yes. If the user declines, stop: Docket needs git.
4. Look for existing source code (anything besides docs, config and dotfiles). If there is real code, say that `/docket:adopt` fits an existing project better, and ask whether to continue with kickoff anyway.

## 1. Interview

Follow the interview rules in conventions §15. Ask item 1 alone and wait for the answer. Then draft the other items from what you know and show them in batches, asking only what to change. Ask 범위 밖 (5) and 절대 원칙 (7) one at a time: they are hard to reverse.

New IDs (`REQ-`, `NFR-`, `D-`, `Q-`, `A-`, ADR numbers) follow conventions §3: unique across the project, next number = highest found anywhere under `docs/` + 1. Search before you add one.

- Keep the number of big open-ended questions to the items below. Anything else that comes up becomes a `Q-`.
- Do not ask about technology choices (language, framework, database). Only record technologies the user says are already fixed, as constraints. The rest is decided in the tech-stack stage.

Items, in order:

1. 한 줄 정의 — first message, exactly: "시작하려고 하는 프로젝트에 대해 간략히 정의해주세요." If the skill was called with an argument, show it and ask the user to confirm or refine it instead.
2. 해결하려는 문제 — what is inconvenient or missing today.
3. 대상 사용자와 사용 상황 — who, where, when.
4. 핵심 기능 — propose 3-7 candidates based on the answers so far; let the user pick, cut, add.
5. 범위 밖 — what this project will not do (at least for now).
6. 제약 — platform, deadline, team size, budget, technologies already fixed.
7. 절대 원칙 — what must never be broken (security, privacy, safety, data loss, legal).
8. 성공 기준 — in observable form (something a person or program can see).

Save after every answer. On the first answer, copy `../../templates/docs/overview.md` to `docs/overview.md` and fill what you know; after each later answer, update the file. Keep `상태: 초안`. This lets the interview resume if the session ends. In the same step, add the answer to the interview record `docs/interview/kickoff.md` (conventions §15).

## 2. Wrap-up and approval

1. Show the draft as a summary (conventions §15): the file link, its main points, and the open `Q-` items. Show the whole file only if the user asks.
2. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). If a Docket doc reviewer agent is available (`docket:doc-reviewer`), run it on `docs/overview.md` in a fresh context and show its findings (format in conventions §11). Let the user choose what to fix; fix only those, and record deferred findings with their reasons as `Q-`/`D-` in the overview. If no reviewer is available, say that the review was skipped.
3. Ask for explicit approval: "이 개요로 확정할까요?" Only an explicit yes given after the user has seen this draft counts. A yes sent earlier (for example several answers sent at once before you showed the draft) is not approval: show the draft and ask again. If the user wants changes, make them and ask again.

## 3. Generate

After approval:

1. `docs/overview.md`: set `상태: 확정`, `리비전: 1.0`, today's date, and fill `근거` (착수 인터뷰, date). Remove any template guidance lines. The first change-history row reads `1.0 | <date> | 처음 작성 | 착수 인터뷰`.
2. `docs/.docket.json`: copy `../../templates/docs/.docket.json` unchanged.
3. `docs/STATUS.md`: from the template. 단계: `착수 완료 → 다음은 기획(PRD)`, 진행 중: 없음, 다음 작업: `/docket:prd로 기획 문서 작성`. Fill 미정 사항 with the open `Q-` items (link to overview), 최근 결정 with the kickoff date. Remove rows and lines that do not apply yet (no tasks yet).
4. `docs/decisions/README.md`: from the template, with the example row removed (empty table).
5. `docs/README.md` (docs map): from the template. Keep only rows for documents that exist now (STATUS, overview, decisions, interview). Later skills add rows as they create documents.
6. `CLAUDE.md` at the repository root:
   - If none exists, create it from `../../templates/CLAUDE.md`: project name, one-line definition, the absolute principles from the overview. Leave 명령 and 코드 규칙 as `[미정] 기술 스택 단계에서 정함`.
   - If one exists, do not overwrite it. Show what Docket would add (a short Docket section and the absolute principles) and add it only if the user agrees.
7. Check that no `{{` placeholder remains in any file you wrote. Replace leftovers with real content or `[미정]`.

## 4. Finish

1. List the files created or changed.
2. Propose the commit `DOC: 착수 — 개요와 문서 뼈대` with exactly those files, and commit only after the user says yes. Do not push.
3. Tell the user the next step, with the clear hint (conventions §14): `/docket:prd`로 기획 문서를 만든다.
