"""Every screen and the doctor report what actually blocks trading.

The 1 Nov 2026 go-live QA found the account in debit while doctor passed, the
durable kill switch HALTED while the Kite UI said Disarmed, Snapback blaming an
env var that was true, trade alerts queued for days while doctor said alerts
were OK, correlation fed sub-hour bars, and a derived risk_pct above 2%.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from types import SimpleNamespace

import pytest

from app.domain.models import Candle
from app.services import broker_funds, db, live_safety


def _check(name):
    from app.core.operator_report import lane_doctor_checks

    return next(c for c in lane_doctor_checks() if c.name == name)


# ── B1: broker funds ─────────────────────────────────────────────────────────
@pytest.fixture
def api_key():
    k = f"key-{uuid.uuid4().hex[:8]}"
    yield k
    db.set_config(broker_funds._key(k), "")
    broker_funds._last_written.pop(broker_funds._key(k), None)


def _margins(net, live_balance):
    return {"equity": {"net": net, "available": {"live_balance": live_balance, "opening_balance": net}}}


def test_debit_reading_fails_the_doctor_verdict(api_key):
    broker_funds.record(api_key, _margins(-6342.10, -6342.10))
    passed, detail = broker_funds.verdict(broker_funds.observed(api_key))
    assert passed is False and "debit" in detail and "-6,342.10" in detail


def test_segment_response_and_positive_funds_pass(api_key):
    broker_funds.record(api_key, {"net": 52000.0, "available": {"live_balance": 50000.0}})
    passed, detail = broker_funds.verdict(broker_funds.observed(api_key))
    assert passed is True and "50,000.00" in detail


def test_missing_or_stale_reading_cannot_be_judged(api_key):
    assert broker_funds.verdict(broker_funds.observed(api_key))[0] is None
    broker_funds.record(api_key, _margins(10000, 10000), now=time.time() - 2 * broker_funds.MAX_AGE_S)
    assert broker_funds.verdict(broker_funds.observed(api_key))[0] is None


def test_unchanged_reading_is_not_rewritten_every_call(api_key, monkeypatch):
    writes = []
    real = db.set_config
    monkeypatch.setattr(db, "set_config", lambda k, v: (writes.append(k), real(k, v)))
    broker_funds.record(api_key, _margins(1000, 1000), now=1000.0)
    broker_funds.record(api_key, _margins(1000, 1000), now=1010.0)
    broker_funds.record(api_key, _margins(900, 900), now=1020.0)
    assert len(writes) == 2


def test_only_live_margins_reads_are_recorded(monkeypatch):
    from app.services.exchanges.kite.client import KiteClient

    seen = []
    monkeypatch.setattr(broker_funds, "record", lambda key, data: seen.append(key))

    async def fake_get(self, path):
        return _margins(1, 1)

    monkeypatch.setattr(KiteClient, "_auth_get", fake_get)
    asyncio.run(KiteClient("live-key", access_token="t", is_paper=False).get_margins("equity"))
    asyncio.run(KiteClient("paper-key", access_token="t", is_paper=True).get_margins("equity"))
    asyncio.run(KiteClient("live-key", access_token="t", is_paper=False).get_margins("commodity"))
    assert seen == ["live-key"]


def test_doctor_fails_on_a_live_account_in_debit(monkeypatch):
    from app.services.exchanges.kite import accounts as kite_accounts

    acct = SimpleNamespace(api_key="k", kite_user_id="AB1234", id="KITE-1", is_paper=False)
    monkeypatch.setattr(kite_accounts, "bootstrap", lambda: None)
    monkeypatch.setattr(kite_accounts, "live_accounts", lambda: [acct])
    monkeypatch.setattr(broker_funds, "observed", lambda key: {
        "net": -6342.1, "live_balance": -6342.1, "observed_ms": int(time.time() * 1000)})
    check = _check("broker_funds")
    assert check.passed is False and "AB1234" in check.detail


# ── B4: kill switch truth ────────────────────────────────────────────────────
_GLOBAL = {"scope": "global", "uid": "default", "account_id": "default", "reason_code": "kill_switch",
           "reason": "manual halt (engaged by ops)", "actor": "operator", "updated_ms": 1793116320000}


def test_durable_halt_is_reported_after_a_restart(monkeypatch):
    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [_GLOBAL])
    state = live_safety.effective_halt_state("USR-A")
    assert state["enabled"] is True and state["source"] == "control_plane"
    assert "manual halt" in state["reason"] and state["set_ts_ms"] == _GLOBAL["updated_ms"]
    assert live_safety.kill_switch_state()["enabled"] is False   # the order path is untouched


def test_another_users_halt_is_not_reported(monkeypatch):
    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    other = {**_GLOBAL, "scope": "user", "uid": "USR-B", "account_id": "default"}
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [other])
    assert live_safety.effective_halt_state("USR-A")["enabled"] is False
    assert live_safety.effective_halt_state("USR-B")["enabled"] is True


def test_unreadable_control_plane_reads_as_halted(monkeypatch):
    def boom():
        raise db.ControlPlaneUnavailableError("down")

    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    monkeypatch.setattr(db, "halted_execution_controls", boom)
    state = live_safety.effective_halt_state("USR-A")
    assert state["enabled"] is True and state["source"] == "control_plane_unreadable"


def test_kill_switch_endpoint_reports_the_durable_halt(monkeypatch):
    from app.api.v1.endpoints import kite as ep
    from app.core.auth import UserContext

    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [_GLOBAL])
    user = UserContext(user_id="USR-A", username="t", role="user")
    assert asyncio.run(ep.get_kill_switch(user))["enabled"] is True


# ── M1: Snapback names the real switch ───────────────────────────────────────
def test_snapback_reason_names_the_durable_halt_not_the_env_var(monkeypatch):
    from app.core import lane_registry
    from app.services import snapback_readiness

    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", True)
    monkeypatch.setattr(live_safety, "effective_halt_state",
                        lambda uid=None: {"enabled": True, "reason": "kill_switch for everyone: x (by ops)"})
    text = snapback_readiness.reason_text("kill_switch")
    assert "STERLING_LIVE_EXECUTION" not in text and "by ops" in text

    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", False)
    assert "STERLING_LIVE_EXECUTION" in snapback_readiness.reason_text("kill_switch")


# ── B5: per-user trade alert delivery ────────────────────────────────────────
def test_doctor_fails_when_a_traders_alerts_are_stuck(monkeypatch):
    from app.services.notifications import telegram_lifecycle

    monkeypatch.setattr(telegram_lifecycle, "pending_uids", lambda: ["USR-0FD8F15C82"])
    monkeypatch.setattr(telegram_lifecycle, "pending_summary",
                        lambda uid: {"pending": 26, "oldest_age_s": 340415, "readable": True})
    check = _check("trade_alert_delivery")
    assert check.passed is False and "USR-0FD8F15C82: 26 queued" in check.detail


def test_doctor_passes_a_briefly_queued_alert(monkeypatch):
    from app.services.notifications import telegram_lifecycle

    monkeypatch.setattr(telegram_lifecycle, "pending_uids", lambda: ["USR-A"])
    monkeypatch.setattr(telegram_lifecycle, "pending_summary",
                        lambda uid: {"pending": 1, "oldest_age_s": 30, "readable": True})
    assert _check("trade_alert_delivery").passed is True


def test_pending_uids_lists_only_users_with_open_alerts():
    from app.services.notifications import telegram_lifecycle

    uids = telegram_lifecycle.pending_uids()
    assert isinstance(uids, list) and uids == sorted(uids)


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


def test_live_status_carries_the_durable_halt_for_the_footer(monkeypatch):
    from app.api.v1.endpoints import ops_live
    from app.core.auth import UserContext
    from app.services import live_runtime

    monkeypatch.setattr(live_runtime, "live_status", lambda: {"live_execution": {"enabled": True}})
    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [_GLOBAL])
    body = ops_live.live_status(UserContext(user_id="USR-A", username="t", role="user"))
    assert body["halt"]["enabled"] is True and body["halt"]["source"] == "control_plane"
    assert body["halt"]["set_ts_ms"] == _GLOBAL["updated_ms"]
