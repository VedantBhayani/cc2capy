"""Data passed between the converters, the plugin generator and the report."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

AS_IS = "as-is"
CONVERTED = "converted"
MANUAL = "manual"


@dataclass
class Item:
    """One line of MIGRATION-REPORT.md. `row` is the MAPPING.md row it implements."""

    row: str
    status: str
    source: str
    title: str
    reason: str = ""
    notes: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)


@dataclass
class Project:
    project_dir: Path
    repo_root: Path
    offset: str
    is_git: bool
    name: str
    user_dir: Path | None = None

    def rel(self, path: Path) -> str:
        """Path relative to the repository root, with forward slashes."""
        return path.resolve().relative_to(self.repo_root.resolve()).as_posix()

    def project_rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.project_dir.resolve()).as_posix()

    def in_repo(self, project_relative: str) -> str:
        """A project-relative path expressed relative to the repository root."""
        if self.offset == "":
            return project_relative
        return f"{self.offset}/{project_relative}" if project_relative else self.offset


@dataclass
class Result:
    project: Project
    items: list[Item] = field(default_factory=list)
    repo_files: dict[str, bytes] = field(default_factory=dict)
    hooks: list[dict] = field(default_factory=list)
    rules: list[dict] = field(default_factory=list)
    env_flags: list[tuple[str, str]] = field(default_factory=list)
    mcp_import: dict | None = None

    def add(self, item: Item) -> Item:
        self.items.append(item)
        return item

    def write_repo_file(self, repo_relative: str, content: str | bytes) -> str:
        data = content.encode("utf-8") if isinstance(content, str) else content
        self.repo_files[repo_relative] = data
        return f"repo/{repo_relative}"
