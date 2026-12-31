"""Universal read-only NSE Index & F&O Stock option-buying scanner.

Reuses Sterling's shared infrastructure instead of duplicating broker plumbing:
- ``app.services.scan_scheduler.scheduler`` — bounded-capacity lanes, clean
  ``contextvars.Context()``, sliding leases, exponential failure backoff.
- ``app.services.exchanges.kite.client.BACKGROUND_CALLS`` — yields Zerodha's
  global GCRA rate limiter to live orders and interactive UI reads.
- ``app.services.scanner_reads`` — coalesces in-flight NFO master downloads and
  historical candle reads across all strategies.
- ``app.services.kite_engine.universe`` & ``stock_registry`` — canonical index
  definitions and production-safe Very High/High liquidity F&O stock list.
- ``app.services.strategy_universe`` — conservative expiry/token/numeric helpers.
- ``app.engines.indicators.ema.compute_ema`` — vectorized SMA-seeded EMA
  (with pure-Python fallback matching the exact same SMA seed when numpy is absent).

Strictly read-only — never places, arms, or authorizes orders.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, time, timedelta
import logging
import json
from pathlib import Path
from typing import Any, Literal, Mapping, Optional, Sequence
from zoneinfo import ZoneInfo

from app.engines.nifty_regime.signals_feed import (
    ENTRY_END_HHMM,
    ENTRY_START_HHMM,
    MAX_SIGNALS_PER_DAY,
    MIN_COOLDOWN_BARS,
    SL_PCT,
    TGT_PCT,
    _evaluate_trade_lifecycle,
    _r2,
)
from app.services.strategy_universe import expiry_of, family_name, positive, token_of

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
_KITE_UNIVERSE_JSON = Path(__file__).resolve().parents[2] / "services" / "kite_engine" / "universe.json"

AssetClass = Literal["index", "stock"]


@dataclass(frozen=True)
class UnderlyingSpec:
    option_name: str
    spot_symbol: str
    asset_class: AssetClass
    display_name: str


def _load_index_specs() -> tuple[UnderlyingSpec, ...]:
    """Derive NSE index specs directly from Sterling's canonical universe.json + MIDCPNIFTY."""
    specs: list[UnderlyingSpec] = []
    seen: set[str] = set()
    cfg: dict[str, Any] = {}
    if _KITE_UNIVERSE_JSON.is_file():
        try:
            cfg = json.loads(_KITE_UNIVERSE_JSON.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            log.debug("universal_scanner universe.json read failed: %s", exc)
    for item in cfg.get("indices", []):
        if str(item.get("option_exchange", "")).upper() != "NFO":
            continue
        opt_name = str(item.get("option_name", "")).upper().strip()
        spot_sym = str(item.get("spot_symbol", "")).strip()
        if opt_name and spot_sym and opt_name not in seen:
            specs.append(UnderlyingSpec(opt_name, spot_sym, "index", opt_name))
            seen.add(opt_name)
    # Include MIDCPNIFTY (tracked by NFO options, listed in strategy_universe.INDEX_ALIASES).
    if "MIDCPNIFTY" not in seen:
        specs.append(UnderlyingSpec("MIDCPNIFTY", "NIFTY MID SELECT", "index", "MIDCPNIFTY"))
    return tuple(specs)


def _load_high_liquidity_stocks() -> tuple[str, ...]:
    """Reuse Sterling's canonical ``HIGH_LIQUIDITY_STOCK_NAMES`` (no duplicate list)."""
    try:
        from app.services.kite_engine.stock_registry import HIGH_LIQUIDITY_STOCK_NAMES

        return tuple(HIGH_LIQUIDITY_STOCK_NAMES)
    except Exception as exc:  # noqa: BLE001
        log.debug("universal_scanner stock_registry lazy import fallback: %s", exc)
        # Parse StockEntry declarations directly if kite_engine/__init__ deps aren't installed.
        reg_path = _KITE_UNIVERSE_JSON.with_name("stock_registry.py")
        if not reg_path.is_file():
            return ()
        import re

        names: list[str] = []
        for match in re.finditer(r'StockEntry\("([A-Z0-9&_-]+)",\s*"[^"]+",\s*"(Very High|High)"', reg_path.read_text(encoding="utf-8")):
            sym = match.group(1)
            if sym not in names:
                names.append(sym)
        return tuple(names)


INDEX_SPECS: tuple[UnderlyingSpec, ...] = _load_index_specs()

# Canonical production-safe Very High / High liquidity F&O equity list from Sterling's registry.
PRIORITY_FNO_STOCKS: tuple[str, ...] = _load_high_liquidity_stocks()

SCAN_LOOKBACK_DAYS = 14
SCAN_INTERVAL_S = 180.0
SCAN_LEASE_S = 240.0
MAX_OPT_FETCHES_PER_UNDERLYING = 4

# Transient partial snapshots keyed strictly by (user_id, account_id) while a lane sweeps.
_PARTIAL_SNAPSHOTS: dict[tuple[str, str], list[dict[str, Any]]] = {}
_ACTIVE_SWEEPS: set[tuple[str, str]] = set()


def is_market_open_ist(now: datetime) -> bool:
    return now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)


def _compute_ema_sma_seeded(values: Sequence[float], period: int) -> list[float]:
    """Delegate to Sterling's vectorized ``compute_ema``; keep identical SMA-seeded fallback."""
    if not values or period < 1 or len(values) < period:
        return [0.0] * len(values)
    try:
        import numpy as np
        from app.engines.indicators.ema import compute_ema

        arr = np.asarray(values, dtype=np.float64)
        return [float(x) for x in compute_ema(arr, period)]
    except Exception:  # noqa: BLE001
        k = 2.0 / (period + 1.0)
        seed = sum(float(v) for v in values[:period]) / float(period)
        out = [0.0] * (period - 1) + [seed]
        prev = seed
        for v in values[period:]:
            prev = float(v) * k + prev * (1.0 - k)
            out.append(prev)
        return out


def parse_15m_candles(payload: Any) -> list[dict[str, Any]]:
    """Parse Kite historical candle payloads (both top-level and nested ``data.candles``)."""
    if isinstance(payload, dict):
        rows = payload.get("candles", (payload.get("data") or {}).get("candles", []))
    else:
        rows = []
    out: list[dict[str, Any]] = []
    for row in rows:
        try:
            if isinstance(row, Mapping):
                stamp = row.get("date", row.get("time", row.get("timestamp")))
                o, h, l, c = row["open"], row["high"], row["low"], row["close"]
            elif isinstance(row, (list, tuple)) and len(row) >= 5:
                stamp, o, h, l, c = row[0], row[1], row[2], row[3], row[4]
            else:
                continue
            ts = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            ts = ts.replace(tzinfo=IST) if ts.tzinfo is None else ts.astimezone(IST)
            if not (time(9, 15) <= ts.time() <= time(15, 29)):
                continue
            out.append(
                {
                    "date": ts.date().isoformat(),
                    "hhmm": ts.strftime("%H:%M"),
                    "open": float(o),
                    "high": float(h),
                    "low": float(l),
                    "close": float(c),
                }
            )
        except (TypeError, ValueError, KeyError):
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

    Reuses ``strategy_universe`` helpers (``expiry_of``, ``family_name``,
    ``positive``, ``token_of``) and enforces Sterling's canonical high-liquidity
    stock registry (``HIGH_LIQUIDITY_STOCK_NAMES`` — never arbitrary thin F&O).
    """
    from datetime import date as _date

    today = _date.fromisoformat(today_iso[:10])
    by_name: dict[str, list[dict[str, Any]]] = {}
    for row in master or []:
        if not isinstance(row, Mapping):
            continue
        inst_type = str(row.get("instrument_type", "")).upper()
        if inst_type not in ("CE", "PE"):
            continue
        exp = expiry_of(row)
        if exp is None or exp < today:
            continue
        fam = family_name(row.get("name"))
        if not fam:
            continue
        by_name.setdefault(fam, []).append(dict(row))

    specs: list[UnderlyingSpec] = list(INDEX_SPECS)
    if include_stocks:
        seen: set[str] = {s.option_name for s in INDEX_SPECS}
        added = 0
        for sym in PRIORITY_FNO_STOCKS:
            if added >= max_stocks:
                break
            fam = family_name(sym)
            if fam in by_name and fam not in seen:
                specs.append(UnderlyingSpec(fam, sym, "stock", sym))
                seen.add(fam)
                added += 1

    universe: list[tuple[UnderlyingSpec, str, dict[tuple[float, str], dict[str, Any]]]] = []
    for spec in specs:
        rows = by_name.get(spec.option_name)
        if not rows:
            continue
        expiries = [expiry_of(r) for r in rows]
        valid_expiries = [e for e in expiries if e is not None and e >= today]
        if not valid_expiries:
            continue
        nearest_exp = min(valid_expiries)
        nearest_iso = nearest_exp.isoformat()
        chain_map: dict[tuple[float, str], dict[str, Any]] = {}
        for r in rows:
            if expiry_of(r) != nearest_exp:
                continue
            strike = r.get("strike")
            opt_type = str(r.get("instrument_type", "")).upper()
            tok = token_of(r)
            if tok and positive(strike) and opt_type in ("CE", "PE"):
                chain_map[(float(strike), opt_type)] = r
        if chain_map:
            universe.append((spec, nearest_iso, chain_map))

    return universe, len(by_name)


def scan_spot_bars_for_setups(
    spot_bars: Sequence[dict[str, Any]],
    today_iso: str,
) -> list[dict[str, Any]]:
    """Identify feasible OR breakout/breakdown setups on 15m spot bars (newest first)."""
    if len(spot_bars) < 25:
        return []
    closes = [b["close"] for b in spot_bars]
    ema9 = _compute_ema_sma_seeded(closes, 9)
    ema21 = _compute_ema_sma_seeded(closes, 21)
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
            if i < 20:  # wait for SMA-seeded EMA21 to warm up cleanly
                continue
            bar = spot_bars[i]
            if bar["hhmm"] < ENTRY_START_HHMM or bar["hhmm"] > ENTRY_END_HHMM:
                continue
            prev_bar = spot_bars[i - 1]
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


def _describe_error(exc: Exception) -> str:
    log.warning("nifty_regime scan lane error: %s", exc)
    return "Live Kite scan unavailable — showing sample archive."


async def _load_shared_nfo_master(client: Any) -> list[dict[str, Any]]:
    """Reuse warm cached NFO master, falling back to coalesced ``scanner_reads.master``."""
    try:
        cached = await client._instruments.load("NFO")
        if cached:
            return cached
    except Exception as exc:  # noqa: BLE001
        log.debug("universal_scanner warm NFO cache miss: %s", exc)
    return await client.get_pcr_instrument_master("NFO")


async def _sweep_account(user_id: str, account_id: str, lane: Any) -> dict[str, Any]:
    """One paced background sweep executed on Sterling's shared ``ScanScheduler``.

    Marks ``BACKGROUND_CALLS=True`` so Kite's global GCRA rate limiter yields
    priority cleanly to live orders and interactive UI requests.
    """
    from app.services import scanner_reads
    from app.services.exchanges.kite import accounts
    from app.services.exchanges.kite.client import BACKGROUND_CALLS

    state_key = (str(user_id), str(account_id))
    bg_token = BACKGROUND_CALLS.set(True)
    _ACTIVE_SWEEPS.add(state_key)
    try:
        acct = accounts.get_active(user_id)
        if not acct or acct.is_paper or not acct.connected or str(acct.id) != account_id:
            _PARTIAL_SNAPSHOTS.pop(state_key, None)
            raise RuntimeError("Kite session unavailable")

        now = datetime.now(IST)
        today_iso = now.date().isoformat()
        market_open = is_market_open_ist(now)
        start_day = (now.date() - timedelta(days=SCAN_LOOKBACK_DAYS)).isoformat()
        start_ts = f"{start_day} 09:15:00"
        end_ts = now.strftime("%Y-%m-%d %H:%M:%S")

        client = await accounts.acquire_client(acct)
        master = await _load_shared_nfo_master(client)
        universe, total_fno = build_universe_from_master(master, today_iso, include_stocks=True)
        lane.total = len(universe)
        lane.progress = 0
        if not universe:
            raise ValueError("No active F&O options in NFO master")

        collected: list[dict[str, Any]] = []
        for spec, nearest_expiry, chain_map in universe:
            if not lane.active():
                break
            try:
                spot_token = await client.resolve_token(spec.spot_symbol, "NSE")
                if not spot_token:
                    lane.progress += 1
                    continue
                # Shared coalesced read + global KiteClient GCRA rate limiter (no custom sleep loop).
                spot_payload = await scanner_reads.history(client, int(spot_token), "15minute", start_ts, end_ts)
                spot_bars = parse_15m_candles(spot_payload)
                setups = scan_spot_bars_for_setups(spot_bars, today_iso)
                opt_cache: dict[int, list[dict[str, Any]]] = {}
                opt_fetches = 0

                for setup in setups:
                    row_meta = pick_nearest_option_row(chain_map, setup["spot_close"], setup["side"])
                    if not row_meta:
                        continue
                    tok = token_of(row_meta)
                    if not tok:
                        continue
                    if tok not in opt_cache:
                        if opt_fetches >= MAX_OPT_FETCHES_PER_UNDERLYING:
                            continue
                        opt_fetches += 1
                        try:
                            opt_payload = await scanner_reads.history(client, tok, "15minute", start_ts, end_ts)
                            opt_cache[tok] = parse_15m_candles(opt_payload)
                        except Exception as exc:  # noqa: BLE001
                            log.debug("universal_scanner option history skipped for %s: %s", tok, exc)
                            opt_cache[tok] = []

                    day_opt = [ob for ob in opt_cache[tok] if ob["date"] == setup["day"]]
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

            lane.progress += 1
            if collected:
                _PARTIAL_SNAPSHOTS[state_key] = sorted(
                    collected,
                    key=lambda s: (s["session_date"], s["signal_time"], s["underlying"]),
                    reverse=True,
                )

        ordered = sorted(
            collected,
            key=lambda s: (s["session_date"], s["signal_time"], s["underlying"]),
            reverse=True,
        )
        _PARTIAL_SNAPSHOTS[state_key] = ordered
        return {
            "signals": ordered,
            "universe_count": len(universe),
            "total_fno_underlyings": total_fno,
            "as_of": now.isoformat(),
        }
    finally:
        _ACTIVE_SWEEPS.discard(state_key)
        BACKGROUND_CALLS.reset(bg_token)


def reset_scan_cache() -> None:
    """Test helper: stop scheduler lanes for this engine and clear partial snapshots."""
    from app.services.scan_scheduler import scheduler as scan_scheduler

    for key in list(scan_scheduler.lanes.keys()):
        if isinstance(key, tuple) and key and key[0] == "nifty_regime":
            scan_scheduler.stop(key)
    _PARTIAL_SNAPSHOTS.clear()
    _ACTIVE_SWEEPS.clear()


def ensure_background_scan(
    user_id: str,
    account_id: Optional[str],
    now: datetime,
    *,
    force: bool = False,
) -> tuple[list[dict[str, Any]] | None, dict[str, Any]]:
    """Non-blocking entry point backed by Sterling's shared ``ScanScheduler``."""
    from app.services.exchanges.kite import accounts
    from app.services.scan_scheduler import scheduler as scan_scheduler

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

    lane_key = ("nifty_regime", str(user_id), str(acct.id))
    state_key = (str(user_id), str(acct.id))
    scope = (str(acct.id), int(getattr(acct, "generation", 0) or 0), is_market_open_ist(now))

    if force and state_key not in _ACTIVE_SWEEPS:
        scan_scheduler.stop(lane_key)

    async def sweep(lane: Any) -> dict[str, Any]:
        return await _sweep_account(user_id, str(acct.id), lane)

    lane = scan_scheduler.ensure(
        lane_key,
        scope,
        sweep,
        lease=SCAN_LEASE_S,
        interval=SCAN_INTERVAL_S,
        describe=_describe_error,
    )
    if not lane:
        partial = _PARTIAL_SNAPSHOTS.get(state_key)
        return (partial if partial else None), {
            "scan_state": "idle",
            "scanned_count": 0,
            "universe_count": len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS),
            "total_fno_underlyings": 0,
            "source_note": "Scanner capacity busy — showing latest snapshot.",
        }

    latest = lane.latest if isinstance(lane.latest, dict) else None
    signals = (latest["signals"] if latest else None) or _PARTIAL_SNAPSHOTS.get(state_key) or []
    is_sweeping = state_key in _ACTIVE_SWEEPS or (lane.completed == 0 and lane.reason is None)
    status = "error" if lane.reason and not signals else ("scanning" if is_sweeping else "ready")

    meta = {
        "scan_state": status,
        "scanned_count": lane.progress if is_sweeping else (latest.get("universe_count", 0) if latest else 0),
        "universe_count": lane.total or (latest.get("universe_count", len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS)) if latest else len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS)),
        "total_fno_underlyings": latest.get("total_fno_underlyings", 0) if latest else 0,
        "source_note": lane.reason or (
            f"No matching setups in the last {SCAN_LOOKBACK_DAYS} days."
            if status == "ready" and not signals
            else None
        ),
    }
    return (signals if signals else None), meta
