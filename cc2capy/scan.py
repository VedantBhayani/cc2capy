"""Finding the project, its repository, and the files cc2capy reads."""

from __future__ import annotations

import os
import re
from pathlib import Path

from .model import Project

# Directories that never hold Claude Code configuration worth migrating.
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", ".mypy_cache",
    ".pytest_cache", "dist", "build", ".next", "target", "cc2capy-out",
}

SECRET_FILE = re.compile(r"^\.env(\..*)?$", re.IGNORECASE)


def is_secret_file(name: str) -> bool:
    """.env files are never read or copied."""
    return SECRET_FILE.match(name) is not None


def find_git_root(start: Path) -> Path | None:
    current = start.resolve()
    while True:
        if (current / ".git").exists():
            return current
        if current.parent == current:
            return None
        current = current.parent


def make_project(project_dir: Path, repo_root: Path | None = None, user_dir: Path | None = None) -> Project:
    project_dir = project_dir.resolve()
    if repo_root is None:
        found = find_git_root(project_dir)
        repo_root = found if found is not None else project_dir
        is_git = found is not None
    else:
        repo_root = repo_root.resolve()
        is_git = (repo_root / ".git").exists()
    offset = project_dir.relative_to(repo_root).as_posix()
    return Project(
        project_dir=project_dir,
        repo_root=repo_root,
        offset="" if offset == "." else offset,
        is_git=is_git,
        name=project_dir.name,
        user_dir=user_dir.resolve() if user_dir else None,
    )


def walk(project: Project, nested: list[str] | None = None):
    """Yields (directory, file names) below the project, skipping nested repositories.

    Each nested repository found is appended to `nested` so the report can list it.
    """
    nested = [] if nested is None else nested
    for current, dirs, files in os.walk(project.project_dir):
        current_path = Path(current)
        keep = []
        for d in sorted(dirs):
            if d in SKIP_DIRS:
                continue
            if (current_path / d / ".git").exists():
                nested.append(project.project_rel(current_path / d))
                continue
            keep.append(d)
        dirs[:] = keep
        yield current_path, sorted(files)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")
