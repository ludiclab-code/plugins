---
name: tech-stack
description: Choose the technology stack of a Docket project by interview. Presents candidates and a recommendation per area, compares alternatives for every new dependency, records big choices as ADRs, fills the commands in CLAUDE.md and drafts docs/review-guide.md. Use after the PRD is approved, or when the user says "기술 스택", "언어 정하기", "프레임워크 선택", "/docket:tech-stack".
argument-hint: "[고칠 분야 (선택)]"
---

# Docket tech-stack

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder). Its rules apply throughout. Templates: `../../templates/docs/tech-stack.md`, `../../templates/docs/decisions/adr.md`, `../../templates/docs/decisions/README.md`. Review guide: template `../../templates/docs/review-guide.md`, starter files per project kind in `../../templates/review-guide/`.

## 0. Readiness check

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Resolve paths from `.docket.json` `paths` (`techStack`, `prd`, `overview`, `decisions`, `reviewGuide`), else the defaults (`docs/tech-stack.md`, `docs/prd.md`, `docs/overview.md`, `docs/decisions/`, `docs/review-guide.md`). Read `docs/STATUS.md`, the overview and the PRD.
3. The PRD must be `상태: 확정`. If not, follow conventions §10 (approval strictness setting, now `${user_config.approvalStrictness}`; warn and ask "그래도 진행할까요?"; `막음`: stop).
4. If `tech-stack.md` exists as an unfinished draft, resume at the first unfilled area. If it is `검토됨`, go on at step 4. If it is `확정`, this is a revision, the same as `/docket:revise`: read `../revise/SKILL.md` and follow it (its step 0.4 names what holds for this call) for the area asked for, instead of steps 1-5 here. The Rules of step 1 (alternatives compared, versions, licenses, an ADR for a big choice) still apply to the new choice. Commands that change are updated in `CLAUDE.md` in the same revision (step 2).

## 1. Interview

Follow the interview rules in conventions §15: ask the big choices (those that get an ADR, see Rules) one at a time, each candidate with one line on its effect for this project; show the small choices together as one draft and ask only what to change. Save the draft to `tech-stack.md` after every answer (copy the template on the first answer), keeping `상태: 초안`, and add the answer to the interview record `docs/interview/tech-stack.md` (conventions §15). The first save also marks the stage as started in STATUS (conventions §15). Anything left undecided becomes a `Q-NNN` in `미정 사항`.

New IDs (`REQ-`, `NFR-`, `D-`, `Q-`, `A-`, ADR numbers) follow conventions §3: unique across the project, next number = highest found anywhere under `docs/` + 1. Search before you add one.

Ground every recommendation in the documents: the overview's constraints (platforms, deadline, team size, technologies already fixed) and principles, and the PRD's NFRs. Say which constraint or NFR drives each recommendation. Technologies the overview lists as already fixed are not asked again; record them with "이미 정해짐 (개요 제약)".

Areas, in order (skip those that do not apply, and say why):

1. 언어와 런타임
2. 프레임워크·주요 라이브러리
3. 데이터 저장 (형식, 위치, 저장 방식 — tie it to data-safety principles if any)
4. 테스트 (framework, how to run, what kinds; when the full run will be slow or needs a device, whether the choice allows what conventions §17 asks of test tools)
5. 빌드·배포·실행 방법 (packaging, target platforms, CI if wanted)
6. 개발 환경 (tools to install, formatter, linter)
7. 외부 서비스 (only if the PRD needs any; costs and rate limits)

Rules:

- **New dependency = alternatives compared.** Never settle a library, framework or external service without comparing at least two options (including "표준 라이브러리만 사용" where it is a real option): strengths, weaknesses, license, maintenance status.
- **Big choices get an ADR.** A choice is big when it is hard to reverse or shapes the structure: language, main framework, data storage, external services. For each, write `decisions/NNNN-<kebab-title>.md` from the ADR template with background, decision, alternatives table and consequences, `상태: 채택` once the user chooses. Next number = highest existing + 1. Add a row to `decisions/README.md`. If the user changes such a choice before this stage is committed, rewrite its ADR instead of replacing it (conventions §4). Link the ADR in the tech-stack table's 결정 column.
- **Small choices** (formatter, minor tools) are recorded as `D-NNN` in the table's 결정 column with a one-line reason.
- **Versions:** do not state a version from memory as fact. Check it where you can (the installed tool's `--version`, the package registry, official docs). Otherwise write the version as `[가정]` with how to confirm it.
- **Licenses:** note the license of each main dependency and flag any that conflicts with how the project will be distributed.

## 2. Commands and CLAUDE.md

After the areas are chosen, fill the `명령` table (빌드, 실행, 테스트, 시험 일부, and others as needed) in `tech-stack.md`. `시험 일부` is the quick command used while working: it runs chosen tests, and reuses a slow preparation (build, server) when the tool can; then the `빠른 시험` note under the table says how to see that what it reuses was made from the current code. Without a slow preparation, remove the note. Where the toolchain is installed, run a harmless version check to confirm each command exists; mark anything unverified as `[가정]`.

Then update the repository's `CLAUDE.md`: replace the `[미정] 기술 스택 단계에서 정함` lines under 명령 and 코드 규칙 with the chosen commands and code rules (language, style, formatter). Change nothing else in `CLAUDE.md` without asking.

## 3. Review guide draft

Draft `docs/review-guide.md` (or `paths.reviewGuide`) from the template `../../templates/docs/review-guide.md`. It tells reviewers what is risky in this project; concrete lessons go to `checklist.md` later, not here.

1. Pick the project kind. Read `../../templates/review-guide/README.md` for the list and the rule for each kind: `web-frontend`, `backend-api`, `mobile`, `embedded`, `cli-library`, `data-processing`. Ask the user which kind fits, recommending one based on the overview and PRD, with one line on why. If the project spans kinds, pick the main one and name the others.
2. Read the chosen starter file `../../templates/review-guide/<kind>.md` (and, for a project spanning kinds, the others named). Use its 주요 위험 and 코드 리뷰 관점 as the starting point. Make each line concrete for this project: name the chosen technologies, files or data, and the REQ/NFR/ADR it protects. Drop lines that do not apply; take only applying lines from secondary kinds.
3. Put the overview's absolute principles first in 주요 위험, and add to 심각도 조정 that breaking one is `차단`.
4. 문서 리뷰 관점: from the PRD's NFRs and the ADRs (e.g. a document that contradicts an ADR, commands in `CLAUDE.md` that differ from `tech-stack.md`).
5. 지적하지 않을 것: from the starter file plus the generated or vendored paths of the chosen stack.
6. Keep it short: 주요 위험 and 코드 리뷰 관점 together 5-10 lines. Fill the header's 근거 with the source documents and the starter file name. Keep `상태: 초안`; the spec stage refines it.

If no starter file matches (the user names a kind not in the list), write the sections from the overview's principles, the PRD's NFRs and the chosen stack, and say so.

## 4. Wrap-up and approval

1. Show a summary (conventions §15): links to `tech-stack.md`, the ADRs written and the review-guide draft; the choice per area in one line each; the `CLAUDE.md` changes; and the open `Q-` items. Show whole files only if the user asks.
2. Before the doc reviewer, run `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" precheck` from the repository root and pass its output to the reviewer (conventions §11). If a Docket doc reviewer agent is available (`docket:doc-reviewer`), run it on these files in a fresh context and show its findings (conventions §11). Let the user choose what to fix; record deferred findings with reasons. If none is available, say that the review was skipped.
3. An important open `Q-` blocks approval: say which one and ask the user to answer it or mark it as not blocking.
4. Ask: "이 기술 스택으로 확정할까요?" Only an explicit yes given after the user has seen this draft counts. A yes sent earlier is not approval: show the draft and ask again.

## 5. Finish

1. Set `tech-stack.md` to `상태: 확정` with revision, date and `근거` (PRD link and revision). Remove template guidance lines. Check that no `{{` placeholder remains in any file you wrote.
2. Update `docs/STATUS.md`: 단계 `기술 스택 완료 → 다음은 설계·스펙`, 진행 중 `없음`, 다음 작업 `/docket:spec`, 미정 사항, 최근 결정 (one line per ADR with its link).
3. Add rows for `tech-stack.md`, `review-guide.md` and `interview/` to the docs map `docs/README.md` if missing.
4. List the files changed and propose the commit `DOC: 기술 스택 확정` with exactly those files. Commit only after the user says yes. Do not push.
5. Tell the user the next step, with the clear hint (conventions §14): `/docket:spec`.
