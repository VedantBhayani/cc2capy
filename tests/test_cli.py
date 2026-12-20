"""Command line behaviour: where output goes, the guard rails, and setups that are almost empty."""

from __future__ import annotations

import json

import pytest

from cc2capy.cli import main


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("cc2capy 0.1.0")


def test_writes_to_cc2capy_out_beside_the_folder_you_run_from(tmp_path, monkeypatch, capsys):
    project = tmp_path / "work" / "my-project"
    write(project / "CLAUDE.md", "# hi\n")
    monkeypatch.chdir(tmp_path / "work")
    assert main([str(project)]) == 0
    out = tmp_path / "work" / "cc2capy-out" / "my-project"
    assert (out / "MIGRATION-REPORT.md").is_file()
    assert (out / ".cc2capy-out").is_file()
    assert "works as-is: 1" in capsys.readouterr().out


def test_replaces_its_own_output_and_refuses_anything_else(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "p" / "CLAUDE.md", "# hi\n")
    assert main([str(tmp_path / "p")]) == 0
    assert main([str(tmp_path / "p")]) == 0
    (tmp_path / "other").mkdir()
    write(tmp_path / "other" / "keep.txt", "mine")
    with pytest.raises(SystemExit, match="wasn't created by cc2capy"):
        main([str(tmp_path / "p"), "--out", str(tmp_path / "other")])
    assert (tmp_path / "other" / "keep.txt").read_text() == "mine"


def test_refuses_to_write_inside_the_source_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "p" / ".git").mkdir(parents=True)
    write(tmp_path / "p" / "CLAUDE.md", "# hi\n")
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "p"), "--out", str(tmp_path / "p" / "out")])
    assert exc.value.code == 2
    assert main([str(tmp_path / "p"), "--out", str(tmp_path / "p" / "out"), "--allow-in-repo"]) == 0


def test_missing_folder(tmp_path):
    with pytest.raises(SystemExit):
        main([str(tmp_path / "nope")])


def test_empty_folder_still_gets_a_report(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "empty")]) == 0
    text = (tmp_path / "cc2capy-out" / "empty" / "MIGRATION-REPORT.md").read_text(encoding="utf-8")
    assert "No Claude Code configuration was found" in text
    assert "works as-is: 0" in capsys.readouterr().out


def test_invalid_settings_json_is_reported_not_fatal(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "p" / ".claude" / "settings.json", "{ not json")
    assert main([str(tmp_path / "p")]) == 0
    text = (tmp_path / "cc2capy-out" / "p" / "MIGRATION-REPORT.md").read_text(encoding="utf-8")
    assert "could not be read" in text and "Invalid JSON" in text


def test_settings_that_are_not_an_object_are_skipped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "p" / ".claude" / "settings.json", json.dumps([1, 2, 3]))
    assert main([str(tmp_path / "p")]) == 0


def test_project_inside_a_larger_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    write(repo / "apps" / "web" / "CLAUDE.md", "# web\n")
    write(repo / "apps" / "web" / ".claude" / "rules" / "css.md", "---\npaths: \"**/*.css\"\n---\n\n- tokens only\n")
    assert main(["--repo-root", str(repo), str(repo / "apps" / "web")]) == 0
    out = tmp_path / "cc2capy-out" / "web"
    assert (out / "repo" / "apps" / "web" / "AGENTS.md").is_file()
    rule = (out / "repo" / ".capy" / "rules" / "css.md").read_text(encoding="utf-8")
    assert '  - "apps/web/**/*.css"' in rule
