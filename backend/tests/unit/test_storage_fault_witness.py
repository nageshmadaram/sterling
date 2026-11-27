"""Cross-process pending storage fault witnesses."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.services import storage_fault_witness as witness


IDENTITY = 'a' * 32


def configure(root, monkeypatch):
    (root / witness.IDENTITY_FILE).write_text(IDENTITY + '\n', encoding='ascii')
    monkeypatch.setenv(witness.ENV_KEY, str(root))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, IDENTITY)


def test_independent_markers_do_not_clear_each_other(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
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
    configure(tmp_path, monkeypatch)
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
    configure(tmp_path, monkeypatch)
    marker = witness.begin()
    other = tmp_path / "other"
    other.mkdir()
    configure(other, monkeypatch)
    with pytest.raises(ValueError, match="configuration changed"):
        witness.finish(marker)
    assert Path(marker).exists()


def test_any_pending_marker_blocks_even_if_empty(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    (tmp_path / "storage-fault-interrupted.pending").touch()
    assert witness.blocker()


def test_unconfigured_installation_keeps_legacy_behavior(monkeypatch):
    monkeypatch.delenv(witness.ENV_KEY, raising=False)
    monkeypatch.delenv(witness.IDENTITY_ENV_KEY, raising=False)
    assert witness.begin() is None
    witness.finish(None)
    assert witness.blocker() == ""


@pytest.mark.parametrize("failure", ["missing", "wrong", "symlink", "fifo", "missing_config"])
def test_unverified_volume_blocks(tmp_path, monkeypatch, failure):
    configure(tmp_path, monkeypatch)
    marker = witness.begin()
    identity = tmp_path / witness.IDENTITY_FILE
    identity.unlink()
    if failure == "wrong":
        identity.write_text("b" * 32 + "\n", encoding="ascii")
    elif failure == "symlink":
        target = tmp_path / "target"
        target.write_text(IDENTITY + "\n", encoding="ascii")
        identity.symlink_to(target)
    elif failure == "fifo":
        os.mkfifo(identity)
    elif failure == "missing_config":
        identity.write_text(IDENTITY + "\n", encoding="ascii")
        monkeypatch.delenv(witness.IDENTITY_ENV_KEY)
    assert witness.blocker()
    with pytest.raises((ValueError, OSError)):
        witness.begin()
    with pytest.raises((ValueError, OSError)):
        witness.finish(marker)
    assert Path(marker).exists()


def test_identity_without_directory_blocks(monkeypatch):
    monkeypatch.delenv(witness.ENV_KEY, raising=False)
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, IDENTITY)
    assert witness.blocker()
