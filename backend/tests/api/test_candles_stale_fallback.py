"""With no broker session a chart gets stored bars, plainly marked stale — never a blank 503."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import candles
from app.services import ohlcv_store

ROWS = [{"time": 1793350000 + i * 300, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10}
        for i in range(3)]
USER = SimpleNamespace(user_id="u1")


def _call(underlying="NSE:NIFTY 50", tf="5m"):
    return asyncio.run(candles.get_candles(underlying, tf=tf, limit=90, token=0, user=USER))


def test_no_session_serves_stored_bars_flagged_with_their_age(monkeypatch):
    monkeypatch.setattr(candles.kite_accounts, "get_active", lambda uid: None)
    asked = []
    monkeypatch.setattr(ohlcv_store, "get_candles",
                        lambda name, res, limit=500: asked.append((name, res)) or (ROWS if name == "NIFTY 50" else []))
    bars = _call()
    assert [b["time"] for b in bars] == [r["time"] for r in ROWS]
    assert all(b["stale"] is True and b["as_of"] == ROWS[-1]["time"] for b in bars)
    assert ("NSE:NIFTY 50", "5m") in asked


def test_no_session_and_nothing_stored_is_still_an_honest_503(monkeypatch):
    monkeypatch.setattr(candles.kite_accounts, "get_active", lambda uid: None)
    monkeypatch.setattr(ohlcv_store, "get_candles", lambda *a, **k: [])
    with pytest.raises(HTTPException) as err:
        _call()
    assert err.value.status_code == 503


def test_a_timeframe_the_store_does_not_keep_falls_through(monkeypatch):
    monkeypatch.setattr(candles.kite_accounts, "get_active", lambda uid: None)
    monkeypatch.setattr(ohlcv_store, "get_candles", lambda *a, **k: ROWS)
    with pytest.raises(HTTPException):
        _call(tf="4H")
