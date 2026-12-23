---
name: prd
description: Write or update the product requirements document (PRD) of a Docket project by interview, starting from usage scenarios, with an observable acceptance criterion for every requirement. Use after the overview is approved, or when the user says "기획 문서", "PRD 작성", "요구사항 정리", "/docket:prd".
argument-hint: "[고칠 부분 (선택)]"
---

# Docket prd

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Its rules apply throughout. The template is `../../templates/docs/prd.md`.

## 0. Readiness check

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Resolve paths: the PRD is at `paths.prd` in `.docket.json`, else `docs/prd.md`; the overview at `paths.overview`, else `docs/overview.md`. Read `docs/STATUS.md` and the overview. Do not read other documents unless needed.
3. The overview must be `상태: 확정`. If it is not, follow conventions §10: with the approval strictness setting (now `${user_config.approvalStrictness}`) at `경고`, warn and ask "그래도 진행할까요?"; at `막음`, stop.
4. If a PRD already exists:
   - `상태: 초안` with `{{...}}` placeholders left: an earlier interview was cut off. Show what is filled and resume at the first unfilled section.
   - `상태: 검토됨`, or a `초안` with nothing left to fill: written but not approved yet. Make the changes the user asks for and go on at step 2.
   - `상태: 확정`: this is a revision, the same as `/docket:revise`. Read `../revise/SKILL.md` and follow its steps 0-5 with the argument as the request (ask what to change if there is none), instead of steps 1-3 here. From this skill take how requirements are written (step 1: observable acceptance criteria, new IDs) and the interview record: the user's choices go into a new section of `docs/interview/prd.md` (conventions §15), in the same commit. STATUS keeps its 단계 and 다음 작업.

## 1. Interview

Follow the interview rules in conventions §15: draft the items below from the overview and show them in batches, asking only what to change; ask one at a time only for 릴리스 범위 and anything else hard to reverse. At most 3-5 big questions in total beyond the items below; anything else becomes a `Q-NNN` in `미정 사항`. Save the draft to the PRD file after every answer (copy the template on the first answer), keeping `상태: 초안`, and add the answer to the interview record `docs/interview/prd.md` (conventions §15). The first save also marks the stage as started in STATUS (conventions §15).

New IDs (`REQ-`, `NFR-`, `D-`, `Q-`, `A-`, ADR numbers) follow conventions §3: unique across the project, next number = highest found anywhere under `docs/` + 1. Search before you add one.

Base every candidate on the overview (core features, scope, constraints, principles, success criteria). Do not ask again what the overview already answers; build on it. If the user gives sketches, photos or screenshots, read the images themselves and list what does not match the overview or each other (conventions §15).

Items, in order:

1. 사용 시나리오 — propose 2-5 scenarios (who wants to do what, step by step) derived from the core features. Let the user confirm, edit, add.
2. 기능 요구 — derive `REQ-NNN` rows from the confirmed scenarios. For each, propose priority (필수 / 중요 / 있으면 좋음) and an acceptance criterion. Show them as a table and ask the user to confirm or edit in one round. Acceptance criteria must describe an observable result (what a user or program sees: output, screen, response, file, log), not "a test exists" or "it works well". If a criterion is not observable, rewrite it and say so.
3. 비기능 요구 — propose `NFR-NNN` rows from the constraints, principles and success criteria (performance, data safety, compatibility, security, accessibility as relevant), with numbers where possible. Mark a number the user is unsure of as `[가정]` with how to confirm it.
4. 화면과 흐름 — a short outline of the main screens, commands or flows. For a CLI, the command list and their forms; for an app, the screens. Keep it brief; details belong to the spec stage.
5. 릴리스 범위 — propose which REQs are in the first release (all 필수 ones by default) and which come later.
6. 성공 지표 — start from the overview's success criteria; add how each will be measured.

Every core feature in the overview must map to at least one REQ, and every overview principle to at least one REQ or NFR. If something does not map, point it out and ask.

Open questions from the overview that this PRD answers: mark them answered in the overview's `미정 사항` (e.g. `Q-002 → 답: REQ-004`) without bumping its revision beyond a minor step, and record that in the overview's change history.

## 2. Wrap-up and approval

1. Show a summary (conventions §15): the file link, the REQ/NFR count, the scenario→REQ mapping, and open `Q-` items. Show the whole PRD only if the user asks.
2. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). If a Docket doc reviewer agent is available (`docket:doc-reviewer`), run it on the PRD and the overview in a fresh context and show its findings (conventions §11). Let the user choose what to fix; fix only those; record deferred findings with reasons as `Q-`/`D-`. If no reviewer is available, say that the review was skipped.
3. An important open `Q-` blocks approval (conventions §10): say which one and ask the user to answer it or mark it as not blocking.
4. Ask: "이 기획으로 확정할까요?" Only an explicit yes given after the user has seen this draft counts. A yes sent earlier is not approval: show the draft and ask again.

## 3. Finish

1. Set `상태: 확정`, revision, today's date, `근거` (overview link and revision). Remove template guidance lines. Check that no `{{` placeholder remains; replace leftovers with content or `[미정]`.
2. Update `docs/STATUS.md`: 단계 `기획 완료 → 다음은 기술 스택`, 진행 중 `없음`, 다음 작업 `/docket:tech-stack`, 미정 사항 (open `Q-` with links), 최근 결정 (one line with the date).
3. Add rows for the PRD and `interview/` to the docs map `docs/README.md` if missing.
4. List the files changed and propose the commit `DOC: 기획 — PRD 확정` with exactly those files. Commit only after the user says yes. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/docket:tech-stack`.
