"""Serialize realized P&L updates on real, disposable SQLite storage."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from app.services.kite_engine import state
from app.services.simulation import halt

DAY = "2026-11-26"
KEY = "kite_engine_daily_pnl_u"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "pnl.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE system_config (key TEXT PRIMARY KEY, value TEXT)")

    @contextmanager
    def connection():
        conn = sqlite3.connect(path, timeout=10)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def put(raw):
        with connection() as conn:
            conn.execute("INSERT OR REPLACE INTO system_config VALUES (?,?)", (KEY, raw))

    def get():
        with connection() as conn:
            row = conn.execute("SELECT value FROM system_config WHERE key=?", (KEY,)).fetchone()
            return row[0] if row else ""

    monkeypatch.setattr(state, "_daily_pnl", {})
    monkeypatch.setattr(state.db, "is_available", lambda: True)
    monkeypatch.setattr(state.db, "connection", connection)
    monkeypatch.setattr(state.db, "get_config", lambda *a, **k: get())
    monkeypatch.setattr(state.db, "set_config_strict", lambda key, raw: put(raw))
    stops = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *a: stops.append(a))
    return put, get, stops


def test_increment_reads_durable_total_not_stale_process_cache(store):
    put, get, _ = store
    put(json.dumps([DAY, -100]))
    state._daily_pnl["u"] = (DAY, 0)
    assert state.record_realized_pnl("u", -20, day_iso=DAY) == -120
    assert json.loads(get()) == [DAY, -120]


def test_parallel_writers_preserve_every_increment(store):
    put, get, _ = store
    put(json.dumps([DAY, -100]))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: state.record_realized_pnl("u", -1, day_iso=DAY), range(40)))
    assert sorted(results) == list(range(-140, -100))
    assert json.loads(get()) == [DAY, -140]


@pytest.mark.parametrize("raw,day,delta", [
    ('["2026-11-27",-100]', DAY, -10),
    ('["2026-11-26",true]', DAY, -10),
    ('["2026-11-26","-100"]', DAY, -10),
    ('["2026-11-26",NaN]', DAY, -10),
    ('["invalid",100]', DAY, -10),
    ('bad', DAY, -10),
    ('["2026-11-26",100]', DAY, True),
    ('["2026-11-26",100]', DAY, "-10"),
    ('["2026-11-26",100]', DAY, float("inf")),
    ('["2026-11-26",1e308]', DAY, 1e308),
    ('["2026-11-26",100]', "20261126", -10),
    ('["2026-11-26",100]', "", -10),
])
def test_invalid_increment_does_not_overwrite_durable_state(store, raw, day, delta):
    put, get, stops = store
    put(raw)
    with pytest.raises(RuntimeError, match="daily PnL persistence failed"):
        state.record_realized_pnl("u", delta, day_iso=day)
    assert get() == raw
    assert stops


def test_next_day_starts_new_accumulator(store):
    put, get, _ = store
    put('["2026-11-25",-100]')
    assert state.record_realized_pnl("u", -20, day_iso=DAY) == -20
    assert json.loads(get()) == [DAY, -20]


def test_database_unavailable_refuses_without_losing_prior_value(store, monkeypatch):
    put, get, stops = store
    put('["2026-11-26",-100]')
    monkeypatch.setattr(state.db, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="daily PnL persistence failed"):
        state.record_realized_pnl("u", -20, day_iso=DAY)
    assert get() == '["2026-11-26",-100]'
    assert stops


def test_failed_transaction_rolls_back_and_halts(store, monkeypatch):
    put, get, stops = store
    put('["2026-11-26",-100]')
    original = state.db.connection

    @contextmanager
    def broken_commit():
        with original() as conn:
            yield conn
            raise OSError("simulated commit failure")

    monkeypatch.setattr(state.db, "connection", broken_commit)
    with pytest.raises(RuntimeError, match="daily PnL persistence failed"):
        state.record_realized_pnl("u", -20, day_iso=DAY)
    assert get() == '["2026-11-26",-100]'
    assert stops
