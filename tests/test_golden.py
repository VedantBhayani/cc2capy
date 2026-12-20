"""Every fixture's full output must match tests/golden/<fixture>/ byte for byte.

Regenerate after an intended change with CC2CAPY_UPDATE_GOLDEN=1 and review the diff.
"""

from __future__ import annotations

import shutil

import pytest

from conftest import CASES, GOLDEN, run_case, update_golden


@pytest.mark.parametrize("name", sorted(CASES))
def test_output_matches_golden(name):
    _, files = run_case(name)
    folder = GOLDEN / name
    if update_golden():
        shutil.rmtree(folder, ignore_errors=True)
        for rel, data in files.items():
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            (folder / rel).write_bytes(data)
    expected = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    assert sorted(files) == sorted(expected)
    for rel, data in files.items():
        assert data.decode("utf-8") == expected[rel].decode("utf-8"), rel


@pytest.mark.parametrize("name", sorted(CASES))
def test_no_secret_or_env_file_is_copied(name):
    _, files = run_case(name)
    for rel, data in files.items():
        assert not rel.rsplit("/", 1)[-1].startswith(".env"), rel
        text = data.decode("utf-8")
        for secret in ("fake-literal-token-123456", "fake-key-abcdef", "fake-password", "fake-value-not-a-secret",
                       "not-a-real-token"):
            assert secret not in text, (rel, secret)
