"""Account attribution survives event replay and legacy-schema upgrade."""
import sqlite3
from contextlib import contextmanager
import pytest
from app.services.kite_engine import state
from app.services import db

DAY = "2026-11-26"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    @contextmanager
    def connection():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    monkeypatch.setattr(db, "connection", connection)
    monkeypatch.setattr(db, "is_available", lambda: True)
    with connection() as conn:
        conn.execute("CREATE TABLE kite_realized_pnl_events (uid TEXT NOT NULL, event_key TEXT NOT NULL, day_iso TEXT NOT NULL, pnl REAL NOT NULL, source TEXT NOT NULL DEFAULT '', created_ms INTEGER NOT NULL, PRIMARY KEY(uid,event_key))")
        conn.execute("INSERT INTO kite_realized_pnl_events VALUES (?,?,?,?,?,?)", ("u", "legacy", DAY, -20, "", 1))
        db._create_tables(conn)
        db._create_tables(conn)
    return connection


def read(connection):
    with connection() as conn:
        return [tuple(r) for r in conn.execute("SELECT uid,event_key,pnl,account_id FROM kite_realized_pnl_events ORDER BY uid,event_key")]


def test_migration_preserves_unattributed_legacy_row(store):
    assert read(store) == [("u", "legacy", -20, "")]


def test_new_events_are_attributed_and_replay_is_idempotent(store):
    assert state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id="A") is True
    assert state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id="A") is False
    assert state.record_realized_pnl_once("u", "two", 200, day_iso=DAY, account_id="B") is True
    assert read(store) == [("u", "legacy", -20, ""), ("u", "one", -100, "A"), ("u", "two", 200, "B")]


def test_conflicting_account_replay_does_not_modify_original(store):
    state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id="A")
    with pytest.raises(RuntimeError, match="realized_pnl_event_account_conflict"):
        state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id="B")
    assert read(store)[-1] == ("u", "one", -100, "A")


def test_legacy_replay_does_not_invent_attribution(store):
    assert state.record_realized_pnl_once("u", "legacy", -20, day_iso=DAY, account_id="A") is False
    assert read(store) == [("u", "legacy", -20, "")]


def test_legacy_writer_preserves_scoped_replay_identity(store):
    state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id="A")
    assert state.record_realized_pnl_once("u", "one", -100, day_iso=DAY) is False
    assert read(store)[-1] == ("u", "one", -100, "A")


@pytest.mark.parametrize("scope", [None, True, 1, " A", "A "])
def test_invalid_account_refused(store, scope):
    with pytest.raises(ValueError):
        state.record_realized_pnl_once("u", "one", -100, day_iso=DAY, account_id=scope)
    assert read(store) == [("u", "legacy", -20, "")]


@pytest.mark.parametrize("pnl", [True, "-100", float("inf"), float("nan")])
def test_invalid_event_pnl_refused(store, pnl):
    with pytest.raises(ValueError):
        state.record_realized_pnl_once("u", "one", pnl, day_iso=DAY, account_id="A")
    assert read(store) == [("u", "legacy", -20, "")]
