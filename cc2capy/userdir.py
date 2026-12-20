"""~/.claude: suggestions only. Nothing here is ever copied."""

from __future__ import annotations

import json

from .model import MANUAL, Item, Project, Result


def convert(project: Project, result: Result) -> None:
    user = project.user_dir
    if user is None or not user.is_dir():
        return
    if (user / "CLAUDE.md").is_file():
        result.add(Item("8", MANUAL, "~/.claude/CLAUDE.md", "Personal instructions",
                        reason="Suggestion: copy what you still want into the AGENTS.md of your personal Drive "
                        "(Capy: Drive → Personal). cc2capy never copies it for you."))
    rules = sorted((user / "rules").rglob("*.md")) if (user / "rules").is_dir() else []
    if rules:
        result.add(Item("9", MANUAL, "~/.claude/rules/", f"{len(rules)} personal rule file(s)",
                        reason="Suggestion: fold them into your personal Drive AGENTS.md. Capy doesn't document "
                        "glob rules in Drive.", notes=[f"`{r.relative_to(user).as_posix()}`" for r in rules]))
    skills = sorted(p.name for p in (user / "skills").iterdir() if (p / "SKILL.md").is_file()) if (user / "skills").is_dir() else []
    if skills:
        result.add(Item("14", MANUAL, "~/.claude/skills/", f"{len(skills)} personal skill(s)",
                        reason="Suggestion: add them as personal Drive skills (Drive → Personal → New skill, "
                        "or skills/<name>/SKILL.md). cc2capy doesn't copy them.", notes=[f"`{s}`" for s in skills]))
    agents = sorted((user / "agents").glob("*.md")) if (user / "agents").is_dir() else []
    if agents:
        result.add(Item("15", MANUAL, "~/.claude/agents/", f"{len(agents)} personal subagent(s)",
                        reason="Capy has no subagent files."))
    settings = user / "settings.json"
    if settings.is_file():
        try:
            data = json.loads(settings.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            data = {}
        hooks = data.get("hooks") if isinstance(data, dict) else None
        if isinstance(hooks, dict) and hooks:
            result.add(Item("63", MANUAL, "~/.claude/settings.json", "Personal hooks",
                            reason="Not converted: their scripts live in your home folder, which Capy cloud machines "
                            "don't have. Run cc2capy on a project that contains the scripts, or port them into a "
                            "personal plugin by hand.", notes=[f"`{e}`" for e in hooks]))
        perms = data.get("permissions") if isinstance(data, dict) else None
        if isinstance(perms, dict) and (perms.get("deny") or perms.get("ask")):
            result.add(Item("63", MANUAL, "~/.claude/settings.json", "Personal deny/ask rules",
                            reason="Not converted. Add them to a project's .claude/settings.json and re-run cc2capy "
                            "if a project needs them.",
                            notes=[f"`{r}`" for r in (perms.get("deny") or []) + (perms.get("ask") or [])]))
