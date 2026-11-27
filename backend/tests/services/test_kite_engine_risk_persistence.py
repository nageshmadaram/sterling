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


@pytest.fixture(autouse=True)
def _avoid_real_safe_mode_file_writes(monkeypatch):
    # Fail-closed tests must not modify the developer's or CI runner's SAFE_MODE.
    from app.services.safe_mode import SafeModeService
    monkeypatch.setattr(SafeModeService, "engage", lambda self, *, trigger, reason: None)


@pytest.fixture
def uid():
    u = f"USR-RISK-{uuid.uuid4().hex[:8]}"
    yield u
    state.reset(u)
    for key in (f"kite_engine_config_{u}", f"kite_engine_risk_infra_migrated_{u}",
                f"kite_engine_drawdown_{u}"):
        db.set_config(key, "")
    with db.connection() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?",
                     (state._BREAKER_INITIALIZED_KEY.format(uid=u),))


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
    # A saved HALT is latched as RESET until explicit broker-verified approval.
    assert (mult, st) == (0.0, "reset")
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


def test_state_reset_preserves_persisted_breaker(uid):
    state.drawdown_multiplier(uid, 1_000_000.0)
    state.drawdown_multiplier(uid, 880_000.0)
    state.reset(uid)
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "reset")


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


def test_breaker_reset_endpoint_requires_admin_and_reason(uid, monkeypatch):
    async def bound_client(_user):
        return object()

    async def bound_equity(_client, _uid, *, strict):
        assert strict is True
        return 500_000.0, "broker-equity"

    monkeypatch.setattr(ep, "_client", bound_client)
    monkeypatch.setattr(ep.service, "account_equity_inr", bound_equity)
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


def test_corrupt_breaker_record_refuses_new_entries(uid, monkeypatch):
    from app.services.simulation import halt
    observed = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: observed.append((user, reason)))
    db.set_config(f"kite_engine_drawdown_{uid}", '{"peak":"broken","state":"halt"}')

    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "storage_unavailable")
    assert uid not in state._breakers
    assert observed and observed[-1][0] == uid


def test_unreadable_breaker_record_refuses_new_entries(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    original = db.get_config_strict

    def fail_read(key, default=""):
        if key == f"kite_engine_drawdown_{uid}":
            raise OSError("database read failed")
        return original(key, default)

    monkeypatch.setattr(state.db, "get_config_strict", fail_read)
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "storage_unavailable")
    assert seen == [uid]


def test_initial_breaker_write_failure_refuses_new_entries(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    original = state._compare_and_set_breaker

    def fail_write(key, expected, value, *authority):
        if key == f"kite_engine_drawdown_{uid}":
            raise OSError("disk full")
        return original(key, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", fail_write)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert uid not in state._breakers
    assert seen == [uid]


def test_halt_write_failure_blocks_and_requests_durable_kill_switch(uid, monkeypatch):
    from app.services.simulation import halt
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    original = state._compare_and_set_breaker

    def fail_write(key, expected, value, *authority):
        if key == f"kite_engine_drawdown_{uid}":
            raise OSError("storage fault while halting")
        return original(key, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", fail_write)
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "storage_unavailable")
    assert seen == [uid]
    assert state._breakers[uid].size_multiplier() == 0.0


def test_admin_reset_failed_persistence_never_reports_success(uid, monkeypatch):
    state.drawdown_multiplier(uid, 1_000_000.0)
    state.drawdown_multiplier(uid, 880_000.0)
    original = state._compare_and_set_breaker

    def fail_write(key, expected, value, *authority):
        if key == f"kite_engine_drawdown_{uid}":
            raise OSError("write refused")
        return original(key, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", fail_write)
    with pytest.raises(state.BreakerStorageError, match="reset could not be verified"):
        state.reset_drawdown_breaker(uid, 880_000.0)
    assert state._breakers[uid].size_multiplier() == 0.0


def test_admin_reset_checks_fresh_bound_broker_equity(uid, monkeypatch):
    async def bound_client(_user):
        return object()

    async def bound_equity(_client, _uid, *, strict):
        return 500_000.0, "broker-equity"

    monkeypatch.setattr(ep, "_client", bound_client)
    monkeypatch.setattr(ep.service, "account_equity_inr", bound_equity)
    admin = UserContext(user_id=uid, username="admin", role="admin")

    with pytest.raises(HTTPException) as mismatch:
        asyncio.run(ep.reset_drawdown_breaker(
            ep.DrawdownResetRequest(equity_inr=900_000, reason="payout reconciled"),
            user=admin,
        ))
    assert mismatch.value.status_code == 409

    async def cannot_read(_client, _uid, *, strict):
        raise TimeoutError("broker unreachable")

    monkeypatch.setattr(ep.service, "account_equity_inr", cannot_read)
    with pytest.raises(HTTPException) as unreadable:
        asyncio.run(ep.reset_drawdown_breaker(
            ep.DrawdownResetRequest(equity_inr=500_000, reason="payout reconciled"),
            user=admin,
        ))
    assert unreadable.value.status_code == 503


def test_unavailable_equity_never_returns_clear(uid):
    assert state.drawdown_multiplier(uid, 0.0) == (0.0, "equity_unavailable")
    assert state.drawdown_multiplier(uid, float("nan")) == (0.0, "equity_unavailable")


def test_blank_saved_breaker_is_corrupt_not_fresh(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    db.set_config(f"kite_engine_drawdown_{uid}", "")
    assert state.drawdown_multiplier(uid, 900_000.0) == (0.0, "storage_unavailable")
    assert seen == [uid]


def test_storage_fault_requests_independent_file_safe_mode(uid, monkeypatch):
    from app.services.safe_mode import SafeModeService, SafeModeTrigger
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(SafeModeService, "engage", lambda self, *, trigger, reason:
                        seen.append((trigger, reason)))
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *a, **k: None)

    db.set_config(f"kite_engine_drawdown_{uid}", '{"peak":"corrupt"}')
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "storage_unavailable")
    assert seen and seen[0][0] == SafeModeTrigger.STORAGE_UNAVAILABLE


def test_admin_reset_must_read_back_the_new_peak(uid, monkeypatch):
    from app.services.safe_mode import SafeModeService, SafeModeTrigger
    seen = []
    monkeypatch.setattr(SafeModeService, "engage",
                        lambda self, *, trigger, reason: seen.append(trigger))
    state.drawdown_multiplier(uid, 1_000_000.0)
    state.drawdown_multiplier(uid, 880_000.0)
    original = db.get_config_strict
    original_write = state._compare_and_set_breaker
    written = False

    def write(key, expected, value, *authority):
        nonlocal written
        original_write(key, expected, value, *authority)
        written = True

    monkeypatch.setattr(state, "_compare_and_set_breaker", write)

    def read_failure_after_write(key, default=""):
        if key == f"kite_engine_drawdown_{uid}" and written:
            raise OSError("read-after-write unavailable")
        return original(key, default)

    monkeypatch.setattr(state.db, "get_config_strict", read_failure_after_write)
    with pytest.raises(state.BreakerStorageError, match="could not be verified"):
        state.reset_drawdown_breaker(uid, 880_000.0)
    assert state._breakers[uid].size_multiplier() == 0.0
    assert seen == [SafeModeTrigger.STORAGE_UNAVAILABLE]


def test_latched_halt_cannot_self_clear_on_equity_recovery(uid):
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "halt")
    _restart(uid)
    assert state.drawdown_multiplier(uid, 990_000.0) == (0.0, "reset")
    # An explicitly approved reset, not merely a newer quote, releases it.
    state.reset_drawdown_breaker(uid, 990_000.0)
    _restart(uid)
    assert state.drawdown_multiplier(uid, 990_000.0) == (1.0, "clear")


@pytest.mark.parametrize("broken", [
    '{"peak":1000000,"equity":900000,"state":"unknown"}',
    '{"peak":1000000,"equity":1100000,"state":"clear"}',
    '{"peak":1000000,"state":"clear"}',
    '{"peak":1000000,"equity":"nan","state":"clear"}',
])
def test_malformed_saved_breaker_metadata_is_not_silently_accepted(uid, monkeypatch, broken):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    db.set_config(f"kite_engine_drawdown_{uid}", broken)
    assert state.drawdown_multiplier(uid, 900_000.0) == (0.0, "storage_unavailable")
    assert seen == [uid]


def test_unreadable_operator_breaker_status_is_unknown(uid, monkeypatch):
    original = db.get_config_strict

    def unreadable(key, default=""):
        if key == f"kite_engine_drawdown_{uid}":
            raise OSError("cannot read breaker state")
        return original(key, default)

    monkeypatch.setattr(state.db, "get_config_strict", unreadable)
    status = state.drawdown_status(uid)
    assert status["state"] == "unknown"
    assert status["storage_ok"] is False
    assert status["error"] == "drawdown_storage_unavailable"
    assert status["halt_dd"] == pytest.approx(0.10)


def test_operator_breaker_status_remains_explicit_after_valid_persistence(uid):
    state.drawdown_multiplier(uid, 100_000.0)
    status = state.drawdown_status(uid)
    assert status["state"] == "clear"
    assert status["storage_ok"] is True
    assert status["peak"] == pytest.approx(100_000.0)


def test_halt_stays_latched_after_equity_recovery_in_same_process(uid):
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "halt")
    assert state.drawdown_multiplier(uid, 990_000.0) == (0.0, "reset")
    assert state.drawdown_status(uid)["state"] == "reset"


def test_durable_breaker_disappearing_after_cache_warmup_blocks_entries(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch",
                        lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    with db.connection() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?",
                     (f"kite_engine_drawdown_{uid}",))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (
        0.0, "storage_unavailable"
    )
    assert seen == [uid]


def test_corrupt_durable_record_after_cache_warmup_blocks_entries(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch",
                        lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    db.set_config(f"kite_engine_drawdown_{uid}", '{"peak":"corrupt"}')
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (
        0.0, "storage_unavailable"
    )
    assert seen == [uid]


def test_partial_authoring_merges_latest_durable_config_not_stale_cache(uid):
    old = state.set_config(uid, EngineConfigModel(risk_pct=0.8, max_lots=5))
    newer = old.model_copy(update={"risk_pct": 0.4})
    db.set_config_strict(f"kite_engine_config_{uid}", newer.model_dump_json())
    user = UserContext(user_id=uid, username="trader", role="user")
    result = asyncio.run(ep.patch_config({"max_lots": 2}, user=user))
    assert result.risk_pct == 0.4 and result.max_lots == 2
    assert _stored_cfg(uid)["risk_pct"] == 0.4


def test_authoring_cas_refuses_concurrent_change(uid, monkeypatch):
    old = state.set_config(uid, EngineConfigModel(risk_pct=0.8, max_lots=5))
    newer = old.model_copy(update={"risk_pct": 0.4})
    def concurrent_write(*args, **kwargs):
        db.set_config_strict(f"kite_engine_config_{uid}", newer.model_dump_json())
    monkeypatch.setattr(ep, "_gate_arming", concurrent_write)
    user = UserContext(user_id=uid, username="trader", role="user")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(ep.patch_config({"max_lots": 2}, user=user))
    assert exc.value.status_code == 409
    assert _stored_cfg(uid)["risk_pct"] == 0.4
    assert _stored_cfg(uid)["max_lots"] == 5


def test_authoring_refuses_corrupt_durable_config(uid):
    key = f"kite_engine_config_{uid}"
    db.set_config_strict(key, "{invalid")
    user = UserContext(user_id=uid, username="trader", role="user")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(ep.patch_config({"max_lots": 2}, user=user))
    assert exc.value.status_code == 503
    assert db.get_config_strict(key) == "{invalid"


@pytest.mark.parametrize("failure", ["missing", "read_error", "stale"])
def test_initial_breaker_requires_verified_readback(uid, monkeypatch, failure):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch",
                        lambda user, reason: seen.append(user))
    original_read = db.get_config_strict
    original_write = state._compare_and_set_breaker
    key = f"kite_engine_drawdown_{uid}"
    written = False

    def write_then_fault(k, expected, value, *authority):
        nonlocal written
        if k != key or failure != "stale":
            original_write(k, expected, value, *authority)
        if k == key:
            written = True

    def read(k, default=""):
        if k == key and written:
            if failure == "read_error":
                raise OSError("read-back unavailable")
            if failure == "stale":
                return '{"peak":500000,"equity":500000,"state":"clear"}'
            return None
        return original_read(k, default)

    monkeypatch.setattr(state, "_compare_and_set_breaker", write_then_fault)
    monkeypatch.setattr(state.db, "get_config_strict", read)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (
        0.0, "storage_unavailable"
    )
    assert uid not in state._breakers
    assert seen == [uid]


@pytest.mark.parametrize("next_equity", [600_000.0, 440_000.0])
def test_unconfirmed_peak_or_halt_update_blocks_new_entries(uid, monkeypatch, next_equity):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch",
                        lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 500_000.0) == (1.0, "clear")
    original_write = state._compare_and_set_breaker
    key = f"kite_engine_drawdown_{uid}"

    def silently_lose_write(k, expected, value, *authority):
        if k != key:
            original_write(k, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", silently_lose_write)
    assert state.drawdown_multiplier(uid, next_equity) == (
        0.0, "storage_unavailable"
    )
    assert seen == [uid]
    assert state.drawdown_status(uid)["peak"] == pytest.approx(500_000.0)


@pytest.mark.parametrize("initial", [True, False])
def test_stale_worker_cannot_overwrite_concurrent_durable_halt(uid, monkeypatch, initial):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    if not initial:
        assert state.drawdown_multiplier(uid, 500_000.0) == (1.0, "clear")
    original = state._compare_and_set_breaker
    key = f"kite_engine_drawdown_{uid}"
    competing = json.dumps({"peak": 1_000_000.0, "equity": 880_000.0,
                            "state": "halt", "updated_ms": 123})

    def race(k, expected, value, *authority):
        if k == key:
            db.set_config_strict(k, competing)
        original(k, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", race)
    assert state.drawdown_multiplier(uid, 600_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key) == competing
    assert seen == [uid]
    monkeypatch.setattr(state, "_compare_and_set_breaker", original)
    _restart(uid)
    assert state.drawdown_multiplier(uid, 990_000.0) == (0.0, "reset")


def test_admin_reset_cannot_overwrite_concurrent_peak(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    original = state._compare_and_set_breaker
    key = f"kite_engine_drawdown_{uid}"
    competing = json.dumps({"peak": 1_200_000.0, "equity": 1_200_000.0,
                            "state": "clear", "updated_ms": 123})

    def race(k, expected, value, *authority):
        if k == key:
            db.set_config_strict(k, competing)
        original(k, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", race)
    with pytest.raises(state.BreakerStorageError, match="reset could not be verified"):
        state.reset_drawdown_breaker(uid, 900_000.0)
    assert db.get_config_strict(key) == competing
    assert seen == [uid]


def test_missing_warm_breaker_reports_unknown(uid):
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    with db.connection() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?", (f"kite_engine_drawdown_{uid}",))
    status = state.drawdown_status(uid)
    assert status["state"] == "unknown"
    assert status["storage_ok"] is False

@pytest.mark.parametrize("fault", ["error", "delete", "halt"])
def test_unchanged_assessment_rechecks_durable_snapshot(uid, monkeypatch, fault):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    key = f"kite_engine_drawdown_{uid}"
    original = db.get_config_strict
    reads = 0

    def read(k, default=""):
        nonlocal reads
        if k == key:
            reads += 1
            if reads == 2:
                if fault == "error":
                    raise OSError("read-back unavailable")
                if fault == "delete":
                    return None
                return json.dumps({"peak": 1_000_000.0, "equity": 800_000.0,
                                   "state": "halt", "updated_ms": 123})
        return original(k, default)

    monkeypatch.setattr(state.db, "get_config_strict", read)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert seen == [uid]


def test_failed_reset_threshold_write_is_retried_even_if_cache_unchanged(uid, monkeypatch):
    from app.services.simulation import halt
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    original = state._compare_and_set_breaker

    def fail(*args):
        raise OSError("unavailable")

    monkeypatch.setattr(state, "_compare_and_set_breaker", fail)
    assert state.drawdown_multiplier(uid, 800_000.0) == (0.0, "storage_unavailable")
    monkeypatch.setattr(state, "_compare_and_set_breaker", original)
    assert state.drawdown_multiplier(uid, 990_000.0) == (0.0, "reset")
    assert state.drawdown_status(uid)["state"] == "reset"
    _restart(uid)
    assert state.drawdown_multiplier(uid, 990_000.0) == (0.0, "reset")

@pytest.mark.parametrize("replacement", [
    {"peak": 900_000.0, "equity": 720_000.0, "state": "halt", "updated_ms": 123},
    {"peak": 900_000.0},
    {"peak": 900_000.0, "equity": 900_000.0, "state": "clear", "updated_ms": -1},
])
def test_admin_reset_rejects_same_peak_changed_payload(uid, monkeypatch, replacement):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert state.drawdown_multiplier(uid, 880_000.0) == (0.0, "halt")
    original = db.get_config_strict
    key = f"kite_engine_drawdown_{uid}"
    reads = 0

    def read(k, default=""):
        nonlocal reads
        if k == key:
            reads += 1
            if reads == 3:
                db.set_config_strict(k, json.dumps(replacement))
        return original(k, default)

    monkeypatch.setattr(state.db, "get_config_strict", read)
    with pytest.raises(state.BreakerStorageError, match="reset could not be verified"):
        state.reset_drawdown_breaker(uid, 900_000.0)
    assert state._breakers[uid].size_multiplier() == 0.0
    assert seen == [uid]
    assert json.loads(original(key)) == replacement


@pytest.mark.parametrize(("saved_state", "saved_equity"), [
    ("clear", 950_000.0),       # warning threshold
    ("clear", 900_000.0),       # halt threshold
    ("clear", 800_000.0),       # reset threshold
    ("warning", 900_000.0),     # halt threshold
    ("warning", 800_000.0),     # reset threshold
    ("warning", 1_000_000.0),   # contradictory but more restrictive
])
def test_inconsistent_permissive_breaker_is_unknown_and_blocks_recovery(
    uid, monkeypatch, saved_state, saved_equity,
):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    key = f"kite_engine_drawdown_{uid}"
    raw = json.dumps({"peak": 1_000_000.0, "equity": saved_equity,
                      "state": saved_state, "updated_ms": 123})
    db.set_config_strict(key, raw)
    _restart(uid)

    status = state.drawdown_status(uid)
    assert status["state"] == "unknown" and status["storage_ok"] is False
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key) == raw
    assert uid not in state._breakers
    assert seen == [uid]


@pytest.mark.parametrize(("saved_state", "saved_equity", "expected"), [
    ("clear", 1_000_000.0, (1.0, "clear")),
    ("warning", 940_000.0, (1.0, "clear")),
    ("halt", 880_000.0, (0.0, "reset")),
    ("reset", 1_000_000.0, (0.0, "reset")),
])
def test_consistent_or_latched_breaker_preserves_existing_recovery_policy(
    uid, saved_state, saved_equity, expected,
):
    db.set_config_strict(f"kite_engine_drawdown_{uid}", json.dumps({
        "peak": 1_000_000.0, "equity": saved_equity,
        "state": saved_state, "updated_ms": 123,
    }))
    _restart(uid)
    status = state.drawdown_status(uid)
    assert status["state"] == saved_state and status["storage_ok"] is True
    assert state.drawdown_multiplier(uid, 1_000_000.0) == expected


def test_cold_restart_missing_initialized_breaker_fails_closed(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    key = state._BREAKER_KEY.format(uid=uid)
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert db.get_config_strict(marker) == "1"
    assert state.drawdown_multiplier(uid, 800_000.0)[0] == 0.0
    with db.connection() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?", (key,))
    _restart(uid)

    assert state.drawdown_status(uid)["state"] == "unknown"
    assert state.drawdown_multiplier(uid, 800_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key, default=None) is None
    assert db.get_config_strict(marker) == "1"
    assert seen == [uid]


def test_valid_legacy_breaker_backfills_initialization_witness(uid):
    key = state._BREAKER_KEY.format(uid=uid)
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    db.set_config_strict(key, json.dumps({"peak": 1_000_000.0, "equity": 800_000.0,
                                         "state": "halt", "updated_ms": 123}))
    assert db.get_config_strict(marker, default=None) is None
    _restart(uid)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "reset")
    assert db.get_config_strict(marker) == "1"
    assert state.drawdown_status(uid)["peak"] == 1_000_000.0


def test_initialization_marker_race_refuses_absent_record(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    key = state._BREAKER_KEY.format(uid=uid)
    original = state._compare_and_set_breaker

    def race(k, expected, payload, *authority):
        db.set_config_strict(marker, "1")
        original(k, expected, payload, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", race)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key, default=None) is None
    assert seen == [uid]


def test_unverified_initialization_marker_blocks_first_entry(uid, monkeypatch):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    original = db.get_config_strict

    def unreadable_marker(key, default=""):
        if key == marker and original(key, default=None) is not None:
            return None
        return original(key, default)

    monkeypatch.setattr(state.db, "get_config_strict", unreadable_marker)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert uid not in state._breakers
    assert seen == [uid]


def test_admin_reset_cannot_silently_reseed_deleted_initialized_breaker(uid, monkeypatch):
    from app.services.simulation import halt
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    key = state._BREAKER_KEY.format(uid=uid)
    with db.connection() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?", (key,))
    _restart(uid)
    with pytest.raises(state.BreakerStorageError, match="reset could not be verified"):
        state.reset_drawdown_breaker(uid, 800_000.0)
    assert db.get_config_strict(key, default=None) is None


@pytest.mark.parametrize("marker_value", [None, "", "0", "corrupt"])
def test_warm_breaker_requires_valid_initialization_marker(uid, monkeypatch, marker_value):
    from app.services.simulation import halt
    seen = []
    monkeypatch.setattr(halt, "engage_kill_switch", lambda user, reason: seen.append(user))
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    key = state._BREAKER_KEY.format(uid=uid)
    saved = db.get_config_strict(key)
    if marker_value is None:
        with db.connection() as conn:
            conn.execute("DELETE FROM system_config WHERE key=?", (marker,))
    else:
        db.set_config_strict(marker, marker_value)
    assert state.drawdown_status(uid)["state"] == "unknown"
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key) == saved
    assert seen == [uid]


def test_cold_breaker_rejects_corrupt_marker_even_with_valid_record(uid, monkeypatch):
    from app.services.simulation import halt
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    db.set_config_strict(marker, "corrupt")
    _restart(uid)
    assert state.drawdown_status(uid)["state"] == "unknown"
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")


def test_unchanged_assessment_rechecks_marker_after_initial_read(uid, monkeypatch):
    from app.services.simulation import halt
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    original = db.get_config_strict
    reads = 0

    def read(key, default=""):
        nonlocal reads
        if key == marker:
            reads += 1
            if reads == 2:
                return None
        return original(key, default)

    monkeypatch.setattr(state.db, "get_config_strict", read)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert reads == 2


def test_independent_witness_detects_rolled_back_drawdown_record(uid, tmp_path, monkeypatch):
    from app.services.kite_engine import drawdown_witness
    from app.services.simulation import halt

    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(tmp_path))
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    key = state._BREAKER_KEY.format(uid=uid)
    drawdown_witness.enroll(tmp_path, key, None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    old = db.get_config_strict(key)
    assert state.drawdown_multiplier(uid, 800_000.0)[0] == 0.0
    db.set_config_strict(key, old)
    _restart(uid)

    assert state.drawdown_status(uid)["state"] == "unknown"
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    with pytest.raises(state.BreakerStorageError):
        state.reset_drawdown_breaker(uid, 1_000_000.0)
    assert db.get_config_strict(key) == old


def test_configured_witness_requires_explicit_enrollment(uid, tmp_path, monkeypatch):
    from app.services.kite_engine import drawdown_witness
    from app.services.simulation import halt

    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(tmp_path))
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    assert state.drawdown_status(uid)["storage_ok"] is False
    assert db.get_config_strict(state._BREAKER_KEY.format(uid=uid), default=None) is None


@pytest.mark.parametrize("restart", [False, True])
def test_witnessed_breaker_refuses_environment_downgrade(uid, tmp_path, monkeypatch, restart):
    from app.services.kite_engine import drawdown_witness
    from app.services.simulation import halt

    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(tmp_path))
    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    key = state._BREAKER_KEY.format(uid=uid)
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    drawdown_witness.enroll(tmp_path, key, None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert db.get_config_strict(marker) == "external-v1"
    saved = db.get_config_strict(key)

    monkeypatch.delenv(drawdown_witness.ENV_KEY)
    if restart:
        _restart(uid)
    assert state.drawdown_status(uid)["state"] == "unknown"
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    with pytest.raises(state.BreakerStorageError):
        state.reset_drawdown_breaker(uid, 1_000_000.0)
    assert db.get_config_strict(key) == saved
    assert db.get_config_strict(marker) == "external-v1"


def test_enrolled_legacy_record_adopts_external_requirement(uid, tmp_path, monkeypatch):
    from app.services.kite_engine import drawdown_witness

    key = state._BREAKER_KEY.format(uid=uid)
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert db.get_config_strict(marker) == "1"
    drawdown_witness.enroll(tmp_path, key, db.get_config_strict(key))
    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(tmp_path))
    _restart(uid)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    assert db.get_config_strict(marker) == "external-v1"

@pytest.mark.parametrize("operation", ["write", "unchanged", "reset"])
def test_witness_requirement_downgrade_during_assessment_blocks(uid, tmp_path, monkeypatch, operation):
    from app.services.kite_engine import drawdown_witness
    from app.services.simulation import halt

    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(tmp_path))
    key = state._BREAKER_KEY.format(uid=uid)
    marker = state._BREAKER_INITIALIZED_KEY.format(uid=uid)
    drawdown_witness.enroll(tmp_path, key, None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    saved = db.get_config_strict(key)

    def downgrade():
        db.set_config_strict(marker, "1")
        monkeypatch.delenv(drawdown_witness.ENV_KEY)

    if operation == "unchanged":
        original = db.get_config_strict
        calls = 0

        def read(k, default=""):
            nonlocal calls
            if k == marker:
                calls += 1
                if calls == 2:
                    downgrade()
            return original(k, default)

        monkeypatch.setattr(db, "get_config_strict", read)
        assert state.drawdown_multiplier(uid, 1_000_000.0) == (0.0, "storage_unavailable")
    else:
        original = state._compare_and_set_breaker

        def race(k, expected, value, *authority):
            downgrade()
            return original(k, expected, value, *authority)

        monkeypatch.setattr(state, "_compare_and_set_breaker", race)
        if operation == "reset":
            with pytest.raises(state.BreakerStorageError):
                state.reset_drawdown_breaker(uid, 1_100_000.0)
        else:
            assert state.drawdown_multiplier(uid, 1_100_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key) == saved
    drawdown_witness.verify(tmp_path, key, saved)


def test_witness_root_change_during_write_blocks(uid, tmp_path, monkeypatch):
    from app.services.kite_engine import drawdown_witness
    from app.services.simulation import halt

    monkeypatch.setattr(halt, "engage_kill_switch", lambda *args: None)
    root = tmp_path / "first"
    root.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    key = state._BREAKER_KEY.format(uid=uid)
    monkeypatch.setenv(drawdown_witness.ENV_KEY, str(root))
    drawdown_witness.enroll(root, key, None)
    assert state.drawdown_multiplier(uid, 1_000_000.0) == (1.0, "clear")
    saved = db.get_config_strict(key)
    drawdown_witness.enroll(other, key, saved)
    original = state._compare_and_set_breaker

    def race(k, expected, value, *authority):
        monkeypatch.setenv(drawdown_witness.ENV_KEY, str(other))
        return original(k, expected, value, *authority)

    monkeypatch.setattr(state, "_compare_and_set_breaker", race)
    assert state.drawdown_multiplier(uid, 1_100_000.0) == (0.0, "storage_unavailable")
    assert db.get_config_strict(key) == saved
    drawdown_witness.verify(root, key, saved)
    drawdown_witness.verify(other, key, saved)
