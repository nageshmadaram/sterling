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

    def fail(*args, **kwargs):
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
        if target == path.name and not replaced:
            replaced = True
            replacement.replace(path)
        return original_stat(target, *args, **kwargs)

    monkeypatch.setattr(witness.os, "stat", replace_before_stat)
    with pytest.raises(ValueError, match="changed during read"):
        witness.verify(tmp_path, key, "old")


def _enrollment_database(path, value="old", marker="1"):
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY,value TEXT)")
        if value is not None:
            conn.execute("INSERT INTO system_config VALUES (?,?)", ("kite_engine_drawdown_a", value))
        if marker is not None:
            conn.execute("INSERT INTO system_config VALUES (?,?)", ("kite_engine_breaker_initialized_a", marker))


def test_enrollment_binds_standalone_candidate_bytes(tmp_path):
    import hashlib
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    before = candidate.read_bytes()
    assert witness.enroll_candidate(candidate, root, "a") == hashlib.sha256(before).hexdigest()
    witness.verify(root, "kite_engine_drawdown_a", "old")
    assert candidate.read_bytes() == before
    with pytest.raises(FileExistsError):
        witness.enroll_candidate(candidate, root, "a")


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_enrollment_refuses_sidecars(tmp_path, suffix):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    candidate.with_name(candidate.name + suffix).touch()
    with pytest.raises(ValueError, match="sidecars"):
        witness.enroll_candidate(candidate, root, "a")
    assert not list(root.iterdir())


def test_enrollment_refuses_symlink_candidate(tmp_path):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    alias = tmp_path / "alias.db"
    alias.symlink_to(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    with pytest.raises(ValueError, match="regular file"):
        witness.enroll_candidate(alias, root, "a")
    assert not list(root.iterdir())


@pytest.mark.parametrize("when", ["before", "after"])
def test_enrollment_refuses_changed_candidate(tmp_path, monkeypatch, when):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    original = witness._candidate_identity
    calls = 0

    def changed(path):
        nonlocal calls
        calls += 1
        if calls == (2 if when == "before" else 3):
            with sqlite3.connect(candidate) as conn:
                conn.execute("UPDATE system_config SET value='new' WHERE key='kite_engine_drawdown_a'")
        return original(path)

    monkeypatch.setattr(witness, "_candidate_identity", changed)
    with pytest.raises(ValueError, match="candidate changed"):
        witness.enroll_candidate(candidate, root, "a")
    if when == "before":
        assert not list(root.iterdir())
    else:
        witness.verify(root, "kite_engine_drawdown_a", "old")
        with pytest.raises(ValueError, match="mismatch"):
            witness.verify(root, "kite_engine_drawdown_a", "new")


def test_enrollment_refuses_already_witnessed_record(tmp_path):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate, marker="external-v1")
    root = tmp_path / "witness"
    root.mkdir()
    with pytest.raises(ValueError, match="already requires independent witness"):
        witness.enroll_candidate(candidate, root, "a")
    assert not list(root.iterdir())


@pytest.mark.parametrize("operation", ["verify", "enroll", "advance", "snapshot"])
def test_witness_directory_swap_is_refused(tmp_path, monkeypatch, operation):
    root = tmp_path / "active"
    root.mkdir()
    key = "key"
    if operation != "enroll":
        witness.enroll(root, key, "old")
    original = tmp_path / "original"
    validate = witness._require_directory
    swapped = False

    def swap_after_validation(path, fd):
        nonlocal swapped
        validate(path, fd)
        if not swapped:
            swapped = True
            root.rename(original)
            root.mkdir()
            if operation != "enroll":
                witness._path(root, key).write_text(witness._digest("old") + '\n', encoding="ascii")

    monkeypatch.setattr(witness, "_require_directory", swap_after_validation)
    with pytest.raises(ValueError, match="directory changed"):
        if operation == "verify":
            witness.verify(root, key, "old")
        elif operation == "enroll":
            witness.enroll(root, key, "old")
        elif operation == "advance":
            witness.advance(root, key, "old", "new")
        else:
            witness._witness_snapshot(root)
    if operation == "enroll":
        assert not list(root.iterdir())
        assert witness._path(original, key).exists()
    else:
        assert witness._path(root, key).read_text(encoding="ascii") == witness._digest("old") + '\n'
    if operation == "advance":
        assert witness._path(original, key).read_text(encoding="ascii") == witness._digest("old") + '\n'
        assert len(list(original.iterdir())) == 1


def test_witness_directory_symlink_refused(tmp_path):
    root = tmp_path / "actual"
    root.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(OSError):
        witness.enroll(alias, "key", "old")
    assert not list(root.iterdir())


def test_staging_collision_does_not_remove_foreign_file(tmp_path, monkeypatch):
    import uuid

    key = "key"
    witness.enroll(tmp_path, key, "old")
    fixed = uuid.UUID(int=1)
    stage = tmp_path / (witness._path(tmp_path, key).name + "." + fixed.hex)
    stage.write_bytes(b"not owned by this operation")
    monkeypatch.setattr(witness.uuid, "uuid4", lambda: fixed)
    with pytest.raises(FileExistsError):
        witness.advance(tmp_path, key, "old", "new")
    assert stage.read_bytes() == b"not owned by this operation"
    witness.verify(tmp_path, key, "old")


@pytest.mark.parametrize("when", ["before", "after"])
def test_enrollment_refuses_replaced_witness_directory(tmp_path, monkeypatch, when):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    original = tmp_path / "original"
    identify = witness._candidate_identity
    calls = 0

    def swap(path):
        nonlocal calls
        calls += 1
        if calls == (2 if when == "before" else 3):
            root.rename(original)
            root.mkdir()
            if when == "after":
                # Identical bytes in a different directory must not certify enrollment.
                target = witness._path(root, "kite_engine_drawdown_a")
                target.write_bytes(witness._path(original, "kite_engine_drawdown_a").read_bytes())
        return identify(path)

    monkeypatch.setattr(witness, "_candidate_identity", swap)
    with pytest.raises(ValueError, match="directory changed"):
        witness.enroll_candidate(candidate, root, "a")
    if when == "before":
        assert not list(root.iterdir()) and not list(original.iterdir())
    else:
        assert witness._path(original, "kite_engine_drawdown_a").exists()


def test_restore_refuses_identical_witness_directory_replacement(tmp_path, monkeypatch):
    candidate = tmp_path / "candidate.db"
    _enrollment_database(candidate)
    root = tmp_path / "witness"
    root.mkdir()
    witness.enroll(root, "kite_engine_drawdown_a", "old")
    original = tmp_path / "original"
    identify = witness._candidate_identity
    calls = 0

    def swap(path):
        nonlocal calls
        calls += 1
        if calls == 2:
            root.rename(original)
            root.mkdir()
            for entry in original.iterdir():
                (root / entry.name).write_bytes(entry.read_bytes())
        return identify(path)

    monkeypatch.setattr(witness, "_candidate_identity", swap)
    before = candidate.read_bytes()
    with pytest.raises(ValueError, match="directory changed"):
        witness.verify_restore_candidate(candidate, root)
    assert candidate.read_bytes() == before
