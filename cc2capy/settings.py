"""Hooks, permission rules and the other keys of .claude/settings.json and settings.local.json."""

from __future__ import annotations

import json
import re

from .envcheck import check_command
from .model import CONVERTED, MANUAL, Item, Project, Result

# Claude Code event -> (Capy event, MAPPING row)
EVENTS = {
    "PreToolUse": ("beforeTool", "16"),
    "PostToolUse": ("afterTool", "17"),
    "PostToolUseFailure": ("afterTool", "18"),
    "UserPromptSubmit": ("userPrompt", "19"),
    "Stop": ("stop", "20"),
    "SessionStart": ("sessionStart", "21"),
    "PreCompact": ("beforeCompact", "22"),
}
TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure"}
MATCHER_EVENTS = TOOL_EVENTS | {"SessionStart", "PreCompact"}

# Seconds: (default, maximum) per Capy event (plugins/hooks.md; the same values in Capy desktop 0.12.1).
CAPY_TIMEOUTS = {
    "sessionStart": (15, 60), "userPrompt": (15, 60), "beforeTool": (30, 300),
    "afterTool": (30, 300), "stop": (30, 300), "beforeCompact": (15, 60),
}
# Claude Code tools a matcher can name (cc:hooks:1900), and the ones Capy can hook.
CLAUDE_TOOLS = ["Bash", "PowerShell", "Edit", "Write", "Read", "Glob", "Grep", "Agent", "Workflow",
                "WebFetch", "WebSearch", "AskUserQuestion", "ExitPlanMode", "NotebookEdit", "Monitor",
                "mcp__server__tool"]
CAPY_MATCH = {"Bash": ["bash"], "Edit": ["edit", "apply_patch"], "Write": ["write", "apply_patch"], "Read": ["read"]}
CAPY_MATCH_ORDER = ["bash", "edit", "write", "apply_patch", "read"]

EVENT_NOTES = {
    "PreToolUse": ['If this hook prints permissionDecision "allow" or "defer", it changes nothing here: Capy runs '
                   'the call unless something blocks it.'],
    "PostToolUse": [
        "tool_response is approximated as {summary, exitCode}: Capy doesn't pass Claude Code's per-tool result.",
        "updatedToolOutput has no Capy equivalent and is ignored.",
    ],
    "PostToolUseFailure": ["error is built from Capy's summary and exit code."],
    "UserPromptSubmit": ["sessionTitle and suppressOriginalPrompt are ignored."],
    "Stop": [
        "Capy allows 3 blocked stops in a row per turn; Claude Code allows 8.",
        "stop_hook_active is tracked by the plugin itself (see MAPPING row 20).",
    ],
    "SessionStart": [
        "Capy's start covers Claude Code's startup and resume, so the hook may run more often.",
        "initialUserMessage, sessionTitle, watchPaths and reloadSkills are ignored.",
    ],
    "PreCompact": [
        "Capy preserves the output verbatim in the summary; Claude Code treats it as instructions for the summary.",
        "Blocking compaction has no Capy equivalent and is ignored.",
    ],
}
COMMON_NOTE = ("transcript_path, permission_mode and tool_use_id aren't sent; session_id is the Capy thread "
               "code. Capy runs hooks one after another in hooks.ts order, while Claude Code runs matching hooks in "
               "parallel, so side effects can happen in a different order.")
MESSAGE_NOTE = " A systemMessage reaches the agent labelled as a message for the user."
NO_MESSAGE_EVENTS = {"Stop", "PreCompact"}
NO_MESSAGE_NOTE = (" A systemMessage is dropped: Claude Code doesn't show one on this event either "
                   "(cc:hooks:3592 for PreCompact, and Stop has no message channel).")

RULE = re.compile(r"^([A-Za-z0-9_*\-]+)(?:\((.*)\))?$", re.DOTALL)
TOOL_PARAMS = {
    "Bash": {"command", "description", "timeout", "run_in_background"},
    "Read": {"file_path", "offset", "limit"},
    "Edit": {"file_path", "old_string", "new_string", "replace_all"},
    "Write": {"file_path", "content"},
}
HANDLED_KEYS = {"hooks", "permissions", "disableAllHooks", "$schema"}


def parse_rule(text: str):
    """Returns (tool, specifier) or None when the rule isn't Tool or Tool(specifier)."""
    m = RULE.match(text.strip())
    if m is None:
        return None
    return m.group(1), m.group(2)


def _param_rule(tool: str, spec: str | None) -> str | None:
    if spec is None:
        return None
    m = re.match(r"^\s*([A-Za-z_]+)\s*:(?!\*$)", spec)
    if m and m.group(1) in TOOL_PARAMS.get(tool, set()):
        return m.group(1)
    return None


def rule_entry(text: str, kind: str, source: str) -> tuple[dict | None, str]:
    """A PermissionRule for hooks.ts, or (None, reason it can't be converted)."""
    parsed = parse_rule(text)
    if parsed is None:
        return None, "it isn't in Tool or Tool(specifier) form."
    tool, spec = parsed
    param = _param_rule(tool, spec)
    if param is not None:
        if param in ("command", "file_path"):
            return None, "Claude Code ignores rules on a tool's main field (it warns at startup), so there is nothing to convert."
        return None, f"it matches the {param} parameter, which Capy's {tool.lower()} tool doesn't have."
    if tool == "Bash":
        return {"rule": text, "kind": kind, "tool": "Bash", "specifier": spec, "source": source}, ""
    if tool in ("Read", "Edit"):
        if spec is not None and spec.startswith("!"):
            return None, "! negation isn't converted. Rewrite the rules without it, or add the exception by hand."
        return {"rule": text, "kind": kind, "tool": tool, "specifier": spec, "source": source}, ""
    if tool in ("Write", "NotebookEdit", "MultiEdit", "Glob", "Grep") and spec not in (None, "*"):
        return None, f"Claude Code doesn't match {tool}(path) rules (cc:permissions:400), so it never applied there either. Use Edit(path) or Read(path)."
    if tool == "Write":
        return {"rule": text, "kind": kind, "tool": "Write", "specifier": None, "source": source}, ""
    return None, f"Capy has no hook point for the {tool} tool."


def _py_matcher(matcher: str, value: str) -> bool:
    if matcher in ("", "*"):
        return True
    if re.fullmatch(r"[A-Za-z0-9_\- ,|]*", matcher):
        return value in [m.strip() for m in re.split(r"[|,]", matcher) if m.strip()]
    try:
        return re.search(matcher, value) is not None
    except re.error:
        return True


KNOWN_CLAUDE_ENTRIES = {"settings.json", "settings.local.json", "skills", "commands", "agents", "rules",
                        "CLAUDE.md", "hooks", "worktrees"}


def convert(project: Project, result: Result) -> None:
    _unknown_entries(project, result)
    loaded = []
    for name in ("settings.json", "settings.local.json"):
        path = project.project_dir / ".claude" / name
        if not path.is_file():
            continue
        source = project.rel(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            result.add(Item("16", MANUAL, source, f"{source} could not be read", reason=f"Invalid JSON: {error}."))
            continue
        if isinstance(data, dict):
            loaded.append((name, source, data))
    # Claude Code reads disableAllHooks after settings precedence: local overrides project
    # (cc:hooks:763), and it switches off the hooks from every settings file at once.
    disabled = next((bool(data["disableAllHooks"]) for _name, _source, data in reversed(loaded)
                     if isinstance(data.get("disableAllHooks"), bool)), False)
    counters: dict[str, int] = {}
    for name, source, data in loaded:
        local = name == "settings.local.json"
        statusline = data.get("statusLine", {}).get("command") if isinstance(data.get("statusLine"), dict) else None
        if disabled and data.get("hooks"):
            result.add(Item("46a", MANUAL, source, "Hooks are disabled (disableAllHooks: true)",
                            reason="Claude Code doesn't run them while disableAllHooks is true, so they weren't converted."))
        elif isinstance(data.get("hooks"), dict):
            _hooks(project, result, data["hooks"], source, local, counters, statusline)
        if isinstance(data.get("permissions"), dict):
            _permissions(result, data["permissions"], source, local)
        _other_keys(result, data, source)


def _hooks(project, result, hooks, source, local, counters, statusline) -> None:
    for event, groups in hooks.items():
        if event not in EVENTS:
            count = sum(len(g.get("hooks", [])) for g in groups if isinstance(g, dict)) if isinstance(groups, list) else 0
            result.add(Item("23", MANUAL, source, f"{event} hook" + ("s" if count != 1 else ""),
                            reason=f"Capy has no {event} hook point. Capy hooks run only at session start, "
                            "prompt, before/after a tool, stop and before compaction."))
            continue
        capy_event, row = EVENTS[event]
        for group in groups if isinstance(groups, list) else []:
            matcher = str(group.get("matcher", "") or "") if event in MATCHER_EVENTS else ""
            for handler in group.get("hooks", []) if isinstance(group, dict) else []:
                counters[event] = counters.get(event, 0) + 1
                hook_id = f"{event.lower()}-{counters[event]}"
                _hook(project, result, event, capy_event, row, matcher, handler, hook_id, source, local, statusline)


def _hook(project, result, event, capy_event, row, matcher, handler, hook_id, source, local, statusline) -> None:
    command = str(handler.get("command", ""))
    title = f"{event} hook {hook_id}" + (f" (matcher \"{matcher}\")" if matcher else "") + (" (local)" if local else "")
    shown_command = f"`{command}`" + (f" with args `{json.dumps(handler['args'])}`" if handler.get("args") else "")
    shown = [f"Command: {shown_command}"]
    kind = handler.get("type", "command")
    if kind != "command":
        result.add(Item("44", MANUAL, source, title, reason=f"It is a {kind} hook. Capy hooks are code; only command hooks are converted."))
        return
    if handler.get("async") or handler.get("asyncRewake"):
        result.add(Item("43", MANUAL, source, title, reason="It runs in the background (async). Capy hooks always wait for their result.", notes=shown))
        return
    if handler.get("shell") == "powershell":
        result.add(Item("45", MANUAL, source, title, reason="It runs in PowerShell. The converted hooks run sh or Git Bash.", notes=shown))
        return
    notes: list[str] = []
    match: list[str] | None = None
    if event in TOOL_EVENTS:
        matched = [t for t in CLAUDE_TOOLS if _py_matcher(matcher, t)]
        supported = [t for t in matched if t in CAPY_MATCH]
        if not supported:
            named = _tool_names(matched) or ["the MCP tools it names" if matcher.startswith("mcp__") else f'"{matcher}"']
            result.add(Item("29", MANUAL, source, title, notes=shown,
                            reason="Its matcher only matches tools Capy can't hook (" + ", ".join(named) + ")."))
            return
        capy_tools = {c for t in supported for c in CAPY_MATCH[t]}
        match = [c for c in CAPY_MATCH_ORDER if c in capy_tools]
        lost = [t for t in matched if t not in CAPY_MATCH]
        if lost:
            notes.append("No longer runs for " + ", ".join(_tool_names(lost)) + ": Capy has no hook point for them.")
        if "apply_patch" in match:
            notes.append("Also runs for Capy's apply_patch: each patch is split into the Write and Edit calls it amounts to.")
    elif event == "SessionStart":
        sources = [s for s in ("startup", "resume", "clear", "compact", "fork") if _py_matcher(matcher, s)]
        if not {"startup", "resume", "compact"} & set(sources):
            result.add(Item("21", MANUAL, source, title, notes=shown,
                            reason="It only runs on " + "/".join(sources) + ", which Capy doesn't report."))
            return
        if {"clear", "fork"} & set(sources):
            notes.append("Capy has no clear or fork session start, so those cases don't run.")
    elif event == "PreCompact":
        if not _py_matcher(matcher, "auto"):
            result.add(Item("22", MANUAL, source, title, notes=shown,
                            reason="It only runs on manual /compact. Capy's hook can't tell a manual compaction apart."))
            return
        if _py_matcher(matcher, "manual"):
            notes.append("Capy can't tell manual compaction apart, so it runs for every compaction.")
    if_rule = None
    if handler.get("if"):
        if event not in TOOL_EVENTS:
            result.add(Item("42", MANUAL, source, title, notes=shown,
                            reason="It sets \"if\" on an event where Claude Code never runs such a hook."))
            return
        if_rule, why = rule_entry(str(handler["if"]), "if", source)
        if if_rule is None or if_rule["tool"] == "Write":
            result.add(Item("42", MANUAL, source, title, notes=shown,
                            reason=f"Its if filter {handler['if']} can't be converted: {why or 'Write rules are not path rules.'}"))
            return
    default_timeout = 30 if event == "UserPromptSubmit" else 600
    cc_timeout = handler.get("timeout") if isinstance(handler.get("timeout"), (int, float)) else default_timeout
    maximum = CAPY_TIMEOUTS[capy_event][1]
    timeout = int(min(cc_timeout, maximum))
    if cc_timeout > maximum:
        notes.append(f"Timeout lowered from {cc_timeout:g}s to {maximum}s, Capy's maximum for {capy_event}.")
    on_failure_block = handler.get("onFailure") == "block"
    if on_failure_block and capy_event not in ("beforeTool", "userPrompt"):
        notes.append("onFailure \"block\" has no effect: Capy always lets this event go ahead when a hook fails.")
    notes.extend(EVENT_NOTES.get(event, []))
    notes.append(COMMON_NOTE + (NO_MESSAGE_NOTE if event in NO_MESSAGE_EVENTS else MESSAGE_NOTE))
    for flag in check_command(project, command, handler.get("args"), statusline):
        result.env_flags.append((hook_id, flag))
    result.hooks.append({
        "id": hook_id,
        "event": event,
        "capyEvent": capy_event,
        "match": match,
        "matcher": matcher,
        "command": command,
        "args": [str(a) for a in handler["args"]] if isinstance(handler.get("args"), list) else None,
        "ifRule": if_rule,
        "timeoutSeconds": timeout,
        "onFailureBlock": on_failure_block,
        "source": source,
    })
    result.add(Item(row, CONVERTED, source, title,
                    reason=f"capy-plugin/hooks.ts runs {shown_command} from a Capy {capy_event} hook.",
                    notes=notes, outputs=["capy-plugin/hooks.ts"]))


def _tool_names(tools: list[str]) -> list[str]:
    return ["MCP tools" if t.startswith("mcp__") else t for t in tools]


def _permissions(result: Result, permissions: dict, source: str, local: bool) -> None:
    suffix = " (local)" if local else ""
    for kind, row in (("deny", "47"), ("ask", "52")):
        for text in permissions.get(kind, []) or []:
            text = str(text)
            entry, why = rule_entry(text, kind, source)
            title = f"{kind} rule {text}{suffix}"
            if entry is None:
                row_out = "50" if "doesn't match" in why or "ignores" in why else "51"
                result.add(Item(row_out, MANUAL, source, title, reason=f"Not converted: {why}"))
                continue
            result.rules.append(entry)
            notes = []
            if kind == "ask":
                notes.append("Capy has no approval prompt, so the call is blocked with a message telling the agent "
                             "to ask you. This is what Claude Code does when nobody can answer a prompt.")
            if entry["tool"] == "Read":
                notes.append("Also blocks edit, write and apply_patch on the same path, as Claude Code does. "
                             "Unlike Claude Code, it doesn't stop `cat` and similar commands in bash.")
            if entry["tool"] == "Bash":
                notes.append("Matched against each subcommand with Claude Code's wildcard rules. Like Claude Code's "
                             "rules, it isn't a security boundary: /usr/bin/x or sh -c 'x' gets past it.")
            row_out = row if kind == "ask" else {"Read": "48", "Edit": "49"}.get(entry["tool"], row)
            result.add(Item(row_out, CONVERTED, source, title,
                            reason="Checked by the permission-rules beforeTool hook in capy-plugin/hooks.ts.",
                            notes=notes, outputs=["capy-plugin/hooks.ts"]))
    if permissions.get("allow"):
        result.add(Item("53", MANUAL, source, f"{len(permissions['allow'])} allow rule(s){suffix}",
                        reason="Nothing to do: Capy has no approval prompts for these rules to skip.",
                        notes=[f"`{a}`" for a in permissions["allow"]]))
    for key in permissions:
        if key not in ("allow", "deny", "ask"):
            result.add(Item("54", MANUAL, source, f"permissions.{key}{suffix}",
                            reason="Capy has no equivalent setting."))


def _other_keys(result: Result, data: dict, source: str) -> None:
    for key, value in data.items():
        if key in HANDLED_KEYS:
            continue
        if key == "statusLine":
            result.add(Item("59", MANUAL, source, "statusLine", reason="Capy has no status line."))
        elif key == "env" and isinstance(value, dict):
            result.add(Item("60", MANUAL, source, "env",
                            reason="Set these in the Capy project's Setup or secrets. Values aren't shown or copied.",
                            notes=[f"`{name}`" for name in value]))
        elif key in ("enabledMcpjsonServers", "disabledMcpjsonServers", "enableAllProjectMcpServers"):
            result.add(Item("58", MANUAL, source, key, reason="Capy has no per-project MCP approval list."))
        else:
            result.add(Item("61", MANUAL, source, key, reason="Capy has no equivalent setting."))


def _unknown_entries(project: Project, result: Result) -> None:
    claude_dir = project.project_dir / ".claude"
    if not claude_dir.is_dir():
        return
    for entry in sorted(claude_dir.iterdir()):
        if entry.name in KNOWN_CLAUDE_ENTRIES:
            continue
        shown = project.rel(entry) + ("/" if entry.is_dir() else "")
        result.add(Item("64", MANUAL, shown, shown,
                        reason="cc2capy doesn't recognise this file as Claude Code configuration Capy can use, "
                        "so it wasn't migrated."))
