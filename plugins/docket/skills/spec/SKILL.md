---
name: spec
description: Design a Docket project. Writes the architecture first (components, dependency rules, data flow, directory layout, error/logging/security principles, test strategy), then component specs one at a time, each tied to the PRD's REQ/NFR IDs, records structural choices as ADRs and refines docs/review-guide.md. Use after the tech stack is approved, or when the user says "설계", "아키텍처", "스펙 작성", "/docket:spec".
argument-hint: "[구성요소 이름 (선택: 그 스펙만 쓰거나 고침)]"
---

# Docket spec

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Its rules apply throughout. Templates: `../../templates/docs/spec/architecture.md`, `../../templates/docs/spec/component.md`. ADRs are written with the procedure in `../decide/SKILL.md` (steps 1-3).

## 0. Readiness check

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Resolve paths from `.docket.json` `paths` (`spec`, `prd`, `techStack`, `decisions`, `reviewGuide`, `overview`), else the defaults (`docs/spec/`, `docs/prd.md`, `docs/tech-stack.md`, `docs/decisions/`, `docs/review-guide.md`, `docs/overview.md`). Read `docs/STATUS.md`, the PRD, `tech-stack.md`, the ADR index and `review-guide.md`. Open the overview and individual ADRs only when needed.
3. `tech-stack.md` must be `상태: 확정`. If not, follow conventions §10 (approval strictness setting, now `${user_config.approvalStrictness}`; warn and ask "그래도 진행할까요?"; `막음`: stop).
4. Where to start:
   - With a component name as argument: architecture must be `확정`; write only that component's spec (steps 3-5), or revise it as below when it is already `확정`.
   - `spec/architecture.md` missing or an unfinished draft: start or resume at step 1.
   - Architecture `검토됨`: go on at step 2.
   - Architecture `확정`: show which component specs exist and which are missing, and ask which to write next (recommend the one the first release needs first).
   - Revising a `확정` document (architecture or a component spec): the same as `/docket:revise`. Read `../revise/SKILL.md` and follow its steps 0-5 for what is asked, instead of steps 1-5 here. If a dependency rule or an ADR-backed choice changes, that is a structural change (+1.0) and needs an ADR via the decide procedure first; the ADR and its index row are files of this revision: same approval, same `DOC:` commit. The user's choices go into a new section of the interview record (conventions §15). STATUS keeps its 단계 and 다음 작업.

## 1. Architecture interview

Follow the interview rules in conventions §15: draft the items below and show them in batches, asking only what to change; ask one at a time only for structural choices that get an ADR. Save the draft to `spec/architecture.md` after every answer (copy the template on the first answer), `상태: 초안`, and add the answer to the interview record `docs/interview/spec.md` (conventions §15; component specs in step 3 use the same file). The first save also marks the stage as started in STATUS (conventions §15). Ground every proposal in the PRD (REQ/NFR), the tech stack and its ADRs, and say which ones drive it. Do not re-ask what those documents decided. Undecided points become `Q-NNN`.

New IDs follow conventions §3: unique across the project, next number = highest found anywhere under `docs/` + 1. Search before you add one.

Items, in order. Keep it to these; propose a full answer for each and let the user confirm or edit:

1. 구성요소와 책임 — propose the components (modules, layers, services) with one-line responsibilities and a mermaid diagram. Size it to the project: a small CLI may have 3-4 modules; do not invent layers the PRD does not need.
2. 의존 규칙 — who may call or import whom, and what is forbidden (e.g. only the storage module writes the data file). These are what the structure reviewer will check, so state them so they can be checked in code.
3. 데이터 흐름 — how the main data moves for each PRD scenario (one or two lines each).
4. 디렉터리 구조 — the folder tree and what each folder holds, matching the components.
5. 오류, 로깅, 보안 원칙 — derived from the overview's principles, NFRs and ADRs; how errors propagate, what is never logged.
6. 테스트 전략 — which kinds of tests live where and run with which command from `tech-stack.md`, and how each NFR with a number is verified.

A structural choice that is hard to reverse (e.g. layering style, a process or thread model, a plugin mechanism, the data format between components) is recorded as an ADR with the decide procedure, linked from the architecture.

## 2. Architecture coverage and approval

1. Build a coverage table: every REQ and NFR → the component(s) responsible. A REQ without a component, or a component without a REQ/NFR, is pointed out and resolved with the user (or recorded as `Q-`).
2. Show a summary (conventions §15): the file link, the components and dependency rules in a few lines, the coverage gaps (or that there are none), new ADRs and open `Q-` items. Show the whole draft or the full coverage table only if the user asks.
3. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). If a Docket doc reviewer agent is available (`docket:doc-reviewer`), run it on the architecture, the PRD and new ADRs in a fresh context and show its findings (conventions §11). The user chooses what to fix; record deferred findings with reasons. If none is available, say that the review was skipped.
4. An important open `Q-` blocks approval: say which one.
5. Ask: "이 아키텍처로 확정할까요?" Only an explicit yes given after the user has seen this draft counts. Then set `상태: 확정`, revision, date, `근거` (PRD, tech-stack, ADR links).

## 3. Component specs

Write one spec per component that needs one (`spec/<component-name>.md`, English kebab-case file name) from the component template, one component at a time:

1. Say which component and which REQ/NFR it serves. Propose the whole spec at once (save it to the file and show a summary, conventions §15): 목적 (with REQ/NFR IDs), 인터페이스 (functions, commands or endpoints with inputs and outputs), 데이터 모델, 동작과 예외 (normal flow, edge cases, failures), 오류 처리, 테스트 방법 (which tests confirm each behavior, tied to the REQ acceptance criteria).
2. Every behavior must be checkable; reuse the PRD's acceptance wording (exact output text, exit codes) rather than restating it differently. If the PRD and the spec would disagree, stop and ask; do not change the PRD here.
3. Ask the user to confirm or edit. Save after each answer. Then ask for this spec's approval ("이 스펙으로 확정할까요?") and set it to `확정`.
4. A trivial component may be covered by its row in the architecture instead of its own spec; say so and let the user choose.
5. Specs for components the first release does not need can wait: list them in the architecture's component table as `[미정] 해당 작업 때 작성` (conventions allow writing a spec during its task).

Keep each spec under `limits.docLines` (default 300); split by sub-area if it grows.

## 4. Review guide

Refine `review-guide.md` with what the architecture makes checkable: add the dependency rules and component boundaries to 코드 리뷰 관점 (e.g. "only `storage` writes the data file"), and to 문서 리뷰 관점 that specs must match the architecture and the REQ acceptance criteria. Keep 주요 위험 + 코드 리뷰 관점 within 10 lines; merge rather than append. Bump its revision (0.1) with a history row, and set it to `확정` together with the architecture approval if the user agrees.

## 5. Finish

1. Check that no `{{` placeholder remains in any file you wrote, and that links between documents resolve.
2. Update `docs/STATUS.md`: 단계 `설계 완료 → 다음은 개발 계획` (or, while specs are still being written, `설계 중: <남은 구성요소>`), 진행 중 `없음`, 다음 작업 `/docket:plan` (or `/docket:spec <다음 구성요소>`), 미정 사항, 최근 결정 (ADRs).
3. Add rows for `spec/architecture.md`, each spec and `interview/` to the docs map `docs/README.md` if missing.
4. List the files changed and propose the commit `DOC: 설계 — 아키텍처와 스펙 확정` (or `DOC: 스펙 <구성요소>` for a single spec) with exactly those files. Commit only after the user says yes. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14).
