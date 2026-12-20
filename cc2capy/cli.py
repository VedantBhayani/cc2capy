"""Command line: cc2capy PROJECT [--out DIR] [--repo-root DIR] [--user-dir DIR]."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__, instructions, mcp, plugin, report, settings, skills, userdir
from .model import Result
from .scan import make_project

MARKER = ".cc2capy-out"


def migrate(project_dir: Path, repo_root: Path | None = None, user_dir: Path | None = None) -> Result:
    """Reads a Claude Code project and returns everything cc2capy would write. Writes nothing."""
    project = make_project(project_dir, repo_root, user_dir)
    result = Result(project)
    instructions.convert(project, result)
    skills.convert(project, result)
    settings.convert(project, result)
    mcp.convert(project, result)
    userdir.convert(project, result)
    return result


def render(result: Result) -> dict[str, bytes]:
    """All output files, keyed by path relative to the output folder."""
    files: dict[str, bytes] = {f"repo/{path}": data for path, data in sorted(result.repo_files.items())}
    built = plugin.build(result)
    if built:
        for name, text in built.items():
            files[f"capy-plugin/{name}"] = text.encode("utf-8")
    if result.mcp_import:
        files["mcp-import.json"] = (json.dumps(result.mcp_import, indent=2) + "\n").encode("utf-8")
    files["MIGRATION-REPORT.md"] = report.render(result, plugin_written=built is not None).encode("utf-8")
    return files


def write(out_dir: Path, files: dict[str, bytes]) -> None:
    if out_dir.exists():
        if not (out_dir / MARKER).exists() and any(out_dir.iterdir()):
            raise SystemExit(f"cc2capy: {out_dir} exists and wasn't created by cc2capy; choose another --out.")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / MARKER).write_text("Created by cc2capy. Re-running cc2capy replaces this folder.\n", encoding="utf-8")
    for rel, data in files.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cc2capy", description="Migrate a Claude Code project setup to Capy.")
    parser.add_argument("project", type=Path, help="the folder Claude Code runs in (usually the repository root)")
    parser.add_argument("--out", type=Path, help="output folder (default: ./cc2capy-out/<project name>)")
    parser.add_argument("--repo-root", type=Path, help="repository root, when it isn't the nearest folder with .git")
    parser.add_argument("--user-dir", type=Path, help="your ~/.claude folder, to list personal items (never copied)")
    parser.add_argument("--allow-in-repo", action="store_true", help="allow --out inside the source repository")
    parser.add_argument("--version", action="version", version=f"cc2capy {__version__}")
    args = parser.parse_args(argv)

    if not args.project.is_dir():
        parser.error(f"{args.project} is not a folder")
    result = migrate(args.project, args.repo_root, args.user_dir)
    out_dir = (args.out or Path.cwd() / "cc2capy-out" / result.project.name).resolve()
    if _inside(out_dir, result.project.repo_root) and not args.allow_in_repo:
        parser.error(f"--out {out_dir} is inside the source repository; pass --allow-in-repo to write there anyway")
    files = render(result)
    write(out_dir, files)

    counts = {s: sum(1 for i in result.items if i.status == s) for s in ("as-is", "converted", "manual")}
    print(f"cc2capy {__version__}: {result.project.name}")
    print(f"  works as-is: {counts['as-is']}   converted: {counts['converted']}   manual: {counts['manual']}")
    print(f"  wrote {len(files)} file(s) to {out_dir}")
    print(f"  read {out_dir / 'MIGRATION-REPORT.md'}")
    return 0


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    sys.exit(main())
