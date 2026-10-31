"""Simulation control API (``/api/v1/sim/*``): the virtual tenant's status, per-strategy mode, reset, capital.

This is NOT the market-replay router (``endpoints/simulation.py``). Every signed-in user owns one
virtual tenant (``sim:<their uid>``) and these routes act on THAT tenant only: the owner is resolved
from the authenticated request context (either view), never from the body, so no caller can reach
another user's Simulation. Nothing here places an order, touches the global kill switch,
SAFE_MODE or a broker session.

* ``GET  /sim/status``                          capital, cash, equity, today's P&L, per-strategy mode, runtime
* ``PUT  /sim/strategy/{name}/mode``            ``{mode: MANUAL|SIMULATION|AUTO}``; AUTO is live-view only
* ``POST /sim/reset``                           ``{confirm: true}``; wipes the virtual books, positions, journal, config
* ``PUT  /sim/capital``                         ``{capital: <INR>}``
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StrictBool

from app.core.auth import VIEW_SIMULATION, UserContext, get_current_user
from app.core.logging import get_logger
from app.services.exchanges.kite import accounts as kite_accounts
from app.services.simulation import identity, mode as sim_mode, tenant

log = get_logger(__name__)

router = APIRouter(prefix="/sim", tags=["simulation"])

MAX_CAPITAL = 10_000_000_000.0


class ModeBody(BaseModel):
    mode: str


class ResetBody(BaseModel):
    confirm: StrictBool = False                      # only a JSON true confirms ("yes" / 1 do not)
    capital: Optional[float] = Field(default=None, gt=0, le=MAX_CAPITAL)


class CapitalBody(BaseModel):
    capital: float = Field(gt=0, le=MAX_CAPITAL)


def _detail(code: str, message: str, **extra: Any) -> Dict[str, Any]:
    return {"code": code, "message": message, **extra}


def owner_of(user: UserContext) -> str:
    """The real user behind the request: the owner of the ONE tenant this request may act on.

    Derived from the authenticated identity only (``owner_uid`` in the Simulation view, else the
    caller), so a request can never name someone else's tenant."""
    owner = str(user.owner_uid or user.user_id or "").strip()
    try:
        tenant.configured_owner_uid()
    except ValueError as exc:                       # STERLING_OWNER_UID names a simulation tenant
        raise HTTPException(503, detail=_detail("owner_misconfigured", str(exc))) from exc
    if not owner or identity.is_sim_uid(owner):
        raise HTTPException(403, detail=_detail("owner_only", "Simulation is available to its owner only."))
    return owner


def _refuse(exc: sim_mode.ModeError) -> HTTPException:
    if isinstance(exc, sim_mode.ModeBlocked):       # the shape the live AUTO gate answers with
        return HTTPException(exc.status, detail={"error": exc.code, "code": exc.code, "message": exc.message,
                                                 "reasons": exc.reasons})
    return HTTPException(exc.status, detail=_detail(exc.code, exc.message))


def _live_session(owner: str) -> Dict[str, Any]:
    """Whether virtual prices can flow: the simulation reads them through the owner's own broker session."""
    acct = kite_accounts.get_active(owner)
    if acct is None or kite_accounts.is_sim_account(acct):
        return {"available": False, "detail": "No broker account: simulation has no prices."}
    if not (acct.connected and acct.token_is_live):
        return {"available": False, "detail": "Broker session is not logged in: simulation is paused."}
    return {"available": True, "detail": ""}


def cycle_health(owner: str) -> Dict[str, Any]:
    """Why the tenant's background work is failing, if it is, and when it last read real prices.

    Two sources: the virtual exchange's price reads (``quotes``) and the tenant's strategy cycle
    (Gamma Unwind runs it in a side lane whose own result is discarded). Without this, an owner
    whose Kite session expired saw a Simulation that looked alive and silently did nothing."""
    from app.services.simulation import quotes

    feed = quotes.market_data_health(owner)
    try:
        from app.services import gamma_move_runner

        cycle = gamma_move_runner.cycle_state(identity.sim_uid(owner))
    except Exception as exc:  # noqa: BLE001 - status must still answer
        log.debug("sim status: gamma cycle state unavailable: %s", exc)
        cycle = {"cycle_error": "", "cycle_error_ms": 0, "last_good_market_data_ms": 0}
    candidates = [(feed["error_ms"], feed["error"]), (cycle["cycle_error_ms"], cycle["cycle_error"])]
    error_ms, error = max((c for c in candidates if c[1]), default=(0, ""))
    return {
        "cycle_error": error,
        "cycle_error_ms": int(error_ms),
        "last_good_market_data_ms": max(int(feed["last_good_ms"]), int(cycle["last_good_market_data_ms"])),
    }


def _session_down(price_feed: Dict[str, Any], cycle_error: str) -> bool:
    text = cycle_error.lower()
    return (not price_feed.get("available")) or "kite session" in text or "no active kite account" in text


def build_status(owner: str) -> Dict[str, Any]:
    from app.services.simulation import sim_runtime

    view = sim_runtime.status(owner)
    today_pnl = round(float(view["net_realised_today"]) + float(view["unrealised"]), 2)
    health = cycle_health(owner)
    feed = _live_session(owner)
    paused = bool(health["cycle_error"]) or not feed["available"]
    return {
        **view,
        **health,
        "virtual": True,
        "today_pnl": today_pnl,
        "strategies": sim_mode.modes(owner),
        "runtime": {
            "running": bool(view["running"]), "last_pass_ms": view["last_pass_ms"], "passes": view["passes"],
            "last_error": view["last_error"], "session_open": sim_runtime.in_session(),
            **health,
        },
        "price_feed": feed,
        "paused": paused,
        "paused_reason": ("owner_session_down" if paused and _session_down(feed, health["cycle_error"])
                          else "cycle_error" if paused else ""),
        "message": "SIMULATION - virtual money, no real orders",
    }


@router.get("/status")
async def sim_status(user: UserContext = Depends(get_current_user)) -> Dict[str, Any]:
    owner = owner_of(user)
    if kite_accounts.sim_account_for(owner) is None:
        try:
            tenant.boot_tenant(owner)               # the first look creates the virtual account
        except Exception as exc:  # noqa: BLE001 - a 503 the UI explains, never a crash
            log.warning("simulation tenant boot failed for %s: %s", owner, exc)
            raise HTTPException(503, detail=_detail("tenant_unavailable",
                                                    "The virtual account could not be prepared.")) from exc
    return build_status(owner)


@router.put("/strategy/{strategy}/mode")
async def put_strategy_mode(strategy: str, body: ModeBody,
                            user: UserContext = Depends(get_current_user)) -> Dict[str, Any]:
    owner = owner_of(user)
    try:
        result = sim_mode.set_mode(owner, strategy, body.mode, allow_live=user.view != VIEW_SIMULATION)
    except sim_mode.ModeError as exc:
        raise _refuse(exc) from exc
    return {**result, "strategies": sim_mode.modes(owner)}


@router.post("/reset")
async def reset(body: ResetBody, user: UserContext = Depends(get_current_user)) -> Dict[str, Any]:
    owner = owner_of(user)
    if body.confirm is not True:
        raise HTTPException(422, detail=_detail("confirm_required",
                                                "Resetting wipes every virtual order, position, trade and journal row; "
                                                "send {\"confirm\": true}."))
    log.warning("simulation reset requested by %s", user.username or user.user_id)
    result = sim_mode.reset_simulation(owner, capital=body.capital)
    return {**result, "status": build_status(owner)}


@router.put("/capital")
async def put_capital(body: CapitalBody, user: UserContext = Depends(get_current_user)) -> Dict[str, Any]:
    from app.services.simulation import sim_runtime

    owner = owner_of(user)
    tenant.boot_tenant(owner)
    try:
        sim_runtime.set_capital(owner, body.capital)
        tenant.apply_capital_limits(owner, body.capital)
    except ValueError as exc:
        raise HTTPException(422, detail=_detail("invalid_capital", str(exc))) from exc
    return build_status(owner)
