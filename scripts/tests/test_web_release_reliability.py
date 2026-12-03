"""Offline regressions for release-lock contention and systemd precedence."""
from pathlib import Path
import json
import os
import subprocess

import pytest

from scripts import release_checkpoint as checkpoints
from scripts import web_entrypoint as entry

ROOT = Path(__file__).resolve().parents[2]
SHA = "a" * 40
OLD = "b" * 40


def fixture_argv(root):
    pin = root / "scripts" / f".sterling-web-{SHA}.py"
    old = root / "scripts" / f".sterling-web-{OLD}.py"
    argv = [str(root / "backend/.venv/bin/python"), str(old),
            "run", "--skip-build", "--dev"]
    return pin, argv


def test_effective_entrypoint_preserves_dev_alias_and_rejects_unknown_flags(tmp_path):
    pin, argv = fixture_argv(tmp_path)
    current = entry.parse_execstart("{ path=x ; argv[]=" + " ".join(argv) + " ; pid=1 }")
    desired = entry.reviewed_argv(current, tmp_path, pin)
    assert desired == [argv[0], str(pin), *argv[2:]]
    with pytest.raises(ValueError):
        entry.reviewed_argv(argv + ["--local"], tmp_path, pin)
    with pytest.raises(ValueError):
        entry.parse_execstart("argv[]=one ; argv[]=two ;")


def test_slot_resolves_observed_long_legacy_names_without_removing_them(tmp_path):
    pin, argv = fixture_argv(tmp_path)
    old = tmp_path / ("z" * 80 + "-release.conf")
    old.write_text("[Service]\nWorkingDirectory=/media/storage\n")
    slot = entry.managed_slot(tmp_path, [old], tmp_path)
    slot.write_text(entry.render_dropin(entry.reviewed_argv(argv, tmp_path, pin)))
    assert entry.managed_slot(tmp_path, [old, slot], tmp_path) == slot
    assert old.read_text() == "[Service]\nWorkingDirectory=/media/storage\n"
    later = tmp_path / ("z" * 100 + "-operator.conf")
    with pytest.raises(ValueError, match="Higher-priority"):
        entry.managed_slot(tmp_path, [slot, later], tmp_path)
    slot.write_text(slot.read_text() + "Environment=OTHER=1\n")
    with pytest.raises(ValueError, match="unknown directives"):
        entry.managed_slot(tmp_path, [old, slot], tmp_path)


def test_checkpoint_atomic_and_never_authorizes_entries(tmp_path):
    path = checkpoints.record(tmp_path, SHA, OLD, "local_verified")
    data = json.loads(path.read_text())
    assert data["phase"] == "local_verified"
    assert data["target"] == SHA and data["backend"] == OLD
    assert data["authorizes_new_entries"] is False
    assert path.stat().st_mode & 0o777 == 0o600
    assert checkpoints.record(tmp_path, SHA, OLD, "public_unverified") == path
    assert json.loads(path.read_text())["phase"] == "public_unverified"
    assert list(path.parent.iterdir()) == [path]
    with pytest.raises(ValueError):
        checkpoints.record(tmp_path, "../bad", OLD, "verified")
    with pytest.raises(ValueError):
        checkpoints.record(tmp_path, SHA, OLD, "invented")


def test_lock_contention_is_nonwaiting_and_released(tmp_path):
    with checkpoints.web_release_lock(tmp_path):
        with pytest.raises(ValueError, match="Another web release"):
            with checkpoints.web_release_lock(tmp_path):
                pytest.fail("second owner acquired lock")
    with checkpoints.web_release_lock(tmp_path):
        pass
    lock = tmp_path / "release-v2.lock"
    lock.unlink()
    lock.symlink_to(tmp_path / "unknown")
    with pytest.raises(OSError):
        with checkpoints.web_release_lock(tmp_path):
            pytest.fail("symlink lock accepted")


def test_legacy_shell_lock_is_shared_with_python_and_allows_nested_scripts(tmp_path):
    state = tmp_path / ".runtime/stack"
    state.mkdir(parents=True)
    helper = ROOT / "scripts/web_release_lock.sh"
    code = 'set -eu; umask 077; ROOT="$1"; export ROOT; source "$2"; sterling_web_release_lock'
    with checkpoints.web_release_lock(state):
        p = subprocess.run(["bash", "-c", code, "lock-test", str(tmp_path), str(helper)],
                           capture_output=True, text=True, timeout=5)
        assert p.returncode != 0
        assert "another web release" in p.stderr
    nested = code + '; bash -c \'set -eu; source "$1"; sterling_web_release_lock\' nested "$2"'
    p = subprocess.run(["bash", "-c", nested, "lock-test", str(tmp_path), str(helper)],
                       capture_output=True, text=True, timeout=5)
    assert p.returncode == 0, p.stderr
    with checkpoints.web_release_lock(state):
        pass
