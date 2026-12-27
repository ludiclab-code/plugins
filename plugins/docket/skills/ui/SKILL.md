---
name: ui
description: Make UI mockups for a Docket project and bring them to approval - mockups for a card, a whole phase or named screens (HTML in docs/ui/phase-N/ rendered to PNG), approving or changing a draft, comparing the built screen with its approved mockup, a before/after image, or the UI spec with screen IDs. Use for cards marked "시안: 필요" or "초안", when /docket:next or the board points here, or when the user says "이번 작업은 시안을 먼저 만들어줘", "시안 만들어줘", "시안 확정", "시안대로 됐는지 비교해줘", "이전과 이후 시안 비교해줘", "화면 비교 이미지", "UI 스펙 정리", "/docket:ui".
argument-hint: "[작업 ID, 단계, 또는 화면 (선택)] [확정]"
---

# Docket ui

Language rule: write everything the user sees in Korean, every sentence of every reply included (the first line too, also after long tool work). Keep IDs, paths, code and commands in English.

Before starting, read `../../reference/conventions.md` (relative to this skill's folder), especially §16. Templates: `../../templates/docs/spec/ui.md`, `../../templates/docs/ui/README.md`. The image command is `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" shot` (run from the repository root).

Which cards get a mockup is the user's choice (conventions §16): work on the cards and screens that were asked for or are marked `필요` or `초안`, and do not add mockups to other cards. `next` follows step 1 when the card it is about to start waits for its mockup; then `next` asks the closing question and commits.

## 0. Readiness

1. If neither `docs/.docket.json` nor the older `docs/.ld.json` (conventions §2) exists, say only: "이 저장소는 Docket을 쓰지 않습니다. `/docket:kickoff` 또는 `/docket:adopt`로 시작하세요." and stop.
2. Read `docs/STATUS.md` and `.docket.json` (`paths.ui`, default `docs/ui/`; `paths.spec`). If the UI spec `spec/ui.md` exists, read its screen list and design values.
3. Decide the kind of request from the user's words; if it is unclear, ask one question. Without an argument, take the cards of the current phase that are `필요` or `초안`; if there are none, ask what to make.
   - **시안 먼저**: mockups for a task, a phase or named screens, before they are built, or changes to a draft (step 1);
   - **확정** (`<작업 ID> 확정`, `단계 N 확정`): approve the drafts as they are (step 1.6);
   - **비교**: one image with the approved mockup and the built screen, or with the screen before and after a change (step 2);
   - **UI 스펙**: write or update `spec/ui.md` (step 3).
4. Scope: a task ID → its card file (read only its 목표, 완료 기준, 근거 and what `읽을 것` lists for screens) and its phase; a phase → its phase file's list, and there the cards marked `필요` or `초안` (all of them in one go, so the user sees and approves the phase's screens together); named screens → those. The folder is always the phase's: `docs/ui/phase-N/` (named after the phase file, e.g. `docs/ui/phase-track/`). Without a phase (before planning), use `docs/ui/draft/`.

## 1. Mockups first (시안 먼저)

If the user gives a sketch, photo or screenshot, open it and work from the image itself. List what does not match between it, the card and the UI spec, and ask which is right.

1. List the screens in scope with their ID (`SCR-NNN` from the UI spec if it exists; otherwise a short English kebab name such as `home`, and say that IDs come with the UI spec). For each, one line on what it must show, from the card's 완료 기준 and the REQ acceptance criteria.
2. Screen size: from the UI spec, the tech stack or the PRD (a device screen, a window, a phone width). If none says it, ask once and propose recording it in the UI spec.
3. Write one self-contained HTML file per screen: `docs/ui/phase-N/<screen>.html`, with `<meta charset="utf-8">` and `<meta name="docket-size" content="WxH">`, inline CSS only, no network resources, realistic sample data, the states the card needs (normal, empty, error) as separate files `<screen>-empty.html` when they differ. Use the UI spec's design values; mark a new value with an HTML comment `<!-- 새 값 -->` so it can go into the spec. Make 2-3 variants (`<screen>-a.html`, `-b`) only when the user asks or a layout choice is genuinely open; recommend one. Only the variant the user picks gets a line in the card.
   A `초안` that exists is compared with the card's 목표 and 완료 기준; change it only where it no longer fits.
4. Render each: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" shot docs/ui/phase-N/<screen>.html`. If it fails (no browser), keep the HTML, say the image could not be made and why, and go on.
5. Show the result: the image files (open them so the user sees them, or give the paths), one line per screen on what it shows, and the new design values. Ask what to change ("고칠 곳만 알려 주세요"; the user may mark up the image and give it back, so open it and read the marks), apply only that, and render again. Whatever is not marked or named stays as it was. Repeat until the user approves.
   Record the draft as soon as it is shown, so an interrupted run can go on from it:
   - `docs/ui/phase-N/README.md` (from the template if missing): one row per screen with links to HTML and PNG, the related task IDs, and the date. Keep earlier rows; a changed screen updates its row.
   - For a task: one line per screen in the card file, `- 시안: [<screen>](<relative link to the PNG, or to the HTML when there is no PNG>) — 초안`. When every screen of the card has its line, remove the `필요` line, not before.
   - Changing a mockup that was `확정` sets it back to `초안` in every card that links it and is not `완료` (Grep the file name in the phase folders). Say which cards that locks again.
6. Approval (conventions §16). Before asking, name anything in which the mockup disagrees with the UI spec and settle which is right.
   - Ask once, for all screens shown: "이 시안으로 확정하고 커밋할까요?" (without "커밋" for a task that is `진행`, step 7), and with it the UI spec: if `spec/ui.md` exists, propose adding the new screens and design values (a revision: +0.1 with a history row whose 이유 is the task ID or phase); if it does not, propose making it with these screens and values: do items 1 and 2 of step 3, show the summary here, and let this one yes approve it and put it into the same commit. The user may take the approval and leave out the rest; an answer that only approves the mockup is no yes to the commit.
   - `확정` in the argument is the user's approval of the drafts named. Do not ask for it again; show the images, set the lines, and ask only about the UI spec and the commit. Drafts of another card or a screen still `필요` are not covered: say what is left.
   - After the yes, set `— 확정 (YYYY-MM-DD)` on the line in every card that links the same file and is not `완료`. Without a yes the lines stay `초안`.
   - Design values that did not go into a UI spec are listed in the phase README under `새 디자인 값`.
   - When the user says to go without a mockup, remove the card's `필요` and `초안` lines; the files stay unless the user says otherwise.
7. Commit: if the task is `진행`, these files belong to that task's commit; say so and do not commit here. Otherwise list the files (mockups, phase README, card files, the UI spec if it changed) and propose `DOC: 시안 — <작업 ID 또는 단계>`; commit only after the user says yes (asked in step 6). When the run ends without an approval, offer to commit the draft (`DOC: 시안 초안 — <작업 ID 또는 단계>`). Do not push.

## 2. Comparisons (비교)

**Mockup and built screen (시안과 구현).** `next` does this for every card with a `확정` mockup (conventions §16 holds the names, what counts as a difference and who decides); the user can also ask for it.

1. Capture the built screen at the mockup's size (`docket-size` in its HTML): `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" shot <http://localhost:… or local HTML build> docs/ui/phase-N/<screen>-built-<작업 ID>.png --size WxH` (all files next to the mockup, also when it lies in another folder). If the command warns that the address refuses to be framed, do not use the picture (conventions §16). For a device or native screen, ask the user for a photo or screenshot file. If it is not a PNG or not at the mockup's size, do not just rename it: write a temporary HTML outside the repository that shows it in an `<img>` fitted to the mockup's size (`object-fit: contain`), and make the `-built-` PNG from that with `shot … --size WxH`.
2. `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" shot compare docs/ui/phase-N/<screen>.png docs/ui/phase-N/<screen>-built-<작업 ID>.png docs/ui/phase-N/<screen>-compare-<작업 ID>.png --labels "시안,<작업 ID> 구현"`. A mockup without a PNG cannot be put into the image: open its HTML, compare by eye and say so.
3. Open the image, list the differences, and settle them as conventions §16 says. Add a row to the phase README (comparison, task ID, date). The files belong to the task's commit (made during `/docket:verify`: to its commit); when the task is already `완료`, commit as in step 1.7.

**Before and after (전후).** Only when the user asks.

1. Before image, in this order of preference: the screen's existing PNG in `docs/ui/`; a screenshot of the current implementation (`docket.sh shot <http://localhost:…> <out.png> --size WxH` for a web page, or a local HTML build); for a device or native screen, ask the user for a photo or screenshot file and its path.
2. After image: the new mockup from step 1, or a screenshot of the implementation after the task, the same way.
3. Make the comparison: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/docket.sh" shot compare <before.png> <after.png> docs/ui/phase-N/<screen>-before-after-<작업 ID>.png --labels "<작업 ID> 전,<작업 ID> 후"`. Keep the before and after images next to it when they are not already in `docs/ui/`.
4. Show the image and list the visible differences in a few lines, and any difference from the UI spec or the mockup that looks unintended (say which is right is the user's call: conventions §9, code and documents disagree).
5. Record a row in the phase README (comparison, task ID, date). If a task is `진행`, the comparison can be its verification evidence: say so; `next` records it in the log. Otherwise commit as in step 1.7.

## 3. UI spec (UI 스펙)

1. Copy `../../templates/docs/spec/ui.md` to `spec/ui.md` if missing (header `상태: 초안`), or revise it (conventions §4).
2. Fill it from what exists: screens already in `docs/ui/` and the PRD's 화면과 흐름 become `SCR-NNN` rows (next number per conventions §3), each with its REQ IDs, states and latest mockup link; design values from accepted mockups. Ask only about what cannot be derived (conventions §15).
3. Show a summary (conventions §15), ask "이 UI 스펙으로 확정할까요?", then set `확정`, add it to the docs map `docs/README.md`, and propose `DOC: UI 스펙`. Commit only after the user says yes.

## Finish

Say what was made and where (paths), what was committed or is left for the task commit, and which cards are still `필요` or `초안`. When the approved card is the next task, name `/docket:next`. Do not suggest mockups for cards the user did not choose.
