"""Operator surfaces must agree with the execution boundary (trader QA 2026-10-31).

The kill switch blocked every live entry for three sessions while `safe status`
said "allowed" and doctor passed `execution_control_state` and `broker_session`.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from app.core import operator_report
from app.services import db


def _check(name):
    return next(c for c in operator_report.lane_doctor_checks() if c.name == name)


@pytest.fixture
def halted(monkeypatch):
    row = {"scope": "global", "uid": "default", "account_id": "default", "reason_code": "kill_switch",
           "reason": "deployment pause", "actor": "operator", "updated_ms": 1793116350760}
    monkeypatch.setattr(db, "init", lambda: True)
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [row])
    monkeypatch.setattr(db, "get_execution_control", lambda *a, **k: {"recovery_state": "CLEAN"})
    return row


def test_a_halted_control_plane_fails_doctor_even_when_recovery_is_clean(halted):
    check = _check("execution_control_state")
    assert check.passed is False
    assert "KILL SWITCH ENGAGED" in check.detail
    assert "deployment pause" in check.detail and "2026-10-27 21:22 IST" in check.detail


def test_a_running_clean_control_plane_still_passes(monkeypatch):
    monkeypatch.setattr(db, "init", lambda: True)
    monkeypatch.setattr(db, "halted_execution_controls", lambda: [])
    monkeypatch.setattr(db, "get_execution_control", lambda *a, **k: {"recovery_state": "CLEAN"})
    assert _check("execution_control_state").passed is True


def test_halt_description_names_scope_reason_actor_and_time():
    line = db.describe_halt({"uid": "USR-1", "account_id": "KITE-1", "reason_code": "kill_switch",
                             "reason": "", "actor": "", "updated_ms": 0})
    assert line == "kill_switch for USR-1/KITE-1: no reason recorded (by unknown)"


def _accounts(monkeypatch, *, live: bool):
    from app.services.exchanges.kite import accounts
    acct = SimpleNamespace(id="KITE-1", kite_user_id="AA0595", is_paper=False,
                           token_is_live=live, last_login_at_ms=1793345794496)
    monkeypatch.setattr(accounts, "bootstrap", lambda: None)
    monkeypatch.setattr(accounts, "live_accounts", lambda: [acct])


def test_an_account_row_with_an_expired_token_is_not_a_broker_session(monkeypatch):
    _accounts(monkeypatch, live=False)
    check = _check("broker_session")
    assert check.passed is False
    assert "Kite session expired for AA0595" in check.detail and "log in before 09:15" in check.detail


def test_a_token_inside_its_window_is_a_broker_session(monkeypatch):
    _accounts(monkeypatch, live=True)
    assert _check("broker_session").passed is True


def test_a_family_account_under_another_user_names_the_fix(monkeypatch):
    from app.services import snapback_family_account as fam
    from app.services.exchanges.kite import accounts
    monkeypatch.setenv(fam.USER_ENV, "default")
    monkeypatch.setenv(fam.ACCOUNT_ENV, "KITE-4DDDB5FE4E")
    monkeypatch.setattr(accounts, "get", lambda uid, aid: None)
    monkeypatch.setattr(accounts, "all_accounts", lambda: [SimpleNamespace(id="KITE-4DDDB5FE4E", user_id="USR-0FD8F15C82")])
    with pytest.raises(fam.FamilyAccountBindingError, match="set STERLING_FAMILY_USER_ID=USR-0FD8F15C82"):
        fam.resolve_family_account()


def test_a_repeating_binding_warning_is_logged_once_per_window(monkeypatch, caplog):
    from app.services import snapback_family_account as fam
    monkeypatch.setattr(fam, "_last_warned", {})
    with caplog.at_level(logging.WARNING, logger=fam.log.name):
        for _ in range(50):
            fam._warn_once("same cause")
    assert sum("same cause" in r.getMessage() for r in caplog.records) == 1
