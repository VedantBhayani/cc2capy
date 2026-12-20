"""Shared helpers: fixture runs, golden files and the Node hook harness."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from cc2capy.cli import migrate, render

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"
GOLDEN = ROOT / "tests" / "golden"
HARNESS = ROOT / "tests" / "harness"

# name -> (project folder, repository root, ~/.claude folder), relative to fixtures/.
# The repository root is always given, because the fixtures sit inside the cc2capy repository.
CASES = {
    "agentphone-hosted-text": ("agentphone-hosted-text", "agentphone-hosted-text", None),
    "agentphone-inbound-guard": ("agentphone-inbound-guard", "agentphone-inbound-guard", None),
    "top-down-learning": ("top-down-learning", "top-down-learning", None),
    "spend-stop-acme": ("claude-code-spend-stop/demo-clients/acme", "claude-code-spend-stop", None),
    "synthetic-everything": ("synthetic-everything", "synthetic-everything", None),
    "synthetic-conflict": ("synthetic-conflict", "synthetic-conflict", None),
    "synthetic-dot-claude-only": ("synthetic-dot-claude-only", "synthetic-dot-claude-only", None),
    "synthetic-user-dir": ("synthetic-user-dir/project", "synthetic-user-dir/project", "synthetic-user-dir/home-claude"),
    "synthetic-runtime": ("synthetic-runtime", "synthetic-runtime", None),
    "synthetic-hooks-disabled": ("synthetic-hooks-disabled", "synthetic-hooks-disabled", None),
    "synthetic-hooks-enabled-local": ("synthetic-hooks-enabled-local", "synthetic-hooks-enabled-local", None),
    "synthetic-if-substitution": ("synthetic-if-substitution", "synthetic-if-substitution", None),
}

_cache: dict = {}


def run_case(name: str, base: Path = FIXTURES):
    """(Result, rendered files) for one fixture case."""
    key = (name, str(base))
    if key not in _cache:
        project, repo_root, user_dir = CASES[name]
        result = migrate(base / project, base / repo_root, (base / user_dir) if user_dir else None)
        _cache[key] = (result, render(result))
    return _cache[key]


def items(name: str, row: str, status: str | None = None, title: str | None = None):
    result, _ = run_case(name)
    return [i for i in result.items
            if i.row == row and (status is None or i.status == status) and (title is None or title in i.title)]


class Harness:
    """Runs a generated hooks.ts through tests/harness/run_hook.mjs, as Capy's runner would."""

    def __init__(self, repo: Path, plugin: Path, data: Path):
        self.repo, self.plugin, self.data = repo, plugin, data

    def run(self, event: str, payload: dict) -> dict:
        proc = subprocess.run(
            ["node", str(HARNESS / "run_hook.mjs"), str(self.plugin), event, json.dumps(payload), str(self.repo), str(self.data)],
            capture_output=True, text=True, timeout=120,
        )
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)

    def tool(self, tool: str, **tool_input) -> dict:
        return self.run("beforeTool", {"tool": tool, "input": tool_input})

    def bash(self, command: str, **extra) -> dict:
        return self.tool("bash", command=command, **extra)

    def records(self, name: str) -> list[dict]:
        path = self.repo / ".out" / f"{name}.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def clear(self) -> None:
        shutil.rmtree(self.repo / ".out", ignore_errors=True)


def make_harness(tmp: Path, fixture: str) -> Harness:
    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    repo = tmp / "repo"
    shutil.copytree(FIXTURES / fixture, repo)
    result = migrate(repo, repo, None)
    files = render(result)
    plugin = tmp / "plugin"
    for rel, data in files.items():
        if rel.startswith("capy-plugin/"):
            target = plugin / rel[len("capy-plugin/"):]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    sdk = plugin / "node_modules" / "@capy" / "plugin-sdk"
    sdk.mkdir(parents=True)
    shutil.copy(HARNESS / "plugin-sdk-stub.mjs", sdk / "index.mjs")
    (sdk / "package.json").write_text(json.dumps({"name": "@capy/plugin-sdk", "type": "module", "exports": "./index.mjs"}))
    return Harness(repo, plugin, tmp / "data")


@pytest.fixture(scope="module")
def runtime(tmp_path_factory) -> Harness:
    return make_harness(tmp_path_factory.mktemp("runtime"), "synthetic-runtime")


def update_golden() -> bool:
    return os.environ.get("CC2CAPY_UPDATE_GOLDEN") == "1"
