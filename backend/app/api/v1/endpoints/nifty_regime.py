"""Authenticated read-only Nifty 50 Options Regime Strategy API.

Exposes the 30 Dec 2026 baseline, 20-concept field guide, Black-76 pricing /
Greeks calculator, 4 regime playbooks, and ``STERLING_SIGNAL/v1`` JSON payload.

Strictly read-only research surface: never accesses brokers, never writes to the
database, and never submits or authorizes orders.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta
import logging
import time as _time
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

# Bounded per-tenant cache so repeated tab opens are instant and never hit Kite limits.
_LIVE_CACHE: dict[tuple[str, str, bool], tuple[float, list[dict[str, Any]]]] = {}
_LIVE_CACHE_TTL_S = 90.0
_LIVE_SCAN_TIMEOUT_S = 10.0
_LIVE_LOOKBACK_DAYS = 14
_MAX_OPT_TOKENS_PER_SCAN = 8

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
from app.engines.nifty_regime.signals_feed import (
    ENTRY_END_HHMM,
    ENTRY_START_HHMM,
    MAX_SIGNALS_PER_DAY,
    MIN_COOLDOWN_BARS,
    SL_PCT,
    TGT_PCT,
    _ema_series,
    _evaluate_trade_lifecycle,
    _r2,
)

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


def _is_market_open_ist(now: datetime) -> bool:
    return now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)


def _parse_15m_candles(payload: Any) -> list[dict[str, Any]]:
    rows = payload.get("candles", []) if isinstance(payload, dict) else []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            continue
        ts = datetime.fromisoformat(str(row[0]))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=IST)
        ts = ts.astimezone(IST)
        if not (time(9, 15) <= ts.time() <= time(15, 29)):
            continue
        out.append(
            {
                "date": ts.date().isoformat(),
                "hhmm": ts.strftime("%H:%M"),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
            }
        )
    return out


async def _fetch_live_kite_signals(
    user_id: str,
    account_id: Optional[str],
    now: datetime,
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Best-effort authenticated read-only Kite scan across the last 30 days.

    Never places orders, never accesses another tenant's account, and returns
    ``(None, reason)`` when live data is unavailable so the UI falls back
    transparently to the bundled historical archive.
    """
    from app.services import scanner_reads
    from app.services.exchanges.kite import accounts

    acct = accounts.get_active(user_id)
    if not acct:
        return None, "No active Kite account connected."
    if acct.is_paper:
        return None, "Simulation account — showing sample archive."
    if account_id and str(acct.id) != account_id:
        return None, "Account mismatch — showing sample archive."
    if not acct.connected:
        return None, "Kite session disconnected — sign in again for live signals."

    market_open = _is_market_open_ist(now)
    cache_key = (str(user_id), str(acct.id), market_open)
    cached_entry = _LIVE_CACHE.get(cache_key)
    if cached_entry and (_time.monotonic() - cached_entry[0]) < _LIVE_CACHE_TTL_S:
        return cached_entry[1], None

    client = await accounts.acquire_client(acct)
    spot_token = await client.resolve_token("NIFTY 50", "NSE")
    if not spot_token:
        return None, "Could not resolve NIFTY 50 spot token."

    start_day = (now.date() - timedelta(days=_LIVE_LOOKBACK_DAYS)).isoformat()
    end_ts = now.strftime("%Y-%m-%d %H:%M:%S")
    spot_bars = _parse_15m_candles(
        await scanner_reads.history(client, spot_token, "15minute", f"{start_day} 09:15:00", end_ts)
    )
    if len(spot_bars) < 25:
        return None, "Insufficient recent NIFTY 50 candles from Kite."

    # Prefer Sterling's warm cached NFO master before requesting a fresh CSV download.
    master: list[dict[str, Any]] = []
    try:
        cached = await client._instruments.load("NFO")
        if cached:
            master = cached
    except Exception as exc:  # noqa: BLE001
        log.debug("nifty_regime cached NFO master unavailable: %s", exc)
    if not master:
        master = await client.get_pcr_instrument_master("NFO")

    today_iso = now.date().isoformat()
    nifty_opts = [
        r for r in (master or [])
        if str(r.get("name", "")).upper() == "NIFTY"
        and str(r.get("instrument_type", "")) in ("CE", "PE")
        and str(r.get("expiry", "")) >= today_iso
    ]
    if not nifty_opts:
        return None, "No active NIFTY option contracts in NFO master."
    nearest_expiry = min(str(r["expiry"]) for r in nifty_opts)
    chain_map: dict[tuple[int, str], dict[str, Any]] = {}
    for r in nifty_opts:
        if str(r.get("expiry", "")) == nearest_expiry:
            try:
                chain_map[(int(round(float(r["strike"]))), str(r["instrument_type"]))] = r
            except (TypeError, ValueError, KeyError):
                continue

    closes = [b["close"] for b in spot_bars]
    ema9 = _ema_series(closes, 9)
    ema21 = _ema_series(closes, 21)
    by_day: dict[str, list[int]] = {}
    for idx, b in enumerate(spot_bars):
        by_day.setdefault(b["date"], []).append(idx)

    opt_cache: dict[int, list[dict[str, Any]]] = {}
    opt_fetches = 0
    signals: list[dict[str, Any]] = []

    for day in sorted(by_day.keys(), reverse=True):
        idxs = by_day[day]
        or_bars = [spot_bars[i] for i in idxs if spot_bars[i]["hhmm"] in ("09:15", "09:30")]
        if len(or_bars) < 2:
            continue
        or_high = max(b["high"] for b in or_bars)
        or_low = min(b["low"] for b in or_bars)
        or_range = max(or_high - or_low, 1.0)
        eod_spot = spot_bars[idxs[-1]]["close"]
        is_today = day == today_iso
        taken = 0
        last_pos = -999
        used_sides: set[str] = set()

        for pos, i in enumerate(idxs):
            if taken >= MAX_SIGNALS_PER_DAY or (pos - last_pos) < MIN_COOLDOWN_BARS:
                continue
            bar = spot_bars[i]
            if bar["hhmm"] < ENTRY_START_HHMM or bar["hhmm"] > ENTRY_END_HHMM:
                continue
            prev_bar = spot_bars[i - 1] if i > 0 else bar
            bar_range = bar["high"] - bar["low"]
            avg_range = sum(spot_bars[j]["high"] - spot_bars[j]["low"] for j in range(max(0, i - 6), i)) / max(1, min(6, i))
            if bar_range < 0.55 * avg_range:
                continue

            side: str | None = None
            setup_name = ""
            reason = ""
            concepts = ["01/20", "04/20", "15/20", "20/20"]
            bullish_break = bar["close"] > or_high and ema9[i] > ema21[i] and bar["close"] > bar["open"]
            bearish_break = bar["close"] < or_low and ema9[i] < ema21[i] and bar["close"] < bar["open"]
            prev_bull_ok = prev_bar["close"] <= or_high or "CE" not in used_sides
            prev_bear_ok = prev_bar["close"] >= or_low or "PE" not in used_sides
            if bullish_break and prev_bull_ok and "CE" not in used_sides:
                side = "CE"
                setup_name = "OR Breakout Long"
                reason = f"Closed > OR high ({or_high:.0f}) with EMA9>EMA21 · 2:1 R:R"
                concepts.extend(["10/20", "11/20"])
            elif bearish_break and prev_bear_ok and "PE" not in used_sides:
                side = "PE"
                setup_name = "OR Breakdown Long"
                reason = f"Closed < OR low ({or_low:.0f}) with EMA9<EMA21 · 2:1 R:R"
                concepts.extend(["11/20", "12/20"])
            if side is None:
                continue

            base_strike = int(round(bar["close"] / 50.0) * 50)
            row_meta = None
            for step in (0, -50, 50, -100, 100):
                row_meta = chain_map.get((base_strike + step, side))
                if row_meta:
                    break
            if not row_meta:
                continue
            token = int(row_meta.get("instrument_token", 0))
            if token <= 0:
                continue
            if token not in opt_cache:
                if opt_fetches >= _MAX_OPT_TOKENS_PER_SCAN:
                    continue
                opt_fetches += 1
                try:
                    opt_cache[token] = _parse_15m_candles(
                        await scanner_reads.history(client, token, "15minute", f"{start_day} 09:15:00", end_ts)
                    )
                except Exception as exc:  # noqa: BLE001
                    log.debug("nifty_regime option history failed for %s: %s", token, exc)
                    opt_cache[token] = []
            day_opt = [ob for ob in opt_cache[token] if ob["date"] == day]
            entry_bar = next((ob for ob in day_opt if ob["hhmm"] == bar["hhmm"]), None)
            if not entry_bar or entry_bar["close"] <= 5.0:
                continue

            entry_px = _r2(entry_bar["close"])
            sl_px = _r2(entry_px * (1.0 - SL_PCT))
            tgt_px = _r2(entry_px * (1.0 + TGT_PCT))
            lot_size = int(row_meta.get("lot_size") or 65)
            strike = int(round(float(row_meta["strike"])))
            life = _evaluate_trade_lifecycle(day_opt, bar["hhmm"], entry_px, sl_px, tgt_px, is_live_session=is_today and market_open)
            cur_px = float(life["current_price"])
            pts_diff = _r2(cur_px - entry_px)
            pts_pct = _r2((pts_diff / entry_px) * 100.0)

            signals.append(
                {
                    "id": f"kite-{day}-{bar['hhmm'].replace(':', '')}-{row_meta['tradingsymbol']}",
                    "session_date": day,
                    "signal_time": f"{bar['hhmm']} IST",
                    "symbol": str(row_meta["tradingsymbol"]),
                    "display_contract": f"NIFTY {strike} {side}",
                    "underlying": "NIFTY 50",
                    "strike": strike,
                    "side": side,
                    "action": "BUY",
                    "expiry": nearest_expiry,
                    "lot_size": lot_size,
                    "entry_price": entry_px,
                    "current_price": cur_px,
                    "points_diff": pts_diff,
                    "points_pct": pts_pct,
                    "pnl_per_lot_inr": _r2(pts_diff * lot_size),
                    "stop_loss": sl_px,
                    "target": tgt_px,
                    "exit_price": life["exit_price"],
                    "exit_time": f"{life['exit_time']} IST" if life["exit_time"] else None,
                    "status": life["status"],
                    "spot_at_entry": _r2(bar["close"]),
                    "spot_current": _r2(eod_spot),
                    "feasibility_score": min(92, max(62, int(round(68 + (bar_range / max(or_range, 1.0)) * 22)))),
                    "setup_name": setup_name,
                    "pdf_concepts": concepts,
                    "reason": reason,
                    "data_source": "live_kite",
                    "historical": not (is_today and life["status"] == "ACTIVE"),
                    "order_eligible": bool(is_today and market_open and life["status"] == "ACTIVE"),
                }
            )
            taken += 1
            last_pos = pos
            used_sides.add(side)

    if not signals:
        return None, f"No matching setups found in the last {_LIVE_LOOKBACK_DAYS} days on Kite."
    _LIVE_CACHE[cache_key] = (_time.monotonic(), signals)
    return signals, None


@router.get("/signals")
async def signals_table(
    response: Response,
    session_date: Optional[str] = Query(None, max_length=16),
    account_id: Optional[str] = Query(None, max_length=128),
    user: UserContext = Depends(get_current_user),
):
    """Feasible Nifty 50 option-buying signals with multi-day history.

    Scans the caller's connected real Kite account read-only under a strict
    server-side deadline (strictly tenant-isolated, 90s cache). Falls back
    transparently to the bundled historical archive when unavailable or slow.
    """
    response.headers["Cache-Control"] = _NO_STORE
    now = datetime.now(IST)
    market_open = _is_market_open_ist(now)
    live_rows: list[dict[str, Any]] | None = None
    source_label = "historical_archive"
    source_note: str | None = None
    try:
        live_rows, source_note = await asyncio.wait_for(
            _fetch_live_kite_signals(user.user_id, account_id, now),
            timeout=_LIVE_SCAN_TIMEOUT_S,
        )
        if live_rows:
            source_label = "live_kite"
            source_note = None
    except asyncio.TimeoutError:
        log.warning("nifty_regime live kite scan timed out after %.1fs for user=%s", _LIVE_SCAN_TIMEOUT_S, user.user_id)
        live_rows = None
        source_note = "Live Kite scan timed out — showing sample archive."
    except Exception as exc:  # noqa: BLE001
        log.warning("nifty_regime live kite scan failed for user=%s: %s", user.user_id, exc)
        live_rows = None
        source_note = "Live Kite scan unavailable — showing sample archive."
    return build_signals_feed(
        session_date=session_date,
        live_signals=live_rows,
        source_label=source_label,
        source_note=source_note,
        market_open=market_open,
        as_of=now.isoformat(),
    )
