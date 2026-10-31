"""Portfolio risk guards survive stored configs and restarts.

Production ran with ``wire_risk_infra=False`` carried forward from an older stored
config, and the drawdown breaker lived only in memory, so any restart re-seeded its
peak at the current (lower) equity and cleared a HALT.
"""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import kite_engine as ep
from app.core.auth import UserContext
from app.engines.sterling_kite_engine.schemas import EngineConfigModel
from app.services import db
from app.services.kite_engine import state


@pytest.fixture
def uid():
    u = f"USR-RISK-{uuid.uuid4().hex[:8]}"
    yield u
    state.reset(u)
    for key in (f"kite_engine_config_{u}", f"kite_engine_risk_infra_migrated_{u}"):
        db.set_config(key, "")


def _restart(u: str) -> None:
    """Drop in-memory state only, as a backend restart would."""
    state._config.pop(u, None)
    state._breakers.pop(u, None)


def _stored_cfg(u: str) -> dict:
    return json.loads(db.get_config(f"kite_engine_config_{u}"))


def test_stored_false_is_migrated_on_once(uid):
    legacy = EngineConfigModel(wire_risk_infra=False, risk_pct=1.5)
    db.set_config(f"kite_engine_config_{uid}", legacy.model_dump_json())

    cfg = state.get_config(uid)

    assert cfg.wire_risk_infra is True
    assert cfg.risk_pct == 1.5                       # nothing else is touched
    assert _stored_cfg(uid)["wire_risk_infra"] is True
    assert db.get_config(f"kite_engine_risk_infra_migrated_{uid}")


def test_operator_choice_after_migration_is_kept(uid):
    state.get_config(uid)                            # migrates (marker set)
    state.set_config(uid, state.get_config(uid).model_copy(update={"wire_risk_infra": False}))
    _restart(uid)
    assert state.get_config(uid).wire_risk_infra is False


def test_halt_survives_restart(uid):
    state.drawdown_multiplier(uid, 1_000_000.0)
    mult, st = state.drawdown_multiplier(uid, 880_000.0)      # -12%
    assert (mult, st) == (0.0, "halt")

    _restart(uid)
    mult, st = state.drawdown_multiplier(uid, 880_000.0)
    assert (mult, st) == (0.0, "halt")
    assert state.drawdown_status(uid)["peak"] == pytest.approx(1_000_000.0)


def test_new_peak_is_persisted(uid):
    state.drawdown_multiplier(uid, 500_000.0)
    state.drawdown_multiplier(uid, 600_000.0)
    _restart(uid)
    mult, st = state.drawdown_multiplier(uid, 540_000.0)      # -10% of 600k
    assert st == "halt" and mult == 0.0


def test_reset_reseeds_peak(uid):
    state.drawdown_multiplier(uid, 1_000_000.0)
    state.drawdown_multiplier(uid, 880_000.0)
    state.reset_drawdown_breaker(uid, 880_000.0)
    _restart(uid)
    assert state.drawdown_multiplier(uid, 880_000.0) == (1.0, "clear")
    with pytest.raises(ValueError):
        state.reset_drawdown_breaker(uid, 0.0)


def test_state_reset_clears_persisted_breaker(uid):
    state.drawdown_multiplier(uid, 1_000_000.0)
    state.reset(uid)
    assert state.drawdown_multiplier(uid, 880_000.0) == (1.0, "clear")


def test_only_admin_may_turn_risk_guards_off(uid):
    state.get_config(uid)
    trader = UserContext(user_id=uid, username="trader", role="user")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(ep.patch_config({"wire_risk_infra": False}, user=trader))
    assert exc.value.status_code == 403
    assert state.get_config(uid).wire_risk_infra is True

    admin = UserContext(user_id=uid, username="admin", role="admin")
    out = asyncio.run(ep.patch_config({"wire_risk_infra": False}, user=admin))
    assert out.wire_risk_infra is False
    # turning it back on is open to anyone
    assert asyncio.run(ep.patch_config({"wire_risk_infra": True}, user=trader)).wire_risk_infra is True


def test_breaker_reset_endpoint_requires_admin_and_reason(uid):
    trader = UserContext(user_id=uid, username="trader", role="user")
    admin = UserContext(user_id=uid, username="admin", role="admin")
    body = ep.DrawdownResetRequest(equity_inr=500_000.0, reason="payout on 1 Nov")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(ep.reset_drawdown_breaker(body, user=trader))
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        asyncio.run(ep.reset_drawdown_breaker(
            ep.DrawdownResetRequest(equity_inr=500_000.0, reason=""), user=admin))
    assert exc.value.status_code == 400
    out = asyncio.run(ep.reset_drawdown_breaker(body, user=admin))
    assert out["peak"] == pytest.approx(500_000.0) and out["state"] == "clear"
    assert asyncio.run(ep.get_drawdown_breaker(user=trader))["halt_dd"] == pytest.approx(0.10)
