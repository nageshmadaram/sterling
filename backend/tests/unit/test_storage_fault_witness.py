"""Cross-process pending storage fault witnesses."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.services import storage_fault_witness as witness


IDENTITY = "0123456789abcdef0123456789abcdef"


def _configure(directory, monkeypatch):
    witness.enroll_directory(directory, IDENTITY)
    monkeypatch.setenv(witness.ENV_KEY, str(directory))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, IDENTITY)


def test_independent_markers_do_not_clear_each_other(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    first = witness.begin()
    second = witness.begin()
    assert first != second
    assert witness.blocker()
    witness.finish(first)
    assert witness.blocker()
    assert Path(second).exists()
    witness.finish(second)
    assert witness.blocker() == ""


def test_abandoned_marker_is_visible_in_a_new_process(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    script = Path(witness.__file__)
    code = (
        "import runpy,sys;"
        "m=runpy.run_path(sys.argv[1]);"
        "assert m['begin']() is not None"
    )
    subprocess.run([sys.executable, "-c", code, str(script)], check=True, timeout=15)
    assert witness.blocker()
    assert len(list(tmp_path.glob("*.pending"))) == 1


def test_unavailable_directory_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv(witness.ENV_KEY, str(tmp_path / "missing"))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, IDENTITY)
    assert "unavailable" in witness.blocker()
    with pytest.raises(ValueError):
        witness.begin()


def test_configuration_change_cannot_retire_marker(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    marker = witness.begin()
    other = tmp_path / "other"
    other.mkdir()
    witness.enroll_directory(other, IDENTITY)
    monkeypatch.setenv(witness.ENV_KEY, str(other))
    with pytest.raises(ValueError, match="configuration changed"):
        witness.finish(marker)
    assert Path(marker).exists()


def test_any_pending_marker_blocks_even_if_empty(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    (tmp_path / "storage-fault-interrupted.pending").touch()
    assert witness.blocker()


def test_unconfigured_installation_keeps_legacy_behavior(monkeypatch):
    monkeypatch.delenv(witness.ENV_KEY, raising=False)
    monkeypatch.delenv(witness.IDENTITY_ENV_KEY, raising=False)
    assert witness.begin() is None
    witness.finish(None)
    assert witness.blocker() == ""


def test_empty_fallback_mountpoint_cannot_appear_healthy(tmp_path, monkeypatch):
    root = tmp_path / "witness"
    root.mkdir()
    _configure(root, monkeypatch)
    marker = witness.begin()
    moved = tmp_path / "retained"
    root.rename(moved)
    root.mkdir()
    assert "unavailable" in witness.blocker()
    with pytest.raises(ValueError):
        witness.finish(marker)
    assert (moved / Path(marker).name).exists()


def test_missing_or_mismatched_identity_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv(witness.ENV_KEY, str(tmp_path))
    monkeypatch.delenv(witness.IDENTITY_ENV_KEY, raising=False)
    assert witness.blocker()
    witness.enroll_directory(tmp_path, IDENTITY)
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, "f" * 32)
    assert witness.blocker()
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, IDENTITY)
    assert witness.blocker() == ""


def test_directory_enrollment_is_create_only(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    before = (tmp_path / witness.IDENTITY_FILE).read_bytes()
    with pytest.raises(FileExistsError):
        witness.enroll_directory(tmp_path, "f" * 32)
    assert (tmp_path / witness.IDENTITY_FILE).read_bytes() == before
