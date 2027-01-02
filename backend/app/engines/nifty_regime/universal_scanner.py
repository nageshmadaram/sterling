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

from app.engines.nifty_regime import signal_store
from app.engines.nifty_regime.risk_controls import (
    RULES_VERSION,
    compute_dynamic_trade_plan,
    empty_gate_stats,
    evaluate_bid_ask_spread_gate,
    evaluate_entry_time_and_dte_gate,
    evaluate_market_regime_gate,
    evaluate_spot_rvol_gate,
)
from app.engines.nifty_regime.signals_feed import (
    ENTRY_END_HHMM,
    ENTRY_START_HHMM,
    MAX_SIGNALS_PER_DAY,
    MIN_COOLDOWN_BARS,
    _evaluate_trade_lifecycle,
    _r2,
    expand_carry_forward_signals,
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
MAX_OPT_FETCHES_PER_UNDERLYING = 6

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
            vol = 0.0
            if isinstance(row, Mapping):
                stamp = row.get("date", row.get("time", row.get("timestamp")))
                o, h, l, c = row["open"], row["high"], row["low"], row["close"]
                vol = float(row.get("volume") or 0.0)
            elif isinstance(row, (list, tuple)) and len(row) >= 5:
                stamp, o, h, l, c = row[0], row[1], row[2], row[3], row[4]
                vol = float(row[5] or 0.0) if len(row) > 5 else 0.0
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
                    "volume": vol,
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
    *,
    asset_class: AssetClass = "index",
    expiry: str = "",
    gate_stats: dict[str, int] | None = None,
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
                reason = f"Closed > OR high ({or_high:.0f}) with EMA9>EMA21 · Dynamic ≥2R"
                concepts.extend(["10/20", "11/20"])
            elif bearish_break and prev_bear_ok and "PE" not in used_sides:
                side = "PE"
                setup_name = "OR Breakdown Long"
                reason = f"Closed < OR low ({or_low:.0f}) with EMA9<EMA21 · Dynamic ≥2R"
                concepts.extend(["11/20", "12/20"])
            if side is None:
                continue

            if gate_stats is not None:
                gate_stats["total_candidates"] += 1

            time_dte = evaluate_entry_time_and_dte_gate(
                session_date=day,
                hhmm=bar["hhmm"],
                expiry=expiry,
                asset_class=asset_class,
            )
            if not time_dte["allowed"]:
                if gate_stats is not None:
                    key = "blocked_dte" if time_dte["gate"] == "dte" else "blocked_time"
                    gate_stats[key] += 1
                continue

            rvol_gate = evaluate_spot_rvol_gate(spot_bars, i, asset_class=asset_class)
            if not rvol_gate["allowed"]:
                if gate_stats is not None:
                    gate_stats["blocked_rvol"] += 1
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
                    "entry_dte": time_dte["dte"],
                    "dte_tier": time_dte["dte_tier"],
                    "dte_size_factor": time_dte["size_factor"],
                    "rvol": rvol_gate["rvol"],
                    "rvol_status": rvol_gate["status"],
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
    msg = str(exc).lower()
    if any(k in msg for k in ("token", "401", "403", "unauth", "session", "expired", "login")):
        return "Kite session expired — sign in again and tap Retry."
    if any(k in msg for k in ("429", "rate", "too many")):
        return "Kite rate limit reached — retrying automatically."
    if any(k in msg for k in ("timeout", "timed out")):
        return "Kite request timed out — tap Retry."
    if "no active f&o" in msg or "instrument" in msg:
        return "Kite NFO instrument list unavailable — tap Retry."
    return "Could not scan Kite right now — tap Retry."


async def _load_shared_nfo_master(client: Any) -> list[dict[str, Any]]:
    """Reuse warm cached NFO master, falling back to coalesced ``scanner_reads.master``."""
    try:
        cached = await client._instruments.load("NFO")
        if cached:
            return cached
    except Exception as exc:  # noqa: BLE001
        log.debug("universal_scanner warm NFO cache miss: %s", exc)
    return await client.get_pcr_instrument_master("NFO")


def _group_bars_by_day(bars: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for b in bars:
        grouped.setdefault(b["date"], []).append(b)
    return grouped


def _last_completed_weekday_iso(now: datetime) -> str:
    d = now.date()
    if now.weekday() >= 5 or now.time() < time(15, 30):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def _read_shared_spot_15m(
    spot_symbol: str,
    now: datetime,
    lookback_days: int,
) -> list[dict[str, Any]] | None:
    """Read fresh 15m spot bars from Sterling's shared ``ohlcv_store`` (zero API cost).

    Strictly read-only; returns ``None`` whenever the store is missing, thin,
    or stale so the caller falls back seamlessly to ``scanner_reads.history``.
    """
    try:
        from app.services import ohlcv_store

        since_epoch = int((now - timedelta(days=max(lookback_days, 1))).timestamp())
        rows = ohlcv_store.get_candles(spot_symbol, "15m", limit=1500, since=since_epoch)
        if not rows or len(rows) < 25:
            return None

        parsed: list[dict[str, Any]] = []
        for r in rows:
            ts = datetime.fromtimestamp(int(r["time"]), tz=IST)
            if not (time(9, 15) <= ts.time() <= time(15, 29)):
                continue
            parsed.append(
                {
                    "date": ts.date().isoformat(),
                    "hhmm": ts.strftime("%H:%M"),
                    "open": float(r["open"]),
                    "high": float(r["high"]),
                    "low": float(r["low"]),
                    "close": float(r["close"]),
                    "volume": float(r.get("volume") or 0.0),
                }
            )
        if len(parsed) < 25:
            return None

        latest_ts = datetime.fromtimestamp(int(rows[-1]["time"]), tz=IST)
        if is_market_open_ist(now):
            if latest_ts.date() != now.date() or (now - latest_ts) > timedelta(minutes=16):
                return None
        else:
            if parsed[-1]["date"] < _last_completed_weekday_iso(now):
                return None
        return parsed
    except Exception as exc:  # noqa: BLE001
        log.debug("universal_scanner shared ohlcv_store read skipped for %s: %s", spot_symbol, exc)
        return None


def _sort_signals(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda s: (s["session_date"], s["signal_time"], s.get("underlying", "")),
        reverse=True,
    )


async def _sweep_account(user_id: str, account_id: str, lane: Any) -> dict[str, Any]:
    """One paced background sweep executed on Sterling's shared ``ScanScheduler``.

    Architecture:
    - Marks ``BACKGROUND_CALLS=True`` so Kite's global GCRA limiter yields priority
      to live orders and interactive UI reads.
    - Reads fresh 15m spot bars from Sterling's shared ``ohlcv_store`` when available
      (zero broker requests), falling back to coalesced ``scanner_reads.history``.
    - Reuses durable multi-week history from ``signal_store`` so already-settled
      historical signals are never re-fetched on restart.
    - Expands every unresolved ``EOD_EXIT`` signal day-by-day via
      ``expand_carry_forward_signals`` (including older persisted open origins even
      after spot drifts away from the Day 0 strike).
    """
    from app.services import scanner_reads
    from app.services.exchanges.kite import accounts
    from app.services.exchanges.kite.client import BACKGROUND_CALLS

    state_key = (str(user_id), str(account_id))
    scope_id = signal_store.scope_key(user_id, account_id)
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

        # Seed from persistent multi-week SQLite history only if saved under the same RULES_VERSION.
        persisted_rows, persisted_meta = signal_store.load_signals(
            scope_id,
            reference_date=today_iso,
            expected_rules_version=RULES_VERSION,
        )
        same_version = bool(persisted_meta and persisted_meta.get("rules_version") == RULES_VERSION)
        by_id: dict[str, dict[str, Any]] = {str(r["id"]): r for r in persisted_rows if r.get("id")}
        settled_origins = signal_store.load_settled_origin_ids(
            scope_id, expected_rules_version=RULES_VERSION
        )
        open_origins = signal_store.load_open_origins(
            scope_id, today_iso, expected_rules_version=RULES_VERSION
        )
        open_by_underlying: dict[str, list[dict[str, Any]]] = {}
        for origin in open_origins:
            u = str(origin.get("underlying") or "").upper()
            if u:
                open_by_underlying.setdefault(u, []).append(origin)
        spot_cov = signal_store.load_spot_coverage(scope_id) if same_version else {}
        dirty_rows: list[dict[str, Any]] = []

        client = await accounts.acquire_client(acct)
        master = await _load_shared_nfo_master(client)
        universe, total_fno = build_universe_from_master(master, today_iso, include_stocks=True)
        lane.total = len(universe)
        lane.progress = 0
        if not universe:
            raise ValueError("No active F&O options in NFO master")

        succeeded = 0
        failed = 0
        spot_bars_seen = 0
        first_error: Exception | None = None
        gate_stats = empty_gate_stats()

        # Fetch live India VIX once per sweep (shared coalesced quote call; graceful fallback).
        live_vix: float | None = None
        try:
            vix_quotes = await scanner_reads.quotes(client, ["NSE:INDIA VIX"])
            if isinstance(vix_quotes, Mapping):
                vix_row = vix_quotes.get("NSE:INDIA VIX")
                if isinstance(vix_row, Mapping):
                    raw_lp = vix_row.get("last_price")
                    if raw_lp is not None and float(raw_lp) > 0:
                        live_vix = float(raw_lp)
        except Exception as exc:  # noqa: BLE001
            log.debug("universal_scanner India VIX quote skipped: %s", exc)
        regime_context = evaluate_market_regime_gate(vix=live_vix)

        for spec, nearest_expiry, chain_map in universe:
            if not lane.active():
                break
            try:
                spot_bars = _read_shared_spot_15m(spec.spot_symbol, now, SCAN_LOOKBACK_DAYS)
                if spot_bars is None:
                    spot_token = await client.resolve_token(spec.spot_symbol, "NSE")
                    if not spot_token:
                        lane.progress += 1
                        continue
                    spot_payload = await scanner_reads.history(client, int(spot_token), "15minute", start_ts, end_ts)
                    spot_bars = parse_15m_candles(spot_payload)

                if spot_bars:
                    succeeded += 1
                    spot_bars_seen += len(spot_bars)
                spot_by_day: dict[str, float] = {}
                for sb in spot_bars:
                    spot_by_day[sb["date"]] = sb["close"]
                if spot_by_day:
                    spot_cov[spec.option_name] = max(spot_by_day.keys())

                setups = scan_spot_bars_for_setups(
                    spot_bars,
                    today_iso,
                    asset_class=spec.asset_class,
                    expiry=nearest_expiry,
                    gate_stats=gate_stats,
                )
                opt_cache: dict[int, list[dict[str, Any]]] = {}
                opt_by_day_cache: dict[int, dict[str, list[dict[str, Any]]]] = {}
                opt_fetches = 0
                symbol_to_token = {
                    str(meta.get("tradingsymbol")): token_of(meta)
                    for meta in chain_map.values()
                    if meta.get("tradingsymbol") and token_of(meta)
                }

                async def _get_opt_by_day(tok_val: int, from_ts: str = start_ts) -> dict[str, list[dict[str, Any]]]:
                    nonlocal opt_fetches
                    if tok_val in opt_by_day_cache:
                        return opt_by_day_cache[tok_val]
                    if opt_fetches >= MAX_OPT_FETCHES_PER_UNDERLYING:
                        return {}
                    opt_fetches += 1
                    try:
                        opt_payload = await scanner_reads.history(client, tok_val, "15minute", from_ts, end_ts)
                        bars = parse_15m_candles(opt_payload)
                        opt_cache[tok_val] = bars
                        grouped = _group_bars_by_day(bars)
                        opt_by_day_cache[tok_val] = grouped
                        return grouped
                    except Exception as exc:  # noqa: BLE001
                        log.debug("universal_scanner option history skipped for %s: %s", tok_val, exc)
                        opt_cache[tok_val] = []
                        opt_by_day_cache[tok_val] = {}
                        return {}

                refreshed_origin_ids: set[str] = set()

                for setup in setups:
                    row_meta = pick_nearest_option_row(chain_map, setup["spot_close"], setup["side"])
                    if not row_meta:
                        continue
                    tok = token_of(row_meta)
                    if not tok:
                        continue
                    origin_id = f"kite-{spec.option_name}-{setup['day']}-{setup['hhmm'].replace(':', '')}-{row_meta['tradingsymbol']}"
                    # Incremental skip: already-settled past signals need zero broker calls.
                    if origin_id in settled_origins and setup["day"] < today_iso:
                        continue
                    existing_origin = by_id.get(origin_id)
                    if (
                        existing_origin is not None
                        and setup["day"] < today_iso
                        and existing_origin.get("status") not in ("EOD_EXIT", "ACTIVE")
                    ):
                        continue

                    exch = str(row_meta.get("exchange") or ("BFO" if spec.option_name in ("SENSEX", "BANKEX") else "NFO"))
                    is_live_entry = bool(setup["is_today"] and market_open)

                    # Live regime gate applies only to today's entries (never retroactively distorts history).
                    if is_live_entry and not regime_context["allowed"]:
                        gate_stats["blocked_regime"] += 1
                        continue

                    # Live bid-ask spread gate via coalesced quote call (candidate contracts only).
                    opt_quote: Mapping[str, Any] | None = None
                    if is_live_entry:
                        q_key = f"{exch}:{row_meta['tradingsymbol']}"
                        try:
                            q_resp = await scanner_reads.quotes(client, [q_key])
                            if isinstance(q_resp, Mapping) and isinstance(q_resp.get(q_key), Mapping):
                                opt_quote = q_resp[q_key]
                        except Exception as exc:  # noqa: BLE001
                            log.debug("universal_scanner spread quote skipped for %s: %s", q_key, exc)
                    spread_gate = evaluate_bid_ask_spread_gate(
                        opt_quote,
                        asset_class=spec.asset_class,
                        historical=not is_live_entry,
                    )
                    if is_live_entry and not spread_gate["allowed"]:
                        gate_stats["blocked_spread"] += 1
                        continue

                    opt_by_day = await _get_opt_by_day(tok)
                    day_opt = opt_by_day.get(setup["day"], [])
                    entry_bar = next((ob for ob in day_opt if ob["hhmm"] == setup["hhmm"]), None)
                    if not entry_bar or entry_bar["close"] <= 2.0:
                        continue

                    entry_px = _r2(entry_bar["close"])
                    lot_size = int(row_meta.get("lot_size") or 1)
                    strike = float(row_meta["strike"])
                    strike_str = _format_strike(strike)
                    plan = compute_dynamic_trade_plan(
                        entry_price=entry_px,
                        lot_size=lot_size,
                        dte=setup.get("entry_dte"),
                        regime_size_factor=regime_context["size_factor"] if is_live_entry else 1.0,
                        dte_size_factor=float(setup.get("dte_size_factor", 1.0)),
                    )
                    sl_px = plan["stop_loss"]
                    tgt_px = plan["target"]
                    life = _evaluate_trade_lifecycle(
                        day_opt,
                        setup["hhmm"],
                        entry_px,
                        sl_px,
                        tgt_px,
                        is_live_session=is_live_entry,
                    )
                    cur_px = float(life["current_price"])
                    pts_diff = _r2(cur_px - entry_px)
                    pts_pct = _r2((pts_diff / entry_px) * 100.0)
                    gate_stats["passed"] += 1

                    origin_sig = {
                        "id": origin_id,
                        "session_date": setup["day"],
                        "signal_time": f"{setup['hhmm']} IST",
                        "symbol": str(row_meta["tradingsymbol"]),
                        "exchange": exch,
                        "option_token": int(tok),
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
                        "initial_stop_loss": life["initial_stop_loss"],
                        "trailing_stop": life["trailing_stop"],
                        "stop_stage": life["stop_stage"],
                        "peak_price": life["peak_price"],
                        "exit_reason": life["exit_reason"],
                        "r_multiple": life["r_multiple"],
                        "premium_tier": plan["premium_tier"],
                        "sl_pct": plan["sl_pct"],
                        "tgt_pct": plan["tgt_pct"],
                        "reward_risk": plan["reward_risk"],
                        "risk_per_lot_inr": plan["risk_per_lot_inr"],
                        "suggested_lots": plan["suggested_lots"],
                        "oversized_lot": plan["oversized_lot"],
                        "size_factor": plan["size_factor"],
                        "entry_dte": setup.get("entry_dte"),
                        "dte_tier": setup.get("dte_tier"),
                        "rvol": setup.get("rvol"),
                        "rvol_status": setup.get("rvol_status"),
                        "spread_pct": spread_gate.get("spread_pct"),
                        "spread_status": spread_gate.get("status"),
                        "spread_checked": bool(spread_gate.get("checked")),
                        "vix": regime_context["vix"] if is_live_entry else None,
                        "vix_checked": bool(regime_context["vix_checked"]) if is_live_entry else False,
                        "regime_label": regime_context["regime_label"] if is_live_entry else "Historical",
                        "iv_checked": False,
                        "event_checked": False,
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
                        "rules_version": RULES_VERSION,
                        "historical": not (setup["is_today"] and life["status"] == "ACTIVE"),
                        "order_eligible": bool(setup["is_today"] and market_open and life["status"] == "ACTIVE"),
                    }
                    chain = expand_carry_forward_signals(
                        origin_sig,
                        opt_by_day,
                        today_iso=today_iso,
                        market_open=market_open,
                        spot_by_day=spot_by_day,
                    )
                    for item in chain:
                        by_id[str(item["id"])] = item
                        dirty_rows.append(item)
                    refreshed_origin_ids.add(origin_id)

                # Carry forward any older persisted unresolved EOD_EXIT signals even if
                # spot drifted away from the Day 0 strike.
                for origin in open_by_underlying.get(spec.option_name, ()):
                    oid = str(origin.get("id") or "")
                    if not oid or oid in refreshed_origin_ids:
                        continue
                    tok_raw = origin.get("option_token") or symbol_to_token.get(str(origin.get("symbol") or ""))
                    if not tok_raw:
                        continue
                    origin_from = f"{str(origin.get('session_date') or start_day)[:10]} 09:15:00"
                    opt_by_day = await _get_opt_by_day(int(tok_raw), from_ts=min(start_ts, origin_from))
                    if not opt_by_day:
                        continue
                    chain = expand_carry_forward_signals(
                        dict(origin),
                        opt_by_day,
                        today_iso=today_iso,
                        market_open=market_open,
                        spot_by_day=spot_by_day,
                    )
                    if len(chain) > 1:
                        for item in chain:
                            by_id[str(item["id"])] = item
                            dirty_rows.append(item)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                if first_error is None:
                    first_error = exc
                log.warning("universal_scanner failed %s: %s", spec.option_name, exc)

            lane.progress += 1
            if by_id:
                _PARTIAL_SNAPSHOTS[state_key] = _sort_signals(list(by_id.values()))

        # Never disguise a total broker outage/auth failure as "0 matching setups".
        if succeeded == 0 and failed > 0 and not by_id:
            assert first_error is not None
            raise first_error

        ordered = _sort_signals(list(by_id.values()))
        _PARTIAL_SNAPSHOTS[state_key] = ordered
        signal_store.upsert_signals(
            scope_id,
            dirty_rows,
            today_iso=today_iso,
            universe_count=len(universe),
            total_fno_underlyings=total_fno,
            as_of=now.isoformat(),
            spot_coverage=spot_cov,
            rules_version=RULES_VERSION,
        )
        return {
            "signals": ordered,
            "universe_count": len(universe),
            "total_fno_underlyings": total_fno,
            "succeeded": succeeded,
            "failed": failed,
            "spot_bars_seen": spot_bars_seen,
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
    """Non-blocking entry point backed by Sterling's ``ScanScheduler`` + SQLite persistence."""
    from app.services.exchanges.kite import accounts
    from app.services.scan_scheduler import scheduler as scan_scheduler

    acct = accounts.get_active(user_id)
    if not acct:
        return None, {
            "scan_state": "disconnected",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Connect Kite to load live option signals.",
        }
    if acct.is_paper:
        return None, {
            "scan_state": "simulation",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Switch to a live Kite account to view live option signals.",
        }
    if account_id and str(acct.id) != account_id:
        return None, {
            "scan_state": "account_mismatch",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Kite account changed — tap Refresh to reload.",
        }
    if not acct.connected:
        return None, {
            "scan_state": "disconnected",
            "scanned_count": 0,
            "universe_count": 0,
            "total_fno_underlyings": 0,
            "source_note": "Kite session disconnected — sign in again and tap Retry.",
        }

    lane_key = ("nifty_regime", str(user_id), str(acct.id))
    state_key = (str(user_id), str(acct.id))
    scope_id = signal_store.scope_key(user_id, str(acct.id))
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

    latest = lane.latest if lane and isinstance(lane.latest, dict) else None
    signals = (latest["signals"] if latest else None) or _PARTIAL_SNAPSHOTS.get(state_key) or []
    persisted_meta: dict[str, Any] | None = None
    # Cross-restart instant cold load: serve durable SQLite history immediately (<5ms).
    if not signals:
        persisted_rows, persisted_meta = signal_store.load_signals(
            scope_id,
            reference_date=now.date().isoformat(),
            expected_rules_version=RULES_VERSION,
        )
        if persisted_rows:
            signals = _sort_signals(persisted_rows)
            _PARTIAL_SNAPSHOTS[state_key] = signals

    if not lane:
        if force:
            return (signals if signals else None), {
                "scan_state": "scanning",
                "scanned_count": 0,
                "universe_count": (persisted_meta or {}).get("universe_count", len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS)),
                "total_fno_underlyings": (persisted_meta or {}).get("total_fno_underlyings", 0),
                "source_note": "Starting a fresh Kite scan…",
            }
        return (signals if signals else None), {
            "scan_state": "ready" if signals else "idle",
            "scanned_count": 0,
            "universe_count": (persisted_meta or {}).get("universe_count", len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS)),
            "total_fno_underlyings": (persisted_meta or {}).get("total_fno_underlyings", 0),
            "source_note": None if signals else "Another strategy scan is using Kite right now — retrying shortly.",
        }

    is_sweeping = state_key in _ACTIVE_SWEEPS or (lane.completed == 0 and lane.reason is None)
    status = "error" if lane.reason and not signals else ("scanning" if is_sweeping else "ready")
    meta_src = latest or persisted_meta or {}
    u_count = lane.total or meta_src.get("universe_count", len(INDEX_SPECS) + len(PRIORITY_FNO_STOCKS))
    note: str | None = lane.reason
    if not note and status == "scanning" and not signals:
        note = f"Checking {lane.progress}/{u_count} indices & F&O stocks — results appear automatically."
    elif not note and status == "ready" and not signals:
        if latest and int(latest.get("spot_bars_seen", 0)) == 0:
            note = "Kite returned no 15m candle data — check session status and tap Retry."
        elif is_market_open_ist(now):
            note = f"Scanned {u_count} indices & F&O stocks (last {SCAN_LOOKBACK_DAYS} days). Auto-checking every 3 min."
        else:
            note = f"Scanned {u_count} indices & F&O stocks (last {SCAN_LOOKBACK_DAYS} days). Market is closed — next scan at 09:45 IST."

    meta = {
        "scan_state": status,
        "scanned_count": lane.progress if is_sweeping else meta_src.get("universe_count", 0),
        "universe_count": u_count,
        "total_fno_underlyings": meta_src.get("total_fno_underlyings", 0),
        "source_note": note,
        "regime_context": (latest or {}).get("regime_context"),
        "gate_stats": (latest or {}).get("gate_stats"),
    }
    return (signals if signals else None), meta
