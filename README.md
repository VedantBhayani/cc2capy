# cc2capy

Every team that moves from Claude Code to Capy rebuilds the same pile by hand. The `CLAUDE.md` that Capy may or may not read. The slash commands that are now skills. The path-scoped rules that need a different frontmatter. The eight hooks bolted into `.claude/settings.json`, whose `PreToolUse` deny and `permissionDecision: "deny"` logic has to become TypeScript in a Capy plugin, with the exit codes, matchers and `$CLAUDE_PROJECT_DIR` still working. Nobody wants to do that from a blog post, and guessing is worse than not migrating: a hook that silently stops blocking `rm -rf` looks exactly like a hook that works until the day it matters. cc2capy reads a Claude Code project, writes the Capy equivalents it can prove from both tools' documentation and source, and puts everything else in `MIGRATION-REPORT.md` with a reason, so the list of things you still have to do by hand is written down instead of discovered later.

It reads. It does not modify your repository. It has no dependencies beyond the Python standard library.

## Install

Needs Python 3.11 or newer and, for the hook tests below, Node.

```
pipx install git+https://github.com/VedantBhayani/cc2capy
# or, from a clone
pip install .
```

## Run it

From your repository root, the folder Claude Code runs in:

```
$ cd ~/code/my-project
$ cc2capy .
cc2capy 0.1.0: my-project
  works as-is: 2   converted: 6   manual: 0
  wrote 3 file(s) to /Users/you/code/my-project/cc2capy-out/my-project
  read /Users/you/code/my-project/cc2capy-out/my-project/MIGRATION-REPORT.md
```

Nothing is written into your source tree; the output folder is always `./cc2capy-out/<project name>/`, and re-running replaces that folder. Three optional flags:

- `--out DIR` writes somewhere else. A path inside the repository needs `--allow-in-repo`.
- `--repo-root DIR` for a Claude Code project that sits in a subfolder of a larger repository.
- `--user-dir DIR` points at your `~/.claude`, so the report can list your personal items. They are never copied.

## Before and after

```
my-project/                          cc2capy-out/my-project/
├── CLAUDE.md                        ├── MIGRATION-REPORT.md
├── .claude/                         ├── capy-plugin/
│   ├── settings.json                │   ├── plugin.json
│   ├── rules/testing.md             │   └── hooks.ts        <- your hooks + deny/ask rules
│   ├── skills/release/SKILL.md      ├── mcp-import.json     <- if you had .mcp.json
│   └── commands/deploy.md           └── repo/              <- copy over your repository
├── .mcp.json                            ├── .agents/skills/deploy/SKILL.md
└── packages/api/CLAUDE.md               ├── .agents/skills/release/  (unchanged)
                                         ├── .capy/rules/testing.md
                                         └── packages/api/AGENTS.md
```

`repo/` mirrors your repository, so `cp -r cc2capy-out/my-project/repo/. .` applies it. `capy-plugin/` is a Capy plugin: open a Capy thread in the repository, ask Capy to save that folder with `plugin_save`, review the hooks, and add it. `MIGRATION-REPORT.md` sorts every item into three lists:

- **Works in Capy as-is.** Nothing to do, and why (for example a root `CLAUDE.md`, which Capy reads when there is no `AGENTS.md`).
- **Converted.** What was written, where, and every behavioural difference from Claude Code.
- **Manual.** What was not converted and what you can do instead.

## What it maps

The full table, with a documentation citation for every cell and a note on why each risky decision went the way it did, is in [MAPPING.md](MAPPING.md). Summary:

| Claude Code | Capy | cc2capy |
| --- | --- | --- |
| Root `CLAUDE.md` | read as a fallback for `AGENTS.md` | as-is |
| Root `CLAUDE.md` and `AGENTS.md` together | only `AGENTS.md` | manual: merge them |
| `.claude/CLAUDE.md` | one root file only | converted to `AGENTS.md` when no root file exists, else manual |
| Nested `dir/CLAUDE.md` | nested `dir/AGENTS.md` | converted; nested `CLAUDE.md` is not read |
| `CLAUDE.local.md` | personal Drive `AGENTS.md` | manual, never copied |
| `@path` imports | not documented | manual |
| `.claude/rules/*.md` without `paths` | `.capy/rules/*.md`, `alwaysApply: true` | converted |
| `.claude/rules/*.md` with `paths` | `globs:` | converted, braces expanded |
| `~/.claude/CLAUDE.md`, `~/.claude/rules/` | personal Drive `AGENTS.md` | listed only |
| Skill with `name` and `description` | read in place | as-is |
| Skill missing either field | skipped by Capy | converted, Claude Code's defaults added |
| Skill below the repository root | not read | converted to `.agents/skills/` |
| `$ARGUMENTS`, `$N`, `` !`cmd` `` in skills | not substituted, not run | converted, flagged in the report |
| `.claude/commands/*.md` | repository skills | converted, invoked with `/name` or `$name` |
| `~/.claude/skills/`, `~/.claude/agents/` | personal Drive skills; no subagent files | listed only |
| `PreToolUse` | `beforeTool` | converted |
| `PostToolUse`, `PostToolUseFailure` | `afterTool` (`isError`) | converted, `tool_response` approximated |
| `UserPromptSubmit` | `userPrompt` | converted |
| `Stop` | `stop` | converted, `stop_hook_active` reproduced |
| `SessionStart` | `sessionStart` (`start`/`compact`) | converted, `clear`/`fork` dropped |
| `PreCompact` | `beforeCompact` | converted, `manual` trigger dropped |
| `Notification`, `SubagentStop`, `SessionEnd`, … | none | manual |
| `Bash`, `Edit`, `Write`, `Read` tool inputs | `bash`, `edit`, `write`, `read` | converted, renamed |
| A relative `file_path` | raw `path` | converted to absolute |
| (none) | `apply_patch` | converted: a patch is split into the Write/Edit calls it amounts to |
| Tools Capy has no hook for (`WebFetch`, `Glob`, `Grep`, `Agent`, `mcp__*`, …) | none | manual |
| Hook input fields | `threadCode`, `repoDir` | converted; `transcript_path`, `permission_mode`, `tool_use_id` are absent and the report says so |
| `$CLAUDE_PROJECT_DIR` | passed to every command | converted |
| Exit code 2 | `block` (turn events), `context` (tool-result events) | converted |
| Exit 0 with JSON | `block`, `context`, `input` | converted, per event |
| Other exit code, bad JSON | does not block | converted |
| `onFailure: "block"` | `onFailure: "block"` | converted on `beforeTool`/`userPrompt` |
| `permissionDecision: "deny"` | `block` | converted |
| `permissionDecision: "ask"` | no approval prompt | converted to a block that tells the agent to ask you |
| `permissionDecision: "allow"` | nothing to allow | converted to a no-op |
| `continue: false`, `stopReason` | no turn control | converted: reported to the agent as context |
| `systemMessage` | shown to the agent only | converted, labelled "Message for the user from hook …" |
| `timeout` (600 s default) | per-event maxima (60–300 s) | converted, lowered and reported |
| Hooks run in parallel | in registration order | converted; side effects may reorder |
| `if` filter, `async`, `http`/`prompt`/`agent` hooks | none | first converted, others manual |
| Shell hooks on Windows | `ctx.exec` has no shell | converted: `sh -c`, or Git Bash found on the machine |
| `deny`/`ask` `Bash(...)` rules | `beforeTool` on `bash` | converted; subcommands, `&&`, `$()`, wrappers handled |
| `Read(...)` rules | `beforeTool` on `read`, `edit`, `write` | converted, Claude Code's path anchoring |
| `Edit(...)` rules | `beforeTool` on `edit`, `write`, `apply_patch` | converted |
| `Write(path)` rules | n/a | not converted: Claude Code never matched them either |
| Rules on `WebFetch`, `mcp__*`, tool parameters | none | manual |
| `allow` rules | no approvals to skip | nothing to do |
| `defaultMode`, sandbox settings | none | manual |
| `.mcp.json` | Settings → MCP & plugins → Add → paste `mcp-import.json` | converted to an import file, credentials replaced with placeholders |
| `env`, `model`, `statusLine`, `enabledMcpjsonServers` | Setup, secrets, or nothing | manual, names listed, values never copied |
| `.claude/settings.local.json` | same plugin | converted, every item labelled `(local)` |
| `~/.claude/settings.json` hooks and rules | personal plugin | listed only |
| Unknown files under `.claude/` | none | manual, listed |

## Honest limits

- **Hooks: tested in Capy on a paired Windows device; not yet on a cloud machine.** The plugin generated for `fixtures/agentphone-inbound-guard` was saved, added, and approved on a device, and in a real Capy thread it blocked `git push … --dry-run` (an ask rule), `twine upload --help` (a deny rule) and a read of `.env` (a `Read(./.env)` deny), while `git status` ran normally. The exact messages are in [docs/capy-demo.md](docs/capy-demo.md). Every other event path (Stop, SessionStart, UserPromptSubmit, PostToolUse, PreCompact, timeouts, exit codes) is tested only against a replica of Capy's hook runner in `tests/harness/run_hook.mjs`.
- Hooks never run unapproved on your own computer; Capy asks per device. Cloud machines and paired devices differ: on a paired device Capy uses remote MCP servers only, and a hook command needs its tools installed on the machine that runs the thread. The report flags the commands it expects (`node`, `jq`, `python`, …).
- `ask` rules become hard blocks, because Capy has no approval prompt. A broad rule such as `Bash(npm *)` means Capy can never run npm; the report lists those rules so you can delete the ones you would always approve before adding the plugin.
- You must commit `repo/`. Capy finds nested `AGENTS.md` files only when git tracks them, and reads repository files from the branch a thread starts on.
- `apply_patch` is the one place where Capy's tool is split into Claude Code's: one patch becomes several Write/Edit checks, so a hook runs once per hunk and an `updatedInput` rewrite inside a patch is reported rather than applied.
- Coverage is per-file configuration, not behaviour. A hook whose script lives outside the project (`~/bin/foo`, an installed CLI) is converted with a command that may not exist on the Capy machine; the report says which commands it cannot see.
- Nothing is copied that looks like a credential. Values in `.mcp.json` become `${PLACEHOLDER}` entries in `mcp-import.json` for you to fill in.
- Personal (`~/.claude`) items are listed, never migrated. The closest equivalent is the `AGENTS.md` in your personal Drive.

## Development

```
python -m pytest -q            # 108 tests, includes Node harness runs
CC2CAPY_UPDATE_GOLDEN=1 python -m pytest -q   # regenerate tests/golden after an intended change
```

`fixtures/` holds twelve Claude Code setups: four taken from real projects (two with real hooks and a real skill, a real project with a personal skill, and `claude-code-spend-stop`'s demo client) and eight synthetic ones that cover every remaining row of the table. `tests/golden/` pins their exact output, and `tests/test_mapping_rows.py` asserts one test per MAPPING row, failing if a row has no test. See [fixtures/README.md](fixtures/README.md) for what each one exercises and why the published `CLAUDE.md` files are placeholders.

## License

MIT.
