"""Universal read-only NSE Index & F&O Stock option-buying scanner.

Applies the same deterministic long-option momentum template (Opening Range
breakout/breakdown + EMA9/EMA21 + range expansion + 2:1 defined-risk
-20% SL / +40% Target) across:
- All 4 major NSE indices (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY)
- Top liquid NSE F&O stocks discovered from the broker's real NFO master

Runs asynchronously in a strictly tenant-isolated background task with paced
broker reads and progressive snapshot updates, so HTTP GET requests always
respond immediately (<20ms) and never hit browser or Zerodha rate-limit
timeouts. Strictly read-only — never places or authorizes orders.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, time, timedelta
import logging
import time as _time
from typing import Any, Literal, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo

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

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

AssetClass = Literal["index", "stock"]


@dataclass(frozen=True)
class UnderlyingSpec:
    option_name: str
    spot_symbol: str
    asset_class: AssetClass
    display_name: str


INDEX_SPECS: tuple[UnderlyingSpec, ...] = (
    UnderlyingSpec("NIFTY", "NIFTY 50", "index", "NIFTY"),
    UnderlyingSpec("BANKNIFTY", "NIFTY BANK", "index", "BANKNIFTY"),
    UnderlyingSpec("FINNIFTY", "NIFTY FIN SERVICE", "index", "FINNIFTY"),
    UnderlyingSpec("MIDCPNIFTY", "NIFTY MID SELECT", "index", "MIDCPNIFTY"),
)

# Priority liquid F&O equities scanned after the 4 NSE indices.
# Only symbols actually present with active options in the broker's NFO master are scanned.
PRIORITY_FNO_STOCKS: tuple[str, ...] = (
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "INFY",
    "TCS",
    "SBIN",
    "AXISBANK",
    "KOTAKBANK",
    "LT",
    "BHARTIARTL",
    "TATAMOTORS",
    "TATASTEEL",
    "BAJFINANCE",
    "MARUTI",
    "ITC",
    "HINDUNILVR",
    "M&M",
    "SUNPHARMA",
    "ADANIENT",
    "POWERGRID",
)

SCAN_LOOKBACK_DAYS = 14
SCAN_TTL_S = 180.0
HISTORY_PACE_S = 0.36  # safely under Zerodha's 3 req/sec historical limit
MAX_OPT_FETCHES_PER_UNDERLYING = 4


def is_market_open_ist(now: datetime) -> bool:
    return now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)


def parse_15m_candles(payload: Any) -> list[dict[str, Any]]:
    rows = payload.get("candles", []) if isinstance(payload, dict) else []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            continue
        try:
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
        except (TypeError, ValueError):
            continue
    return out


def pick_nearest_option_row(
    chain_map: Mapping[tuple[float, str], dict[str, Any]],
    spot: float,
    side: str,
) -> dict[str, Any] | None:
    """Select the active option strike closest to spot without hardcoded step sizes."""
    candidates = [
        (abs(strike - spot), strike, meta)
        for (strike, opt_type), meta in chain_map.items()
        if opt_type == side
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]


def build_universe_from_master(
    master: Sequence[Mapping[str, Any]],
    today_iso: str,
    *,
    include_stocks: bool = True,
    max_stocks: int = len(PRIORITY_FNO_STOCKS),
) -> tuple[list[tuple[UnderlyingSpec, str, dict[tuple[float, str], dict[str, Any]]]], int]:
    """Group active NFO option rows into (spec, nearest_expiry, chain_map).

    Returns ``(universe, total_fno_underlyings_in_master)``.
    """
    by_name: dict[str, list[dict[str, Any]]] = {}
    for row in master or []:
        if not isinstance(row, Mapping):
            continue
        inst_type = str(row.get("instrument_type", "")).upper()
        if inst_type not in ("CE", "PE"):
            continue
        expiry = str(row.get("expiry", ""))
        if not expiry or expiry < today_iso:
            continue
        name = str(row.get("name", "")).upper().strip()
        if not name:
            continue
        by_name.setdefault(name, []).append(dict(row))

    specs: list[UnderlyingSpec] = list(INDEX_SPECS)
    if include_stocks:
        stock_names: list[str] = []
        seen: set[str] = {s.option_name for s in INDEX_SPECS}
        for sym in PRIORITY_FNO_STOCKS:
            if sym in by_name and sym not in seen:
                stock_names.append(sym)
                seen.add(sym)
        for sym in sorted(by_name.keys()):
            if len(stock_names) >= max_stocks:
                break
            if sym not in seen:
                stock_names.append(sym)
                seen.add(sym)
        for sym in stock_names[:max_stocks]:
            specs.append(UnderlyingSpec(sym, sym, "stock", sym))

    universe: list[tuple[UnderlyingSpec, str, dict[tuple[float, str], dict[str, Any]]]] = []
    for spec in specs:
        rows = by_name.get(spec.option_name)
        if not rows:
            continue
        nearest_expiry = min(str(r["expiry"]) for r in rows)
        chain_map: dict[tuple[float, str], dict[str, Any]] = {}
        for r in rows:
            if str(r.get("expiry", "")) != nearest_expiry:
                continue
            try:
                strike = float(r["strike"])
                opt_type = str(r["instrument_type"]).upper()
                token = int(r.get("instrument_token", 0))
            except (TypeError, ValueError, KeyError):
                continue
            if token > 0 and opt_type in ("CE", "PE"):
                chain_map[(strike, opt_type)] = r
        if chain_map:
            universe.append((spec, nearest_expiry, chain_map))

    return universe, len(by_name)


def scan_spot_bars_for_setups(
    spot_bars: Sequence[dict[str, Any]],
    today_iso: str,
) -> list[dict[str, Any]]:
    """Identify feasible OR breakout/breakdown setups on 15m spot bars (newest first)."""
    if len(spot_bars) < 25:
        return []
    closes = [b["close"] for b in spot_bars]
    ema9 = _ema_series(closes, 9)
    ema21 = _ema_series(closes, 21)
    by_day: dict[str, list[int]] = {}
    for idx, b in enumerate(spot_bars):
        by_day.setdefault(b["date"], []).append(idx)

    setups: list[dict[str, Any]] = []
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
            avg_range = sum(
                spot_bars[j]["high"] - spot_bars[j]["low"] for j in range(max(0, i - 6), i)
            ) / max(1, min(6, i))
            if bar_range < 0.55 * avg_range:
                continue

            bullish_break = bar["close"] > or_high and ema9[i] > ema21[i] and bar["close"] > bar["open"]
            bearish_break = bar["close"] < or_low and ema9[i] < ema21[i] and bar["close"] < bar["open"]
            prev_bull_ok = prev_bar["close"] <= or_high or "CE" not in used_sides
            prev_bear_ok = prev_bar["close"] >= or_low or "PE" not in used_sides

            side: str | None = None
            setup_name = ""
            reason = ""
            concepts = ["01/20", "04/20", "15/20", "20/20"]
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

            setups.append(
                {
                    "day": day,
                    "hhmm": bar["hhmm"],
                    "side": side,
                    "spot_close": bar["close"],
                    "eod_spot": eod_spot,
                    "is_today": is_today,
                    "bar_range": bar_range,
                    "or_range": or_range,
                    "setup_name": setup_name,
                    "reason": reason,
                    "concepts": concepts,
                }
            )
            taken += 1
            last_pos = pos
            used_sides.add(side)

    return setups


def _format_strike(strike: float) -> str:
    return str(int(round(strike))) if abs(strike - round(strike)) < 1e-6 else f"{strike:g}"


@dataclass
class _TenantScanState:
    signals: list[dict[str, Any]]
    updated_at: float
    as_of_iso: str
    status: Literal["idle", "scanning", "ready", "error"]
    scanned_count: int
    universe_count: int
    total_fno_underlyings: int
    note: str | None
    task: Optional[asyncio.Task[None]] = None


_TENANT_STATES: dict[tuple[str, str], _TenantScanState] = {}


def get_cached_state(user_id: str, account_id: str) -> _TenantScanState | None:
    return _TENANT_STATES.get((str(user_id), str(account_id)))


def reset_scan_cache() -> None:
    """Test helper: cancel any pending background tasks and clear cached snapshots."""
    for st in list(_TENANT_STATES.values()):
        if st.task and not st.task.done():
            st.task.cancel()
    _TENANT_STATES.clear()


async def _run_paced_history(
    scanner_reads_mod: Any,
    client: Any,
    token: int,
    start_ts: str,
    end_ts: str,
    last_call: list[float],
) -> list[dict[str, Any]]:
    gap = HISTORY_PACE_S - (_time.monotonic() - last_call[0])
    if gap > 0:
        await asyncio.sleep(gap)
    last_call[0] = _time.monotonic()
    payload = await scanner_reads_mod.history(client, token, "15minute", start_ts, end_ts)
    return parse_15m_candles(payload)


async def _scan_worker(
    user_id: str,
    account_id: str,
    acct: Any,
    now: datetime,
) -> None:
    from app.services import scanner_reads
    from app.services.exchanges.kite import accounts

    key = (str(user_id), str(account_id))
    state = _TENANT_STATES[key]
    state.status = "scanning"
    state.note = None
    state.scanned_count = 0
    collected: list[dict[str, Any]] = []
    last_call = [0.0]

    try:
        client = await accounts.acquire_client(acct)
        master: list[dict[str, Any]] = []
        try:
            cached = await client._instruments.load("NFO")
            if cached:
                master = cached
        except Exception as exc:  # noqa: BLE001
            log.debug("universal_scanner cached NFO master unavailable: %s", exc)
        if not master:
            master = await client.get_pcr_instrument_master("NFO")

        today_iso = now.date().isoformat()
        market_open = is_market_open_ist(now)
        start_day = (now.date() - timedelta(days=SCAN_LOOKBACK_DAYS)).isoformat()
        start_ts = f"{start_day} 09:15:00"
        end_ts = now.strftime("%Y-%m-%d %H:%M:%S")

        universe, total_fno = build_universe_from_master(master, today_iso, include_stocks=True)
        state.universe_count = len(universe)
        state.total_fno_underlyings = total_fno
        if not universe:
            state.status = "error"
            state.note = "No active F&O options found in NFO master."
            return

        for spec, nearest_expiry, chain_map in universe:
            try:
                spot_token = await client.resolve_token(spec.spot_symbol, "NSE")
                if not spot_token:
                    state.scanned_count += 1
                    continue
                spot_bars = await _run_paced_history(
                    scanner_reads, client, int(spot_token), start_ts, end_ts, last_call
                )
                setups = scan_spot_bars_for_setups(spot_bars, today_iso)
                opt_cache: dict[int, list[dict[str, Any]]] = {}
                opt_fetches = 0

                for setup in setups:
                    row_meta = pick_nearest_option_row(chain_map, setup["spot_close"], setup["side"])
                    if not row_meta:
                        continue
                    token = int(row_meta.get("instrument_token", 0))
                    if token <= 0:
                        continue
                    if token not in opt_cache:
                        if opt_fetches >= MAX_OPT_FETCHES_PER_UNDERLYING:
                            continue
                        opt_fetches += 1
                        try:
                            opt_cache[token] = await _run_paced_history(
                                scanner_reads, client, token, start_ts, end_ts, last_call
                            )
                        except Exception as exc:  # noqa: BLE001
                            log.debug("universal_scanner option history failed for %s: %s", token, exc)
                            opt_cache[token] = []

                    day_opt = [ob for ob in opt_cache[token] if ob["date"] == setup["day"]]
                    entry_bar = next((ob for ob in day_opt if ob["hhmm"] == setup["hhmm"]), None)
                    if not entry_bar or entry_bar["close"] <= 2.0:
                        continue

                    entry_px = _r2(entry_bar["close"])
                    sl_px = _r2(entry_px * (1.0 - SL_PCT))
                    tgt_px = _r2(entry_px * (1.0 + TGT_PCT))
                    lot_size = int(row_meta.get("lot_size") or 1)
                    strike = float(row_meta["strike"])
                    strike_str = _format_strike(strike)
                    life = _evaluate_trade_lifecycle(
                        day_opt,
                        setup["hhmm"],
                        entry_px,
                        sl_px,
                        tgt_px,
                        is_live_session=setup["is_today"] and market_open,
                    )
                    cur_px = float(life["current_price"])
                    pts_diff = _r2(cur_px - entry_px)
                    pts_pct = _r2((pts_diff / entry_px) * 100.0)

                    collected.append(
                        {
                            "id": f"kite-{spec.option_name}-{setup['day']}-{setup['hhmm'].replace(':', '')}-{row_meta['tradingsymbol']}",
                            "session_date": setup["day"],
                            "signal_time": f"{setup['hhmm']} IST",
                            "symbol": str(row_meta["tradingsymbol"]),
                            "display_contract": f"{spec.display_name} {strike_str} {setup['side']}",
                            "underlying": spec.display_name,
                            "asset_class": spec.asset_class,
                            "strike": strike,
                            "side": setup["side"],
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
                            "spot_at_entry": _r2(setup["spot_close"]),
                            "spot_current": _r2(setup["eod_spot"]),
                            "feasibility_score": min(
                                92,
                                max(62, int(round(68 + (setup["bar_range"] / max(setup["or_range"], 1.0)) * 22))),
                            ),
                            "setup_name": setup["setup_name"],
                            "pdf_concepts": setup["concepts"],
                            "reason": setup["reason"],
                            "data_source": "live_kite",
                            "historical": not (setup["is_today"] and life["status"] == "ACTIVE"),
                            "order_eligible": bool(setup["is_today"] and market_open and life["status"] == "ACTIVE"),
                        }
                    )
            except Exception as exc:  # noqa: BLE001
                log.debug("universal_scanner skipped %s: %s", spec.option_name, exc)

            state.scanned_count += 1
            # Progressively publish partial results (indices populate in ~2s, stocks stream in after).
            collected_sorted = sorted(
                collected,
                key=lambda s: (s["session_date"], s["signal_time"], s["underlying"]),
                reverse=True,
            )
            state.signals = collected_sorted
            state.updated_at = _time.monotonic()
            state.as_of_iso = now.isoformat()

        state.status = "ready"
        state.note = (
            f"No matching setups across {len(universe)} underlyings in the last {SCAN_LOOKBACK_DAYS} days."
            if not collected
            else None
        )
    except asyncio.CancelledError:
        state.status = "idle"
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("universal_scanner failed for user=%s: %s", user_id, exc)
        state.status = "error"
        state.note = "Live Kite scan unavailable — showing sample archive."


def ensure_background_scan(
    user_id: str,
    account_id: Optional[str],
    now: datetime,
    *,
    force: bool = False,
) -> tuple[list[dict[str, Any]] | None, dict[str, Any]]:
    """Non-blocking entry point: returns cached signals immediately and schedules refresh if needed."""
    from app.services.exchanges.kite import accounts

    acct = accounts.get_active(user_id)
    if not acct:
        return None, {
            "scan_state": "fallback",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "No active Kite account connected — showing sample archive.",
        }
    if acct.is_paper:
        return None, {
            "scan_state": "fallback",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Simulation account — showing sample archive.",
        }
    if account_id and str(acct.id) != account_id:
        return None, {
            "scan_state": "fallback",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Account mismatch — showing sample archive.",
        }
    if not acct.connected:
        return None, {
            "scan_state": "fallback",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Kite session disconnected — sign in again for live signals.",
        }

    key = (str(user_id), str(acct.id))
    state = _TENANT_STATES.get(key)
    now_mono = _time.monotonic()
    running = bool(state and state.task and not state.task.done())
    is_fresh = bool(state and state.status == "ready" and (now_mono - state.updated_at) < SCAN_TTL_S)

    if state is None:
        state = _TenantScanState(
            signals=[],
            updated_at=0.0,
            as_of_iso=now.isoformat(),
            status="idle",
            scanned_count=0,
            universe_count=len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS),
            total_fno_underlyings=0,
            note=None,
        )
        _TENANT_STATES[key] = state

    if not running and (force or not is_fresh):
        state.status = "scanning"
        state.task = asyncio.create_task(_scan_worker(user_id, str(acct.id), acct, now))

    meta = {
        "scan_state": state.status,
        "scanned_count": state.scanned_count,
        "universe_count": state.universe_count,
        "total_fno_underlyings": state.total_fno_underlyings,
        "source_note": state.note,
    }
    if state.signals:
        return state.signals, meta
    return None, meta
