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
    assert witness.verify_restore_candidate(candidate, root) == {"matched_records": 1, "enrolled_absent": 1}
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
