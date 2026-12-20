"""Checks that a converted hook command can run on a Capy machine."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from .model import Project

CHECKS = [
    (re.compile(r"(^|[\s\"'/\\])\.?venv[/\\]"), "uses a local virtualenv (.venv/). A fresh Capy machine doesn't have it: create it in the project Setup."),
    (re.compile(r"Scripts[/\\][\w.-]+\.exe|[A-Za-z]:[\\/]|\.exe\b|\.cmd\b|\.bat\b"), "uses a Windows-only path or program. Capy cloud machines run Linux, so the command fails there."),
    (re.compile(r"(^|[\s;&|(\"'])python(\s|\"|$)"), "runs `python`. Check that `python` exists on the Capy machine (Linux images often only have `python3`)."),
    (re.compile(r"(^|[\s;&|(])jq(\s|$)"), "needs `jq`. Install it in the project Setup if the machine lacks it."),
    (re.compile(r"(^|[\s;&|(])(npx|node|npm|pnpm|yarn|bun|uv|uvx)(\s|$)"), "needs a toolchain (node/npm/uv…) on the Capy machine."),
]
SECRETISH = re.compile(r"(?i)(api[_-]?key|token|secret|password|bearer)\s*[=:]\s*[^\s\"'$]{8,}")
PATH_TOKEN = re.compile(r"[\w.\-/\\${}]+\.(?:py|sh|js|mjs|cjs|ts|rb|ps1)\b")


def check_command(project: Project, command: str, args: list[str] | None, statusline: str | None) -> list[str]:
    text = command + (" " + " ".join(args) if args else "")
    flags = [message for pattern, message in CHECKS if pattern.search(text)]
    flags.extend(_outside_project(project, text))
    if SECRETISH.search(text):
        flags.append("looks like it contains a credential. It is copied verbatim into hooks.ts: move the value "
                     "to a Capy secret before saving the plugin.")
    for script in _scripts(project, text):
        if not script.exists():
            flags.append(f"refers to {script.name}, which doesn't exist in this folder.")
        else:
            try:
                body = script.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for pattern, message in CHECKS[:2]:
                if pattern.search(body):
                    flags.append(f"{script.name} itself {message}")
            if "transcript_path" in body:
                flags.append(f"{script.name} reads transcript_path, which Capy can't provide.")
    if statusline and _same_program(command, statusline):
        flags.append("shares its program with the statusLine command, which Capy doesn't run. If the hook "
                     "depends on data the status line writes (spend-stop reads costs from it), it won't work "
                     "as intended in Capy.")
    if "transcript_path" in text:
        flags.append("reads transcript_path, which Capy can't provide.")
    return flags


def _outside_project(project: Project, text: str) -> list[str]:
    """Paths reached through ${CLAUDE_PROJECT_DIR}/.. must be inside the repository Capy checks out."""
    flags = []
    for m in re.finditer(r"\$\{?CLAUDE_PROJECT_DIR\}?((?:/\.\.)+(?:/[\w.\-]+)*)", text):
        target = (project.project_dir / m.group(1).lstrip("/")).resolve()
        try:
            rel = target.relative_to(project.repo_root.resolve()).as_posix()
        except ValueError:
            flags.append(f"reaches {m.group(0)}, which is outside the repository, so Capy won't have it.")
            continue
        if target.exists():
            flags.append(f"reaches outside the project folder to `{rel}`. It exists in the repository, so this "
                         "works when Capy checks out the whole repository.")
        else:
            flags.append(f"reaches `{rel}`, which doesn't exist in the repository.")
    return flags


def _scripts(project: Project, text: str) -> list[Path]:
    found = []
    for token in PATH_TOKEN.findall(text):
        token = token.replace("${CLAUDE_PROJECT_DIR}", str(project.project_dir)).replace("$CLAUDE_PROJECT_DIR", str(project.project_dir))
        if "$" in token:
            continue
        path = Path(token)
        if not path.is_absolute():
            path = project.project_dir / path
        found.append(path)
    return found


def _same_program(a: str, b: str) -> bool:
    try:
        first_a, first_b = shlex.split(a)[:2], shlex.split(b)[:2]
    except ValueError:
        return False
    return len(first_a) == 2 and first_a == first_b
