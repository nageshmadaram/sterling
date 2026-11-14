"""Arming real-money automatic entry needs a ready account (audit UI-ST-01-1).

``arming_readiness_blockers`` adds the account checks (broker session, risk config,
breakers) to the position-book preflight, and every write path that can arm a
strategy for real money runs it on off->on: the master switch, SuperTrend's own
flag while the master is on, and Gamma's and Snapback's own ``auto_execute``.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.engines.sterling_kite_engine.schemas import EngineConfigModel
from app.services import live_safety
from app.services.exchanges.kite import accounts as kite_accounts
from app.services.kite_engine import positions, service, state
from app.services.simulation import identity

UID = "arm-ready"


@pytest.fixture(autouse=True)
def _clean():
    state.reset(UID)
    positions.reset(UID)
    state.set_config(UID, EngineConfigModel(auto_execute=False))
    yield
    state.reset(UID)
    positions.reset(UID)


@pytest.fixture()
def healthy(monkeypatch):
    """A logged-in live account, kill switch off, breakers clear."""
    acct = SimpleNamespace(api_key="k", access_token_enc="tok",
                           token_expires_at=int(time.time() * 1000) + 3_600_000,
                           is_paper=False, id="a1", kite_user_id="AB1234")
    monkeypatch.setattr(kite_accounts, "get_active", lambda uid: acct)
    monkeypatch.setattr(kite_accounts, "is_sim_account", lambda a: False)
    monkeypatch.setattr(live_safety, "effective_kill_switch_state", lambda: {"enabled": False})
    monkeypatch.setattr(live_safety, "daily_loss_state", lambda **kw: {"level": "clear", "pnl_inr": 0.0})
    monkeypatch.setattr(state, "drawdown_status", lambda uid: {"state": "clear"})
    return acct


# ─── the account checks ────────────────────────────────────────────────────
@pytest.mark.real_arming_readiness
def test_a_healthy_account_is_ready(healthy):
    assert service.arming_readiness_blockers(UID) == []


@pytest.mark.real_arming_readiness
def test_no_zerodha_account_blocks(healthy, monkeypatch):
    monkeypatch.setattr(kite_accounts, "get_active", lambda uid: None)
    reasons = service.arming_readiness_blockers(UID)
    assert any("No Zerodha account" in r for r in reasons)


@pytest.mark.real_arming_readiness
def test_an_expired_session_blocks(healthy):
    healthy.token_expires_at = int(time.time() * 1000) - 1000
    reasons = service.arming_readiness_blockers(UID)
    assert any("session is logged out or expired" in r for r in reasons)


@pytest.mark.real_arming_readiness
def test_risk_config_without_a_daily_loss_cap_or_risk_guards_blocks(healthy):
    state.set_config(UID, EngineConfigModel(max_daily_loss_pct=None, wire_risk_infra=False))
    reasons = service.arming_readiness_blockers(UID)
    assert any("No daily loss limit" in r for r in reasons)
    assert any("risk guards" in r for r in reasons)


@pytest.mark.real_arming_readiness
@pytest.mark.parametrize("dd_state", ["halt", "reset", "unknown"])
def test_a_tripped_or_unreadable_drawdown_breaker_blocks(healthy, monkeypatch, dd_state):
    monkeypatch.setattr(state, "drawdown_status", lambda uid: {"state": dd_state})
    reasons = service.arming_readiness_blockers(UID)
    assert any("drawdown breaker" in r for r in reasons)


@pytest.mark.real_arming_readiness
def test_the_kill_switch_blocks(healthy, monkeypatch):
    monkeypatch.setattr(live_safety, "effective_kill_switch_state",
                        lambda: {"enabled": True, "reason": "operator halt"})
    reasons = service.arming_readiness_blockers(UID)
    assert any("kill switch is on (operator halt)" in r for r in reasons)


@pytest.mark.real_arming_readiness
def test_a_breached_daily_loss_blocks(healthy, monkeypatch):
    monkeypatch.setattr(live_safety, "daily_loss_state",
                        lambda **kw: {"level": "halt", "pnl_inr": -5000.0})
    reasons = service.arming_readiness_blockers(UID)
    assert any("daily loss limit" in r and "5,000" in r for r in reasons)


@pytest.mark.real_arming_readiness
def test_the_virtual_tenant_is_never_refused_on_account_grounds(monkeypatch):
    monkeypatch.setattr(kite_accounts, "get_active", lambda uid: None)
    assert service.arming_readiness_blockers(identity.sim_uid(UID)) == []


@pytest.mark.real_arming_readiness
def test_the_master_gate_includes_the_account_checks(healthy, monkeypatch):
    monkeypatch.setattr(kite_accounts, "get_active", lambda uid: None)
    reasons = service.autoexec_enable_blockers(UID, was_on=False, now_on=True)
    assert any("No Zerodha account" in r for r in reasons)
    # leaving it on, or turning it off, is never gated
    assert service.autoexec_enable_blockers(UID, was_on=True, now_on=True) == []
    assert service.autoexec_enable_blockers(UID, was_on=True, now_on=False) == []


# ─── SuperTrend's own flag through the engine config route ─────────────────
@pytest.fixture()
def engine_client():
    from main import create_app
    with TestClient(create_app()) as c:
        yield c


ENGINE_URL = "/api/v1/kite/engine/config"
HEADERS = {"X-User-Id": UID}


def _blocked(monkeypatch, reasons=("The Zerodha session is logged out or expired.",)):
    calls = []

    def fake(uid, *, was_on, now_on):
        calls.append((uid, was_on, now_on))
        return list(reasons) if (now_on and not was_on) else []
    monkeypatch.setattr(service, "autoexec_enable_blockers", fake)
    return calls


@pytest.mark.kite_features('default', UID)
def test_supertrend_flag_on_while_master_on_is_gated(engine_client, monkeypatch):
    state.set_config(UID, EngineConfigModel(auto_execute=True, supertrend_auto_execute=False))
    _blocked(monkeypatch)

    r = engine_client.patch(ENGINE_URL, headers=HEADERS, json={"supertrend_auto_execute": True})

    assert r.status_code == 409, r.text
    assert r.json()["detail"]["reasons"] == ["The Zerodha session is logged out or expired."]
    assert state.get_config(UID).supertrend_auto_execute is False


@pytest.mark.kite_features('default', UID)
def test_supertrend_flag_on_while_master_off_arms_nothing_and_is_not_gated(engine_client, monkeypatch):
    state.set_config(UID, EngineConfigModel(auto_execute=False, supertrend_auto_execute=False))
    _blocked(monkeypatch)

    r = engine_client.patch(ENGINE_URL, headers=HEADERS, json={"supertrend_auto_execute": True})

    assert r.status_code == 200, r.text
    assert state.get_config(UID).supertrend_auto_execute is True


@pytest.mark.kite_features('default', UID)
def test_supertrend_flag_off_is_never_gated(engine_client, monkeypatch):
    state.set_config(UID, EngineConfigModel(auto_execute=True, supertrend_auto_execute=True))
    _blocked(monkeypatch)

    r = engine_client.patch(ENGINE_URL, headers=HEADERS, json={"supertrend_auto_execute": False})

    assert r.status_code == 200, r.text


# ─── Gamma's and Snapback's own auto_execute through the config routes ─────
@pytest.fixture()
def config_client(tmp_path, monkeypatch):
    monkeypatch.setenv("STERLING_DB_PATH", str(tmp_path / "test.db"))
    from app.services import db
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "test.db"), raising=False)
    db.init()
    from app.api.v1.endpoints.config import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/config/gamma-move", "/config/snapback"])
def test_strategy_auto_execute_on_is_refused_with_reasons(config_client, monkeypatch, path):
    calls = _blocked(monkeypatch, reasons=("The drawdown breaker is HALT.",))

    r = config_client.put(path, json={"auto_execute": True})

    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["error"] == "auto_execute_blocked"
    assert detail["reasons"] == ["The drawdown breaker is HALT."]
    assert calls and calls[0][1:] == (False, True)
    cfg = config_client.get(path).json()["config"]
    assert cfg["auto_execute"] is False


def test_gamma_auto_execute_on_proceeds_when_ready(config_client, monkeypatch):
    _blocked(monkeypatch, reasons=())

    r = config_client.put("/config/gamma-move", json={"auto_execute": True})

    assert r.status_code == 200, r.text
    assert r.json()["config"]["auto_execute"] is True


@pytest.mark.parametrize("path", ["/config/gamma-move", "/config/snapback"])
def test_strategy_auto_execute_off_and_other_settings_are_not_gated(config_client, monkeypatch, path):
    calls = _blocked(monkeypatch)

    r = config_client.put(path, json={"auto_execute": False})

    assert r.status_code in (200, 409), r.text
    if r.status_code == 409:   # Snapback's frozen-experiment refusal, never the arming gate
        assert r.json()["detail"].get("code") == "SNAPBACK_CONFIG_FROZEN"
    assert calls == []
