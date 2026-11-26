"""Real SQLite snapshot tests with a disposable database connection boundary."""
import json
import sqlite3
from contextlib import contextmanager

import pytest

from app.services.kite_engine import state

DAY = "2026-11-26"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "snapshot.db"
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE system_config(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        conn.execute("CREATE TABLE kite_realized_pnl_events(uid TEXT,day_iso TEXT,pnl REAL NOT NULL)")
        conn.execute("CREATE TABLE kite_execution_increments(uid TEXT,day_iso TEXT,realized_delta REAL NOT NULL)")
    flags = {"interleave": False, "writes": 0, "connections": 0}

    def write(sql, args=()):
        with sqlite3.connect(path) as conn:
            conn.execute(sql, args)

    @contextmanager
    def connection():
        flags["connections"] += 1
        conn = sqlite3.connect(path)
        def trace(sql):
            if flags["interleave"] and "FROM kite_realized_pnl_events" in sql and not flags["writes"]:
                # One atomic external update moves 100 from accumulator to events.
                with sqlite3.connect(path) as other:
                    other.execute("UPDATE system_config SET value=?", (json.dumps([DAY, 0]),))
                    other.execute("INSERT INTO kite_realized_pnl_events VALUES (?,?,?)", ("u", DAY, -100))
                flags["writes"] += 1
        conn.set_trace_callback(trace)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_config(key):
        with connection() as conn:
            row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
            return row[0] if row else ""

    def aggregate(table, column, uid, day):
        with connection() as conn:
            return conn.execute(f"SELECT COALESCE(SUM({column}),0) FROM {table} WHERE uid=? AND day_iso=?", (uid, day)).fetchone()[0]

    monkeypatch.setattr(state.db, "connection", connection)
    monkeypatch.setattr(state.db, "is_available", lambda: True)
    monkeypatch.setattr(state.db, "get_config_strict", get_config)
    monkeypatch.setattr(state, "_event_realized", lambda uid, day: aggregate("kite_realized_pnl_events", "pnl", uid, day))
    monkeypatch.setattr(state, "_ledger_realized", lambda uid, day: aggregate("kite_execution_increments", "realized_delta", uid, day))
    return write, flags


def test_snapshot_cannot_double_count_interleaved_atomic_update(store):
    write, flags = store
    write("INSERT INTO system_config VALUES (?,?)", ("kite_engine_daily_pnl_u", json.dumps([DAY, -100])))
    flags["interleave"] = True
    assert state.daily_realized_pnl_strict("u", day_iso=DAY) == -100
    assert flags["writes"] == 1
    assert flags["connections"] == 1
    assert state.daily_realized_pnl_strict("u", day_iso=DAY) == -100


def test_aggregation_preserves_uid_day_scope(store):
    write, _ = store
    write("INSERT INTO system_config VALUES (?,?)", ("kite_engine_daily_pnl_u", json.dumps([DAY, -100])))
    for uid, day, pnl in [("u", DAY, -20), ("v", DAY, 999), ("u", "2026-11-25", 999)]:
        write("INSERT INTO kite_realized_pnl_events VALUES (?,?,?)", (uid, day, pnl))
        write("INSERT INTO kite_execution_increments VALUES (?,?,?)", (uid, day, pnl))
    assert state.daily_realized_pnl_strict("u", day_iso=DAY) == -140


@pytest.mark.parametrize("table", ["kite_realized_pnl_events", "kite_execution_increments"])
@pytest.mark.parametrize("value", ["bad", b"bad", float("inf")])
def test_malformed_ledger_values_refuse(store, table, value):
    write, _ = store
    write(f"INSERT INTO {table} VALUES (?,?,?)", ("u", DAY, value))
    with pytest.raises(ValueError):
        state.daily_realized_pnl_strict("u", day_iso=DAY)


@pytest.mark.parametrize("table", ["kite_realized_pnl_events", "kite_execution_increments"])
def test_indeterminate_infinite_sum_is_not_zero(store, table):
    write, _ = store
    for value in (float("inf"), float("-inf")):
        write(f"INSERT INTO {table} VALUES (?,?,?)", ("u", DAY, value))
    with pytest.raises(ValueError):
        state.daily_realized_pnl_strict("u", day_iso=DAY)


@pytest.mark.parametrize("uid,day", [("", DAY), ("u", "20261126"), ("u", "invalid"), ("u", "")])
def test_invalid_scope_refuses(store, uid, day):
    with pytest.raises(ValueError):
        state.daily_realized_pnl_strict(uid, day_iso=day)


def test_unavailable_database_refuses(store, monkeypatch):
    monkeypatch.setattr(state.db, "is_available", lambda: False)
    with pytest.raises(RuntimeError):
        state.daily_realized_pnl_strict("u", day_iso=DAY)


def test_empty_snapshot_is_zero(store):
    assert state.daily_realized_pnl_strict("u", day_iso=DAY) == 0
