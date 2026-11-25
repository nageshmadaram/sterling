"""Durable realized P&L admission must not trust stale or malformed evidence."""
import pytest

from app.services.kite_engine import state

DAY = "2026-11-26"


@pytest.mark.parametrize("raw,cached,event,ledger,expected", [
    ("", None, 0, 0, 0),
    ('["2026-11-26",-100]', None, -20, 30, -90),
    ('["2026-11-25",-100]', None, -20, 30, 10),
    ('["2026-11-26",-100]', (DAY, 500), 0, 0, -100),
    ("", (DAY, 500), 0, 0, 0),
    ('["2026-11-26",true]', None, 0, 0, None),
    ('["2026-11-26","-100"]', None, 0, 0, None),
    ('["2026-11-26",NaN]', None, 0, 0, None),
    ('["2026-11-26",Infinity]', None, 0, 0, None),
    ('["2026-11-26",0,1]', None, 0, 0, None),
    ('["invalid",0]', None, 0, 0, None),
    ('["20261126",0]', None, 0, 0, None),
    ('{"0":"2026-11-26","1":0}', None, 0, 0, None),
    ("null", None, 0, 0, None),
    ("", None, True, 0, None),
    ("", None, float("nan"), 0, None),
    ("", None, 0, float("inf"), None),
    ("", None, 1e308, 1e308, None),
])
def test_strict_realized_pnl_reads_durable_validated_values(monkeypatch, raw, cached, event, ledger, expected):
    monkeypatch.setattr(state, "_daily_pnl", {"u": cached} if cached is not None else {})
    monkeypatch.setattr(state.db, "get_config", lambda *a, **k: raw)
    monkeypatch.setattr(state.db, "get_config_strict", lambda *a, **k: raw)
    monkeypatch.setattr(state, "_event_realized", lambda *a: event)
    monkeypatch.setattr(state, "_ledger_realized", lambda *a: ledger)
    if expected is None:
        with pytest.raises((ValueError, TypeError, OverflowError)):
            state.daily_realized_pnl_strict("u", day_iso=DAY)
    else:
        assert state.daily_realized_pnl_strict("u", day_iso=DAY) == expected


@pytest.mark.parametrize("cached", [None, (DAY, 1000)])
def test_strict_realized_pnl_propagates_database_failure_even_with_cache(monkeypatch, cached):
    monkeypatch.setattr(state, "_daily_pnl", {"u": cached} if cached is not None else {})
    monkeypatch.setattr(state.db, "get_config", lambda *a, **k: "")
    def unavailable(*args, **kwargs):
        raise OSError("database unavailable")
    monkeypatch.setattr(state.db, "get_config_strict", unavailable)
    monkeypatch.setattr(state, "_event_realized", lambda *a: 0)
    monkeypatch.setattr(state, "_ledger_realized", lambda *a: 0)
    with pytest.raises(OSError, match="database unavailable"):
        state.daily_realized_pnl_strict("u", day_iso=DAY)


def test_persist_daily_pnl_uses_strict_writer(monkeypatch):
    writes = []
    monkeypatch.setattr(state, "_daily_pnl", {"u": (DAY, -100.0)})
    monkeypatch.setattr(state.db, "set_config", lambda *a: None)
    monkeypatch.setattr(state.db, "set_config_strict", lambda *a: writes.append(a))
    state._persist_daily_pnl("u")
    assert writes == [("kite_engine_daily_pnl_u", '["2026-11-26", -100.0]')]


def test_persist_daily_pnl_propagates_write_failure(monkeypatch):
    monkeypatch.setattr(state, "_daily_pnl", {"u": (DAY, -100.0)})
    monkeypatch.setattr(state.db, "set_config", lambda *a: None)
    def unavailable(*args):
        raise OSError("database unavailable")
    monkeypatch.setattr(state.db, "set_config_strict", unavailable)
    with pytest.raises(OSError, match="database unavailable"):
        state._persist_daily_pnl("u")
