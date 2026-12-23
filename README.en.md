# LudicLab plugins

[한국어](README.md) | **English**

A collection of [Claude Code](https://code.claude.com/docs/en/overview) plugins by LudicLab-code. The repository itself is the marketplace (`ludiclab`) and can hold several plugins.

## Plugins

| Name | What it does | Details |
| --- | --- | --- |
| **Docket** (`docket`) | Document-driven development. It interviews you to write the product, tech stack, design and plan documents, then implements, verifies, reviews and commits one task card at a time. Decisions and history stay in the repository's `docs/`. It includes **Docket Board**, a desktop app that shows the cards of several projects on one screen and lets you hand work to Claude | [English](plugins/docket/README.en.md) · [한국어](plugins/docket/README.md) |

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
│       ├── README.md           user guide (Korean)
│       └── README.en.md        user guide (English)
├── docs/                       development documents (not published)
│   └── <name>/                 overview, plan, decisions and log per plugin
└── tools/                      maintenance and test tools (not published)
```

Docket also has `board/`, which holds the board's page.

## Rules

- The folder name, `name` in `plugin.json` and `name` in the `marketplace.json` entry must match.
- To add a plugin, create `plugins/<name>/` and add `{ "name": "<name>", "source": "./plugins/<name>", "description": "..." }` to `plugins` in `marketplace.json`. Add a row to the plugin table above too.
- A plugin uses only files inside its own folder. Installing copies just that folder, so it cannot refer to other plugins or to files at the repository root. If several plugins need the same file, each keeps its own copy.
- Development documents go in `docs/<name>/`. Anything inside `plugins/<name>/` is copied on install.
- The Korean README (`README.md`) is the original. When it changes, update the English one (`README.en.md`) in the same commit.
- Commit messages start with the plugin name (for example `docket: T-001 ...`). Changes to the whole repository start with `repo:`.
- Each plugin folder has its own `LICENSE`, and `plugin.json` states the `license`, because only that folder is copied on install.
- To deliver a change to users, raise `version` in `plugin.json`. Commits that do not raise it never reach installed copies.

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
