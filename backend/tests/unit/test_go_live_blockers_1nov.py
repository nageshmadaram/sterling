"""Blockers from the trader QA of 1 Nov 2026.

B1 doctor passed on configured capital while the broker account was in debit.
B4 the kill-switch API and readiness said "Disarmed" during a durable HALT.
B5 doctor passed on a system channel while the trader's alerts queued for days.
"""
from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest

from app.core import operator_report
from app.services import db, live_safety


def _check(name):
    return next(c for c in operator_report.lane_doctor_checks() if c.name == name)


# ── B4 ────────────────────────────────────────────────────────────────────────
_GLOBAL = {"scope": "global", "uid": "default", "account_id": "default", "reason_code": "kill_switch",
           "reason": "deployment pause", "actor": "operator", "updated_ms": 1793116350760}


@pytest.fixture
def flag_off(monkeypatch):
    monkeypatch.setitem(live_safety._KILL_SWITCH, "enabled", False)
    monkeypatch.setattr(db, "is_available", lambda: True)


def test_a_durable_global_halt_reads_as_engaged_after_a_restart(flag_off, monkeypatch):
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [_GLOBAL])
    ks = live_safety.effective_kill_switch_state()
    assert ks["enabled"] is True and ks["reason"] == "deployment pause"
    assert "2026-10-27 21:22 IST" in ks["halts"][0]
    assert live_safety.kill_switch_state()["enabled"] is False   # the order path's own flag is untouched


def test_a_per_account_halt_is_listed_but_is_not_the_global_switch(flag_off, monkeypatch):
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [{**_GLOBAL, "uid": "U1", "account_id": "K1"}])
    ks = live_safety.effective_kill_switch_state()
    assert ks["enabled"] is False and len(ks["halts"]) == 1


def test_an_unreadable_control_plane_reads_as_engaged(flag_off, monkeypatch):
    def boom():
        raise db.ControlPlaneUnavailableError("locked")
    monkeypatch.setattr(db, "halted_execution_controls", boom)
    assert live_safety.effective_kill_switch_state()["enabled"] is True


def test_unavailable_durable_control_db_reads_as_engaged(flag_off, monkeypatch):
    monkeypatch.setattr(db, "is_available", lambda: False)
    ks = live_safety.effective_kill_switch_state()
    assert ks["enabled"] is True
    assert ks["source"] == "control_plane"
    assert "database unavailable" in ks["reason"]


def test_unreadable_halt_description_reads_as_engaged(flag_off, monkeypatch):
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [_GLOBAL])

    def failed_description(_row):
        raise db.ControlPlaneUnavailableError("locked")

    monkeypatch.setattr(db, "describe_halt", failed_description)
    ks = live_safety.effective_kill_switch_state()
    assert ks["enabled"] is True
    assert "unreadable" in ks["reason"]


def test_no_halt_reads_as_disarmed(flag_off, monkeypatch):
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [])
    assert live_safety.effective_kill_switch_state()["enabled"] is False


# ── B1 ────────────────────────────────────────────────────────────────────────
def _runtime(monkeypatch, funds):
    body = json.dumps({"broker": {}, "feed": {}, "funds": funds}).encode()

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: _Resp(body))


def test_a_broker_account_in_debit_fails_doctor(monkeypatch):
    _runtime(monkeypatch, {"available_inr": -6342.1, "net_inr": -6342.1})
    check = _check("broker_funds")
    assert check.passed is False
    assert "₹-6,342.10" in check.detail and "₹25,000" in check.detail


def test_funds_above_the_minimum_pass(monkeypatch):
    _runtime(monkeypatch, {"available_inr": 60000.0, "net_inr": 61000.0})
    assert _check("broker_funds").passed is True


def test_unreadable_funds_cannot_be_checked(monkeypatch):
    _runtime(monkeypatch, {"available_inr": None, "detail": "no connected live broker account"})
    check = _check("broker_funds")
    assert check.passed is None and "no connected live broker account" in check.detail


# ── B5 ────────────────────────────────────────────────────────────────────────
def _channels(monkeypatch, by_uid, *, pending=None, telegram=("USR-T",)):
    from app.services.exchanges.kite import accounts
    from app.services.notifications import channels, telegram_lifecycle
    from app.services.notifications import notification_router as nr

    monkeypatch.setattr(db, "init", lambda: True)
    monkeypatch.setattr(nr, "known_uids", lambda: sorted(by_uid))
    monkeypatch.setattr(nr.notification_router, "channel_status", lambda uid: by_uid.get(uid, []))
    monkeypatch.setattr(accounts, "bootstrap", lambda: None)
    monkeypatch.setattr(accounts, "live_accounts", lambda: [SimpleNamespace(user_id="USR-T", is_paper=False)])
    monkeypatch.setattr(telegram_lifecycle, "pending_summary",
                        lambda uid: pending or {"pending": 0, "oldest_age_s": 0, "readable": True})
    monkeypatch.setattr(channels, "_telegram_destinations", lambda uid: (["t"] if uid in telegram else [], False))


def _ch(ok_ms=1):
    return {"id": "telegram", "kind": "telegram", "enabled": True, "available": True, "status": "ready",
            "critical_capable": True, "last_success_ms": ok_ms}


def test_a_system_channel_alone_does_not_reach_the_trader(monkeypatch):
    _channels(monkeypatch, {"default": [_ch()], "USR-T": []})
    check = _check("notification_channels")
    assert check.passed is False and "USR-T" in check.detail


def test_the_traders_own_verified_channel_passes(monkeypatch):
    _channels(monkeypatch, {"default": [_ch()], "USR-T": [_ch()]})
    assert _check("notification_channels").passed is True


def test_trade_alerts_stuck_in_the_telegram_queue_fail(monkeypatch):
    _channels(monkeypatch, {"USR-T": [_ch()]},
              pending={"pending": 31, "oldest_age_s": 389451, "readable": True})
    check = _check("notification_channels")
    assert check.passed is False and "31 queued" in check.detail
