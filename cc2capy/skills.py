"""Skills, slash commands and subagents."""

from __future__ import annotations

import re
from pathlib import Path

from . import fm
from .model import AS_IS, CONVERTED, MANUAL, Item, Project, Result
from .scan import SKIP_DIRS, is_secret_file, read_text, walk

# Frontmatter fields Claude Code acts on that Capy's docs don't mention (cc:skills:415-440).
CLAUDE_ONLY_FIELDS = [
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent", "background",
    "hooks", "paths", "shell",
]
ARGUMENT = re.compile(r"\$(ARGUMENTS(\[\d+\])?|\d+)\b")
NAMED = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")
CLAUDE_VARS = re.compile(r"\$\{(CLAUDE_[A-Z_]+)\}")
INJECTED = re.compile(r"!`[^`]+`|^```!", re.MULTILINE)
SKILL_NAME = re.compile(r"[^a-z0-9]+")


def convert(project: Project, result: Result) -> None:
    taken = _existing_skill_names(project)
    _skills_dir(project, result, project.project_dir / ".claude" / "skills", top_level=project.offset == "")
    for directory, _files in walk(project):
        if directory == project.project_dir:
            continue
        rel_parts = directory.relative_to(project.project_dir).parts
        if rel_parts[-2:] == (".claude", "skills") and len(rel_parts) > 2:
            _skills_dir(project, result, directory, top_level=False)
    _commands(project, result, taken)
    _agents(project, result)


def _existing_skill_names(project: Project) -> set[str]:
    names = set()
    for base in (project.repo_root / ".agents" / "skills", project.repo_root / ".claude" / "skills",
                 project.project_dir / ".claude" / "skills"):
        if base.is_dir():
            names.update(p.name for p in base.iterdir() if (p / "SKILL.md").is_file())
    return names


def _body_notes(body: str, fields: dict | None = None) -> list[str]:
    notes = []
    if ARGUMENT.search(body):
        notes.append("Uses $ARGUMENTS or $N placeholders. Capy doesn't substitute arguments, so the agent "
                     "sees the placeholder text and works from your request instead.")
    declared = fields.get("arguments") if fields else None
    if isinstance(declared, str):
        declared = fm.split_flow_list(declared)
    if declared:
        used = sorted({m.group(1) for m in NAMED.finditer(body) if m.group(1) in declared})
        if used:
            notes.append("Uses named arguments (" + ", ".join("$" + u for u in used) + ") from the arguments "
                         "frontmatter. Capy doesn't substitute them, so the agent sees the placeholder text.")
    variables = sorted({m.group(1) for m in CLAUDE_VARS.finditer(body)})
    if variables:
        notes.append("Uses ${...} substitutions that Capy doesn't provide: " + ", ".join(variables) +
                     ". Replace them with the literal path or value before you rely on this skill.")
    if INJECTED.search(body):
        notes.append("Uses !`command` dynamic context. Capy doesn't run these commands, so the agent sees "
                     "the command text instead of its output.")
    return notes


def _claude_only(field_names) -> list[str]:
    present = [f for f in CLAUDE_ONLY_FIELDS if f in field_names]
    if not present:
        return []
    notes = ["Claude Code-only frontmatter that Capy's docs don't mention: " + ", ".join(present) + "."]
    if "disable-model-invocation" in present:
        notes.append("disable-model-invocation has no Capy equivalent: Capy may use this skill on its own when "
                     "a request matches its description.")
    return notes


def _skills_dir(project: Project, result: Result, skills_dir: Path, top_level: bool) -> None:
    if not skills_dir.is_dir():
        return
    for folder in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        skill_md = folder / "SKILL.md"
        if not skill_md.is_file():
            continue
        source = project.rel(skill_md)
        text = read_text(skill_md)
        capy = fm.capy_fields(text)
        fm_text, body = fm.split(text)
        cc = fm.fields(fm_text)
        notes = _claude_only(cc.keys()) + _body_notes(body, cc)
        if top_level and capy["name"] and capy["description"]:
            result.add(Item("10", AS_IS, source, f"Skill {folder.name}",
                            reason="Capy reads .claude/skills/ at the repository root, and the frontmatter has "
                            "the name and description Capy needs.", notes=notes))
            continue
        target_dir = f".agents/skills/{folder.name}"
        if (project.repo_root / target_dir).exists():
            result.add(Item("11" if top_level else "12", MANUAL, source, f"Skill {folder.name}",
                            reason=f"{target_dir} already exists in the repository."))
            continue
        fixed, added = _fixed_skill_md(text, folder.name, capy)
        if fixed is None:
            result.add(Item("11", MANUAL, source, f"Skill {folder.name}",
                            reason="It has no description and no body text to take one from."))
            continue
        outputs = [result.write_repo_file(f"{target_dir}/SKILL.md", fixed)]
        skipped = _copy_folder(project, result, folder, target_dir)
        if skipped:
            notes.append("Not copied: " + ", ".join(skipped) + ".")
        if top_level:
            row, reason = "11", "Capy skips a repository skill without both name and description. Added " + \
                " and ".join(added) + " using Claude Code's own defaults (folder name, first body line)."
        else:
            row = "12"
            reason = "Capy doesn't read skills below the repository root, so it was copied to .agents/skills/."
            if added:
                reason += " Added " + " and ".join(added) + " using Claude Code's defaults."
        result.add(Item(row, CONVERTED, source, f"Skill {folder.name}", reason=reason, notes=notes,
                        outputs=outputs + [f"repo/{target_dir}/"]))


def _fixed_skill_md(text: str, folder_name: str, capy: dict) -> tuple[str | None, list[str]]:
    fm_text, body = fm.split(text)
    added = []
    lines = []
    if not capy["name"]:
        lines.append(f"name: {folder_name}")
        added.append("name")
    if not capy["description"]:
        first = fm.first_nonempty_line(body)
        if first is None:
            return None, added
        lines.append(fm.folded_description(first))
        added.append("description")
    if not lines:
        return text, added
    kept = strip_keys(fm_text, {k for k, missing in (("name", "name" in added), ("description", "description" in added)) if missing})
    return "---\n" + "\n".join(lines + kept) + "\n---\n" + body, added


def _copy_folder(project: Project, result: Result, folder: Path, target_dir: str) -> list[str]:
    skipped = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name == "SKILL.md" and path.parent == folder:
            continue
        rel = path.relative_to(folder)
        if is_secret_file(path.name):
            skipped.append(rel.as_posix() + " (secret file)")
            continue
        if any(part in SKIP_DIRS for part in rel.parts) or path.suffix == ".pyc":
            continue
        result.write_repo_file(f"{target_dir}/{rel.as_posix()}", path.read_bytes())
    return skipped


def _commands(project: Project, result: Result, taken: set[str]) -> None:
    commands_dir = project.project_dir / ".claude" / "commands"
    if not commands_dir.is_dir():
        return
    for path in sorted(commands_dir.rglob("*.md")):
        source = project.rel(path)
        rel = path.relative_to(commands_dir).with_suffix("")
        claude_name = ":".join(rel.parts)
        name = SKILL_NAME.sub("-", "-".join(rel.parts).lower()).strip("-")
        if name in taken:
            result.add(Item("13", MANUAL, source, f"Command /{claude_name}",
                            reason=f"A skill named {name} already exists. In Claude Code the skill wins over "
                            "the command too, so nothing was converted."))
            continue
        text = read_text(path)
        fm_text, body = fm.split(text)
        cc = fm.fields(fm_text)
        description = cc.get("description") if isinstance(cc.get("description"), str) else None
        description = description or fm.first_nonempty_line(body)
        if not description:
            result.add(Item("13", MANUAL, source, f"Command /{claude_name}",
                            reason="The command is empty, so there is nothing to turn into a skill."))
            continue
        kept = strip_keys(fm_text, {"name", "description"})
        header = ["---", f"name: {name}", fm.folded_description(description)] + kept + ["---"]
        out = result.write_repo_file(f".agents/skills/{name}/SKILL.md", "\n".join(header) + "\n" + body.lstrip("\n"))
        taken.add(name)
        notes = _claude_only(cc.keys()) + _body_notes(body, cc)
        if name != claude_name:
            notes.insert(0, f"Renamed from /{claude_name} to {name}, because Capy skill folder names are lowercase "
                         "letters, digits and hyphens.")
        result.add(Item("13", CONVERTED, source, f"Command /{claude_name}",
                        reason="Claude Code merged commands into skills. In Capy, use it with $" + name + " or /" + name + ".",
                        notes=notes, outputs=[out]))


def strip_keys(fm_text: str | None, keys: set[str]) -> list[str]:
    """Frontmatter lines without the given top-level keys and their indented continuation lines."""
    kept = []
    owner = None
    for line in (fm_text or "").splitlines():
        if line.strip() and not line.startswith((" ", "\t", "-")):
            owner = line.split(":", 1)[0].strip()
        if owner in keys:
            continue
        kept.append(line)
    return kept


def _agents(project: Project, result: Result) -> None:
    agents_dir = project.project_dir / ".claude" / "agents"
    if not agents_dir.is_dir():
        return
    for path in sorted(agents_dir.rglob("*.md")):
        result.add(Item("15", MANUAL, project.rel(path), f"Subagent {path.stem}",
                        reason="Capy has no repository subagent files. Its plugin loader ignores subagents too."))
