# Docket conventions

Every Docket skill and agent follows these rules. Skills point here instead of repeating them. If a skill and this file disagree, this file wins; report the mismatch to the user.

## 1. Language

- Write every document, question, button label and summary for the user in Korean, every sentence of every reply (the first line too, also after long tool work).
- Keep IDs, file paths, commands and code in English.
- Status values are Korean and fixed (scripts read them exactly):
  - document status: `초안` / `검토됨` / `확정`
  - task status: `대기` / `진행` / `검증대기` / `완료` / `막힘` (`검증대기`: committed after the fast verification, the slow one waits for its batch, §6)
  - phase status in the phase list: `대기` / `진행` / `보류` / `완료`; batch state: `대기` / `완료` (§6)
  - mockup state of a card: `필요` / `초안` / `확정` (§16)
  - ADR status: `제안` / `채택` / `대체됨`
  - feedback status: `열림` / `처리됨`
  - a card that a document revision affects gets an extra line `- 다시 볼 것: <이유> (<DOC 날짜>)` in its card file; `plan` or `next` removes it after re-checking
  - a card that an earlier task hands something to gets `- 앞 작업 메모: <내용> (<작업 ID>)`; `next` applies it at replan and keeps the line as a record
- Template placeholders look like `{{이름}}`. None may remain in a saved document.

## 2. Is Docket active here?

- Docket is active in a repository only when its marker file `docs/.docket.json` exists.
- Old name: the plugin was called LD up to 0.3.2. A repository that has only `docs/.ld.json` is active too: that file is its marker, with the same content, wherever `.docket.json` is named in these files. Read `/ld:<skill>` in its documents as `/docket:<skill>`, and write `/docket:<skill>` in new text. Do not create a second marker; `/docket:adopt` moves the names when the user asks.
- When it does not exist, every skill except `kickoff`, `adopt` and `board` only says: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." Hooks do nothing.
- Hooks (only where the marker exists): at session start `docs/STATUS.md` is added to the context; editing `.env`, key and certificate files is blocked (ask the user to enter secret values themselves); a task commit with code but no log entry gets a warning right after it is made (option `docMissingWarning`, default on): add the missing log entry and STATUS update in a new commit under the same task ID (`T-012: 빠진 일지`) instead of ignoring it, and do not amend the commit. It needs approval like any task commit (§7, §18). Hooks need `sh` and Python 3; without them they skip, so skills still read STATUS themselves.
- `.docket.json` holds machine-read values only:

```json
{
  "docket": "1",
  "paths": {},
  "taskPrefix": "T-",
  "limits": { "docLines": 300, "changelogRows": 5, "structureReviewEvery": 8, "pendingVerify": 5 }
}
```

- `paths` maps a document kind to a location (relative to the repository root) when it differs from the default below (set by `adopt`). The plan is not a matter of choice: phase files, card folders, `roadmap.md`, `debt.md` and `backlog.md` live in `docs/plan/`, finished phases in `archive/plan/`, and `adopt` moves them there. `plan` and `phases` are still read for a project that has not been moved yet. Keys: `overview`, `prd`, `techStack`, `spec`, `decisions`, `interview`, `plan`, `log`, `checklist`, `reviewGuide`, `status`, `archive`, `feedback`, `ui`, and two lists:
  - `phases`: glob patterns of phase files (default `["docs/plan/phase-*.md"]`). A phase file is numbered (`phase-2`) or named (`phase-track`, a separate track that runs beside the numbered phases). STATUS says which one is current. Its task cards are files in the folder of the same name beside it (`plan/phase-2.md` → `plan/phase-2/T-012.md`, §6); this folder is never configured separately. `roadmap.md`, `backlog.md` and `debt.md` of the plan folder are never phase files, also when a wide pattern such as `docs/plan/*.md` matches them. A `README.md` is one only when a pattern that matches it ends in that name. A file under the archive or in `records` is never an open phase, also when a pattern matches it.
  - `records`: files and folders kept as they were before Docket (finished-task records, research notes, test reports). A folder needs no `/` at the end; `*` also crosses folders. A value of only `*` and `/` (`*`, `**/*`) would match every file: it is not used, and the pre-check says so. They are read like `archive/`: search only, no header or length rules, their task IDs count as defined, their references are not checked.
- `taskPattern` (optional): a regular expression for a whole task ID when the project's IDs are not `taskPrefix` + three digits, e.g. `(?:P\d+|TRK)-[A-Z]?\d+[a-z0-9]*` for `P3-16a`, `P3-F3a`, `TRK-01`. Without it a task ID is `taskPrefix` + three or more digits + an optional split letter (`T-012a`). The commands put it inside longer patterns, so it takes no capturing group, numbered `( )` or named `(?P<name> )`, and no leading flag such as `(?i)`: group with `(?: )`. With a pattern they cannot use, the commands stop and name it.
- Every path in this document and in the skills (`docs/prd.md`, `plan/phase-N.md`, `T-012`, …) is the default. Resolve it through `.docket.json` first.

Default layout:

```
docs/
├── .docket.json
├── README.md            문서 지도
├── STATUS.md            현황 (항상 읽음)
├── overview.md
├── prd.md
├── tech-stack.md
├── spec/architecture.md, spec/<name>.md
├── decisions/README.md, decisions/NNNN-<title>.md
├── interview/<stage>.md 단계별 문답 요약 (§15)
├── plan/roadmap.md, plan/phase-N.md, plan/debt.md, plan/backlog.md
├── plan/phase-N/<ID>.md 작업 카드 (카드마다 파일 하나)
├── log/YYYY-MM.md
├── checklist.md
├── review-guide.md
├── ui/phase-N/          시안 (/docket:ui, §16)
└── archive/             끝난 내용 (구조는 docs/를 따름)
```

## 3. IDs

| Kind | Form | Where it lives |
| --- | --- | --- |
| Requirement | `REQ-001` | `prd.md` |
| Non-functional requirement | `NFR-001` | `prd.md` |
| Decision record | file `decisions/0001-<title>.md`, cited as `ADR-0001` | `decisions/` |
| Small decision | `D-001` | the document it changed, and the log entry |
| Open question | `Q-001` | the document's `미정 사항` section, collected in STATUS |
| Assumption | `A-001` (marked `[가정]`) | the document that relies on it |
| Task | `T-001` (prefix from `taskPrefix`, or `taskPattern`), split as `T-012a`, `T-012b` | card file `plan/phase-N/T-001.md`, listed in `plan/phase-N.md` (or `paths.phases`) |
| Screen | `SCR-001` | the UI spec `spec/ui.md` (§16) |
| Feedback | `FB-001` | `feedback/` |
| Review finding | `R-1`, numbered from 1 in each review | the review result, and the log entry |

- IDs are unique across the whole project, not per document. The next number is the highest one found anywhere under `docs/` (and the paths in `.docket.json`) plus one: search with a pattern such as `Q-[0-9]+` before adding one. Never take it from memory, from the current document alone, or from a list document.
- Link documents by ID: `REQ-003` → `spec/auth.md §2` → `T-012` → log entry.

## 4. Document header and revisions

Every document except the exceptions below starts with:

```
# 제목

- 리비전: 1.0   - 상태: 초안   - 최근 개정: YYYY-MM-DD
- 근거: 바탕이 된 문서와 결정 (링크)
- 표기: [가정] 아직 확인 안 됨(확인 방법 적음), [미정] 아직 안 정함
```

and ends with:

```
## 변경 이력 (최근 5줄)

| 리비전 | 날짜 | 바뀐 내용 | 이유 |
| --- | --- | --- | --- |
```

- A content change adds 0.1. A change of scope or structure adds 1.0 (1.3 → 2.0).
- Bump at most once per task. Several edits in one task share one row.
- The `이유` cell names the task, decision or feedback ID.
- Typo and wording fixes get no bump and no row.
- Keep only the newest rows (`limits.changelogRows`, default 5). Move older rows to `archive/changelog/<path under docs/ with / replaced by ->.changelog.md` (e.g. `prd.changelog.md`, `spec-storage.changelog.md`, `README.changelog.md` for the docs map), newest last, and leave the line `이전 이력: [<file name>](<relative link>)` under the table.
- A command makes these edits: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" rev <문서> '<바뀐 내용>' '<이유 ID>'` from the repository root, `--major` for +1.0. Edit the body first, then run it once per document: it bumps 리비전, sets 최근 개정, adds the row, moves the oldest rows and keeps the 이전 이력 line. Run again with the same reason before the commit, it keeps the revision and joins the text to that row. Keep the single quotes (inside double quotes the shell runs a `` `command` ``); write a `'` in the text as `’`. It never changes the body or `상태`. By hand only when it cannot run (exit code 127). Exit code 1 says why and changes nothing: correct what it names and run it again.
- Status: `초안` while being written, `검토됨` after the doc reviewer ran and the user saw the result, `확정` only after the user explicitly approves.

Exceptions:

- ADR: never edited once it is `채택` and committed. A new ADR replaces it; the old one becomes `대체됨 → ADR-NNNN`. An ADR that was never committed is still a draft: when the choice changes, rewrite that file under the same number (rename it if the title no longer fits, and fix its index row and links), put the dropped choice into its alternatives table, and note the change in the stage's interview record (§15).
- Interview records (`interview/<stage>.md`, §15): append only, no revision, no history.
- Log: append only.
- STATUS: overwritten freely, no revision, no history.
- `decisions/README.md`: a plain index, no revision.
- Feedback items (`feedback/FB-NNN-<title>.md`, template `templates/docs/feedback/item.md`): records, no revision. Status `열림` → `처리됨`.
- Mockup folder README (`ui/phase-N/README.md`, §16): a plain index, no header, no history.
- Card files (`plan/phase-N/<ID>.md`, §6): no header of their own; their revision is the phase file's.

## 5. What to read (read layers)

1. Always, at session start: `CLAUDE.md`, `docs/STATUS.md`.
2. Per task: the task card (its card file only, not the other cards), the sections its `읽을 것` lists, checklist items whose tags overlap the card's `바뀔 파일`.
3. When a judgment needs it: `decisions/README.md` → the ADR, `prd.md`, `spec/architecture.md`.
4. Search only: `archive/`, `log/`, `interview/`, `research/`, `test-reports/`, `git log`, chat transcripts (last resort).

Do not read layer 3 or 4 documents whole when a search answers the question.

## 6. Tasks

- One task = one commit = one log entry. Plan tasks in this unit from the start.
- A task gives one result that can be checked at once, and fits in one session. Split by result, not by size: small steps that share files and the same check are one card, and an `L` card is fine when it gives one result. If a task grows a second result or no longer fits a session, split it (`a`/`b`) and revise the plan.
- Card format: `templates/docs/plan/card.md`. Kinds: `기능` (behavior changes) and `정리` (no behavior change).
- Screen cards: whichever skill writes or changes a card (`plan`, `feedback`, `restructure`), a card that makes or changes a screen the user sees is the moment to ask, once and together with that skill's own question, whether it gets a mockup first; a yes writes `- 시안: 필요` (§16).
- Open choices (정할 것): when a card leaves a choice that only the user can make (visible behavior, a trade-off, a name users see), `plan` writes it in the optional field `정할 것`, one numbered item per choice with the recommendation first: `(1) <질문> — 권장: <안> (<이유>), 다른 안: <안>`. A choice that can be settled while planning is asked then, not left in the card. `next` holds a briefing before writing code when the card has this field, or always when the `briefing` option is on: what will be done, each choice with its recommendation, then it waits for the answer. The answers go into the log entry as `D-` with who decided (§8), and the card's field is replaced by `- 정한 것: (1) <안> …`. A `검증대기` or `완료` card with an open `정할 것` is a problem the pre-check reports. A card without the field or with `없음` has no open choice.
- Phase list (`plan/roadmap.md`, template `templates/docs/plan/roadmap.md`): the table under `## 단계` is the one list of phases, always at this path. Other documents link to it and do not keep a list of their own; the Docket board shows its phase list from it.
  - One row per phase, finished and named ones included: `단계` (the number, or the track's short name such as `BLE`), `목표` (`<이름>: <목표>`), `완료 기준`, `계획` (link to the phase file where it is now, `archive/` included; `없음` before it is planned), `상태`. In this and every other table a `|` inside a cell is written `\|`, also inside code; otherwise it starts a new cell, as on GitHub.
  - `상태` is `대기`, `진행`, `보류 (<이유나 시작 조건>)` or `완료`. `plan` sets `진행` when the phase's cards are approved, `phase-end` sets `완료` and the archived link; `보류` is the user's choice. Such a state or link change bumps no revision; a phase added, removed or redefined does (§4).
  - Work that nobody has decided to start is a backlog row, not a phase.
  - The pre-check reports a missing roadmap, a phase file without a row and an unknown state (`[단계 목록]`). `/docket:adopt` builds or repairs the list, also in a project that already uses Docket.
- Backlog (`plan/backlog.md`, template `templates/docs/plan/backlog.md`): features and improvements not taken into a phase yet, one row each with where it came from and when to look again. It holds no cards, and its rows get no task IDs; `plan` reads it when it plans a phase, turns the picked rows into cards and removes those rows. Structure findings go to `plan/debt.md` instead (§13).
  - Writing a row, whichever skill does it: only one the user accepted; create the file from the template if missing and add it to the docs map `docs/README.md`; bump its revision with a history row; include both files in that skill's commit.
  - Work noticed during a task is proposed with that task's candidates (§8) and written in the task's commit. Noticed at another time, it goes through `/docket:feedback`.
- Every card is its own file. A phase file holds no card bodies:
  - Phase file `plan/phase-N.md` (template `templates/docs/plan/phase.md`): header, goal and done criterion, readiness check, the card list, history. The card list under `## 작업` has one line per card, in working order: `- [T-001](phase-1/T-001.md) <이름> — <상태>`.
  - Card file `plan/phase-N/<ID>.md` in the folder named after the phase file: `# <ID> <이름>`, then the field lines. The file name is the ID. A card file has no document header: it belongs to its phase file, whose revision and history row cover any change to a card's content (a change of only the `상태` line bumps nothing, as before).
  - Status lives in both places; the card file is the source. The list line repeats only the state word (`대기` / `진행` / `검증대기` / `완료` / `막힘`, without the reason). Whoever changes a card's state changes the list line in the same edit. Progress (`status`) is counted from the card files. The pre-check reports a state mismatch, a card file missing from the list, a list line without a card file, and a file name that differs from the card's ID.
  - A field is written once. When it appears twice, the commands read the first line and the pre-check reports it. Only `앞 작업 메모`, `다시 볼 것` and `시안` (§16) may have several lines, and every one of them is read.
  - Relative links in a card file are relative to its own folder (`../../spec/auth.md`).
  - Splitting `T-012` into `T-012a` and `T-012b` creates both card files, removes `T-012.md`, and replaces its list line with two.
  - Merging cards keeps the first ID; its card file gets `- 합친 작업: T-013, T-014` and the other card files and list lines are removed (`/docket:plan`).
  - A card body inside a phase file (`### T-001 …` with field lines) is the old layout and is not supported: `/docket:plan` moves each such card into its card file; the pre-check reports it.
- An adopted project may keep tasks in its older form (a checklist line such as `- [ ] **P3-31 제목**`, or a `### P3-31` section in a phase file, with its own fields). Such a task is converted to a Docket card file (`/docket:plan <ID>`), its line or section replaced by a list line, before `next` starts it; finished ones stay as they are.
- Only one task may be `진행`. STATUS shows it and it works as a lock: `next` refuses to start another. This holds in both paces (§18).
- A task's state lives in three places that change together: the card file's `상태`, its list line in the phase file, STATUS (진행 중, 막힌 것, 검증대기, and 다음 작업 on 검증대기/완료: a card of this phase, or of another phase that is `확정` (a phase file without a state in its header counts as `확정`); else the end of this phase). `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" card <ID> <대기|진행|검증대기|완료|막힘> [이유]` changes all three at once (and the batch line when the last card of a batch becomes `완료`); edit by hand only when it cannot run, which means exit code 127 (no `sh` or Python 3). When it stops with another code, it says why, and it has put back what it changed or names the files it could not restore: settle that cause and run it again. When `card` or `job` stops because of a wrong value in `.docket.json` (it names the value), nothing was changed and nothing is changed by hand either, since the file locations or task IDs may be read wrongly: show the message, propose the corrected value and wait for the user; after the yes, correct `.docket.json` and run the same command again.
- Special jobs (특수 작업): a document revision (문서 개정), a structure review (구조 점검), a batch verification (묶음 검증) and closing a phase (단계 정리) are not tasks: no card file, no ID, no count in the phase's progress. While one runs, STATUS `진행 중` names it, next to a task if there is one: `문서 개정 (T-014 전)`, `T-012 (막힘) · 문서 개정 (T-012 전)`, `묶음 검증 (B1)`, `구조 점검`, `단계 정리 (단계 4)`. The Docket board shows it as a special card from this line.
  - `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" job <문서개정|구조점검|묶음검증|단계정리> 시작 [대상]` writes it when the skill's readiness checks have passed and before its first edit or long run; `… job <종류> 끝` removes it after the user's yes and before the skill's commit, so the commit never holds the line. Edit by hand only when it cannot run.
  - Exit code 3: another special job is still named. Say which, and ask whether to finish it or drop it.
  - Document edits made inside another special job (closing a phase, a structure review) belong to that job: no separate `문서개정` mark.
  - Found at the start of a run: the job was interrupted. When it is this skill's own, resume it: look at `git status` and `git diff` for the draft and go on from there; the uncommitted changes of that job (and STATUS) are expected and do not count as a dirty tree. When it is another skill's, say so and ask first.
  - The user drops the job: take back its edits as they choose, then `끝`. A question that waits for the user's answer leaves the line in place.
  - When it is done, one log entry stays as its record: `## 구조 점검 — …`, `## 묶음 검증 … — …`, `## 단계 N 정리 — …`, `## 문서 개정 — YYYY-MM-DD` (what changed, why, which commit it belongs to by its reason IDs). A typo or wording fix (no revision) needs none.
- Time spent: the card command also writes `시작`, `끝` and `걸린 시간` under the card's `상태` line (from the first `진행` to `완료` or `검증대기`; a card that was `막힘` or reopened adds up its parts). The time spent leaves out waiting for the user's answers, taken from the Claude Code transcripts on this PC, and is rough. It also leaves out the time the PC seems to have slept. Leave these lines to the command: do not fill or estimate them by hand, and they bump no revision. In the commit summary give `걸린 시간` in one phrase.
  - `시간 나눔` says where that time went: `전체 시험`, `일부 시험`, `빌드`, `리뷰`, `그 밖의 명령`, `생각하고 쓰기`, `기다림` (a wait for something unknown), `알 수 없음` (time measured before this line existed), with the number of test runs. Things done at the same time count once, so the parts add up to `걸린 시간`. Tests and builds are recognized by the command table of `tech-stack.md` (its command column is headed `명령`): keep a row for the test, one for a part of the tests (`시험 일부`) and one for the build. `멈춘 때` and `쉰 때` hold when the card was not `진행`. Only kinds, times and counts are written, never the text of a command.
  - `docket.sh time [단계 번호나 트랙 이름]` adds the cards of a phase up by kind and names the longest cards and the costliest test commands. `docket.sh time <문서개정|구조점검|묶음검증|단계정리>` gives the two lines `걸린 시간` and `시간 나눔` for the special job that is running; its skill puts them in the log entry. Both only read.
- Verification batches (묶음 검증), for projects whose full check is slow (a long build, flashing a device, a check on hardware):
  - A card's `검증 방법` is the fast check run every time (host tests, lint, a quick compile). Its optional `느린 검증` field names the slow check (full build, flash, device check), or `없음`.
  - `plan` groups consecutive cards that share the same slow check into a batch, marked by one line in the phase file's list right after the batch's last card: `- 묶음 B1 (T-012, T-013, T-014): <느린 검증 절차> — 대기`. When `tech-stack.md` says `전체 시험: 묶음 검증에서`, every new card names the full suite in `느린 검증`, not in `검증 방법`, and goes into a batch. Batch IDs `B1`, `B2` … are numbered within the phase file. A batch holds at most `limits.pendingVerify` cards (default 5). Planning rules: split so that what fast checks can show is apart from what needs the slow one; put risky cards (unconfirmed assumptions, a new hardware path) alone or first and verify them right away; end a batch before a card that relies on an earlier card's behavior being proven by the slow check; avoid two cards of one batch changing the same file.
  - `next` runs the fast check, review and commit, and sets a batched card to `검증대기` instead of `완료`. The user can override per task: "이번 작업은 바로 빌드까지 해줘" (verify fully now, `완료`) or "빌드는 나중에 묶어서" (defer a card that has no batch; it joins the next `verify` run).
  - `verify` (`/docket:verify`) runs the slow check once for a batch or for all `검증대기` cards, checks each card's done criterion against the result, sets passed cards to `완료` and the batch line to `완료`, writes one log entry and commits `DOC: 묶음 검증 …`. A failing card stays `검증대기` until a fix commit (`T-013 고침: …`) passes.
  - A `선행 작업` that appears in no open phase (no list line, card file, `합친 작업` line or older-form task) belongs to an archived phase and counts as finished. A card may start while a `선행 작업` is `검증대기` (say so). `next` recommends `verify` when a batch's last card is committed or `검증대기` cards reach `limits.pendingVerify`. `phase-end` does not close a phase with `검증대기` cards.
- `막힘` always has a one-sentence reason, also shown in STATUS.
- Change only the files listed in `바뀔 파일`, plus side files (부수 파일): a file this card's goal cannot work without and that only follows its change, namely tests of the changed code, callers that must follow a changed signature, and registration lines (build file, index, route, export). A test or build script that §17 keeps counts too. Add a side file to the card's `바뀔 파일`, report it, and go on without stopping. It is not a side file, so stop and ask (`next`, Blocking), when it means a new dependency, a change to an approved document or a dependency rule, a behavior change outside the card's goal, or a file that holds someone else's uncommitted changes.
- Small-change fast path: a small bug or wording fix may use a short card (goal, done criterion, files). It still gets a commit and a log entry.

## 7. Commits

- Task commit: `T-012: 요약` (prefix from `taskPrefix`). It holds the code, the documents the task changed and the log entry together.
- Documents only: `DOC: 요약` (document stages, feedback, requirement changes, measured results).
- Commit only after the user approves. In a phase the user set to `단계 이어서` (§18) that choice is the approval for its task commits. Never push unless asked.
- A repository may add its own prefix rule in `CLAUDE.md` (for example `docket: T-001 ...`); follow it.

## 8. Log entry

Format: `templates/docs/log/entry.md`. Write it at the end of each task in `log/YYYY-MM.md` (month of the commit).

- Verification evidence is required: the command run this time, exit code, result, verdict (`PASS`/`FAIL`). Without evidence the task is not `완료`. A batched task's entry holds the fast check's evidence and the line `느린 검증: 묶음 B1 대기`; the slow check's evidence goes into the batch's own entry `## 묶음 검증 <단계> B1 — YYYY-MM-DD`, which makes the tasks `완료`.
- What was not checked is written too, in the entry's `확인하지 않음` line: each environment, input or case the done criterion or the change touches that this run did not cover, with the reason (e.g. "macOS: 기기 없음"), or `없음`. Do not present it as passed. It is for limits of the check, not a way around it: an item of the done criterion that was not shown keeps the task from `완료` (§6, §9), unless the user accepts it, and then the line says so. A deferred slow check has its own line and is not repeated here.
- `결정` names who decided: `(사용자)` for the user's choice, `(구현 중)` for a small one made while implementing and shown to the user.
- At the end of a task, propose at most 3 candidates for decisions (`D-`), assumptions (`A-`) or questions (`Q-`). Record only what the user accepts. Do not raise rejected ones again; skip trivial changes. Work worth doing later that was noticed on the way is proposed at the same time, as rows for the backlog (§6).
- No commit hash. Find commits with `git log --grep T-012`.

## 9. When documents change

Update on events, not on a schedule:

| Event | Required action |
| --- | --- |
| Before a task (replan) | Take what earlier tasks handed forward; if premises changed, fix plan and spec first; show the replan result, "바꿀 것 없음" with what was checked |
| A design decision during a task | Document first, then code. Big → ADR, small → `D-` in the log |
| End of task, before commit | Spec matches code; plan status; hand impact forward to later cards (card fix, `앞 작업 메모`, `다시 볼 것`) and show it; STATUS; log |
| After a review | Add repeated findings to the checklist |
| End of a phase | Structure review and its cards before closing (§13), doc review, move lasting constraints, archive, raise doc status |
| Outside change (feedback, measurement, requirement) | Revise now with `DOC:`, mark affected tasks |

Changing documents during development:

- In the task's scope (a document listed in the card's `바뀔 것 같은 문서`, details only): edit the document first, then the code, in the same task commit; the history row names the task (`docket.sh rev`, §4).
- Out of scope, or changing an approved decision (PRD scope, architecture dependency rules, against an ADR): set the task to `막힘`, stop, explain what and why, and after approval revise with a separate `DOC:` commit via `revise`. Replace ADRs, never edit them. Mark affected tasks `다시 볼 것`.
- Documents to revise (고칠 문서): an approved document that is known to need a change, but is not being changed now, gets one line under `## 고칠 문서` in STATUS, whichever skill found it (`next`, `restructure`, `decide`, `feedback`, `adopt`, `phase-end`, `verify`). Put it in that skill's own commit. The Docket board shows this list as a card with a button.
  - Format: `- <문서와 절>: <고칠 내용> — <출처>, <때>`, e.g. `- spec/architecture.md §9: 드라이버 허용 목록에 공조 6종 — 구조 점검 2026-12-23 R-2, T-014 전에`.
  - `<때>` is one of two:
    - `<ID> 전에: <그 작업에서 틀어지는 것>` (must): only when that card, built from the text as it stands, would come out wrong. Name the first such card and what would go wrong, e.g. `T-014 전에: 허용 목록에 없어 공조 명령이 거부됨`. This locks the card: `docket.sh card <ID> 진행` refuses (exit code 3) while the line is there.
    - `다음 개정 때` (later): everything else. A document that only lags behind finished code is later, even when a coming card is in the same area. When unsure, look at the card's 근거, 읽을 것 and 완료 기준; if none relies on the text, it is later.
  - A choice still to be made (keep or change an ID format, which of two rules holds) is not a revision: it goes to `미정 사항` as a `Q-`, and becomes a line here only when the answer needs a document change.
  - `/docket:revise` takes the lines, and removes each one in the commit that settles it (also when the user decides to leave the document as it is). An empty list keeps the heading with `- 없음`.
  - `next` settles a must line before its card starts, and with it the rest of the list when that is short and simple or the user asks (`문서 모두`): it drafts the revision, asks once, commits it as `DOC:` and goes on with the card. Without the user's yes the card does not start. A line that turns out not to matter for the card is moved to later with the reason: `다음 개정 때 (T-014에서 내림: <이유>)`. Never remove or reword a line just to get past the lock.
- When code and documents disagree: ask which is right. Wrong document → `DOC:` commit; wrong code → new task card.
- When unsure, treat it as out of scope.
- Changing the content of a `확정` document always needs user approval. A +1.0 change gets a doc review again.

## 10. Approval

- Approval is an explicit answer from the user. A finished draft or an existing file is not approval.
- Ask an approval question (`…할까요?`) only at the end of the message that shows what is being approved, and only one per message. Do not announce it in advance (not "답을 주시면 … 할까요?라고 여쭙겠습니다"); a yes to an announced question is not approval.
- Stage gates: the doc reviewer checks first, the result is shown, then ask "다음 단계로 갈까요?".
- When a previous stage is not approved: with the `approvalStrictness` option at `경고` (default), warn and ask "그래도 진행할까요?"; at `막음`, do not proceed.
- An important open `Q-` blocks approval of its document.

## 11. Reviews

- Reviews run in a fresh context (a subagent), never in the session that wrote the work.
- Severity: `차단` (principle violation, data loss, security), `높음` (wrong behavior), `중간` (missed case or omission), `낮음` (suggestion).
- Finding format: `R-1 높음 — src/auth/login.ts:42 — 빈 비밀번호를 통과시킨다.` followed by one sentence on why it matters. Code findings need a `file:line`.
- Before a doc review, run the Docket pre-check script (the calling skill gives the exact command) and pass its output to the reviewer, which then skips those mechanical problems (headers, `{{ }}`, broken links, size, duplicate or undefined IDs, card fields). If it cannot run (no `sh` or Python 3), say so; the reviewer checks those itself.
- Review only what is new or changed; read around it for contradictions and duplicates.
- A reviewer's finding is a claim to check, not an order. Before showing the findings, the calling session looks at each cited place and marks it `맞음`, `틀림` (with what it saw there) or `불확실` (with what is missing). It judges only whether the finding is true. It still shows every finding, `틀림` ones included, with the reviewer's severity; the user decides.
- Review again only when the fixes were large, and at most 2 times per task or document. If findings remain after that, show them and let the user decide.
- Show the result to the user as a compact table, one row per finding: ID, 심각도, 확인 (`맞음`/`틀림`/`불확실`), 내용 (one line, with `file:line` for code), 수정안 (one line). Give the why and the details only when the user asks. Let the user choose what to fix. Never fix findings on your own, except in a `단계 이어서` run (§18).
- One decision per review: ask about all findings at once (and, in `next`, the `D-`/`A-`/`Q-` and backlog candidates too), each with a prefilled recommendation (fix, or defer with a proposed reason), so the user can accept it in one answer or change only some.
- A finding the user defers is recorded with its reason (log for tasks, the document's `Q-`/`D-` for doc reviews). Next time the same finding is shown as `보류됨`, not as a blocker. An empty or token reason is not a valid deferral.
- A finding that repeats goes into `checklist.md` with tags, for example `[auth, src/auth/*]`.

## 12. Size and archive

- A document over `limits.docLines` (default 300) lines is split. Card files count too; a card that long is split into `a`/`b` cards.
- At the end of a phase: each list line of the phase file gets a log link (`- [T-012](phase-2/T-012.md) <이름> — 완료, [일지](../../log/YYYY-MM.md)`); then the phase file and its card folder move to `archive/plan/`, so the list links keep working and card bodies stay whole for search. `docket.sh archive <N or track name> --apply` does this, with the row in `plan/roadmap.md` and the links (without `--apply` it only shows); it changes nothing while a card of the phase is not `완료`. In the moved files only relative links are changed: they are one level deeper now. Replaced ADRs, finished feedback and checklist items now enforced by tools also move to `archive/` (same structure as `docs/`). The mockup folder `docs/ui/phase-N/` stays where it is (§16).
- Before archiving, move constraints that still apply into the spec or the checklist.
- Specs hold the current what and how; the why lives in ADRs.

## 13. Structure upkeep

- Before implementing, look for similar existing code and check that the feature fits the current structure. If it does not fit, do not force it: set `막힘` and ask; on approval add a `정리` task before the feature task.
- A `정리` task never changes behavior and is never mixed with a feature. The same tests pass before and after; if there are none, a task adding tests that pin current behavior comes first.
- A structural change gets an ADR and an architecture revision. Large changes go in steps where old and new structure coexist for a while.
- Structure review (`/docket:restructure`, agent `structure-reviewer`, read-only): at phase end before the phase is closed (`phase-end` asks), every `limits.structureReviewEvery` tasks (default 8) counted from the last log entry `## 구조 점검 — YYYY-MM-DD`, or when the code reviewer flags a second `[구조]` finding in the same area. Picked findings become `정리` cards; the code is changed only by `/docket:next`.
- Cards from a structure review always go into the phase that was reviewed, and the phase is closed after they are finished. `phase-end` does not ask for another review when only those cards were finished since. The one exception: a review run after the phase was closed puts its cards into the draft of the next phase and says so; a closed phase is not opened again.
- Findings not fixed now go to `plan/debt.md` with problem, location, impact, when to pay, and the reason for deferring.

## 14. Sessions

- State lives in documents, not in chat. A session can be cleared at any time.
- Main session: document stages, planning, revisions, decisions, reviews, phase end. No implementation.
- Work session: one task with `next` up to the commit, then suggest `/clear` before the next task. In a `단계 이어서` phase (§18) one session runs the cards in order; the clear hint comes when it stops.
- Clear hint: after a stage's or task's commit, tell the user in one line: "상태는 문서에 남아 있으니 `/clear`로 대화를 비운 뒤 `<다음 명령>`으로 새로 시작하세요." Continuing several stages in one conversation makes every reply re-read the whole chat. Document stages (`kickoff`, `prd`, `tech-stack`, `spec`, `plan`, `phase-end`) always give it; `next` gives it as its options say.
- If the card does not say something the work needs, ask instead of guessing.

## 15. Interviews and drafts

Document stages (`kickoff`, `prd`, `tech-stack`, `spec`, `plan`) gather answers this way. Each skill lists its items and says which of them count as hard to reverse.

- Draft first. Do not ask what earlier documents (overview, PRD, tech stack, ADRs, architecture) already answer or let you derive: fill it in and say which document it came from.
- Batch the rest. Show several items at once as a draft (a short list or table: your proposal for each, and where useful 2-4 alternatives with one line on the effect of each) and ask the user to name only what to change ("고칠 곳만 알려 주세요"). Accepting a batch is not approval of the document (§10).
- One question per message only for choices that are hard to reverse: an ADR-sized choice, an absolute principle, the scope (what is in or out). Each says in one line why it matters and offers 2-4 candidates, your recommendation first, with one line on the effect of each.
- Sketches, photos and screenshots the user gives are opened and read directly, not worked from a description. When several sources (images, documents, the user's words) disagree, list what does not match and ask which is right.
- The user may pick, edit or answer freely. What the user does not know or wants to decide later becomes a `Q-NNN` in the document's `미정 사항`.
- Save the draft file after every answer, keeping `상태: 초안`, so the interview can resume.
- Stage start in STATUS: with the first save of the draft, set STATUS to 단계 `<단계 이름> 진행 중` (`기획`, `기술 스택`, `설계`; for `plan` `개발 단계 N 계획 중`), 진행 중 `<문서 이름> 초안`, 다음 작업 `/docket:<skill>` 이어서 하기. The stage's last step sets them to the finished values. Skip this in `kickoff` (STATUS does not exist yet), when revising a confirmed document, and while a task is `진행`.

Interview record: each stage keeps a summary of what was asked and answered in `docs/interview/<stage>.md` (`paths.interview`; `<stage>` is `kickoff`, `prd`, `tech-stack`, `spec` or `plan`), so the user can see later why the document says what it says. Template `templates/docs/interview/stage.md`.

- Update it in the same step as the draft, after every answer, from the first one. A stage run again (a revision, the next phase's plan) adds a new `## <date> <what>` section at the end; earlier sections stay as they are.
- One row per answer that decided something: a choice between candidates, a correction or addition to your draft, something the user cut. The third column gives the reason the user stated and the candidates not taken; write `이유를 말하지 않음` rather than guess one. Draft items accepted without comment share one row (`나머지 초안: 그대로`). Approvals to commit or to go on get no row.
- When a later answer in the same stage changes an earlier one, keep the earlier row and add a new one that says what it changes.
- `### 설명한 것`: things the user asked you to explain (a term, why something is needed), one or two sentences each. Leave the heading out when there are none.
- A summary in your own words, not the transcript: no word-for-word chat, no passwords, keys or personal remarks that decide nothing.
- It is a record, not a source of rules: what holds now is in the stage's document. Later work does not read it (§5, layer 4), the doc reviewer does not review it, and it is committed with its stage.
- When a stage starts and an earlier stage has a document but no record, say so once in one line: "이전 단계의 문답 기록이 없습니다. '지난 문답도 정리해줘'라고 하시면 이 PC에 남은 대화에서 요약합니다." Read the session transcripts only after the user asks. Take from them only that stage's questions and answers, mark the section `(대화 기록에서 나중에 정리)`, and say which stages could not be found.

Showing a draft for approval: show a summary, not the whole document: the file link, what changed this time (for a new document, its main points in a few lines), the counts the stage has (REQ/NFR, ADRs, cards), and the open `Q-` items. Show the whole document only when the user asks.

Doc reviewer model: `docket:doc-reviewer` runs on `sonnet` as a trial (agent front matter); if its findings get worse, remove the line to go back to the session's model. `code-reviewer` and `structure-reviewer` keep the session's model.

## 16. UI mockups

- The user decides which cards get a mockup, and is asked once: when a card that makes or changes a screen the user sees is written (`plan` asks for the whole phase in one question, with the approval), and later only for a card that is new or whose screen changed, by the skill that writes it (§6). When the screen of a card changed after its mockup was made, the mockup is changed too: its lines go to `초안`, and a screen without a mockup adds `- 시안: 필요`. A phase or card without a screen is never asked about. The user can also ask at any time (`/docket:ui`, "이번 작업은 시안을 먼저 만들어줘"). A card the user did not choose gets no line and is worked on as before.
- The order is: `필요` → mockup made (`초안`) → changed until the user approves it (`확정`) → built. `ui` makes, changes and approves mockups; `next` follows the same steps when the card it is about to start is not there yet.
- Approval is the user's explicit word after seeing the mockup ("확정", or `/docket:ui <ID> 확정`, which the board sends from the card that shows it). "좋네요" with a change, silence, or a review by Claude is not approval. Changing an approved mockup sets it back to `초안`.
- When the user says to go without a mockup, remove the card's `필요` and `초안` lines and start the card. A card that is `진행` when its mockup falls back to `초안` is not finished before the mockup is `확정` again. Mockup lines bump no revision of the phase file.
- Mockups are grouped per phase, not per task: `docs/ui/phase-N/` (`paths.ui`), one self-contained HTML file per screen (the source, readable in git diffs) and its PNG made with `docket.sh shot`. The folder's `README.md` lists screens, files, related tasks and dates (an index: no revision, no history). The folder stays there when the phase is closed: the UI spec and later cards link to it.
- Mockup lines of a card (optional field, one line per screen, all lines count). The state is the word after `—`:
  - `- 시안: 필요`: the card needs a mockup and has none yet. It goes away when every screen of the card has its own line.
  - `- 시안: [home](../../ui/phase-1/home.png) — 초안`: made, not approved. The link names the PNG, or the HTML file when no PNG could be made. A `%` that belongs to a file name is written `%25` in the link.
  - `- 시안: [home](../../ui/phase-1/home.png) — 확정 (YYYY-MM-DD)`: approved by the user on that day.
  - No line, or `없음`: the card has no mockup and nothing about it changes. An older line with a link and no state is a reference and locks nothing.
- While a line says `필요` or `초안`, `docket.sh card <ID> 진행` refuses with exit code 3 and changes nothing, also for a `막힘` card and for one that is already `진행`. The message names the mockup, so it cannot be mistaken for a must line of `고칠 문서` (§9), which is reported first when both hold. The board shows the reason in place of its start buttons.
- Cards that link the same mockup file share its state: whoever changes it changes the line in every card that is not `완료`. A `완료` card keeps its line as the record of what it was built from.
- The pre-check reports an unknown mockup state in a card that is not `완료`, and `필요` or `초안` left in a `완료` or `검증대기` card.
- An approved mockup is what its card is built to. What holds beyond one card lives in the UI spec (`spec/ui.md`, screen IDs `SCR-NNN`): its screen list and design values are the source of truth, and when a mockup disagrees with them, ask which is right before it is approved (§9). With each approval `ui` proposes adding the new screens and design values to the UI spec, or making the document when there is none.
- `next` opens the mockup image of a card that has a `시안` line before implementing. When a mockup is revised, whatever the user did not mark or name stays as it was.
- Comparing with the approved mockup: a card with a `확정` mockup is `완료` only after the built screen was compared with it, screen by screen.
  - Files, in the folder of the mockup itself: the built screen `<screen>-built-<ID>.png`, taken at the mockup's size, and the comparison `<screen>-compare-<ID>.png` with the mockup on the left (`docket.sh shot compare`). `<screen>` is the mockup's file name without its extension. The board finds the comparison by this name. These images and the folder's README go into the task's commit, or into the batch's commit when `verify` made them, and need not be listed in `바뀔 파일`.
  - The built screen counts only when it was laid out at the mockup's size. When `docket.sh shot` warns that the address refuses to be framed, the picture is laid out smaller or cut off on the right: do not compare with it and do not change code because of it. Turn the header off on the development server and capture again, or ask the user for a screenshot.
  - A screen Claude cannot capture (a device, a native window): ask the user for a photo or a screenshot file. When only the slow check shows the screen, the comparison is part of that check: `next` adds `시안 비교 (conventions §16)` to the card's `느린 검증`, and `verify` makes the comparison before the card becomes `완료`.
  - A difference is anything visible that the mockup does not have or has otherwise. Sample data and the way a browser draws edges and fonts are not differences.
  - Changing the code to match the mockup needs no question while the card is worked on; in `verify` the code is already committed, so the fix is asked for. Changing the mockup, or leaving a difference as it is, is the user's choice, in both paces: list those differences in one question. A changed mockup goes to `초안` and is approved again before the card is finished, and the screen is compared again.
  - The log entry's 검증 names the comparison image and each difference with what was done and why. When no comparison could be made, the card is finished only if the user accepts that, and `확인하지 않음` says so (§8).
- A before/after image (`<screen>-before-after-<ID>.png`) shows a screen before and after a change. It is made when the user asks and can serve as verification evidence.

## 17. How much to check, and pace

- While implementing: run only the tests of what changed.
- Quick command: the row `시험 일부` of the command table. When it reuses a preparation (a build, a server, data), the note under the table says how to see that it was made from the current code; check that before every use. It never replaces the full suite.
- Full test suite: once per task, on the final code and from a fresh preparation (after the review fixes, before the commit). Do not run it again when no code or test changed since it passed. A suite that takes under about a minute may run whenever useful.
- Do not re-run passing checks, benchmark, or compare old and new unless the card or the user asks.
- Exception: for a risky change (data migration, security, concurrency, something hard to undo) or a bug that is hard to reproduce, check as much as it needs and say why.
- These rules limit repetition only. Every check the card and `CLAUDE.md` name still runs at least once on the final code, and evidence (§8) is still required. The slow check of a batched card follows §6; the full suite is part of it only when the user chose that (`/docket:speed`) and the card's `느린 검증` names it.
- Slow tests or builds: `/docket:speed` measures, shows the ways and writes the chosen one into the documents. `next` recommends it; nothing starts it by itself.
- Test and build tools (test runners, build and device scripts) are written so they stay fast and can be timed. This holds when the full run takes, or will clearly take, more than about a minute, or uses a device; a small fast suite keeps the plain command of its framework and gets none of it:
  - one test or group can be chosen by name; the command without options runs everything, and the result names what was skipped and why;
  - preparation (build, server, flashing) is a step apart from the tests. The command without options prepares from scratch; an option for the quick run reuses what is there, after the tool itself has checked (a hash or time of the sources) that it is not stale, and prepares again or stops when it is;
  - each test uses its own folder and port, so tests can run together; what exists once (a device, a serial port) is used one at a time;
  - a very long check can be switched off for a quick run, never for the full one;
  - it prints the time of each step (preparation, tests, the slowest ones).
- A test or build script that later tasks will run again belongs in the repository's tools folder and in the command table, not only in a temporary folder. A throwaway script says in its name what it runs (`test_login.sh`, `build_app.sh`, not `a.sh`), so the time lists of `docket.sh time` can be read.
- Slow commands: run checks that do not depend on each other at the same time, unless they share a device, a port, a build folder or data. Never skip a check to save time.
- Updates: before starting, say in a sentence or two what you will do; then one line when a major part starts, the plan changes, or something slow starts (what it is).
- Other work worth doing that you notice: propose where it goes (a new card, `plan/backlog.md` as in §6 or, for structure, `plan/debt.md`), and leave the work itself alone.

## 18. Pace of a phase (진행 방식)

The user chooses per phase how far one `next` run goes. The choice lives in the phase file, under `## 목표와 완료 기준`, and nowhere else:

```
- 진행 방식: 단계 이어서 (YYYY-MM-DD 사용자)
- 멈출 곳: 기기에 올리기 전, T-003 뒤
```

- `카드마다` (default, also when the line is missing): one card per run. `next` asks about the review findings and the commit, commits, and stops.
- `단계 이어서`: `next` goes on to the next card without asking until the phase's cards are done or a stop below applies. Everything else stays per card: replan, verification evidence, fresh-context review, one commit, one log entry. The choice approves the local commits of this phase's cards and nothing more: no push, no other phase, no `DOC:` commit other than a `/docket:verify` record inside the run (a revision or a mockup is committed with the yes given for it at its stop).
- `멈출 곳` (optional): places the user named for this phase, as `<ID> 전`, `<ID> 뒤` or a kind of action (`기기에 올리기 전`).
- Only the user's own answer sets `단계 이어서`; the date and `사용자` record it. A line without them, or one Claude would add on its own, is not approval: ask. `plan` asks when the phase's cards are approved. Later the user changes it in words or with an argument of `next`: `단계 끝까지` writes `단계 이어서` to the phase file, `하나만` limits only that run, "카드마다로 바꿔줘" writes `카드마다`. Changing these two lines bumps no revision; they go into the next commit.
- A message from the user during a run comes first ("T-001 끝나면 멈춰줘"). A request that holds for the rest of the phase is offered as a `멈출 곳` line.

Stops in `단계 이어서`. Finish what is safe, leave the documents in a true state, and ask one clear question:

1. Before anything that cannot be undone: burning eFuses, deleting or overwriting data that has no backup, deploying, sending something out, spending money. Being named in a card does not lift this. Flashing a development board as an approved card or batch line says is not such an act, unless `멈출 곳` or the project's `CLAUDE.md` says to ask.
2. A place in `멈출 곳`.
3. A card with an open `정할 것`, or missing information (`정할 것` of later cards can be asked in the same question). A card whose mockup is `필요` or `초안` (§16): make it, show it and ask for the approval, offering the later cards' mockups in the same stop; after the yes the run goes on. A difference between the built screen and its approved mockup that is not settled by changing the code (§16).
4. A must line of `고칠 문서` for the next card (§9): show the drafted revision and ask; after the yes the run goes on. Or Blocking (`next`): a file outside the card, a change to an approved document or decision, a structure that only fits with a workaround.
5. The same check still fails after three different fixes, or a `차단`/`높음` finding remains after the second review, or stays `불확실`.
6. A check only a person can do that the card cannot wait for. One that can wait is the card's `느린 검증`: the card becomes `검증대기` and the run goes on.
7. A batch is fully committed, or `검증대기` cards reach `limits.pendingVerify`: run `/docket:verify` inside the run when commands alone can judge it, and go on when every card passes; otherwise show the checklist for the user and stop.
8. Uncommitted changes that are not this task's.
9. The phase's cards are done. Report and recommend `/docket:phase-end`; do not start it or the next phase.

Without asking in this pace: findings marked `맞음` are fixed; `틀림` ones are logged with what was seen; a finding that is not fixed gets a real reason in the log. `D-`/`A-`/`Q-` and backlog candidates are not written into approved documents or the backlog: they go into the log entry's line `확인 받을 후보:` and are asked about together at the next stop.

If a project's `CLAUDE.md` says commits always need approval, that rule and `단계 이어서` contradict each other: show both and ask which holds before the first commit, and fix the losing one with the user's yes.
