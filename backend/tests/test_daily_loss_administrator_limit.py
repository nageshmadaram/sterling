"""The administrator's daily-loss limit for each Sterling user.

Rules (owner decision, November 2026):
* the administrator sets the most a user may lose in a day; the shipped default applies until then;
* a user may set a stricter limit of their own, and undo it back up to the administrator's limit,
  never past it; the stricter of the two is in force;
* once the halt engages it holds for the rest of the IST day: a recovering mark or a loosened limit
  does not reopen entries; only the administrator's "Resume today" does;
* only the administrator can switch the breaker off, and only until the end of that day;
* every administrator decision is audited; exits are never blocked.
"""
from __future__ import annotations

import json

import pytest
from fastapi import HTTPException, Response

from app.api.v1.endpoints import kite as kite_ep
from app.api.v1.endpoints import sterling_users as users_ep
from app.core.auth import UserContext
from app.services import db, live_safety
from app.services.auth import account_policy, user_store

ADMIN = UserContext(user_id="default", username="primary", role="admin")
TRADER = UserContext(user_id="trader", username="trader", role="user")


@pytest.fixture(autouse=True)
def _identities(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "daily-loss-admin.db"))
    monkeypatch.setattr(db, "_available", True)
    live_safety.reset_all_for_tests()
    assert db.init()
    user_store._init_table()
    monkeypatch.setattr(user_store, "_users", {})
    from app.services.auth import mfa
    mfa.migrate()
    user_store.add("primary", "Synthetic-admin-password-123", role="admin", user_id="default")
    user_store.add("trader", "Synthetic-trader-password-123", user_id="trader")
    # the admin() helper checks broker configuration visibility for the administrator
    from app.services.auth import configuration_policy
    monkeypatch.setattr(configuration_policy, "require", lambda *a, **k: {"administrator": True})
    yield
    live_safety.reset_all_for_tests()


def _loss(monkeypatch, pnl):
    monkeypatch.setattr(live_safety, "_account_daily_pnl_inr", lambda uid: pnl)
    monkeypatch.setattr(live_safety, "open_mtm_inr", lambda uid=None: 0.0)


def _set(soft, hard, reason="sized for this account"):
    return users_ep.DailyLossLimitEdit(soft_warn_inr=soft, hard_halt_inr=hard, reason=reason)


def _why(reason="checked with the trader"):
    return users_ep.DailyLossDecision(reason=reason)


@pytest.mark.asyncio
async def test_the_shipped_default_applies_until_the_administrator_sets_a_limit():
    view = await users_ep.get_daily_loss("trader", Response(), user=ADMIN)
    assert view["administrator_limit"]["is_default"] is True
    assert view["in_force"]["hard_halt_inr"] == live_safety.daily_loss_config().hard_halt_inr


@pytest.mark.asyncio
async def test_a_user_cannot_go_past_the_administrators_limit_but_can_be_stricter():
    await users_ep.set_daily_loss("trader", _set(-20_000, -50_000), Response(), user=ADMIN)

    with pytest.raises(HTTPException) as exc:
        await kite_ep.set_daily_loss(
            kite_ep.DailyLossRequest(enabled=True, soft_warn_inr=-50_000, hard_halt_inr=-80_000), user=TRADER)
    assert exc.value.status_code == 403 and "₹50,000" in exc.value.detail
    with pytest.raises(HTTPException):
        await kite_ep.set_daily_loss(
            kite_ep.DailyLossRequest(enabled=False, soft_warn_inr=-1_000, hard_halt_inr=-1_500), user=TRADER)

    stricter = await kite_ep.set_daily_loss(
        kite_ep.DailyLossRequest(enabled=True, soft_warn_inr=-5_000, hard_halt_inr=-10_000), user=TRADER)
    assert stricter["hard_halt_inr"] == -10_000

    # Undoing your own tightening back up to the administrator's limit is allowed.
    back = await kite_ep.set_daily_loss(
        kite_ep.DailyLossRequest(enabled=True, soft_warn_inr=-20_000, hard_halt_inr=-50_000), user=TRADER)
    assert back["hard_halt_inr"] == -50_000
    cleared = await kite_ep.clear_daily_loss(user=TRADER)
    assert cleared["hard_halt_inr"] == -50_000 and cleared["is_account_override"] is False


@pytest.mark.asyncio
async def test_the_stricter_of_the_two_limits_is_in_force(monkeypatch):
    await users_ep.set_daily_loss("trader", _set(-20_000, -50_000), Response(), user=ADMIN)
    await kite_ep.set_daily_loss(
        kite_ep.DailyLossRequest(enabled=True, soft_warn_inr=-5_000, hard_halt_inr=-10_000), user=TRADER)
    _loss(monkeypatch, -12_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"


@pytest.mark.asyncio
async def test_tightening_binds_at_once_and_loosening_does_not_reopen_the_day(monkeypatch):
    await users_ep.set_daily_loss("trader", _set(-20_000, -50_000), Response(), user=ADMIN)
    _loss(monkeypatch, -30_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").allowed is True

    await users_ep.set_daily_loss("trader", _set(-10_000, -25_000), Response(), user=ADMIN)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"

    await users_ep.set_daily_loss("trader", _set(-50_000, -100_000), Response(), user=ADMIN)
    state = live_safety.daily_loss_state(uid="trader")
    assert state["live_level"] == "clear" and state["level"] == "halt" and state["halted_today"] is True
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"


@pytest.mark.asyncio
async def test_a_recovering_mark_does_not_reopen_the_day_but_resume_today_does(monkeypatch):
    await users_ep.set_daily_loss("trader", _set(-10_000, -25_000), Response(), user=ADMIN)
    _loss(monkeypatch, -30_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"

    _loss(monkeypatch, -5_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"

    view = await users_ep.resume_daily_loss_today("trader", _why(), Response(), user=ADMIN)
    assert view["today"]["halted_today"] is False
    assert live_safety.assert_safe_to_trade([], None, uid="trader").allowed is True

    # It engages again if the loss reaches the limit after the resume.
    _loss(monkeypatch, -26_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"


@pytest.mark.asyncio
async def test_resume_today_is_refused_when_nothing_is_halted():
    with pytest.raises(HTTPException) as exc:
        await users_ep.resume_daily_loss_today("trader", _why(), Response(), user=ADMIN)
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_only_the_administrator_switches_the_breaker_off_and_only_until_end_of_day(monkeypatch):
    _loss(monkeypatch, -100_000.0)
    assert live_safety.assert_safe_to_trade([], None, uid="trader").code == "daily_loss_halt"

    view = await users_ep.switch_daily_loss_off_today("trader", _why("broker outage, reviewed"), Response(), user=ADMIN)
    assert view["administrator_limit"]["enabled"] is False
    until = view["administrator_limit"]["disabled_until_ms"]
    assert until == live_safety._ist_day_end_ms()
    assert live_safety.assert_safe_to_trade([], None, uid="trader").allowed is True

    # The next day the administrator's limit is back on its own.
    monkeypatch.setattr(live_safety, "_now_ms", lambda: until + 1)
    assert live_safety.daily_loss_ceiling("trader").enabled is True


@pytest.mark.asyncio
async def test_exits_are_never_blocked_by_the_halt(monkeypatch):
    await users_ep.set_daily_loss("trader", _set(-10_000, -25_000), Response(), user=ADMIN)
    _loss(monkeypatch, -30_000.0)
    exit_decision = live_safety.assert_safe_to_trade([], None, uid="trader", exposure_effect="REDUCE_EXPOSURE")
    assert exit_decision.code != "daily_loss_halt"


@pytest.mark.asyncio
async def test_every_administrator_decision_is_audited_with_its_reason(monkeypatch):
    _loss(monkeypatch, -30_000.0)
    await users_ep.set_daily_loss("trader", _set(-10_000, -25_000, "first limit"), Response(), user=ADMIN)
    live_safety.assert_safe_to_trade([], None, uid="trader")
    await users_ep.resume_daily_loss_today("trader", _why("reviewed losses"), Response(), user=ADMIN)
    await users_ep.switch_daily_loss_off_today("trader", _why("exchange incident"), Response(), user=ADMIN)
    await users_ep.reset_daily_loss("trader", _why("back to default"), Response(), user=ADMIN)
    with db._conn() as c:
        rows = c.execute("SELECT actor_id,target_id,action,after_json FROM auth_audit_events "
                         "WHERE action LIKE 'daily_loss.%' ORDER BY rowid").fetchall()
    actions = [r["action"] for r in rows]
    assert actions == ["daily_loss.limit_set", "daily_loss.resumed_today",
                       "daily_loss.disabled_today", "daily_loss.limit_reset"]
    assert all(r["actor_id"] == "default" and r["target_id"] == "trader" for r in rows)
    assert "reviewed losses" in rows[1]["after_json"] and "exchange incident" in rows[2]["after_json"]


@pytest.mark.asyncio
async def test_only_the_designated_administrator_may_decide():
    for call in (
        lambda: users_ep.set_daily_loss("trader", _set(-10_000, -25_000), Response(), user=TRADER),
        lambda: users_ep.switch_daily_loss_off_today("trader", _why(), Response(), user=TRADER),
        lambda: users_ep.resume_daily_loss_today("trader", _why(), Response(), user=TRADER),
    ):
        with pytest.raises(HTTPException) as exc:
            await call()
        assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await users_ep.set_daily_loss("default", _set(-10_000, -25_000), Response(), user=ADMIN)
    assert exc.value.status_code == 422


def test_an_existing_looser_user_limit_is_carried_over_as_the_administrators_limit():
    db.set_config("daily_loss_cfg_trader", json.dumps(
        {"enabled": True, "soft_warn_inr": -100_000.0, "hard_halt_inr": -200_000.0}))
    assert live_safety.daily_loss_config("trader").hard_halt_inr == -200_000.0
    record = live_safety.daily_loss_ceiling_record("trader")
    assert record["hard_halt_inr"] == -200_000.0 and record["actor_id"] == "migration"


def test_simulation_tenants_keep_their_capital_sized_limits():
    live_safety.configure_daily_loss(
        live_safety.DailyLossConfig(enabled=True, soft_warn_inr=-40_000, hard_halt_inr=-80_000), uid="sim:trader")
    assert live_safety.daily_loss_config("sim:trader").hard_halt_inr == -80_000
