"""Kite Sterling Kite Engine endpoints — `/api/v1/kite/engine/*`.

Scoped to the calling Kite user. Advisory by default; auto-execute is opt-in via
config and runs through the same Kite order path + live-safety gate as manual
orders. Imports no other engine's strategy/signal/derivative logic.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.auth import UserContext, get_current_user, require_admin
from app.core.logging import get_logger
from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.engines.sterling_kite_engine.schemas import (
    ActivityResponse, BacktestRequest, BacktestResponse,
    ActivityResponse, BacktestRequest, BacktestResponse, EmergencyActionResponse,
    EngineConfigModel, EngineDetailResponse, EngineOrderRequest, EngineOrderResponse,
    EngineSignalRow, OpenPositionRecord, OpenPositionsResponse, SetupChart, SignalsResponse,
    EngineSignalRow, OpenPositionRecord, OpenPositionsResponse, ReadinessResponse, SetupChart, SignalsResponse,
)
from app.services.exchanges.kite import accounts as kite_accounts
from app.services.exchanges.kite.errors import KiteError
from app.services.kite_engine import positions as kite_positions, service, state
from app.services.kite_engine.detail import build_detail
from app.services.kite_engine.expiry_calendar import build_expiry_calendar
from app.services.kite_engine.market_hours import is_market_open
from app.services.kite_engine.scanner import build_setup_chart, scanner
from app.services.kite_engine.stock_registry import CURATED_STOCK_NAMES
from app.services.kite_engine.universe import load_cfg as load_universe_config

log = get_logger(__name__)
router = APIRouter(prefix="/kite/engine", tags=["kite-engine"])
_IST = timezone(timedelta(hours=5, minutes=30))


def _ts_cfg(c: EngineConfigModel) -> SterlingKiteEngineConfig:
    return SterlingKiteEngineConfig(
        trail_target=c.trail_target,
        exit_mode=c.exit_mode,
        # Must mirror ``service._ts_cfg``: the setup chart marks entries with this
        # config, and a gate that differs from the scanner's draws a different trade.
        allow_short=getattr(c, 'allow_short', False),
        exit_aligned_trail=getattr(c, 'exit_aligned_trail', False),
        price_stop_exit=getattr(c, 'price_stop_exit', True),
        max_contract_staleness_bars=getattr(c, 'max_contract_staleness_bars', 0),
        time_stop_bars=getattr(c, 'time_stop_bars', 0),
        adx_min=getattr(c, 'adx_min', None),
        atr_pct_min=getattr(c, 'atr_pct_min', None),
    )


async def _client(user: UserContext):
    acct = kite_accounts.get_active(user.user_id)
    if not acct:
        raise HTTPException(409, "No active Kite account — add credentials and log in first.")
    return await kite_accounts.acquire_client(acct)   # warm, cached (no per-call close)


def _signal_row_key(row: EngineSignalRow) -> tuple:
    leg = row.legs[0].option_symbol if row.legs else ""
    return (
        row.source or "spot",
        getattr(row, "horizon_mode", "swing"),
        row.underlying,
        row.token,
        row.direction,
        row.option_type,
        row.timestamp_ms,
        leg,
    )


def _merge_signal_rows(base_rows: list[EngineSignalRow], navigator_rows: list[EngineSignalRow]) -> list[EngineSignalRow]:
    merged: dict[tuple, EngineSignalRow] = {}
    for row in [*base_rows, *navigator_rows]:
        key = _signal_row_key(row)
        existing = merged.get(key)
        if existing is None:
            merged[key] = row
            continue
        row_rank = (1 if row.is_fresh else 0, 1 if row.is_active else 0, row.timestamp_ms)
        existing_rank = (1 if existing.is_fresh else 0, 1 if existing.is_active else 0, existing.timestamp_ms)
        if row_rank >= existing_rank:
            merged[key] = row
    return sorted(merged.values(), key=lambda r: (r.is_fresh or r.is_active, r.timestamp_ms), reverse=True)


def _today_signal_rows(rows: list[EngineSignalRow]) -> list[EngineSignalRow]:
    """Restrict the first board read to today's IST signals and still-active rows.

    Only the response is filtered. Scanner state, journal history, open position
    management and trade-admission evidence remain untouched. Bad dates cannot
    be promoted into a fresh signal on a clock parsing guess.
    """
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    active: list[EngineSignalRow] = []
    for row in rows:
        if row.is_active:
            active.append(row)
            continue
        try:
            stamp = float(row.timestamp_ms)
            day = datetime.fromtimestamp(
                stamp / 1000, timezone(timedelta(hours=5, minutes=30))
            ).date()
        except (ValueError, TypeError, OverflowError, OSError):
            continue
        if day == today:
            active.append(row)
    return active


def _signals_response(uid: str, *, today_only: bool = False) -> SignalsResponse:
    from app.services.simulation import simulation_runner

    cfg = state.get_config(uid)
    us = scanner.snapshot(uid)
    st = state.status(uid)
    live_rows = list(us.rows if cfg.engine_enabled else [])
    if cfg.engine_enabled:
        # Other modes' signals, view-only, so the board can filter by mode (service.PREVIEW_MODES).
        live_rows += service.preview_rows(uid, cfg.horizon_mode)
    generated_ms = us.generated_ms if cfg.engine_enabled else 0
    scanning = bool(us.scanning and cfg.engine_enabled)
    scanning_label = us.scanning_label if scanning else ""
    next_scan_ms = st.next_scan_ms if cfg.engine_enabled else 0
    auto_scan = service.is_auto_running()

    try:
        from app.services.navigator import config_store as navigator_config_store
        from app.services.navigator import runtime as navigator_runtime

        nav_record = navigator_config_store.get(uid, default_underlyings=cfg.scan_indices)
        if nav_record.config.enabled:
            nav_snap = navigator_runtime.snapshot(uid)
            nav_status = navigator_runtime.status(uid)
            live_rows = _merge_signal_rows(live_rows, list(nav_snap.rows))
            generated_ms = max(generated_ms, nav_snap.generated_ms)
            if nav_status.scanning:
                scanning = True
                scanning_label = nav_status.scanning_label
            if nav_status.next_scan_ms and (next_scan_ms == 0 or nav_status.next_scan_ms < next_scan_ms):
                next_scan_ms = nav_status.next_scan_ms
            auto_scan = auto_scan or navigator_runtime.is_auto_running()
    except Exception as exc:  # noqa: BLE001
        log.debug("Navigator rows unavailable for shared signal response user=%s: %s", uid, exc)

    if simulation_runner.has_session_view and getattr(simulation_runner, '_uid', None) == uid:
        # Replay rows belong to this session; live rows would mix clocks and authority.
        sim_res = simulation_runner.get_kite_signals_response()
        try:
            from app.engines.sterling_kite_engine.schemas import EngineSignalRow as SchemaRow
            sim_rows = [SchemaRow(**r) if isinstance(r, dict) else r for r in sim_res.get("rows", [])]
        except Exception:  # noqa: BLE001
            sim_rows = []
        merged_rows = sim_rows
        replay_live = simulation_runner.is_replay_live
        return SignalsResponse(
            generated_ms=sim_res.get("generated_ms", generated_ms),
            scanning=False,
            # A finished session held for review is not a running replay, and it
            # is certainly not an open market. Reporting `market_open=True` for
            # it is what let a replay from hours ago keep the live board looking
            # live; `feed_mode` lets the client label the table instead of
            # guessing from the rows.
            scanning_label="SIMULATION_REPLAY" if replay_live else "SIMULATION_REVIEW",
            rows=merged_rows,
            next_scan_ms=0,
            auto_scan=False,
            market_open=replay_live,
            feed_mode="replay" if replay_live else "replay_review",
            replay_live=replay_live,
        )

    try:
        # Mark which contract automatic entry would buy (QA H2). Display only.
        live_rows = service.annotate_algo_picks(live_rows, state.get_effective_config(uid))
    except Exception as exc:  # noqa: BLE001 - annotation must never blank the board
        log.debug("algo-pick annotation failed user=%s: %s", uid, exc)
    try:
        # Why ALGO did / did not take each signal (audit UI-ST-03-1). Display only.
        from app.services.kite_engine import entry_decisions
        live_rows = entry_decisions.annotate(
            uid, live_rows,
            auto_armed=service.supertrend_auto_entry_armed(state.get_effective_config(uid)))
    except Exception as exc:  # noqa: BLE001 - annotation must never blank the board
        log.debug("entry-decision annotation failed user=%s: %s", uid, exc)
    return SignalsResponse(
        generated_ms=generated_ms,
        scanning=scanning,
        scanning_label=scanning_label,
        rows=_today_signal_rows(live_rows) if today_only else live_rows,
        next_scan_ms=next_scan_ms,
        auto_scan=auto_scan,
        market_open=is_market_open(),
    )


@router.get("/config")
async def get_config(user: UserContext = Depends(get_current_user)) -> EngineConfigModel:
    return state.get_config(user.user_id)


def _gate_autoexec(uid: str, was_on: bool, now_on: bool, force: bool) -> None:
    """Refuse to switch auto-execute ON while the engine cannot account for what it is
    already carrying.

    Turning this on tells an unattended process to open new real-money positions. Doing
    that on top of holdings with no stop, entries whose fill we never confirmed, or a red
    counter that stopped updating is how one unguarded position becomes several. Turning
    it OFF is never gated. The legacy `force` parameter is accepted for API
    compatibility but cannot bypass unresolved exposure or protection.
    """
    reasons = service.autoexec_enable_blockers(uid, was_on=was_on, now_on=now_on)
    if reasons:
        raise HTTPException(409, {
            "error": "auto_execute_blocked",
            "message": "Auto-execute was not enabled — resolve these conditions first.",
            "reasons": reasons,
        })


def _gate_arming(uid: str, current: EngineConfigModel, new: EngineConfigModel, force: bool) -> None:
    """Gate both ways this config can arm SuperTrend real-money entries.

    The master ``auto_execute`` off->on, and SuperTrend's own
    ``supertrend_auto_execute`` off->on while the master is (or becomes) on: the
    second used to skip the readiness check entirely (audit UI-ST-01-1).
    """
    _gate_autoexec(uid, bool(current.auto_execute), bool(new.auto_execute), force)
    _gate_autoexec(uid,
                   bool(current.auto_execute and current.supertrend_auto_execute),
                   bool(new.auto_execute and new.supertrend_auto_execute), force)


def _gate_risk_infra(user: UserContext, was_on: bool, now_on: bool) -> None:
    """Turning off the drawdown breaker and correlation sizing is an administrator
    decision, like loosening the daily-loss limit. Turning it on stays open."""
    if not (was_on and not now_on):
        return
    if user.role != "admin":
        raise HTTPException(403, "Administrator privileges required to turn off portfolio "
                                 "risk guards (wire_risk_infra)")
    log.warning("wire_risk_infra turned OFF for %s by %s", user.user_id, user.username)


@router.post("/config")
async def set_config(body: EngineConfigModel,
                     force: bool = False,
                     user: UserContext = Depends(get_current_user)) -> EngineConfigModel:
    current, raw = state.config_for_mutation(user.user_id)
    _gate_arming(user.user_id, current, body, force)
    _gate_risk_infra(user, bool(current.wire_risk_infra), bool(body.wire_risk_infra))
    return state.set_config(user.user_id, body, expected_raw=raw)


@router.patch("/config")
async def patch_config(body: dict,
                       force: bool = False,
                       user: UserContext = Depends(get_current_user)) -> EngineConfigModel:
    """Merge only the supplied fields into the stored config.

    ``POST /config`` replaces the whole model, so every UI write had to be a
    read-modify-write off a cached copy: change one toggle and the client
    re-sends its idea of all 38 fields. If anything had moved in between — a
    second browser tab, another surface in the same tab, a server-side
    normalisation — those fields were silently reverted to the stale snapshot,
    with no error and nothing on screen to show it. These are real-money
    settings; a stop mode that quietly reverts is not an acceptable failure.

    A partial write cannot revert a field it does not mention. Unknown keys are
    rejected rather than ignored, so a typo in a client fails loudly instead of
    silently not taking effect.
    """
    unknown = sorted(set(body) - set(EngineConfigModel.model_fields))
    if unknown:
        raise HTTPException(422, f"Unknown engine config field(s): {', '.join(unknown)}")
    current, raw = state.config_for_mutation(user.user_id)
    merged = EngineConfigModel(**{**current.model_dump(), **body})
    _gate_arming(user.user_id, current, merged, force)
    _gate_risk_infra(user, bool(current.wire_risk_infra), bool(merged.wire_risk_infra))
    # Re-validate through the model so field validators still run on the merged
    # result (scan_expiries_stocks is forced to monthly, target_delta is bounded).
    return state.set_config(user.user_id, merged, expected_raw=raw)


@router.post("/config/reset")
async def reset_config(user: UserContext = Depends(get_current_user)) -> EngineConfigModel:
    current, raw = state.config_for_mutation(user.user_id)
    reset = EngineConfigModel()
    _gate_arming(user.user_id, current, reset, False)
    _gate_risk_infra(user, bool(current.wire_risk_infra), bool(reset.wire_risk_infra))
    return state.set_config(user.user_id, reset, expected_raw=raw)


@router.post("/config/production")
async def apply_production_config(user: UserContext = Depends(get_current_user)) -> EngineConfigModel:
    """Apply the disclosed preset overlay without resetting or arming the strategy."""
    return state.apply_production_preset(user.user_id)


@router.get("/risk/drawdown-breaker")
async def get_drawdown_breaker(user: UserContext = Depends(get_current_user)) -> dict:
    """The persisted portfolio drawdown breaker: peak equity, last state, thresholds."""
    cfg = state.get_config(user.user_id)
    return {"enabled": bool(cfg.wire_risk_infra), **state.drawdown_status(user.user_id)}


class DrawdownResetRequest(BaseModel):
    equity_inr: float
    reason: str


@router.post("/risk/drawdown-breaker/reset")
async def reset_drawdown_breaker(body: DrawdownResetRequest,
                                 user: UserContext = Depends(get_current_user)) -> dict:
    """Re-seed the breaker peak at the given equity (administrator only).

    The peak is persisted, so a HALT survives restarts and only clears when equity
    recovers. A payout or a deliberate restart of the drawdown budget needs this.
    """
    if user.role != "admin":
        raise HTTPException(403, "Administrator privileges required to reset the drawdown breaker")
    reason = (body.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(400, "A reason is required to reset the drawdown breaker")
    # A typed-in equity value is not evidence of the broker's current account
    # state. Reconcile it against a fresh bound Kite read before clearing a HALT.
    try:
        client = await _client(user)
        observed_equity, source = await service.account_equity_inr(
            client, user.user_id, strict=True
        )
    except Exception as exc:  # noqa: BLE001 - refuse reset when broker cannot be read
        raise HTTPException(503, "Cannot verify broker equity for breaker reset") from exc
    if observed_equity is None or not isinstance(observed_equity, (int, float)):
        raise HTTPException(503, "Broker equity unavailable; breaker reset refused")
    from math import isfinite
    if not isfinite(float(observed_equity)) or float(observed_equity) <= 0:
        raise HTTPException(409, "Broker equity is not positive; breaker reset refused")
    if not isfinite(body.equity_inr) or body.equity_inr <= 0:
        raise HTTPException(422, "equity_inr must be positive")
    if abs(float(observed_equity) - body.equity_inr) > max(1.0, float(observed_equity) * 0.001):
        raise HTTPException(
            409,
            "Requested equity differs from the bound Kite account; breaker reset refused",
        )
    try:
        rec = state.reset_drawdown_breaker(user.user_id, float(observed_equity))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except state.BreakerStorageError as exc:
        raise HTTPException(503, "Drawdown breaker could not be saved; reset refused") from exc
    log.warning("Drawdown breaker reset for %s by %s at ₹%.0f: %s",
                user.user_id, user.username, body.equity_inr, reason)
    return {"enabled": bool(state.get_config(user.user_id).wire_risk_infra), **rec}


@router.get("/readiness")
async def live_readiness(user: UserContext = Depends(get_current_user)) -> ReadinessResponse:
    """Pre-flight diagnostic for live production trading."""
    client = None
    acct = kite_accounts.get_active(user.user_id)
    if acct:
        try:
            client = await kite_accounts.acquire_client(acct)
        except Exception:
            client = None
    report = await service.check_live_readiness(client, user.user_id)
    return ReadinessResponse(**report)


@router.post("/emergency-square-off")
async def emergency_square_off(user: UserContext = Depends(get_current_user)) -> EmergencyActionResponse:
    """Emergency manual square-off for all open/pending positions in this engine."""
    client = await _client(user)
    res = await service.emergency_square_off_all(client, user.user_id)
    return EmergencyActionResponse(**res)


@router.post("/emergency-halt")
async def emergency_halt_all(user: UserContext = Depends(get_current_user)) -> EmergencyActionResponse:
    """Engage global kill switch, turn off auto-execute, and square off all open positions."""
    client = await _client(user)
    res = await service.emergency_halt(client, user.user_id)
    return EmergencyActionResponse(
        status=res["status"],
        message=res["message"],
        positions_count=res["square_off"]["positions_count"],
        squared_off=res["square_off"]["squared_off"],
        submitted_awaiting_fill=res["square_off"].get("submitted_awaiting_fill", 0),
        failed=res["square_off"]["failed"],
        details=res["square_off"]["details"],
    )


@router.get("/expiry-calendar")
async def expiry_calendar(user: UserContext = Depends(get_current_user)) -> dict:
    """Return exact option expiries listed by Kite for every supported underlying.

    The response is display metadata for the expiry selector. Dates are copied from
    the cached NFO/BFO instrument dumps and classified with the same month-end rule
    as the production strike resolver; no weekday or holiday date is calculated.
    """
    client = await _client(user)
    try:
        nfo_rows, bfo_rows = await asyncio.gather(
            client.search_instruments("", "NFO", limit=1_000_000),
            client.search_instruments("", "BFO", limit=1_000_000),
        )
    except KiteError as exc:
        log.warning("Kite instrument fetch failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Kite instrument fetch failed") from None

    universe_config = load_universe_config()
    return build_expiry_calendar(
        nfo_rows=nfo_rows,
        bfo_rows=bfo_rows,
        index_definitions=universe_config.get("indices", []),
        stock_names=CURATED_STOCK_NAMES,
        today=datetime.now(_IST).date(),
    )


@router.post("/backtest")
async def backtest(body: BacktestRequest,
                   user: UserContext = Depends(get_current_user)) -> BacktestResponse:
    """Honest options backtest (workstream H). data_mode synthetic | real | both:
    synthetic replays the signal on real underlying history with BS-modeled premium
    (full history, modeled price); real replays an actual live-contract premium
    series (true price, short lookback); both runs each + reports BS-vs-real drift.
    Read-only: no orders, no live-safety gate."""
    from app.services.kite_engine import backtest_service
    client = await _client(user)
    try:
        result = await backtest_service.run_backtest(client, body)
    except KiteError as exc:
        log.warning("Kite backtest data fetch failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Kite data fetch failed") from None
    return BacktestResponse(**result)


@router.get("/signals")
async def signals(
    today_only: bool = False,
    user: UserContext = Depends(get_current_user),
) -> SignalsResponse:
    return _signals_response(user.user_id, today_only=today_only)


@router.get("/activity")
async def activity(limit: int = 2000,
                   user: UserContext = Depends(get_current_user)) -> ActivityResponse:
    uid = user.user_id
    st = state.status(uid)
    us = scanner.snapshot(uid)
    return ActivityResponse(
        events=state.activity(uid, limit), scanning=st.scanning, auto_scan=service.is_auto_running(),
        last_scan_ms=st.last_scan_ms, next_scan_ms=st.next_scan_ms, signal_count=st.signal_count,
        scanning_label=us.scanning_label if us.scanning else "",
        market_open=is_market_open(),
    )


@router.get("/server-logs")
async def server_logs(limit: int = 300,
                      user: UserContext = Depends(require_admin)) -> dict:
    """Recent backend server logs (in-memory ring buffer) for the Sterling Kite Terminal.
    Lets the UI interleave real server logs with engine activity. Read-only."""
    from app.core.logging import recent_logs
    return {"logs": recent_logs(limit)}


@router.post("/scan")
async def run_scan(user: UserContext = Depends(get_current_user)) -> SignalsResponse:
    """Manual scan trigger (the background loop also scans automatically)."""
    uid = user.user_id
    client = await _client(user)
    await service.scan_user(client, uid)
    return _signals_response(uid)


@router.post("/scan/cancel")
async def cancel_scan(user: UserContext = Depends(get_current_user)) -> SignalsResponse:
    """Force-stop a running scan. Returns the current snapshot after cancellation."""
    uid = user.user_id
    cancelled = scanner.cancel(uid)
    if cancelled:
        state.log(uid, "info", "Scan cancelled by user.")
        state.set_scanning(uid, False)
        state.set_cooldown(uid)
    return _signals_response(uid)


@router.get("/setup/{token}")
async def setup(token: int, underlying: str = "",
                user: UserContext = Depends(get_current_user)) -> SetupChart:
    client = await _client(user)
    return await build_setup_chart(client, token, underlying, _ts_cfg(state.get_config(user.user_id)))


@router.post("/order")
async def place_order(body: EngineOrderRequest,
                     user: UserContext = Depends(get_current_user)) -> EngineOrderResponse:
    """Place a manual BUY/SELL from the detail panel — same live-safety gate as the
    standard order path, but logged to the engine terminal with full error surfacing."""
    res = await service.place_manual_order(
        user.user_id, body.option_symbol, body.side, body.quantity, body.exchange)
    if res["status"] == "blocked":
        raise HTTPException(423, detail={"reason": res.get("reason"), "code": res.get("code")})
    if res["status"] == "error":
        raise HTTPException(502, detail=res.get("message", "Order failed"))
    return EngineOrderResponse(
        order_id=res.get("order_id", ""), status=res["status"],
        message=res.get("message", ""),
        # A BUY that could not be armed is still status "ok" (the order is live), so
        # these two are the only way the board learns the position has no stop.
        protected=bool(res.get("protected", True)),
        protection=str(res.get("protection", "") or ""))


@router.get("/detail/{token}")
async def detail(
    token: int, timestamp_ms: int = 0, source: str = "",
    user: UserContext = Depends(get_current_user),
) -> EngineDetailResponse:
    """Trigger context + live underlying price + per-leg quote/depth/greeks for a
    ready signal (BUY/SELL are placed via the standard /kite/orders endpoint).

    `source` is the clicked row's own scan source. A Navigator origination shares
    its underlying's token with every SuperTrend row for that instrument, so
    without it the two are indistinguishable here and the wrong plan can answer."""
    client = await _client(user)
    d = await build_detail(client, user.user_id, token, timestamp_ms, source=source or None)
    if d is None:
        raise HTTPException(404, "No ready signal for that instrument in the latest scan.")
    return d


def _position_record(p) -> OpenPositionRecord:
    """One registry position as the API states it (shared by list and delete)."""
    from app.engines.common.exit_counter import get_exit_threshold
    em = getattr(p, 'exit_mode', 'one_red')
    return OpenPositionRecord(
        symbol=p.symbol, exchange=p.exchange, token=p.token,
        qty=p.qty, lot_size=p.lot_size,
        entry_premium=p.entry_premium, fill_price=p.fill_price,
        stop_premium=p.stop_premium,
        initial_stop_premium=float(getattr(p, 'initial_stop_premium', 0.0) or 0.0),
        status=p.status,
        direction=p.direction, vehicle=p.vehicle, underlying=p.underlying,
        opened_ms=p.opened_ms, exit_reason=p.exit_reason, order_id=p.order_id,
        exit_pending=bool(p.exit_order_id) and p.status in (kite_positions.OPEN, kite_positions.PENDING),
        pnl_reconciliation_required=p.pnl_reconciliation_required,
        exit_mode=em,
        current_red_count=getattr(p, 'current_red_count', 0),
        exit_threshold=get_exit_threshold(em),
    )


@router.get("/open-positions")
async def open_positions(user: UserContext = Depends(get_current_user)) -> OpenPositionsResponse:
    """Return the engine's currently tracked open positions including vehicle/direction labels."""
    return OpenPositionsResponse(
        positions=[_position_record(p) for p in kite_positions.open_positions(user.user_id)])


@router.delete("/open-positions/{symbol}")
async def close_position(symbol: str, user: UserContext = Depends(get_current_user)) -> OpenPositionsResponse:
    """Manually close (mark-closed) a tracked position without placing a broker order.
    Cancels any live broker GTT stop before closing, so it can't fire after removal.
    Use when an order was filled outside the engine or to clean up stale entries."""
    uid = user.user_id
    p = kite_positions.get(uid, symbol)
    if p is not None and p.status in (kite_positions.OPEN, kite_positions.PENDING):
        client = await _client(user)
        # A stale PENDING row cannot be resolved by closed-position reconciliation:
        # that path intentionally inspects OPEN holdings only. Recover the exact
        # entry order first (fill/reject/cancel), then reconcile any confirmed holding
        # against the broker before allowing the local row to disappear.
        await service._reconcile_pending_positions(client, uid)
        await service._reconcile_closed_positions(client, uid)
        p = kite_positions.get(uid, symbol)
        if p is not None and p.status in (kite_positions.OPEN, kite_positions.PENDING):
            raise HTTPException(status_code=409, detail="Broker position is not confirmed flat; use an exit order.")
    return OpenPositionsResponse(
        positions=[_position_record(p) for p in kite_positions.open_positions(uid)])


class PnlAcknowledgeRequest(BaseModel):
    #: What was checked, e.g. "compared with the Kite tradebook, realized P&L 450".
    note: str


@router.post("/open-positions/{symbol}/acknowledge-pnl")
async def acknowledge_pnl_reconciliation(
    symbol: str, body: PnlAcknowledgeRequest, user: UserContext = Depends(get_current_user),
) -> dict:
    """Clear a position's realized-P&L reconciliation flag after an operator checked it.

    The flag stops unattended entries. An administrator who compared the position with
    the broker's tradebook records that here, with a note, and entries may resume.
    """
    if user.role != "admin":
        raise HTTPException(403, "Administrator privileges required to acknowledge a P&L reconciliation.")
    note = (body.note or "").strip()
    if len(note) < 3:
        raise HTTPException(400, "A note saying what was checked is required.")
    actor = (user.username or user.user_id or "").strip() or "unknown"
    try:
        return service.acknowledge_pnl_reconciliation(user.user_id, symbol, actor=actor, note=note)
    except KeyError as exc:
        raise HTTPException(404, f"No tracked position {symbol}.") from exc


@router.get("/stock-registry")
async def stock_registry() -> list[dict]:
    """Return the curated stock registry with liquidity / volatility metadata,
    plus a separate optional-stocks group for the '+' picker."""
    from app.services.kite_engine.stock_registry import OPTIONAL_STOCKS, STOCKS_BY_LIQUIDITY
    groups = [
        {"liquidity": liq, "stocks": [e.to_dict() for e in entries]}
        for liq in ["Very High", "High", "Good"]
        if liq in STOCKS_BY_LIQUIDITY
        for entries in [STOCKS_BY_LIQUIDITY[liq]]
    ]
    groups.append({"liquidity": "optional", "stocks": [e.to_dict() for e in OPTIONAL_STOCKS]})
    return groups
