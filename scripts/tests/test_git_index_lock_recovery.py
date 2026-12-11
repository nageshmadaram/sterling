"""Isolated regression tests for abandoned Git lock recovery."""
import importlib.util
import os
from pathlib import Path
import time

import pytest

P = Path(__file__).resolve().parents[1] / "recover_git_index_lock.py"
SPEC = importlib.util.spec_from_file_location("recover_git_index_lock", P)
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


@pytest.fixture
def abandoned(tmp_path, monkeypatch):
    p = tmp_path / "index.lock"
    p.touch()
    old = time.time() - 3600
    os.utime(p, (old, old))
    monkeypatch.setattr(m, "apparent_owner", lambda _: False)
    monkeypatch.setattr(m, "git_process_present", lambda: False)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    return p


def test_abandoned_lock_is_quarantined_without_deletion(abandoned):
    original = abandoned.stat().st_ino
    assert m.recover(abandoned) == 0
    assert not abandoned.exists()
    saved = list(abandoned.parent.glob("sterling-lock-recovery-*/index.lock"))
    assert len(saved) == 1
    assert saved[0].stat().st_ino == original
    assert m.recover(abandoned) == 0


@pytest.mark.parametrize("kind", ["recent", "nonempty", "active", "git", "changed", "symlink", "hardlink"])
def test_unsafe_or_active_lock_is_preserved(abandoned, monkeypatch, kind):
    p = abandoned
    if kind == "recent":
        os.utime(p, None)
    elif kind == "nonempty":
        p.write_bytes(b"pending staged data")
    elif kind == "active":
        monkeypatch.setattr(m, "apparent_owner", lambda _: True)
    elif kind == "git":
        monkeypatch.setattr(m, "git_process_present", lambda: True)
    elif kind == "changed":
        monkeypatch.setattr(m.time, "sleep", lambda _: p.write_bytes(b"new"))
    elif kind == "symlink":
        p.unlink()
        p.symlink_to(p.parent / "target")
    else:
        os.link(p, p.parent / "other")
    assert m.recover(p) == m.RETRY
    assert p.exists() or p.is_symlink()
    assert not list(p.parent.glob("sterling-lock-recovery-*"))


def test_only_explicit_deployment_blob_readers_are_excluded():
    assert m.canonical_blob_reader(["git", "show", "origin/main:scripts/deploy.sh"])
    assert m.canonical_blob_reader(["/usr/bin/git", "show", "a"*40+":scripts/recover_git_index_lock.py"])
    assert not m.canonical_blob_reader(["git", "status"])
    assert not m.canonical_blob_reader(["git", "merge", "--ff-only"])
    assert not m.canonical_blob_reader(["git", "show", "HEAD"])
    assert not m.canonical_blob_reader(["git", "show", "--ext-diff", "origin/main:scripts/deploy.sh"])
