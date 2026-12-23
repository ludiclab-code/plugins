# ludiclab 플러그인 모음

ludiclab-code가 만드는 Claude Code 플러그인을 모아 둔 저장소다. 저장소 자체가 마켓플레이스(`ludiclab`)이고, 플러그인 여러 개를 함께 담는다.

## 설치

```
claude plugin marketplace add ludiclab-code/plugins
claude plugin install <플러그인 이름>@ludiclab
```

직접 추가한 마켓플레이스는 자동 갱신이 기본으로 꺼져 있다. `/plugin` → Marketplaces → `ludiclab`에서 켜거나, `claude plugin update <플러그인 이름>@ludiclab`으로 받는다.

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
│       ├── agents/
│       ├── hooks/              hooks.json + 훅 스크립트
│       ├── reference/          스킬이 함께 읽는 공통 규칙
│       ├── templates/
│       └── README.md           사용자를 위한 설명
├── docs/                       개발 문서 (배포되지 않음)
│   └── <이름>/                 플러그인마다 개요, 계획, 결정, 일지
└── tools/                      저장소 관리 스크립트와 시험 도구 (배포되지 않음)
```

## 규칙

- 폴더 이름, `plugin.json`의 `name`, `marketplace.json` 항목의 `name`을 모두 같게 한다.
- 새 플러그인은 `plugins/<이름>/`을 만들고 `marketplace.json`의 `plugins`에 `{ "name": "<이름>", "source": "./plugins/<이름>", "description": "..." }`를 더한다.
- 플러그인은 자기 폴더 안의 파일만 쓴다. 설치하면 그 폴더만 복사되므로 다른 플러그인이나 저장소 루트의 파일을 참조할 수 없다. 여러 플러그인에 같은 파일이 필요하면 각 폴더에 복사본을 둔다.
- 개발 문서는 `docs/<이름>/`에 둔다. `plugins/<이름>/` 안에 두면 설치할 때 함께 복사된다.
- 커밋 메시지는 플러그인 이름으로 시작한다 (예: `docket: T-001 ...`). 저장소 공통 변경은 `repo:`로 시작한다.
- 플러그인 폴더에도 `LICENSE`를 두고 `plugin.json`에 `license`를 적는다. 설치하면 그 폴더만 복사된다.
- 사용자에게 변경을 보내려면 `plugin.json`의 `version`을 올린다. 버전을 올리지 않은 커밋은 설치된 쪽에 전달되지 않는다.

## 개발 중 시험

```
claude plugin validate .
claude plugin validate plugins/<이름>
claude --plugin-dir plugins/<이름>
```

로컬 저장소를 마켓플레이스로 등록해 시험할 수도 있다: `claude plugin marketplace add <이 저장소의 로컬 경로>`. 고친 뒤에는 `/reload-plugins`로 다시 불러온다.

## 라이선스

Copyright (c) 2026 ludiclab-code. 따로 표시하지 않으면 이 저장소의 내용은 [CC BY-ND 4.0](LICENSE)을 따른다. 플러그인마다 추가 허락이 있을 수 있으니 각 플러그인의 README를 본다.
