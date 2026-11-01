"""1 Nov 2026 go-live QA findings not covered by the B1/B4/B5 fixes (#389).

M1 Snapback blamed STERLING_LIVE_EXECUTION while it read true, M11 correlation
was fed sub-hour bars, and a derived risk_pct could exceed 2%.
"""
from __future__ import annotations

from types import SimpleNamespace

from app.domain.models import Candle
from app.services import live_safety


# ── M1: Snapback names the switch that is actually engaged ───────────────────
def test_snapback_reason_names_the_durable_halt_not_the_env_var(monkeypatch):
    from app.core import lane_registry
    from app.services import snapback_readiness

    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", True)
    monkeypatch.setattr(live_safety, "effective_kill_switch_state", lambda: {
        "enabled": True, "reason": "x",
        "halts": ["kill_switch for everyone: x (by ops, since 2026-10-27 21:22 IST)"]})
    text = snapback_readiness.reason_text("kill_switch")
    assert "STERLING_LIVE_EXECUTION" not in text and "by ops" in text

    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", False)
    assert "STERLING_LIVE_EXECUTION" in snapback_readiness.reason_text("kill_switch")


# ── M11: correlation takes finalized 1H closes only ──────────────────────────
_IST_0915_MS = 1793591100000  # 2026-11-02 09:15 IST


def _bars(tf_min, n, start=_IST_0915_MS):
    return [Candle(timestamp_ms=start + i * tf_min * 60_000, open=1, high=1, low=1, close=100 + i, volume=0)
            for i in range(n)]


def test_hourly_lane_feeds_its_last_bar():
    from app.services.kite_engine.scanner import hourly_close

    bars = _bars(60, 3)
    assert hourly_close(bars, 60) == (102.0, bars[-1].timestamp_ms)


def test_sub_hour_lane_feeds_the_close_that_ends_an_hour():
    from app.services.kite_engine.scanner import hourly_close

    assert hourly_close(_bars(15, 3), 15) is None              # 09:15-10:00 not yet an hour
    close, ts = hourly_close(_bars(15, 6), 15)                 # bar 10:00-10:15 ends the hour
    assert (close, ts) == (103.0, _IST_0915_MS)


def test_last_short_session_bar_counts_as_an_hourly_close():
    from app.services.kite_engine.scanner import hourly_close

    start_1515 = _IST_0915_MS + 6 * 3_600_000
    bars = _bars(5, 3, start=start_1515)                       # 15:15, 15:20, 15:25 → ends 15:30
    assert hourly_close(bars, 5) == (102.0, start_1515)


# ── M11: derived risk_pct is capped ──────────────────────────────────────────
def test_shared_risk_derived_pct_is_capped(monkeypatch):
    from app.engines.sterling_kite_engine.schemas import MAX_RISK_PCT
    from app.services import shared_risk

    monkeypatch.setattr(shared_risk, "selected", lambda uid, s: SimpleNamespace(
        allocation_inr=10000, per_trade_risk_inr=1000))
    assert shared_risk.sizing_inputs("u", 50000, 1.0) == (10000, MAX_RISK_PCT)
    monkeypatch.setattr(shared_risk, "selected", lambda uid, s: None)
    assert shared_risk.sizing_inputs("u", 50000, 9.0) == (50000, MAX_RISK_PCT)
