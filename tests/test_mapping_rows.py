"""One test per MAPPING.md row. test_every_row_has_a_test keeps this file and MAPPING.md in step.

Report rows are checked on the fixtures' MigrationReport items and output files. Runtime rows run the
generated hooks.ts under Node through tests/harness/run_hook.mjs.
"""

from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT, items, make_harness, run_case

EVERY = "synthetic-everything"
RUNTIME = "synthetic-runtime"


def mapping_rows() -> list[str]:
    text = (ROOT / "MAPPING.md").read_text(encoding="utf-8")
    return re.findall(r"^\| (\d+[a-z]?) \|", text, re.MULTILINE)


def one(name, row, status, title=None):
    found = items(name, row, status, title)
    assert len(found) == 1, [(i.row, i.status, i.title) for i in run_case(name)[0].items if i.row == row]
    return found[0]


def file(name, rel) -> str:
    return run_case(name)[1][rel].decode("utf-8")


def report(name) -> str:
    return file(name, "MIGRATION-REPORT.md")


# ---------------------------------------------------------------- instructions


def test_row_1_root_claude_md_works_as_is():
    one(EVERY, "1", "as-is", "Root CLAUDE.md")
    one("top-down-learning", "1", "as-is", "Root CLAUDE.md")
    assert not any(k.endswith("AGENTS.md") and k.count("/") == 1 for k in run_case(EVERY)[1])


def test_row_1a_claude_md_and_agents_md_conflict():
    one("synthetic-conflict", "1a", "manual")


def test_row_2_dot_claude_claude_md():
    one("synthetic-conflict", "2", "manual")
    one(EVERY, "2", "manual")
    one("synthetic-dot-claude-only", "2", "converted")
    assert file("synthetic-dot-claude-only", "repo/AGENTS.md").startswith("# Instructions that live only")


def test_row_3_nested_claude_md_becomes_agents_md():
    one(EVERY, "3", "converted", "packages/api/CLAUDE.md")
    assert file(EVERY, "repo/packages/api/AGENTS.md") == "# API package\n\n- Validate every request with zod.\n"
    one(EVERY, "3", "manual", "packages/web/CLAUDE.md")
    assert "repo/packages/web/AGENTS.md" not in run_case(EVERY)[1]


def test_row_4_claude_local_md_is_never_copied():
    one(EVERY, "4", "manual")
    assert all("sandbox-7" not in d.decode("utf-8") for d in run_case(EVERY)[1].values())


def test_row_5_imports_are_manual_and_code_spans_and_emails_are_not_imports():
    item = one(EVERY, "5", "manual")
    assert "@docs/conventions.md" in item.title


def test_row_6_rule_without_paths_always_applies():
    one(EVERY, "6", "converted")
    assert file(EVERY, "repo/.capy/rules/testing.md").startswith("---\nalwaysApply: true\n---\n")


def test_row_7_rule_paths_become_globs():
    assert len(items(EVERY, "7", "converted")) == 2
    nested = one(EVERY, "7", "manual", "packages/api/.claude/rules/db.md")
    assert ".capy/rules/" in nested.reason
    assert len(items(EVERY, "7", "manual")) == 1, "root .claude/rules files are converted, never also listed as nested"
    text = file(EVERY, "repo/.capy/rules/frontend-components.md")
    assert '  - "src/**/*.ts"\n  - "src/**/*.tsx"\n  - "**/*.css"\n  - "README.md"\nalwaysApply: false' in text
    assert '  - "migrations/**/*.sql"\n  - "db/*.sql"' in file(EVERY, "repo/.capy/rules/sql.md")


def test_row_8_user_claude_md_is_only_suggested():
    one("synthetic-user-dir", "8", "manual")
    assert "My personal rules" not in report("synthetic-user-dir")


def test_row_9_user_rules():
    assert "rules/style.md" in one("synthetic-user-dir", "9", "manual").notes[0]


# ---------------------------------------------------------------- skills and commands


def test_row_10_skill_with_name_and_description_works_as_is():
    one(EVERY, "10", "as-is", "complete")
    one("top-down-learning", "10", "as-is", "ui-ux-pro-max")
    assert not any("/complete/" in k for k in run_case(EVERY)[1])


def test_row_11_skill_missing_fields_gets_claude_code_defaults():
    one(EVERY, "11", "converted", "no-description")
    one(EVERY, "11", "converted", "no-frontmatter")
    text = file(EVERY, "repo/.agents/skills/no-description/SKILL.md")
    assert text.startswith("---\nname: no-description\ndescription: >-\n  Summarise the open pull requests")
    assert "repo/.agents/skills/no-description/scripts/list.sh" in run_case(EVERY)[1]


def test_row_12_nested_skill_is_copied_to_the_root():
    one(EVERY, "12", "converted", "api-docs")
    assert "repo/.agents/skills/api-docs/SKILL.md" in run_case(EVERY)[1]


def test_row_13_commands_become_skills():
    one(EVERY, "13", "converted", "/deploy")
    one(EVERY, "13", "converted", "/frontend:Component_New")
    one(EVERY, "13", "manual", "/complete")
    one(EVERY, "13", "manual", "/empty")
    assert file(EVERY, "repo/.agents/skills/deploy/SKILL.md").startswith("---\nname: deploy\ndescription: >-\n  Deploy to an environment\n")


def test_row_13a_argument_placeholders_are_flagged():
    assert any("$ARGUMENTS" in n for n in one(EVERY, "13", "converted", "/deploy").notes)


def test_row_13a_named_arguments_and_claude_variables_are_flagged():
    notes = one(EVERY, "10", "as-is", "triage").notes
    assert any("named arguments ($branch, $issue)" in n for n in notes)
    assert any("CLAUDE_SKILL_DIR" in n for n in notes)


def test_row_13b_dynamic_context_is_flagged():
    assert any("dynamic context" in n for n in one(EVERY, "13", "converted", "/deploy").notes)
    assert "!" + chr(96) + "git branch --show-current" + chr(96) in file(EVERY, "repo/.agents/skills/deploy/SKILL.md")


def test_row_14_user_skills_are_listed_not_copied():
    one("synthetic-user-dir", "14", "manual")


def test_row_15_subagents_are_manual():
    one(EVERY, "15", "manual", "reviewer")
    one("synthetic-user-dir", "15", "manual")


# ---------------------------------------------------------------- hook events (run under Node)


def test_row_16_pre_tool_use(runtime):
    one(RUNTIME, "16", "converted", "pretooluse-1")
    assert runtime.bash("echo EXIT2")["blocked"] is True
    assert runtime.bash("echo fine")["blocked"] is False


def test_row_17_post_tool_use(runtime):
    runtime.clear()
    out = runtime.run("afterTool", {"tool": "bash", "input": {"command": "ls"}, "isError": False, "exitCode": 0, "summary": "ok", "durationMs": 7})
    assert out["contexts"] == []
    [record] = runtime.records("post")
    assert record["hook_event_name"] == "PostToolUse"
    assert record["tool_response"] == {"summary": "ok", "exitCode": 0}
    assert record["duration_ms"] == 7


def test_row_18_post_tool_use_failure(runtime):
    runtime.clear()
    out = runtime.run("afterTool", {"tool": "bash", "input": {"command": "ls"}, "isError": True, "exitCode": 1, "summary": "boom"})
    assert out["contexts"] == ["see docs/troubleshooting.md"]
    assert runtime.records("post") == []


def test_row_19_user_prompt_submit(runtime):
    assert runtime.run("userPrompt", {"text": "hi"})["contexts"] == ["Current sprint: 42"]
    out = runtime.run("userPrompt", {"text": "BLOCKME"})
    assert out["blocked"] and out["blockReason"] == "prompt blocked by exit 2"
    assert runtime.run("userPrompt", {"text": "JSONBLOCK"})["blockReason"] == "prompt blocked by json"


def test_row_20_stop_and_stop_hook_active(runtime):
    runtime.clear()
    first = runtime.run("stop", {"reason": "done", "attempt": 1, "maxAttempts": 3, "text": "all done"})
    assert first["blocked"] and first["blockReason"] == "tests are failing, keep going"
    second = runtime.run("stop", {"reason": "done", "attempt": 2, "maxAttempts": 3, "text": "really done"})
    assert second["blocked"] is False
    records = runtime.records("stop")
    assert [r["stop_hook_active"] for r in records] == [False, True]
    assert records[0]["last_assistant_message"] == "all done"
    new_turn = runtime.run("stop", {"reason": "done", "attempt": 1, "maxAttempts": 3})
    assert new_turn["blocked"] is True


def test_row_21_session_start(runtime):
    assert runtime.run("sessionStart", {"source": "start"})["contexts"] == ["session context"]
    assert runtime.run("sessionStart", {"source": "compact"})["contexts"] == ["after compact"]
    one(EVERY, "21", "manual", "sessionstart-2")


def test_row_22_pre_compact(runtime):
    assert runtime.run("beforeCompact", {"trigger": "soft"})["contexts"] == ["keep the open questions"]
    one(EVERY, "22", "manual", "precompact-2")


def test_row_23_events_capy_does_not_have():
    one(EVERY, "23", "manual", "Notification")
    one(EVERY, "23", "manual", "SubagentStop")


# ---------------------------------------------------------------- tool input


def test_row_24_bash_input(runtime):
    runtime.clear()
    runtime.bash("echo one", timeoutSeconds=12)
    record = runtime.records("pre")[-1]
    assert record["tool_name"] == "Bash"
    assert record["tool_input"] == {"command": "echo one", "timeout": 12000}
    out = runtime.bash("echo REWRITE")
    assert out["updatedInput"] == {"command": "echo rewritten", "timeoutSeconds": 5}


def _file_record(runtime):
    return runtime.records("pre-file")[-1]


def test_row_25_edit_input(runtime):
    runtime.clear()
    runtime.tool("edit", filePath="src/a.ts", oldString="a", newString="b", replaceAll=True)
    record = _file_record(runtime)
    assert record["tool_name"] == "Edit"
    assert record["tool_input"]["old_string"] == "a" and record["tool_input"]["new_string"] == "b"
    assert record["tool_input"]["replace_all"] is True


def test_row_26_write_input(runtime):
    runtime.clear()
    runtime.tool("write", filePath="notes.txt", content="hello")
    record = _file_record(runtime)
    assert record["tool_name"] == "Write" and record["tool_input"]["content"] == "hello"


def test_row_27_read_input(runtime):
    runtime.clear()
    runtime.tool("read", filePath="notes.txt", offset=3, limit=9)
    record = _file_record(runtime)
    assert record["tool_name"] == "Read"
    assert record["tool_input"]["offset"] == 3 and record["tool_input"]["limit"] == 9


def test_row_27a_relative_paths_become_absolute(runtime):
    runtime.clear()
    runtime.tool("read", filePath="src/x.ts")
    path = _file_record(runtime)["tool_input"]["file_path"].replace("\\", "/")
    assert path == (runtime.repo / "src" / "x.ts").as_posix()


PATCH = "*** Begin Patch\n*** Add File: docs/new.md\n+hello\n*** Update File: src/a.ts\n@@\n-old\n+new\n*** End Patch"


def test_row_28_apply_patch_is_split_into_write_and_edit(runtime):
    runtime.clear()
    assert runtime.tool("apply_patch", patch=PATCH, filePaths=["docs/new.md", "src/a.ts"])["blocked"] is False
    records = runtime.records("pre-file")
    assert [(r["tool_name"], r["tool_input"]["file_path"].replace("\\", "/").rsplit("/", 2)[-2:]) for r in records] == [
        ("Write", ["docs", "new.md"]), ("Edit", ["src", "a.ts"])]
    assert records[1]["tool_input"]["old_string"] == "old" and records[1]["tool_input"]["new_string"] == "new"
    env_patch = PATCH.replace("docs/new.md", ".env")
    out = runtime.tool("apply_patch", patch=env_patch, filePaths=[".env", "src/a.ts"])
    assert out["blocked"] and "Read(./.env)" in out["blockReason"]


def test_row_29_tools_capy_cannot_hook():
    one(EVERY, "29", "manual", "pretooluse-3")
    mcp = one(EVERY, "29", "manual", "pretooluse-7")
    assert "the MCP tools it names" in mcp.reason and "()" not in mcp.reason


def test_row_30_common_input(runtime):
    runtime.clear()
    runtime.bash("echo common")
    record = runtime.records("pre")[-1]
    assert record["session_id"] == "TEST-1"
    assert record["hook_event_name"] == "PreToolUse"
    assert record["cwd"].replace("\\", "/") == runtime.repo.as_posix()
    assert "transcript_path" not in record
    assert any("transcript_path" in n for n in one(RUNTIME, "16", "converted", "pretooluse-1").notes)


def test_row_31_claude_project_dir(runtime):
    runtime.clear()
    runtime.bash("echo dir")
    assert runtime.records("pre"), "the hook ran through ${CLAUDE_PROJECT_DIR}"
    cwd = (runtime.repo / ".out" / "pre-cwd.txt").read_text().strip().lower()
    assert cwd.endswith("/repo"), cwd


# ---------------------------------------------------------------- hook results


def test_row_32_exit_2(runtime):
    out = runtime.bash("echo EXIT2")
    assert out["blocked"] and out["blockReason"] == "blocked by exit 2"


def test_row_33_json_decisions(runtime):
    assert runtime.bash("echo JSONDENY")["blockReason"] == "denied by json"
    assert runtime.bash("echo LEGACYBLOCK")["blockReason"] == "legacy block"


def test_row_34_other_failures_do_not_block(runtime):
    for command in ("echo EXIT1", "echo BADJSON"):
        out = runtime.bash(command)
        assert out["blocked"] is False
        assert out["warnings"] and out["warnings"][0]["hookId"] == "pretooluse-1"


def test_row_35_on_failure_block(runtime):
    out = runtime.bash("failhard now")
    assert out["blocked"] and "pretooluse-3" in out["blockReason"]


def test_row_36_ask_becomes_block(runtime):
    out = runtime.bash("echo ASKME")
    assert out["blocked"] and "ask the user" in out["blockReason"] and "needs a human" in out["blockReason"]


def test_row_37_allow_is_a_no_op(runtime):
    assert runtime.bash("echo ALLOWME")["blocked"] is False
    assert runtime.bash("echo ALLOWME && git push origin main")["blocked"] is True
    assert any('"defer"' in n for n in one(RUNTIME, "16", "converted", "pretooluse-1").notes)


def test_row_38_continue_false_is_reported_to_the_agent(runtime):
    out = runtime.bash("echo CONTINUEFALSE")
    assert out["blocked"] is False
    assert any("requested the turn to end: enough for today" in c for c in out["contexts"])


def test_row_39_system_message_is_labelled(runtime):
    out = runtime.bash("echo SYSMSG")
    assert out["contexts"] == ["Message for the user from hook pretooluse-1: tell the user hello"]


def test_row_40_timeouts(runtime):
    out = runtime.bash("sleep 1")
    assert out["blocked"] is False
    assert any("timed out after 2s" in w["message"] for w in out["warnings"])
    assert any("lowered from 900s to 300s" in n for n in one(EVERY, "20", "converted", "stop-1").notes)
    stop_notes = " ".join(one(EVERY, "20", "converted", "stop-1").notes)
    assert "systemMessage is dropped" in stop_notes and "reaches the agent" not in stop_notes
    assert "reaches the agent labelled" in " ".join(one(EVERY, "16", "converted", "pretooluse-1").notes)


def test_row_41_registration_order(runtime):
    assert runtime.bash("echo order")["matchedIds"] == ["pretooluse-1", "pretooluse-3", "pretooluse-4", "permission-rules"]
    assert any("in parallel" in n for n in one(RUNTIME, "16", "converted", "pretooluse-1").notes)


def test_row_42_if_filter(runtime):
    assert runtime.bash("echo failhard")["blocked"] is False
    assert runtime.bash("failhard x")["blocked"] is True
    one(EVERY, "16", "converted", "pretooluse-4")


def test_row_42_if_pattern_says_more_than_the_command_name(tmp_path):
    """cc:hooks:469: a pattern with more than the command name runs the hook anyway on $() and $VAR."""
    runtime = make_harness(tmp_path, "synthetic-if-substitution")
    assert runtime.bash("echo $(date)")["blocked"] is True
    assert runtime.bash("echo $BRANCH")["blocked"] is True
    assert runtime.bash("echo hello")["blocked"] is False
    assert runtime.bash("git push origin main")["blocked"] is True


def test_row_43_async_hooks_are_manual():
    one(EVERY, "43", "manual", "pretooluse-6")


def test_row_44_non_command_hooks_are_manual():
    one(EVERY, "44", "manual", "pretooluse-5")


def test_row_45_shell(runtime):
    one(EVERY, "45", "manual", "sessionstart-3")
    assert runtime.bash("echo shell")["warnings"] == []
    text = file(RUNTIME, "capy-plugin/hooks.ts")
    assert 'ctx.exec(shell, ["-c", hook.command], options)' in text
    assert 'return "sh";' in text


def test_row_46_device_approval_is_explained():
    assert "approve the plugin" in report(RUNTIME)


def test_row_46a_disable_all_hooks():
    assert len(items("synthetic-hooks-disabled", "46a", "manual")) == 2
    assert not any(k.startswith("capy-plugin/") for k in run_case("synthetic-hooks-disabled")[1])


def test_row_46a_local_setting_overrides_project_setting():
    files = run_case("synthetic-hooks-enabled-local")[1]
    assert items("synthetic-hooks-enabled-local", "46a") == []
    assert any(k.startswith("capy-plugin/") for k in files)


# ---------------------------------------------------------------- permission rules


def test_row_47_bash_deny(runtime):
    for command in ("rm -rf /tmp/x", "cd x && rm -rf y", "FOO=1 timeout 30 rm -rf y", "rm -rf y | tee log.txt"):
        out = runtime.bash(command)
        assert out["blocked"] and "Bash(rm -rf *)" in out["blockReason"], command
    # A $() body is checked as its own subcommand too, but an "if" hook runs on it first, as in
    # Claude Code (cc:hooks:469), so only the block itself is asserted here.
    assert runtime.bash("echo $(rm -rf y)")["blocked"] is True
    assert runtime.bash("rm -r y")["blocked"] is False


def test_row_48_read_deny(runtime):
    assert runtime.tool("read", filePath=".env")["blocked"] is True
    assert runtime.tool("read", filePath=str(runtime.repo / ".env"))["blocked"] is True
    assert runtime.tool("write", filePath=".env", content="x")["blocked"] is True
    assert runtime.tool("read", filePath="src/.env")["blocked"] is False


def test_row_49_edit_deny(runtime):
    one(RUNTIME, "49", "converted", "Edit(/config/**)")
    assert runtime.tool("edit", filePath="config/prod.json", oldString="a", newString="b")["blocked"] is True
    assert runtime.tool("write", filePath="config/deep/x.json", content="{}")["blocked"] is True
    assert runtime.tool("read", filePath="config/prod.json")["blocked"] is False
    assert runtime.tool("edit", filePath="src/config/prod.json", oldString="a", newString="b")["blocked"] is False


def test_row_50_path_rules_claude_code_ignores():
    one(EVERY, "50", "manual", "Write(docs/**)")
    one(EVERY, "50", "manual", "Bash(command:curl *)")


def test_row_51_rules_on_tools_capy_cannot_hook():
    one(EVERY, "51", "manual", "WebFetch(domain:example.com)")
    one(EVERY, "51", "manual", "mcp__*")
    one(EVERY, "51", "manual", "Bash(run_in_background:true)")


def test_row_52_ask_rules_block_with_ask_message(runtime):
    out = runtime.bash("git push origin main")
    assert out["blocked"] and "ask the user" in out["blockReason"]
    one(EVERY, "52", "converted", "Edit(package.json)")
    section = report(EVERY).split("## Ask rules become hard blocks")[1].split("## ")[0]
    assert "2 ask rule(s)" in section and "cover a whole program" not in section


def test_row_52_whole_program_ask_rules_are_called_out(tmp_path):
    from cc2capy.cli import migrate, render
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"ask": ["Bash(npm *)", "Bash(rm:*)", "Bash(git push *)"]}}))
    text = render(migrate(tmp_path, tmp_path))["MIGRATION-REPORT.md"].decode("utf-8")
    section = text.split("## Ask rules become hard blocks")[1].split("## ")[0]
    assert "- `Bash(npm *)`" in section and "- `Bash(rm:*)`" in section and "git push" not in section


def test_row_53_allow_rules():
    one(EVERY, "53", "manual", "2 allow rule(s)")


def test_row_54_default_mode():
    one(EVERY, "54", "manual", "defaultMode")


# ---------------------------------------------------------------- MCP


def mcp_import() -> dict:
    return json.loads(file(EVERY, "mcp-import.json"))


def test_row_55_mcp_servers_go_to_the_import_file():
    for name in ("docs", "github", "db"):
        one(EVERY, "55", "manual", f"MCP server {name}")
    servers = mcp_import()["mcpServers"]
    assert servers["docs"]["headers"]["Authorization"] == "Bearer ${DOCS_AUTHORIZATION}"
    assert servers["db"]["env"]["DB_PASSWORD"] == "${DB_PASSWORD}"
    assert servers["db"]["env"]["DB_HOST"] == "localhost"


def test_row_55_urls_with_passwords_are_not_copied():
    note = " ".join(one(EVERY, "55", "manual", "MCP server db").notes)
    assert "env.DATABASE_URL" in note
    assert "fake-password@localhost" not in file(EVERY, "mcp-import.json")
    assert mcp_import()["mcpServers"]["db"]["env"]["DATABASE_URL"] == "${DB_DATABASE_URL}"


def test_row_56_variable_references_are_listed():
    assert any("GITHUB_TOKEN" in n for n in one(EVERY, "55", "manual", "MCP server github").notes)
    assert mcp_import()["mcpServers"]["github"]["headers"]["Authorization"] == "Bearer ${GITHUB_TOKEN}"


def test_row_57_stdio_servers_are_flagged():
    assert any(n.startswith("STDIO server") for n in one(EVERY, "55", "manual", "MCP server db").notes)


def test_row_58_mcp_approval_lists():
    one(EVERY, "58", "manual", "enabledMcpjsonServers")


# ---------------------------------------------------------------- other settings


def test_row_59_status_line():
    one(EVERY, "59", "manual", "statusLine")


def test_row_60_env_names_but_not_values():
    item = one(EVERY, "60", "manual", "env")
    assert item.notes == ["`FAKE_API_TOKEN`", "`NODE_ENV`"]


def test_row_61_other_keys():
    one(EVERY, "61", "manual", "model")


def test_row_62_local_settings_are_labelled():
    one(EVERY, "47", "converted", "Bash(sudo *) (local)")
    one(EVERY, "53", "manual", "1 allow rule(s) (local)")


def test_row_63_user_settings():
    assert len(items("synthetic-user-dir", "63", "manual")) == 2


def test_row_64_unknown_claude_entries():
    one("top-down-learning", "64", "manual", ".claude/launch.json")
    one(EVERY, "64", "manual", ".claude/output-styles/")


def test_every_row_has_a_test():
    rows = mapping_rows()
    assert len(rows) == len(set(rows))
    tested = {name[len("test_row_"):].split("_", 1)[0] for name in globals() if name.startswith("test_row_")}
    assert set(rows) == tested
