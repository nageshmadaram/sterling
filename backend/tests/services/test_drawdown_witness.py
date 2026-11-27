"""Independent witness cannot silently adopt a rolled-back database."""
import sqlite3

import pytest

from app.services.kite_engine import drawdown_witness as witness


def test_witness_enrollment_is_create_only(tmp_path):
    witness.enroll(tmp_path, "key", None)
    witness.verify(tmp_path, "key", None)
    with pytest.raises(FileExistsError):
        witness.enroll(tmp_path, "key", "replacement")
    witness.verify(tmp_path, "key", None)


def test_older_database_snapshot_is_detected(tmp_path):
    witness.enroll(tmp_path, "key", "old")
    witness.advance(tmp_path, "key", "old", "new")
    witness.verify(tmp_path, "key", "new")
    with pytest.raises(ValueError, match="mismatch"):
        witness.verify(tmp_path, "key", "old")
    with pytest.raises(ValueError, match="mismatch"):
        witness.advance(tmp_path, "key", "old", "reseed")
    witness.verify(tmp_path, "key", "new")


def test_interrupted_cross_store_commit_blocks_old_snapshot(tmp_path):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE states (value TEXT)")
        db.execute("INSERT INTO states VALUES ('old')")
        db.commit()
        witness.enroll(tmp_path, "key", "old")
        db.execute("UPDATE states SET value='new'")
        witness.advance(tmp_path, "key", "old", "new")
        db.rollback()
        with pytest.raises(ValueError, match="mismatch"):
            witness.verify(tmp_path, "key", db.execute("SELECT value FROM states").fetchone()[0])
    finally:
        db.close()


def test_missing_or_corrupt_witness_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        witness.verify(tmp_path, "key", None)
    witness.enroll(tmp_path, "key", "old")
    witness._path(tmp_path, "key").write_text("invalid")
    with pytest.raises(ValueError, match="mismatch"):
        witness.verify(tmp_path, "key", "old")


def test_unavailable_configured_root_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setenv(witness.ENV_KEY, str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="unavailable"):
        witness.verify_configured("key", None)


def test_atomic_advance_failure_keeps_previous_witness(tmp_path, monkeypatch):
    witness.enroll(tmp_path, "key", "old")

    def fail(*args):
        raise OSError("replace failed")

    monkeypatch.setattr(witness.os, "replace", fail)
    with pytest.raises(OSError, match="replace failed"):
        witness.advance(tmp_path, "key", "old", "new")
    witness.verify(tmp_path, "key", "old")
    assert len(list(tmp_path.iterdir())) == 1


def test_witness_is_key_scoped(tmp_path):
    witness.enroll(tmp_path, "first", "old")
    witness.enroll(tmp_path, "second", "other")
    witness.advance(tmp_path, "first", "old", "new")
    witness.verify(tmp_path, "second", "other")
    with pytest.raises(ValueError, match="mismatch"):
        witness.verify(tmp_path, "second", "new")


def test_restore_preflight_refuses_older_or_missing_witnessed_records(tmp_path):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    key = "kite_engine_drawdown_a"
    marker = "kite_engine_breaker_initialized_a"
    witness.enroll(root, key, "old")
    witness.advance(root, key, "old", "new")
    witness.enroll(root, "kite_engine_drawdown_never", None)
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        conn.executemany("INSERT INTO system_config VALUES (?,?)", [(key, "old"), (marker, "1")])
    before = candidate.read_bytes()
    with pytest.raises(ValueError, match="mismatch"):
        witness.verify_restore_candidate(candidate, root)
    assert candidate.read_bytes() == before

    with sqlite3.connect(candidate) as conn:
        conn.execute("DELETE FROM system_config")
    with pytest.raises(ValueError, match="omits"):
        witness.verify_restore_candidate(candidate, root)

    with sqlite3.connect(candidate) as conn:
        conn.executemany("INSERT INTO system_config VALUES (?,?)", [(key, "new"), (marker, "external-v1")])
    before = candidate.read_bytes()
    import hashlib
    assert witness.verify_restore_candidate(candidate, root) == {
        "matched_records": 1, "enrolled_absent": 1,
        "candidate_sha256": hashlib.sha256(before).hexdigest(),
    }
    assert candidate.read_bytes() == before


def test_restore_preflight_rejects_unenrolled_record_and_empty_witness_directory(tmp_path):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        conn.execute("INSERT INTO system_config VALUES ('kite_engine_drawdown_a', 'old')")
    with pytest.raises(ValueError, match="no independent"):
        witness.verify_restore_candidate(candidate, root)
    witness.enroll(root, "kite_engine_drawdown_other", None)
    with pytest.raises(FileNotFoundError):
        witness.verify_restore_candidate(candidate, root)


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_restore_preflight_refuses_sqlite_sidecars(tmp_path, suffix):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
    witness.enroll(root, "kite_engine_drawdown_a", None)
    sidecar = candidate.with_name(candidate.name + suffix)
    sidecar.touch()
    before = candidate.read_bytes()
    with pytest.raises(ValueError, match="sidecars"):
        witness.verify_restore_candidate(candidate, root)
    assert candidate.read_bytes() == before
    assert sidecar.exists()


def test_restore_preflight_refuses_live_wal_view(tmp_path):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    key = "kite_engine_drawdown_a"
    conn = sqlite3.connect(candidate)
    try:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        conn.execute("INSERT INTO system_config VALUES (?,?)", (key, "old"))
        conn.commit()
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("UPDATE system_config SET value='new' WHERE key=?", (key,))
        conn.commit()
        witness.enroll(root, key, "new")
        with pytest.raises(ValueError, match="sidecars"):
            witness.verify_restore_candidate(candidate, root)
        assert conn.execute("SELECT value FROM system_config").fetchone() == ("new",)
    finally:
        conn.close()


def test_restore_preflight_refuses_changed_witness_set(tmp_path, monkeypatch):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    key = "kite_engine_drawdown_a"
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        conn.execute("INSERT INTO system_config VALUES (?,?)", (key, "new"))
    witness.enroll(root, key, "new")
    original = witness._candidate_identity
    calls = 0

    def identity(path):
        nonlocal calls
        calls += 1
        if calls == 2:
            witness.advance(root, key, "new", "newer")
        return original(path)

    monkeypatch.setattr(witness, "_candidate_identity", identity)
    with pytest.raises(ValueError, match="witnesses changed"):
        witness.verify_restore_candidate(candidate, root)


@pytest.mark.parametrize("kind", ["symlink", "fifo", "directory", "oversized"])
def test_unsafe_witness_file_is_refused_by_runtime_and_restore(tmp_path, kind):
    import os

    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    key = "kite_engine_drawdown_a"
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        conn.execute("INSERT INTO system_config VALUES (?,?)", (key, "old"))
    path = witness._path(root, key)
    target = tmp_path / "target"
    target.write_text(witness._digest("old") + "\n", encoding="ascii")
    if kind == "symlink":
        path.symlink_to(target)
    elif kind == "fifo":
        os.mkfifo(path)
    elif kind == "directory":
        path.mkdir()
    else:
        path.write_bytes(b"x" * 66)
    before = candidate.read_bytes()
    with pytest.raises((OSError, ValueError)):
        witness.verify(root, key, "old")
    with pytest.raises((OSError, ValueError)):
        witness.advance(root, key, "old", "new")
    with pytest.raises((OSError, ValueError)):
        witness.verify_restore_candidate(candidate, root)
    assert candidate.read_bytes() == before
    assert target.read_text(encoding="ascii") == witness._digest("old") + "\n"


def test_restore_preflight_refuses_invalid_witness_filename(tmp_path):
    root = tmp_path / "witness"
    root.mkdir()
    candidate = tmp_path / "candidate.db"
    with sqlite3.connect(candidate) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
    (root / "unrecognized.sha256").write_text("absent\n", encoding="ascii")
    with pytest.raises(ValueError, match="invalid drawdown witness filename"):
        witness.verify_restore_candidate(candidate, root)


def test_read_rejects_replaced_witness_even_with_identical_bytes(tmp_path, monkeypatch):
    key = "key"
    witness.enroll(tmp_path, key, "old")
    path = witness._path(tmp_path, key)
    replacement = tmp_path / "replacement"
    replacement.write_bytes(path.read_bytes())
    original_stat = witness.os.stat
    replaced = False

    def replace_before_stat(target, *args, **kwargs):
        nonlocal replaced
        if target == path and not replaced:
            replaced = True
            replacement.replace(path)
        return original_stat(target, *args, **kwargs)

    monkeypatch.setattr(witness.os, "stat", replace_before_stat)
    with pytest.raises(ValueError, match="changed during read"):
        witness.verify(tmp_path, key, "old")
