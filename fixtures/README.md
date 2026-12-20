# Fixtures

Read-only copies of real Claude Code setups, plus synthetic ones that cover the rest of MAPPING.md.
No .env files and no secrets are copied. Golden outputs live in `tests/golden/<fixture>/`.

| Fixture | Source | What was copied |
| --- | --- | --- |
| `agentphone-hosted-text` | the author's agentphone-hosted-text project | `.claude/settings.json` and `tools/stop_hook.py` verbatim. CLAUDE.md is a placeholder, see below. |
| `agentphone-inbound-guard` | the author's agentphone-inbound-guard project | `.claude/settings.json` and `.claude/skills/be-ambitious/` verbatim. CLAUDE.md is a placeholder. |
| `top-down-learning` | the author's learning workspace | `.claude/skills/ui-ux-pro-max/SKILL.md` and its MIT LICENSE (not the 3.7 MB of data files, which the converter never reads for a skill that works as-is). `.claude/launch.json` with local paths replaced. CLAUDE.md is a placeholder. |
| `claude-code-spend-stop` | github.com/VedantBhayani/claude-code-spend-stop | `demo-clients/acme/.claude/settings.json`, `demo-clients/acme/budget.json`, `bin/spend-stop` and LICENSE verbatim. Run with `--repo-root fixtures/claude-code-spend-stop` on `demo-clients/acme`, the folder Claude Code runs in. |
| `synthetic-everything` | written for cc2capy | One project that exercises every other MAPPING row. Every credential in it is fake. |
| `synthetic-conflict` | written for cc2capy | Root CLAUDE.md and AGENTS.md together, plus .claude/CLAUDE.md. |
| `synthetic-dot-claude-only` | written for cc2capy | Only .claude/CLAUDE.md, which becomes the root AGENTS.md. |
| `synthetic-runtime` | written for cc2capy | Small `sh` hooks that answer with every Claude Code exit code and JSON decision, plus one hook per path-rule kind. `tests/test_mapping_rows.py` runs these through the Node harness. |
| `synthetic-hooks-disabled` | written for cc2capy | `disableAllHooks: true` in both settings files, which must produce a report and no plugin. |
| `synthetic-hooks-enabled-local` | written for cc2capy | `disableAllHooks: true` in project settings and `false` in local settings: the local value wins, as in Claude Code. |
| `synthetic-if-substitution` | written for cc2capy | One `if` filter, for the rule that a pattern naming more than the command runs the hook on `$()` and `$VAR` too. |
| `synthetic-user-dir` | written for cc2capy | A fake ~/.claude for the user-level rows. |

**Placeholders.** The real CLAUDE.md files hold private project notes, so they aren't published here. cc2capy only
reads a root CLAUDE.md to report it as working as-is and to look for @imports, and none of the real files has an
import, so a placeholder exercises the same path. The real files were checked by running cc2capy on the original
folders, read-only.
