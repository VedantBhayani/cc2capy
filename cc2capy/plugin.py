"""Writes capy-plugin/: plugin.json and a readable hooks.ts."""

from __future__ import annotations

import json
import re
from importlib import resources

from . import __version__
from .model import Result

RULE_MATCH = {"Bash": ["bash"], "Read": ["edit", "write", "apply_patch", "read"],
              "Edit": ["edit", "write", "apply_patch"], "Write": ["write", "apply_patch"]}
MATCH_ORDER = ["bash", "edit", "write", "apply_patch", "read"]
RUNNERS = {
    "beforeTool": "runBeforeTool", "afterTool": "runAfterTool", "userPrompt": "runUserPrompt",
    "stop": "runStop", "sessionStart": "runSessionStart", "beforeCompact": "runBeforeCompact",
}
EVENT_ORDER = ["sessionStart", "userPrompt", "beforeTool", "afterTool", "stop", "beforeCompact"]


def plugin_name(project_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", project_name.lower()).strip("-") or "project"
    return f"cc2capy-{slug}"[:64]


def build(result: Result) -> dict[str, str] | None:
    """Returns {"plugin.json": ..., "hooks.ts": ...} or None when there is nothing to run."""
    if not result.hooks and not result.rules:
        return None
    name = plugin_name(result.project.name)
    sources = sorted({h["source"] for h in result.hooks} | {r["source"] for r in result.rules})
    manifest = {
        "name": name,
        "version": "1.0.0",
        "description": f"Claude Code hooks and permission rules from {result.project.name}, converted by cc2capy.",
        "extensions": {"ai.capy": {"hooks": "./hooks.ts"}},
    }
    template = resources.files("cc2capy").joinpath("templates/hooks_runtime.ts").read_text(encoding="utf-8")
    text = (template
            .replace("@@VERSION@@", __version__)
            .replace("@@SOURCES@@", ", ".join(sources))
            .replace("@@CONFIG@@", _config(result))
            .replace("@@PLUGIN@@", _registration(result, name)))
    return {"plugin.json": json.dumps(manifest, indent=2) + "\n", "hooks.ts": text}


def _ts(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def _config(result: Result) -> str:
    hooks = [{k: h[k] for k in ("id", "event", "matcher", "command", "args", "ifRule", "timeoutSeconds",
                                 "onFailureBlock", "source")} for h in result.hooks]
    return "\n".join([
        "// Where the Claude Code project sits inside the repository (\"\" = the repository root).",
        f"const PROJECT_SUBDIR = {json.dumps(result.project.offset)};",
        "",
        "// The original Claude Code hook handlers, one entry per converted handler.",
        f"const CLAUDE_HOOKS: ClaudeHook[] = {_ts(hooks)};",
        "",
        "// The converted Claude Code deny and ask rules, checked in this order.",
        f"const PERMISSION_RULES: PermissionRule[] = {_ts(result.rules)};",
    ])


def _describe(hook: dict) -> str:
    command = hook["command"] + (" " + " ".join(hook["args"]) if hook["args"] else "")
    text = f"Claude Code {hook['event']} hook from {hook['source']}: {command}"
    return text if len(text) <= 255 else text[:252] + "..."


def _registration(result: Result, name: str) -> str:
    by_event: dict[str, list[str]] = {}
    for hook in result.hooks:
        lines = [
            "      {",
            f"        id: {json.dumps(hook['id'])},",
            f"        description: {json.dumps(_describe(hook), ensure_ascii=False)},",
        ]
        if hook["match"] is not None:
            lines.append(f"        match: {json.dumps(hook['match'])},")
        lines += [
            f"        timeoutSeconds: {hook['timeoutSeconds']},",
            f"        onFailure: {json.dumps('block' if hook['onFailureBlock'] else 'open')},",
            f"        run: (event, ctx) => {RUNNERS[hook['capyEvent']]}(hook({json.dumps(hook['id'])}), event, ctx),",
            "      },",
        ]
        by_event.setdefault(hook["capyEvent"], []).append("\n".join(lines))
    if result.rules:
        match = {m for r in result.rules for m in RULE_MATCH[r["tool"]]}
        rules_text = ", ".join(r["rule"] for r in result.rules)
        description = f"Claude Code deny/ask rules: {rules_text}"
        if len(description) > 255:
            description = description[:252] + "..."
        by_event.setdefault("beforeTool", []).append("\n".join([
            "      {",
            '        id: "permission-rules",',
            f"        description: {json.dumps(description, ensure_ascii=False)},",
            f"        match: {json.dumps([m for m in MATCH_ORDER if m in match])},",
            "        timeoutSeconds: 30,",
            '        onFailure: "block",',
            "        run: (event, ctx) => checkPermissionRules(event, ctx),",
            "      },",
        ]))
    body = []
    for event in EVENT_ORDER:
        if event in by_event:
            body.append(f"    {event}: [\n" + "\n".join(by_event[event]) + "\n    ],")
    return "\n".join([
        "// Claude Code runs a hook before the permission rules are checked, so the rules come last.",
        "export default definePlugin({",
        f"  name: {json.dumps(name)},",
        "  hooks: {",
        *body,
        "  },",
        "});",
    ])
