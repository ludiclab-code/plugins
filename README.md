# LudicLab Plugins

<details name="lang">
<summary><b>English</b></summary>

**A collection of Claude Code plugins**

A collection of [Claude Code](https://code.claude.com/docs/en/overview) plugins by LudicLab-code. The repository itself is the marketplace (`ludiclab`) and can hold several plugins.

## Plugins

| Name | What it does |
| --- | --- |
| **Docket** (`docket`) | Document-driven development. It interviews you to write the product, tech stack, design and plan documents, then implements, verifies, reviews and commits one task card at a time. Decisions and history stay in the repository's `docs/`. It includes **Docket Board**, a desktop app that shows the cards of several projects on one screen and lets you hand work to Claude. On Windows there is also a separate [local app](apps/docket-board/README.md) for it ([details](plugins/docket/README.md)) |

Docket's documents and screens are in Korean.

## Install

Install [Claude Code](https://code.claude.com/docs/en/setup) and log in first. Then run these in a terminal (PowerShell on Windows):

```
claude plugin marketplace add ludiclab-code/plugins
claude plugin install docket@ludiclab
```

If Claude Code is already open, run `/reload-plugins` or restart it to see the commands.

## Update

Automatic updates are off by default for marketplaces you add yourself. Turn them on under `/plugin` → Marketplaces → `ludiclab`, or update by hand:

```
claude plugin marketplace update ludiclab
claude plugin update docket@ludiclab
```

## Folder layout

```
plugins/                        repository root = marketplace
├── .claude-plugin/
│   └── marketplace.json        list of plugins in this repository
├── plugins/                    published plugins, one folder each
│   └── <name>/
│       ├── .claude-plugin/
│       │   └── plugin.json     name, version, description, user options
│       ├── skills/             one folder per skill, with a SKILL.md
│       ├── agents/             subagents
│       ├── hooks/              hooks.json
│       ├── scripts/            scripts run by hooks and skills
│       ├── reference/          shared rules the skills read
│       ├── templates/          document templates copied into your project
│       └── README.md           user guide (Korean and English)
├── .github/workflows/          builds a draft release of the Windows app
├── apps/
│   └── docket-board/           Docket Board as a Windows app, downloaded separately (not part of the plugin)
├── docs/                       development documents (not published)
│   ├── README.md               map of the documents
│   ├── plan/                   phases, task cards, backlog
│   ├── decisions/              decision records (ADR)
│   ├── spec/                   architecture
│   └── docket/                 current status, overview, log
└── tools/                      maintenance and test tools (not published)
```

Docket also has `board/`, which holds the board's page.

## Rules

- The folder name, `name` in `plugin.json` and `name` in the `marketplace.json` entry must match.
- To add a plugin, create `plugins/<name>/` and add `{ "name": "<name>", "source": "./plugins/<name>", "description": "..." }` to `plugins` in `marketplace.json`. Add a row to the plugin table above too.
- A plugin uses only files inside its own folder. Installing copies just that folder, so it cannot refer to other plugins or to files at the repository root. If several plugins need the same file, each keeps its own copy.
- Development documents go in `docs/`; [docs/README.md](docs/README.md) says what is where. Do not put them inside `plugins/<name>/`, because that folder is copied on install.
- Each README holds both Korean and English; click a language name to switch. Korean is the original. When it changes, update the English in the same commit.
- Commit messages start with the plugin name (for example `docket: T-001 ...`). Changes to the whole repository start with `repo:`.
- Each plugin folder has its own `LICENSE`, and `plugin.json` states the `license`, because only that folder is copied on install.
- To deliver a change to users, raise `version` in `plugin.json`. Commits that do not raise it never reach installed copies. Docket shows its version in a few more places that must match ([docs/tech-stack.md](docs/tech-stack.md)).

## Testing during development

```
claude plugin validate .
claude plugin validate plugins/<name>
claude --plugin-dir plugins/<name>
python tools/docket-test/test_hooks.py
python tools/docket-test/check_links.py .
```

You can also add your local clone as a marketplace: `claude plugin marketplace add <path to your clone>`. After a change, reload with `/reload-plugins`.

## License

Copyright (c) 2026 LudicLab-code. Unless stated otherwise, the contents of this repository are licensed under [CC BY-ND 4.0](LICENSE). A plugin may grant additional permissions; see its README.

</details>

<details name="lang" open>
<summary><b>한국어</b></summary>

**LudicLab 플러그인 모음**

LudicLab-code가 만드는 [Claude Code](https://code.claude.com/docs/en/overview) 플러그인을 모아 둔 저장소다. 저장소 자체가 마켓플레이스(`ludiclab`)이고, 플러그인 여러 개를 함께 담는다.

## 플러그인

| 이름 | 하는 일 |
| --- | --- |
| **Docket** (`docket`) | 문서 주도 개발. 인터뷰로 기획·기술 스택·설계·계획 문서를 만들고, 작업 카드 하나씩 구현·검증·리뷰·커밋한다. 결정과 경과는 저장소의 `docs/`에 남는다. 여러 프로젝트의 카드를 한 화면에서 보고 일을 시키는 데스크톱 앱 **Docket 보드**가 들어 있다. Windows에서는 따로 받는 [로컬 앱](apps/docket-board/README.md)으로도 쓴다 ([설명](plugins/docket/README.md)) |

Docket의 문서와 화면은 한국어다.

## 설치

[Claude Code](https://code.claude.com/docs/en/setup)를 먼저 설치하고 로그인한 뒤, 터미널(Windows는 PowerShell)에서 실행한다.

```
claude plugin marketplace add ludiclab-code/plugins
claude plugin install docket@ludiclab
```

이미 열려 있는 Claude Code에서는 `/reload-plugins`를 실행하거나 새로 시작하면 명령이 나온다.

## 업데이트

직접 추가한 마켓플레이스는 자동 갱신이 기본으로 꺼져 있다. `/plugin` → Marketplaces → `ludiclab`에서 켜거나, 직접 받는다.

```
claude plugin marketplace update ludiclab
claude plugin update docket@ludiclab
```

## 폴더 구조

```
plugins/                        저장소 루트 = 마켓플레이스
├── .claude-plugin/
│   └── marketplace.json        이 저장소의 플러그인 목록
├── plugins/                    배포되는 플러그인. 플러그인 하나 = 폴더 하나
│   └── <이름>/
│       ├── .claude-plugin/
│       │   └── plugin.json     이름, 버전, 설명, 사용자 옵션
│       ├── skills/             스킬마다 폴더 하나, 안에 SKILL.md
│       ├── agents/             서브에이전트
│       ├── hooks/              hooks.json
│       ├── scripts/            훅과 스킬이 돌리는 스크립트
│       ├── reference/          스킬이 함께 읽는 공통 규칙
│       ├── templates/          사용자의 프로젝트에 복사하는 문서 틀
│       └── README.md           사용자를 위한 설명 (한국어·영어)
├── .github/workflows/              Windows 앱의 릴리스 초안을 만드는 워크플로
├── apps/
│   └── docket-board/           Docket 보드의 Windows 앱. 따로 받음 (플러그인에 들지 않음)
├── docs/                       개발 문서 (배포되지 않음)
│   ├── README.md               문서 지도
│   ├── plan/                   단계, 작업 카드, 백로그
│   ├── decisions/              결정 기록 (ADR)
│   ├── spec/                   아키텍처
│   └── docket/                 현황, 개요, 일지
└── tools/                      저장소 관리 스크립트와 시험 도구 (배포되지 않음)
```

Docket에는 보드 화면을 담은 `board/`가 더 있다.

## 규칙

- 폴더 이름, `plugin.json`의 `name`, `marketplace.json` 항목의 `name`을 모두 같게 한다.
- 새 플러그인은 `plugins/<이름>/`을 만들고 `marketplace.json`의 `plugins`에 `{ "name": "<이름>", "source": "./plugins/<이름>", "description": "..." }`를 더한다. 위의 플러그인 표에도 한 줄 더한다.
- 플러그인은 자기 폴더 안의 파일만 쓴다. 설치하면 그 폴더만 복사되므로 다른 플러그인이나 저장소 루트의 파일을 참조할 수 없다. 여러 플러그인에 같은 파일이 필요하면 각 폴더에 복사본을 둔다.
- 개발 문서는 `docs/`에 둔다. 무엇이 어디 있는지는 [docs/README.md](docs/README.md)에 있다. `plugins/<이름>/` 안에 두면 설치할 때 함께 복사된다.
- README 하나에 한국어와 영어를 함께 두고, 제목을 눌러 바꿔 본다. 한국어가 원본이고, 고치면 영어도 같은 커밋에서 고친다.
- 커밋 메시지는 플러그인 이름으로 시작한다 (예: `docket: T-001 ...`). 저장소 공통 변경은 `repo:`로 시작한다.
- 플러그인 폴더에도 `LICENSE`를 두고 `plugin.json`에 `license`를 적는다. 설치하면 그 폴더만 복사된다.
- 사용자에게 변경을 보내려면 `plugin.json`의 `version`을 올린다. 버전을 올리지 않은 커밋은 설치된 쪽에 전달되지 않는다. Docket은 버전을 함께 맞출 곳이 더 있다 ([docs/tech-stack.md](docs/tech-stack.md)).

## 개발 중 시험

```
claude plugin validate .
claude plugin validate plugins/<이름>
claude --plugin-dir plugins/<이름>
python tools/docket-test/test_hooks.py
python tools/docket-test/check_links.py .
```

로컬 저장소를 마켓플레이스로 등록해 시험할 수도 있다: `claude plugin marketplace add <이 저장소의 로컬 경로>`. 고친 뒤에는 `/reload-plugins`로 다시 불러온다.

## 라이선스

Copyright (c) 2026 LudicLab-code. 따로 표시하지 않으면 이 저장소의 내용은 [CC BY-ND 4.0](LICENSE)을 따른다. 플러그인마다 추가 허락이 있을 수 있으니 각 플러그인의 README를 본다.

</details>
