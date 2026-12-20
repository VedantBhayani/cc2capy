"""Instruction files: CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md, @imports, .claude/rules."""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import fm
from .model import AS_IS, CONVERTED, MANUAL, Item, Project, Result
from .scan import read_text, walk

FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
CODE_SPAN = re.compile(r"`[^`\n]*`")
IMPORT = re.compile(r"(?<![\w`])@((?:~|\.{1,2})?(?:[\w.\-]|\\ |/)+)")


def find_imports(text: str, base: Path) -> list[tuple[str, Path]]:
    """@path imports that Claude Code would load: outside code, pointing at an existing file."""
    stripped = CODE_SPAN.sub("", FENCE.sub("", text))
    found = []
    for m in IMPORT.finditer(stripped):
        raw = m.group(1).rstrip(".")
        path_text = raw.replace("\\ ", " ")
        if path_text.startswith("~"):
            target = Path(os.path.expanduser(path_text))
        else:
            target = (base / path_text)
        if target.is_file():
            found.append((raw, target.resolve()))
    return found


def convert(project: Project, result: Result) -> None:
    root = project.project_dir
    claude_md = root / "CLAUDE.md"
    agents_md = root / "AGENTS.md"
    dot_claude_md = root / ".claude" / "CLAUDE.md"

    if project.offset == "":
        _root_files(project, result, claude_md, agents_md, dot_claude_md)
    else:
        if claude_md.is_file():
            _nested_file(project, result, claude_md, row="3")
        if dot_claude_md.is_file():
            result.add(Item(
                "2", MANUAL, project.rel(dot_claude_md), ".claude/CLAUDE.md of a project inside a larger repository",
                reason="Capy reads instructions only from the repository root and from nested AGENTS.md files. "
                "Merge this file into " + project.in_repo("AGENTS.md") + " by hand.",
            ))

    nested_repos: list[str] = []
    for directory, files in walk(project, nested_repos):
        if directory == root:
            if "CLAUDE.local.md" in files:
                _local(project, result, directory / "CLAUDE.local.md")
            continue
        if ".claude" in directory.relative_to(root).parts:
            continue
        if "CLAUDE.md" in files:
            _nested_file(project, result, directory / "CLAUDE.md", row="3")
        if "CLAUDE.local.md" in files:
            _local(project, result, directory / "CLAUDE.local.md")

    nested_repos = [r for r in nested_repos if _has_claude_config(root / r)]
    if nested_repos:
        result.add(Item(
            "3", MANUAL, ".", "Nested git repositories with their own Claude Code setup",
            reason="Each is its own repository in Capy, so it wasn't scanned here. Run cc2capy on each one.",
            notes=[f"`{p}/`" for p in nested_repos],
        ))

    _rules(project, result)


def _root_files(project: Project, result: Result, claude_md: Path, agents_md: Path, dot_claude_md: Path) -> None:
    if claude_md.is_file() and agents_md.is_file() and not _same_file(claude_md, agents_md):
        result.add(Item(
            "1a", MANUAL, "CLAUDE.md + AGENTS.md", "Root CLAUDE.md and root AGENTS.md both exist",
            reason="Claude Code reads only CLAUDE.md when both exist, and Capy reads only AGENTS.md. "
            "The two tools follow different instructions until you merge them into one file.",
        ))
    elif claude_md.is_file():
        notes = []
        if claude_md.is_symlink():
            notes.append("CLAUDE.md is already a symlink.")
        else:
            notes.append(
                "Optional, to standardise on AGENTS.md while Claude Code keeps working (from the Capy docs): "
                "`mv CLAUDE.md AGENTS.md && ln -s AGENTS.md CLAUDE.md`. On Windows, git stores a symlink as a "
                "plain text file unless `core.symlinks` is enabled, so check the result before committing."
            )
        result.add(Item("1", AS_IS, "CLAUDE.md", "Root CLAUDE.md",
                        reason="Capy reads the root CLAUDE.md when there is no AGENTS.md.", notes=notes))
        _imports(project, result, claude_md)
    elif agents_md.is_file():
        result.add(Item("1", AS_IS, "AGENTS.md", "Root AGENTS.md", reason="Capy reads the root AGENTS.md."))
        _imports(project, result, agents_md)

    if dot_claude_md.is_file():
        if claude_md.is_file() or agents_md.is_file():
            result.add(Item(
                "2", MANUAL, ".claude/CLAUDE.md", ".claude/CLAUDE.md next to a root instruction file",
                reason="Capy reads only one root file. Claude Code loads both, so merge .claude/CLAUDE.md into "
                "the root file by hand.",
            ))
        else:
            out = result.write_repo_file("AGENTS.md", read_text(dot_claude_md))
            result.add(Item("2", CONVERTED, ".claude/CLAUDE.md", ".claude/CLAUDE.md",
                            reason="Capy reads instructions only from the repository root.", outputs=[out]))
            _imports(project, result, dot_claude_md)


def _nested_file(project: Project, result: Result, path: Path, row: str) -> None:
    directory = path.parent
    target = project.rel(directory / "AGENTS.md")
    if (directory / "AGENTS.md").exists():
        result.add(Item(
            row, MANUAL, project.rel(path), f"Nested {project.rel(path)}",
            reason=f"{target} already exists. Capy reads only the AGENTS.md, so merge the two by hand.",
        ))
        return
    out = result.write_repo_file(target, read_text(path))
    notes = ["Commit it: Capy only finds nested AGENTS.md files that git tracks."]
    if not project.is_git:
        notes.append("This folder is not a git repository yet, so Capy can't find nested files until it is one.")
    result.add(Item(row, CONVERTED, project.rel(path), f"Nested {project.rel(path)}",
                    reason="Capy loads nested AGENTS.md files, not nested CLAUDE.md files.",
                    notes=notes, outputs=[out]))
    _imports(project, result, path)


def _local(project: Project, result: Result, path: Path) -> None:
    result.add(Item(
        "4", MANUAL, project.rel(path), f"{project.rel(path)} (personal instructions)",
        reason="It is personal and usually gitignored, so cc2capy does not copy it. To keep it in Capy, "
        "add what you need to the AGENTS.md in your personal Drive (Capy: Drive → Personal).",
    ))


def _imports(project: Project, result: Result, path: Path) -> None:
    for raw, target in find_imports(read_text(path), path.parent):
        try:
            shown = project.rel(target)
        except ValueError:
            shown = str(target)
        result.add(Item(
            "5", MANUAL, project.rel(path), f"@{raw} import in {project.rel(path)}",
            reason="Capy's docs don't say that @imports are expanded. Inline the imported text, or move it to "
            "a nested AGENTS.md, so Capy is sure to see it.",
            notes=[f"Imported file: `{shown}`"],
        ))


def _rules(project: Project, result: Result) -> None:
    _rule_files(project, result, project.project_dir / ".claude" / "rules")
    _nested_rules(project, result)


def _nested_rules(project: Project, result: Result) -> None:
    """A subdirectory's .claude/rules/ loads only when Claude works in that folder (cc:memory:659)."""
    root = project.project_dir
    target = f"{project.offset}/.capy/rules/" if project.offset else ".capy/rules/"
    for directory, _files in walk(project):
        if directory == root:
            continue
        parts = directory.relative_to(root).parts
        if len(parts) < 3 or parts[-1] != "rules" or parts[-2] != ".claude":
            continue
        for path in sorted(directory.rglob("*.md")):
            result.add(Item(
                "7", MANUAL, project.rel(path), f"Rule {project.rel(path)}",
                reason="A subdirectory's .claude/rules/ loads only when Claude works in that folder. Capy has no "
                       f"per-folder rules, so copy what still matters into {target} with globs for this folder.",
            ))


def _rule_files(project: Project, result: Result, rules_dir: Path) -> None:
    if not rules_dir.is_dir():
        return
    for path in sorted(rules_dir.rglob("*.md")):
        source = project.rel(path)
        stem = "-".join(path.relative_to(rules_dir).with_suffix("").parts)
        target = f".capy/rules/{stem}.md"
        if (project.repo_root / target).exists() or target in result.repo_files:
            result.add(Item("6", MANUAL, source, f"Rule {source}",
                            reason=f"{target} already exists in the repository."))
            continue
        fm_text, body = fm.split(read_text(path))
        paths_value = fm.fields(fm_text).get("paths")
        if isinstance(paths_value, str):
            paths_value = fm.split_flow_list(paths_value)
        notes: list[str] = []
        if paths_value:
            globs = []
            for pattern in paths_value:
                for expanded in fm.expand_braces(pattern):
                    globs.append(_repo_glob(project, expanded))
            if any(len(fm.expand_braces(p)) > 1 for p in paths_value):
                notes.append("Brace patterns were expanded, because Capy's frontmatter parser splits inline lists on commas.")
            if any(g.split("/")[0] != "**" and "/" not in g.lstrip("/") for g in globs):
                notes.append("A pattern for files directly in the folder (leading / in Claude Code) became a plain "
                             "pattern. Capy's docs don't say whether it matches only that folder.")
            header = "---\nglobs:\n" + "\n".join(f'  - "{g}"' for g in globs) + "\nalwaysApply: false\n---\n"
            row, how = "7", "Path-scoped rule: paths became globs."
        else:
            header = "---\nalwaysApply: true\n---\n"
            row, how = "6", "Rule without paths: it loads at thread start, as in Claude Code."
        out = result.write_repo_file(target, header + body.lstrip("\n"))
        result.add(Item(row, CONVERTED, source, f"Rule {source}", reason=how, notes=notes, outputs=[out]))


def _repo_glob(project: Project, pattern: str) -> str:
    """A Claude Code rule pattern (relative to the project) as a repository-relative glob."""
    if pattern.startswith("/"):
        rel = pattern[1:]
    elif "/" not in pattern:
        rel = f"**/{pattern}"
    else:
        rel = pattern[2:] if pattern.startswith("./") else pattern
    return f"{project.offset}/{rel}" if project.offset else rel


def _has_claude_config(folder: Path) -> bool:
    return (folder / "CLAUDE.md").is_file() or (folder / ".claude").is_dir() or (folder / ".mcp.json").is_file()


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False
