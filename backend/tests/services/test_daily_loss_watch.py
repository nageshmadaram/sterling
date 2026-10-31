"""A breach must be acted on between signals, not only when the next one arrives."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from app.services import live_safety
from app.services.kite_engine import service, state


def _run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def _setup(monkeypatch, *, flatten: bool, level: str):
    calls = []
    monkeypatch.setattr(service, "_daily_loss_checked", {})
    monkeypatch.setattr(live_safety, "daily_loss_config", lambda uid: SimpleNamespace(flatten_on_breach=flatten))
    monkeypatch.setattr(service.positions, "open_positions", lambda uid: [SimpleNamespace(status=service.positions.OPEN)])

    async def mtm(uid, client):
        return -5000.0
    monkeypatch.setattr(live_safety, "refresh_open_mtm", mtm)
    monkeypatch.setattr(live_safety, "daily_loss_state",
                        lambda **k: {"level": level, "pnl_inr": -5000.0, "hard_halt_inr": -1500.0})

    async def fake_flatten(client, uid, why):
        calls.append(why)
        return 1
    monkeypatch.setattr(service, "_flatten_on_daily_loss", fake_flatten)
    return calls


def test_an_open_loss_past_the_halt_is_flattened_without_a_new_signal(monkeypatch):
    calls = _setup(monkeypatch, flatten=True, level="halt")
    _run(service._daily_loss_watch(object(), "u1", 100.0))
    assert calls and "realized+unrealized" in calls[0]


def test_the_watch_respects_the_opt_in_and_its_interval(monkeypatch):
    calls = _setup(monkeypatch, flatten=False, level="halt")
    _run(service._daily_loss_watch(object(), "u1", 100.0))
    assert calls == []
    calls = _setup(monkeypatch, flatten=True, level="halt")
    _run(service._daily_loss_watch(object(), "u1", 100.0))
    _run(service._daily_loss_watch(object(), "u1", 110.0))   # inside the 30s window
    assert len(calls) == 1


def test_a_loss_inside_the_limit_is_left_alone(monkeypatch):
    calls = _setup(monkeypatch, flatten=True, level="warning")
    _run(service._daily_loss_watch(object(), "u1", 100.0))
    assert calls == []


def test_correlation_is_fed_once_per_finalized_bar():
    seen = []
    state._correlation_last_ts.pop(("u-corr", "NIFTY"), None)
    orig = state.CorrelationTracker.update
    try:
        state.CorrelationTracker.update = lambda self, a, c: seen.append((a, c))
        for _ in range(5):
            state.feed_correlation("u-corr", "NIFTY", 24000.0, bar_ts_ms=1_000)
        state.feed_correlation("u-corr", "NIFTY", 24010.0, bar_ts_ms=2_000)
    finally:
        state.CorrelationTracker.update = orig
    assert seen == [("NIFTY", 24000.0), ("NIFTY", 24010.0)]
