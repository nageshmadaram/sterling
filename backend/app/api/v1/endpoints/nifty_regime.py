"""Authenticated read-only Nifty 50 Options Regime Strategy API.

Exposes the 30 Dec 2026 baseline, 20-concept field guide, Black-76 pricing /
Greeks calculator, 4 regime playbooks, and ``STERLING_SIGNAL/v1`` JSON payload.

Strictly read-only research surface: never accesses brokers, never writes to the
database, and never submits or authorizes orders.
"""
from __future__ import annotations

from datetime import datetime
import logging
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.core.auth import UserContext, get_current_user
from app.engines.nifty_regime import (
    black76_snapshot,
    build_signals_feed,
    build_sterling_signal,
    evaluate_all_playbooks,
    get_baseline_snapshot,
    get_field_guide,
    put_call_parity_check,
    resolve_inputs,
)

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
router = APIRouter(prefix="/nifty-regime", tags=["nifty-regime"])

_NO_STORE = "no-store, private"


class PriceRequest(BaseModel):
    forward: float = Field(..., gt=0, le=1e8, description="Expiry-matched Nifty forward price")
    strike: float = Field(..., gt=0, le=1e8, description="Option strike price")
    dte: float = Field(..., gt=0, le=3650, description="Calendar days to expiry")
    side: Literal["CE", "PE"] = "CE"
    sigma: Optional[float] = Field(None, gt=0, le=5.0, description="Annualized IV decimal (e.g. 0.118)")
    market_price: Optional[float] = Field(None, gt=0, le=1e8, description="Observed option price for IV solve")
    risk_free_rate: float = Field(0.0611, ge=-0.25, le=0.50, description="Continuously compounded rate (PDF baseline: 6.11%)")
    counterpart_price: Optional[float] = Field(
        None,
        ge=0,
        le=1e8,
        description="Opposite side (PE if CE, CE if PE) price for put-call parity check",
    )


@router.get("/baseline")
async def baseline(
    response: Response,
    _user: UserContext = Depends(get_current_user),
):
    """Return the 30 Dec 2026 Nifty 50 baseline snapshot and modeled chain."""
    response.headers["Cache-Control"] = _NO_STORE
    return get_baseline_snapshot()


@router.get("/field-guide")
async def field_guide(
    response: Response,
    category: Optional[str] = Query(None, max_length=64),
    q: Optional[str] = Query(None, max_length=120),
    _user: UserContext = Depends(get_current_user),
):
    """Return the 20-concept field guide (filterable by category and keyword)."""
    response.headers["Cache-Control"] = _NO_STORE
    return get_field_guide(category=category, query=q)


@router.get("/playbooks")
async def playbooks(
    response: Response,
    spot: Optional[float] = Query(None, gt=0, le=1e6),
    forward: Optional[float] = Query(None, gt=0, le=1e6),
    dte: Optional[float] = Query(None, ge=0.25, le=365),
    atm_iv: Optional[float] = Query(None, ge=0.03, le=2.0),
    vix: Optional[float] = Query(None, ge=3.0, le=150.0),
    rv20: Optional[float] = Query(None, ge=0.01, le=2.0),
    iv_rank: Optional[float] = Query(None, ge=0.0, le=100.0),
    pcr_oi: Optional[float] = Query(None, ge=0.1, le=5.0),
    skew_25d_pts: Optional[float] = Query(None, ge=-15.0, le=30.0),
    term_spread_pts: Optional[float] = Query(None, ge=-20.0, le=20.0),
    gex_regime: Optional[Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]] = Query(None),
    risk_free_rate: Optional[float] = Query(None, ge=-0.25, le=0.50),
    lots: Optional[int] = Query(None, ge=1, le=100),
    bias: Optional[Literal["BULLISH", "NEUTRAL", "BEARISH"]] = Query(None),
    _user: UserContext = Depends(get_current_user),
):
    """Evaluate all 4 regime playbooks against the baseline or scenario overrides."""
    response.headers["Cache-Control"] = _NO_STORE
    try:
        inputs = resolve_inputs(
            spot=spot,
            forward=forward,
            dte=dte,
            atm_iv=atm_iv,
            vix=vix,
            rv20=rv20,
            iv_rank=iv_rank,
            pcr_oi=pcr_oi,
            skew_25d_pts=skew_25d_pts,
            term_spread_pts=term_spread_pts,
            gex_regime=gex_regime,
            risk_free_rate=risk_free_rate,
            lots=lots,
            bias=bias,
        )
        return {
            "baseline_date": inputs.as_of_date,
            "lot_size": inputs.lot_size,
            "lots": inputs.lots,
            "playbooks": evaluate_all_playbooks(inputs),
            "read_only": True,
            "live_execution": False,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/signal")
async def signal(
    response: Response,
    playbook_id: Optional[str] = Query(None, max_length=40),
    spot: Optional[float] = Query(None, gt=0, le=1e6),
    forward: Optional[float] = Query(None, gt=0, le=1e6),
    dte: Optional[float] = Query(None, ge=0.25, le=365),
    atm_iv: Optional[float] = Query(None, ge=0.03, le=2.0),
    vix: Optional[float] = Query(None, ge=3.0, le=150.0),
    rv20: Optional[float] = Query(None, ge=0.01, le=2.0),
    iv_rank: Optional[float] = Query(None, ge=0.0, le=100.0),
    iv_percentile: Optional[float] = Query(None, ge=0.0, le=100.0),
    pcr_oi: Optional[float] = Query(None, ge=0.1, le=5.0),
    pcr_volume: Optional[float] = Query(None, ge=0.1, le=5.0),
    skew_25d_pts: Optional[float] = Query(None, ge=-15.0, le=30.0),
    term_spread_pts: Optional[float] = Query(None, ge=-20.0, le=20.0),
    gex_regime: Optional[Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]] = Query(None),
    risk_free_rate: Optional[float] = Query(None, ge=-0.25, le=0.50),
    lots: Optional[int] = Query(None, ge=1, le=100),
    bias: Optional[Literal["BULLISH", "NEUTRAL", "BEARISH"]] = Query(None),
    _user: UserContext = Depends(get_current_user),
):
    """Emit the deterministic read-only ``STERLING_SIGNAL/v1`` JSON payload."""
    response.headers["Cache-Control"] = _NO_STORE
    try:
        return build_sterling_signal(
            playbook_id=playbook_id,
            spot=spot,
            forward=forward,
            dte=dte,
            atm_iv=atm_iv,
            vix=vix,
            rv20=rv20,
            iv_rank=iv_rank,
            iv_percentile=iv_percentile,
            pcr_oi=pcr_oi,
            pcr_volume=pcr_volume,
            skew_25d_pts=skew_25d_pts,
            term_spread_pts=term_spread_pts,
            gex_regime=gex_regime,
            risk_free_rate=risk_free_rate,
            lots=lots,
            bias=bias,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/price")
async def price_option(
    body: PriceRequest,
    response: Response,
    _user: UserContext = Depends(get_current_user),
):
    """Stateless Black-76 pricer, IV solver, Greeks, and optional parity check."""
    response.headers["Cache-Control"] = _NO_STORE
    try:
        valuation = black76_snapshot(
            forward=body.forward,
            strike=body.strike,
            dte=body.dte,
            sigma=body.sigma,
            market_price=body.market_price,
            risk_free_rate=body.risk_free_rate,
            side=body.side,
        )
        parity = None
        if body.counterpart_price is not None:
            call_px = float(valuation["price"]) if body.side == "CE" else body.counterpart_price
            put_px = body.counterpart_price if body.side == "CE" else float(valuation["price"])
            parity = put_call_parity_check(
                call_price=call_px,
                put_price=put_px,
                forward=body.forward,
                strike=body.strike,
                dte=body.dte,
                risk_free_rate=body.risk_free_rate,
            )
        return {**valuation, "parity_check": parity}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/signals")
async def signals_table(
    response: Response,
    session_date: Optional[str] = Query(None, max_length=16),
    scope: Optional[Literal["all", "indices", "stocks"]] = Query(None),
    account_id: Optional[str] = Query(None, max_length=128),
    force: bool = Query(False),
    include_archive: bool = Query(False),
    user: UserContext = Depends(get_current_user),
):
    """Universal option-buying signals across NSE indices and liquid F&O stocks.

    Always responds immediately (<20ms) from a strictly tenant-isolated store/cache
    and kicks off a paced background Kite scan when stale or ``force=true``.
    Never silently substitutes the August 2026 sample archive unless
    ``include_archive=true`` is explicitly requested. Never places orders.
    """
    from app.engines.nifty_regime.universal_scanner import (
        ensure_background_scan,
        is_market_open_ist,
    )

    response.headers["Cache-Control"] = _NO_STORE
    now = datetime.now(IST)
    market_open = is_market_open_ist(now)
    live_rows: list[dict[str, Any]] | None = None
    source_label = "live_kite"
    meta: dict[str, Any] = {
        "scan_state": "disconnected",
        "scanned_count": 0,
        "universe_count": 0,
        "total_fno_underlyings": 0,
        "source_note": "Connect Kite to load live option signals.",
    }
    try:
        live_rows, meta = ensure_background_scan(user.user_id, account_id, now, force=force)
        if live_rows:
            source_label = "live_kite"
        elif include_archive:
            source_label = "historical_archive"
        else:
            source_label = str(meta.get("scan_state", "empty"))
    except Exception as exc:  # noqa: BLE001
        log.warning("nifty_regime background scan dispatch failed for user=%s: %s", user.user_id, exc)
        live_rows = None
        source_label = "historical_archive" if include_archive else "error"
        meta["scan_state"] = "error"
        meta["source_note"] = "Could not start Kite scan — tap Retry."
    return build_signals_feed(
        session_date=session_date,
        scope=scope,
        live_signals=live_rows,
        source_label=source_label,
        source_note=None if live_rows else meta.get("source_note"),
        market_open=market_open,
        as_of=now.isoformat(),
        scan_state=str(meta.get("scan_state", "disconnected")),
        scanned_count=int(meta.get("scanned_count", 0)),
        universe_count=int(meta.get("universe_count", 0)),
        total_fno_underlyings=int(meta.get("total_fno_underlyings", 0)),
        include_archive=include_archive,
        regime_context=meta.get("regime_context"),
        gate_stats=meta.get("gate_stats"),
    )
