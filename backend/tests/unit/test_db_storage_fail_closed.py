"""H1: a disk I/O failure of the trading database fails CLOSED.

It never "runs in-memory only": new entries are blocked (SAFE_MODE, durable and in-process),
a CRITICAL alert is raised, and the file database is reopened with backoff. Exits stay possible:
SAFE_MODE never gates managing existing exposure.
"""
from __future__ import annotations

import logging
import sqlite3
from types import SimpleNamespace

import pytest

from app.services import db, live_runtime
from app.services.safe_mode import SafeModeService, SafeModeTrigger


def _broken_sqlite(message="disk I/O error"):
    def connect(*_args, **_kwargs):
        raise sqlite3.OperationalError(message)

    return SimpleNamespace(connect=connect, Row=sqlite3.Row, DatabaseError=sqlite3.DatabaseError,
                           OperationalError=sqlite3.OperationalError)


@pytest.fixture
def storage(monkeypatch, tmp_path):
    """A NORMAL safe-mode file, no real timers, and a clean fault state; the real DB reopened after."""
    monkeypatch.setattr(db, "_storage_fault", {})
    monkeypatch.setattr(db, "_storage_fault_epoch", 0)
    service = SafeModeService(tmp_path / "safe_mode.json")
    service.initialise(operator_ack=True)
    monkeypatch.setattr(live_runtime, "_safe_mode_service", lambda: service)
    delays = []
    monkeypatch.setattr(db, "_schedule_reopen", delays.append)
    yield SimpleNamespace(service=service, delays=delays)
    monkeypatch.undo()
    assert db.init()                                       # the shared test database is healthy again
    assert db.storage_fault() == {}


def test_an_io_error_at_open_engages_safe_mode_alerts_critical_and_schedules_a_reopen(storage, monkeypatch, caplog):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    caplog.set_level(logging.DEBUG, logger=db.log.name)
    assert db.init() is False
    assert db.is_available() is False
    fault = db.storage_fault()
    assert "disk I/O error" in fault["error"] and fault["attempts"] == 1 and fault["since_ms"] > 0
    state = storage.service.read()
    assert state.active and SafeModeTrigger.STORAGE_UNAVAILABLE in state.triggers
    assert state.may_open_new_exposure is False and state.may_manage_existing_exposure is True
    assert storage.delays == [db.STORAGE_RETRY_INITIAL_S]
    assert any(r.levelno == logging.CRITICAL and "database_unavailable" in r.getMessage() for r in caplog.records)
    assert not any("in-memory" in r.getMessage() for r in caplog.records)


def test_reopen_retries_back_off_exponentially_and_cap(storage, monkeypatch):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    for _ in range(9):
        assert db.retry_reopen() is False
    assert storage.delays == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0]
    assert db.storage_fault()["attempts"] == 9


def test_a_successful_reopen_clears_the_fault_but_leaves_safe_mode_for_an_operator(storage, monkeypatch):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    monkeypatch.setattr(db, "sqlite3", sqlite3)              # the disk is back
    assert db.retry_reopen() is True
    assert db.is_available() is True and db.storage_fault() == {}
    state = storage.service.read()
    assert state.active and SafeModeTrigger.STORAGE_UNAVAILABLE in state.triggers   # release is manual


def test_new_entries_stay_blocked_even_when_the_safe_mode_file_cannot_be_written(storage, monkeypatch):
    def unwritable(*_a, **_k):
        raise OSError("disk I/O error")

    monkeypatch.setattr(storage.service, "_write", unwritable)
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    assert db.storage_fault()["safe_mode"] is False         # the durable switch could not be set...
    state = storage.service.read()                          # ...yet the process still refuses new risk
    assert state.active and state.may_open_new_exposure is False
    assert state.may_manage_existing_exposure is True


def test_a_runtime_io_error_on_a_live_connection_also_fails_closed(storage, monkeypatch):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite("database or disk is full"))
    with pytest.raises(sqlite3.OperationalError):
        with db.connection() as conn:
            conn.execute("SELECT 1")
    assert "disk is full" in db.storage_fault()["error"]
    assert storage.service.read().active


def test_a_non_storage_error_does_not_engage_safe_mode(storage, monkeypatch):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite("no such table: positions"))
    with pytest.raises(sqlite3.OperationalError):
        with db.connection() as conn:
            conn.execute("SELECT 1")
    assert db.storage_fault() == {}
    assert storage.service.read().active is False


def test_an_application_permission_refusal_is_not_a_storage_fault():
    import errno
    from app.services import db
    assert db.is_storage_fault(PermissionError("Designated administrator access required.")) is False
    assert db.is_storage_fault(PermissionError(errno.EACCES, "Permission denied", "/data/sterling.db")) is True
    assert db.is_storage_fault(OSError(errno.EIO, "Input/output error")) is True


def test_reopen_retries_failed_durable_halt_before_clearing_fault(storage, monkeypatch):
    original_write = storage.service._write

    def unwritable(*args, **kwargs):
        raise OSError("safety file unavailable")

    monkeypatch.setattr(storage.service, "_write", unwritable)
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    assert db.storage_fault()["safe_mode"] is False

    monkeypatch.setattr(db, "sqlite3", sqlite3)
    assert db.retry_reopen() is True
    assert db.is_available() is True
    # Reopened SQLite is not sufficient to clear the admission halt.
    assert db.storage_fault()
    assert storage.service.read().active
    assert len(storage.delays) >= 2

    monkeypatch.setattr(storage.service, "_write", original_write)
    assert db.retry_reopen() is True
    assert db.storage_fault() == {}
    assert storage.service.read().active
    assert SafeModeTrigger.STORAGE_UNAVAILABLE in storage.service.read().triggers


def test_old_reopen_cannot_erase_new_storage_failure(storage, monkeypatch):
    original_fault = {"error": "old", "attempts": 1, "since_ms": 1, "safe_mode": False}
    db._storage_fault.update(original_fault)

    def new_fault_during_halt(reason):
        with db._storage_lock:
            db._storage_fault.update(error="new", attempts=2)
        return True

    monkeypatch.setattr(db, "_engage_storage_safe_mode", new_fault_during_halt)
    db._storage_recovered()
    assert db.storage_fault()["error"] == "new"
    assert db.storage_fault()["attempts"] == 2


def test_reopen_started_before_new_fault_cannot_clear_it(storage, monkeypatch):
    monkeypatch.setattr(db, "_engage_storage_safe_mode", lambda reason: True)
    original_create = db._create_tables

    def create_with_fault(conn):
        original_create(conn)
        db.note_storage_failure(OSError("new fault during reopen"))

    monkeypatch.setattr(db, "_create_tables", create_with_fault)
    assert db.init() is True
    assert db.storage_fault()["error"].endswith("new fault during reopen")


def test_late_halt_result_cannot_resurrect_recovered_fault(storage, monkeypatch):
    def delayed_halt(reason):
        monkeypatch.setattr(db, "_engage_storage_safe_mode", lambda reason: True)
        db._storage_recovered(db._storage_fault_epoch)
        return False

    monkeypatch.setattr(db, "_engage_storage_safe_mode", delayed_halt)
    db.note_storage_failure(OSError("old fault"))
    assert db.storage_fault() == {}


def test_late_halt_result_cannot_certify_newer_fault(storage, monkeypatch):
    def delayed_halt(reason):
        db.note_storage_failure(OSError("new fault"))
        return True

    monkeypatch.setattr(db, "_engage_storage_safe_mode", delayed_halt)
    db.note_storage_failure(OSError("old fault"))
    assert db.storage_fault()["attempts"] == 2
    assert not db.storage_fault().get("safe_mode")


def test_independent_marker_survives_failed_durable_halt(storage, tmp_path, monkeypatch):
    from pathlib import Path
    from app.services import storage_fault_witness

    root = tmp_path / "independent"
    root.mkdir()
    identity = "0123456789abcdef0123456789abcdef"
    storage_fault_witness.enroll_directory(root, identity)
    monkeypatch.setenv(storage_fault_witness.ENV_KEY, str(root))
    monkeypatch.setenv(storage_fault_witness.IDENTITY_ENV_KEY, identity)
    original_write = storage.service._write

    def unwritable(*args):
        raise OSError("safe file unavailable")

    monkeypatch.setattr(storage.service, "_write", unwritable)
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    marker = Path(db.storage_fault()["independent_marker"])
    assert marker.exists()
    assert storage_fault_witness.blocker()

    monkeypatch.setattr(db, "sqlite3", sqlite3)
    assert db.retry_reopen() is True
    assert marker.exists()
    assert db.storage_fault()

    monkeypatch.setattr(storage.service, "_write", original_write)
    assert db.retry_reopen() is True
    assert not marker.exists()
    assert db.storage_fault() == {}
    assert storage.service.read().active
    assert SafeModeTrigger.STORAGE_UNAVAILABLE in storage.service.read().triggers


def test_other_process_marker_blocks_release_with_empty_local_fault(storage, tmp_path, monkeypatch):
    from app.services import storage_fault_witness
    from app.services.safe_mode import SafeModeError

    root = tmp_path / "independent"
    root.mkdir()
    identity = "0123456789abcdef0123456789abcdef"
    storage_fault_witness.enroll_directory(root, identity)
    monkeypatch.setenv(storage_fault_witness.ENV_KEY, str(root))
    monkeypatch.setenv(storage_fault_witness.IDENTITY_ENV_KEY, identity)
    marker = storage_fault_witness.begin()
    before = storage.service.path.read_bytes()
    assert db.storage_fault() == {}
    assert storage.service.read().active
    assert not storage.service.may_open_new_exposure()
    assert storage.service.read().may_manage_existing_exposure
    with pytest.raises(SafeModeError, match="independent storage fault witness"):
        storage.service.release(operator_ack=True)
    assert storage.service.path.read_bytes() == before
    # Another process's successful SQLite init is not authorization to retire it.
    assert db.init() is True
    assert storage_fault_witness.blocker()
    storage_fault_witness.finish(marker)


def test_reopen_reestablishes_deleted_durable_halt(storage, monkeypatch):
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    assert db.storage_fault()["safe_mode"] is True
    storage.service.path.unlink()
    monkeypatch.setattr(db, "sqlite3", sqlite3)
    assert db.retry_reopen() is True
    assert db.storage_fault() == {}
    assert storage.service.path.is_file()
    assert SafeModeTrigger.STORAGE_UNAVAILABLE in storage.service.read().triggers


def test_witness_retirement_failure_retries_and_preserves_incident(storage, tmp_path, monkeypatch):
    from app.services import storage_fault_witness as witness

    root = tmp_path / "independent"
    root.mkdir()
    identity = "0123456789abcdef0123456789abcdef"
    witness.enroll_directory(root, identity)
    monkeypatch.setenv(witness.ENV_KEY, str(root))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, identity)
    original_finish = witness.finish

    def fail_finish(marker):
        raise OSError("retirement unavailable")

    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    marker = db.storage_fault()["independent_marker"]
    monkeypatch.setattr(db, "sqlite3", sqlite3)
    monkeypatch.setattr(witness, "finish", fail_finish)
    assert db.retry_reopen() is True
    assert db.storage_fault()["independent_marker"] == marker
    assert witness.blocker()
    assert len(storage.delays) >= 2
    monkeypatch.setattr(witness, "finish", original_finish)
    assert db.retry_reopen() is True
    assert db.storage_fault() == {}
    assert not witness.blocker()
    assert storage.service.read().active


def test_failed_witness_creation_cannot_be_bypassed_by_disabling_configuration(storage, tmp_path, monkeypatch):
    from app.services import storage_fault_witness as witness

    root = tmp_path / "independent"
    identity = "0123456789abcdef0123456789abcdef"
    monkeypatch.setenv(witness.ENV_KEY, str(root))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, identity)
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    assert db.storage_fault()["independent_marker_error"]
    monkeypatch.setattr(db, "sqlite3", sqlite3)
    monkeypatch.delenv(witness.ENV_KEY)
    monkeypatch.delenv(witness.IDENTITY_ENV_KEY)
    assert db.retry_reopen() is True
    assert db.storage_fault()["independent_marker_error"]
    assert storage.service.read().active
    root.mkdir()
    witness.enroll_directory(root, identity)
    monkeypatch.setenv(witness.ENV_KEY, str(root))
    monkeypatch.setenv(witness.IDENTITY_ENV_KEY, identity)
    assert db.retry_reopen() is True
    assert db.storage_fault() == {}
    assert not witness.blocker()
    assert storage.service.read().active


def test_empty_marker_error_is_not_treated_as_success(storage, monkeypatch):
    from app.services import storage_fault_witness as witness

    def no_message():
        raise OSError()

    monkeypatch.setattr(witness, "begin", no_message)
    monkeypatch.setattr(db, "sqlite3", _broken_sqlite())
    assert db.init() is False
    assert db.storage_fault()["independent_marker_error"] == ""
    monkeypatch.setattr(db, "sqlite3", sqlite3)
    monkeypatch.setattr(witness, "begin", lambda: None)
    assert db.retry_reopen() is True
    assert "independent_marker_error" in db.storage_fault()
    assert storage.service.read().active
