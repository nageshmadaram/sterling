"""Simple, feasible Nifty 50 option-buying signals with real multi-day history.

Combines the PDF field guide's core decision filters (Expected Move 01/20,
IV/RV & VRP 04/20 & 08/20, Gamma Regime & Flip 09/20-12/20, Theta Decay 15/20,
PCR & OI Walls 17/20-19/20, and 2:1 defined-risk payoff 20/20) into a single
deterministic long-option signal generator (``BUY CE`` / ``BUY PE``).

Data honesty:
- Uses real 1-minute NSE Nifty 50 + option candles from Sterling's bundled
  ``backend/data/nifty_options/raw.json`` archive (2026-08-24 .. 2026-08-27)
  when no live Kite account is connected or market is closed.
- Includes the 30 Dec 2026 PDF baseline breakout watch triggers (Black-76
  modeled premiums on forward 25,145, r = 6.11%), explicitly marked
  ``BASELINE_REF`` / ``historical=True`` / ``order_eligible=False``.
- Can also score live/recent Kite candles directly via ``scan_spot_and_options``
  without ever placing or automating an order.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from app.engines.nifty_regime.baseline import BASELINE_INPUTS, NIFTY_LOT_SIZE
from app.engines.nifty_regime.pricing import black76_snapshot
from app.engines.nifty_regime.risk_controls import (
    BREAKEVEN_BUFFER_PCT,
    BREAKEVEN_TRIGGER_R,
    ENTRY_END_HHMM,
    ENTRY_START_HHMM,
    EOD_EXIT_HHMM,
    MIN_INDEX_ENTRY_DTE,
    MIN_SPOT_RVOL,
    MIN_STOCK_ENTRY_DTE,
    TRAIL_DISTANCE_R,
    TRAIL_TRIGGER_R,
    compute_dte,
    compute_dynamic_trade_plan,
    compute_feed_analytics,
    empty_gate_stats,
    evaluate_entry_time_and_dte_gate,
    evaluate_market_regime_gate,
    evaluate_spot_rvol_gate,
)

_RAW_ARCHIVE_PATH = Path(__file__).resolve().parents[3] / "data" / "nifty_options" / "raw.json"

# Legacy fallback ratios kept for baseline watch templates (live/archive scans use
# premium-tier dynamic sizing from risk_controls.compute_dynamic_trade_plan).
SL_PCT = 0.20
TGT_PCT = 0.40
MAX_SIGNALS_PER_DAY = 2
MIN_COOLDOWN_BARS = 3  # 45 minutes on 15m candles

# Default is strictly intraday (15:15 IST exit). Overnight carry-forward is an
# exception allowed only for strong late-day trend closes with enough DTE,
# sized at half size or converted to a debit spread (manual event check required).
MIN_CARRY_DTE = 4
MIN_CARRY_RETURN_PCT = 10.0
MIN_CARRY_CLOSE_STRENGTH = 0.75
CARRY_SIZE_FACTOR = 0.5


def _r2(v: float) -> float:
    return round(float(v), 2)


def _ema_series(values: Sequence[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(float(v) * k + out[-1] * (1.0 - k))
    return out


def _aggregate_15m(candles: Sequence[Sequence[Any]]) -> list[dict[str, Any]]:
    """Aggregate 1-minute [ts, o, h, l, c, v] rows into 15-minute bars."""
    buckets: dict[str, list[Sequence[Any]]] = defaultdict(list)
    for row in candles:
        if len(row) < 5:
            continue
        ts_str = str(row[0])
        day = ts_str[:10]
        hh = int(ts_str[11:13])
        mm = int(ts_str[14:16])
        slot_mm = (mm // 15) * 15
        # Keep regular NSE session 09:15..15:29
        hhmm = hh * 100 + mm
        if hhmm < 915 or hhmm > 1529:
            continue
        key = f"{day}T{hh:02d}:{slot_mm:02d}"
        buckets[key].append(row)

    out: list[dict[str, Any]] = []
    for key in sorted(buckets):
        rows = buckets[key]
        out.append(
            {
                "key": key,
                "date": key[:10],
                "hhmm": key[11:16],
                "open": float(rows[0][1]),
                "high": max(float(r[2]) for r in rows),
                "low": min(float(r[3]) for r in rows),
                "close": float(rows[-1][4]),
                "volume": sum(float(r[5]) for r in rows if len(r) > 5),
            }
        )
    return out


def _pick_strike_key(spot: float, side: str, available_keys: set[str]) -> str | None:
    """Pick nearest available ATM 50-pt strike key (e.g. '24200CE')."""
    base = int(round(spot / 50.0) * 50)
    for step in (0, -50, 50, -100, 100, -150, 150, -200, 200):
        cand = f"{base + step}{side}"
        if cand in available_keys:
            return cand
    return None


def _build_option_lookup(opt_bars: Sequence[Sequence[Any]]) -> dict[str, list[dict[str, Any]]]:
    """Map 'YYYY-MM-DD' -> ordered 15-minute option bars."""
    agg = _aggregate_15m(opt_bars)
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for b in agg:
        by_day[b["date"]].append(b)
    return by_day


def _ratchet_stop(
    *,
    entry_price: float,
    initial_stop: float,
    active_stop: float,
    peak_price: float,
    stop_stage: str,
) -> tuple[float, str]:
    """Ratchet stop upward using strictly prior bars (never loosens)."""
    risk = max(0.05, float(entry_price) - float(initial_stop))
    new_stop = float(active_stop)
    new_stage = stop_stage
    if peak_price >= entry_price + TRAIL_TRIGGER_R * risk:
        cand = _r2(peak_price - TRAIL_DISTANCE_R * risk)
        if cand > new_stop:
            new_stop = cand
        new_stage = "TRAILING"
    elif peak_price >= entry_price + BREAKEVEN_TRIGGER_R * risk:
        be_stop = _r2(entry_price * (1.0 + BREAKEVEN_BUFFER_PCT))
        if be_stop > new_stop:
            new_stop = be_stop
        if new_stage == "INITIAL":
            new_stage = "BREAKEVEN_LOCK"
    return _r2(new_stop), new_stage


def _compute_r_multiple(entry_price: float, initial_stop: float, ref_price: float) -> float | None:
    risk = float(entry_price) - float(initial_stop)
    if risk <= 0.01:
        return None
    return _r2((float(ref_price) - float(entry_price)) / risk)


def _evaluate_trade_lifecycle(
    day_opt_bars: Sequence[dict[str, Any]],
    entry_hhmm: str,
    entry_price: float,
    stop_loss: float,
    target: float,
    *,
    is_live_session: bool = False,
    enable_trailing: bool = True,
) -> dict[str, Any]:
    """Walk option bars after entry with conservative BE lock & trailing stop.

    Ordering per bar (strictly zero look-ahead):
      1. Check ``low <= active_stop`` (using stop known BEFORE this bar).
      2. Check ``high >= target``.
      3. Only after surviving the bar, update ``peak_price`` and ratchet stop.
    """
    init_sl = _r2(stop_loss)
    active_sl = init_sl
    stop_stage = "INITIAL"
    peak_px = _r2(entry_price)
    after = [b for b in day_opt_bars if b["hhmm"] > entry_hhmm]
    if not after:
        return {
            "status": "ACTIVE" if is_live_session else "EOD_EXIT",
            "current_price": _r2(entry_price),
            "last_price": _r2(entry_price),
            "exit_price": None if is_live_session else _r2(entry_price),
            "exit_time": None if is_live_session else entry_hhmm,
            "initial_stop_loss": init_sl,
            "trailing_stop": active_sl,
            "stop_stage": stop_stage,
            "peak_price": peak_px,
            "exit_reason": None if is_live_session else "EOD_TIME_STOP",
            "r_multiple": 0.0,
        }

    latest_px = float(after[-1]["close"])
    status = "ACTIVE" if is_live_session else "EOD_EXIT"
    exit_px: float | None = None
    exit_time: str | None = None
    exit_reason: str | None = None

    for b in after:
        if b["hhmm"] > EOD_EXIT_HHMM and not is_live_session:
            break
        # Conservative ordering: check stop-loss before target if both hit in same bar.
        if b["low"] <= active_sl:
            status = "STOP_HIT"
            exit_px = _r2(active_sl)
            exit_time = b["hhmm"]
            exit_reason = (
                "TRAILING_STOP"
                if stop_stage == "TRAILING"
                else ("BREAKEVEN_STOP" if stop_stage == "BREAKEVEN_LOCK" else "INITIAL_STOP")
            )
            break
        if b["high"] >= target:
            status = "TARGET_HIT"
            exit_px = _r2(target)
            exit_time = b["hhmm"]
            exit_reason = "TARGET_HIT"
            peak_px = _r2(max(peak_px, float(b["high"])))
            break

        if enable_trailing:
            peak_px = _r2(max(peak_px, float(b["high"])))
            active_sl, stop_stage = _ratchet_stop(
                entry_price=entry_price,
                initial_stop=init_sl,
                active_stop=active_sl,
                peak_price=peak_px,
                stop_stage=stop_stage,
            )

    if status == "EOD_EXIT" and exit_px is None:
        eod_candidates = [b for b in after if b["hhmm"] <= EOD_EXIT_HHMM]
        eod_bar = eod_candidates[-1] if eod_candidates else after[-1]
        exit_px = _r2(eod_bar["close"])
        exit_time = eod_bar["hhmm"]
        exit_reason = "EOD_TIME_STOP"
        # Use actual last traded bar of the session for current_price fallback
        # so unhit EOD rows don't lag behind official close by the 15:15–15:30 move.
        latest_px = float(after[-1]["close"])

    cur_px = _r2(latest_px if status == "EOD_EXIT" else (exit_px if exit_px is not None else latest_px))
    return {
        "status": status,
        "current_price": cur_px,
        "last_price": _r2(latest_px),
        "exit_price": exit_px,
        "exit_time": exit_time,
        "initial_stop_loss": init_sl,
        "trailing_stop": _r2(active_sl),
        "stop_stage": stop_stage,
        "peak_price": _r2(peak_px),
        "exit_reason": exit_reason,
        "r_multiple": _compute_r_multiple(entry_price, init_sl, exit_px if exit_px is not None else cur_px),
    }


def _eval_carry_day_bars(
    day_bars: Sequence[dict[str, Any]],
    stop_loss: float,
    target: float,
    *,
    is_live_today: bool = False,
    entry_price: float | None = None,
    initial_stop: float | None = None,
    peak_price: float | None = None,
    stop_stage: str = "INITIAL",
    enable_trailing: bool = True,
) -> dict[str, Any]:
    """Evaluate one subsequent session for a carried-forward long option.

    Checks bar open for overnight gaps first, checks stop-loss before target
    if both touch inside the same bar, and ratchets trailing/breakeven stops
    strictly after surviving each bar.
    """
    init_sl = _r2(initial_stop if initial_stop is not None else stop_loss)
    active_sl = _r2(stop_loss)
    stage = stop_stage or "INITIAL"
    peak_px = _r2(peak_price if peak_price is not None else (entry_price if entry_price is not None else stop_loss))
    latest_px = float(day_bars[-1]["close"])
    status = "ACTIVE" if is_live_today else "CARRIED"
    exit_px: float | None = None
    exit_time: str | None = None
    exit_reason: str | None = None

    for b in day_bars:
        if b["open"] <= active_sl:
            status = "STOP_HIT"
            exit_px = _r2(b["open"])
            exit_time = b["hhmm"]
            exit_reason = (
                "TRAILING_STOP"
                if stage == "TRAILING"
                else ("BREAKEVEN_STOP" if stage == "BREAKEVEN_LOCK" else "GAP_STOP")
            )
            break
        if b["open"] >= target:
            status = "TARGET_HIT"
            exit_px = _r2(b["open"])
            exit_time = b["hhmm"]
            exit_reason = "GAP_TARGET"
            break
        if b["low"] <= active_sl:
            status = "STOP_HIT"
            exit_px = _r2(active_sl)
            exit_time = b["hhmm"]
            exit_reason = (
                "TRAILING_STOP"
                if stage == "TRAILING"
                else ("BREAKEVEN_STOP" if stage == "BREAKEVEN_LOCK" else "INITIAL_STOP")
            )
            break
        if b["high"] >= target:
            status = "TARGET_HIT"
            exit_px = _r2(target)
            exit_time = b["hhmm"]
            exit_reason = "TARGET_HIT"
            peak_px = _r2(max(peak_px, float(b["high"])))
            break

        if enable_trailing and entry_price is not None and entry_price > 0:
            peak_px = _r2(max(peak_px, float(b["high"])))
            active_sl, stage = _ratchet_stop(
                entry_price=entry_price,
                initial_stop=init_sl,
                active_stop=active_sl,
                peak_price=peak_px,
                stop_stage=stage,
            )

    cur_px = _r2(exit_px if exit_px is not None else latest_px)
    return {
        "status": status,
        "current_price": cur_px,
        "exit_price": exit_px,
        "exit_time": exit_time,
        "initial_stop_loss": init_sl,
        "trailing_stop": _r2(active_sl),
        "stop_stage": stage,
        "peak_price": _r2(peak_px),
        "exit_reason": exit_reason,
        "r_multiple": _compute_r_multiple(entry_price, init_sl, cur_px) if entry_price else None,
    }


def evaluate_overnight_carry_exception(
    origin_signal: Mapping[str, Any],
    day0_bars: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Check whether an unhit ``EOD_EXIT`` long option qualifies for overnight C/F.

    Intraday 15:15 exit is the default. Overnight carry-forward is an exception
    requiring ALL of:
      1. ``DTE >= MIN_CARRY_DTE`` (4 calendar days — avoids expiry theta/gamma crush).
      2. ``EOD return >= +MIN_CARRY_RETURN_PCT`` (+10% — never carry losers/chop).
      3. Strong late-day close in the top 25% of the post-entry option range.
      4. Spot closed on the trade's side of entry (CE: above entry, PE: below).

    Live economic/earnings event feeds are not wired yet, so ``carry_event_note``
    always reminds the trader to verify there is no major overnight event.
    """
    session_date = str(origin_signal.get("session_date") or "")[:10]
    expiry = str(origin_signal.get("expiry") or "")[:10]
    entry_px = float(origin_signal.get("entry_price") or 0.0)
    eod_px = float(origin_signal.get("current_price") or 0.0)
    entry_hhmm = str(origin_signal.get("signal_time") or "")[:5]
    side = str(origin_signal.get("side") or "").upper()
    spot_entry = float(origin_signal.get("spot_at_entry") or 0.0)
    spot_eod = float(origin_signal.get("spot_current") or 0.0)

    reasons: list[str] = []

    dte: int | None = None
    try:
        if session_date and expiry:
            dte = (datetime.strptime(expiry, "%Y-%m-%d").date() - datetime.strptime(session_date, "%Y-%m-%d").date()).days
    except ValueError:
        dte = None
    if dte is None or dte < MIN_CARRY_DTE:
        reasons.append(f"DTE {dte if dte is not None else '?'} < {MIN_CARRY_DTE}")

    eod_pct = _r2(((eod_px - entry_px) / entry_px) * 100.0) if entry_px > 0 else 0.0
    if eod_pct < MIN_CARRY_RETURN_PCT:
        reasons.append(f"EOD {eod_pct:+.1f}% < +{int(MIN_CARRY_RETURN_PCT)}%")

    close_strength: float | None = None
    if day0_bars:
        window = [b for b in day0_bars if (not entry_hhmm or str(b["hhmm"]) >= entry_hhmm) and str(b["hhmm"]) <= EOD_EXIT_HHMM]
        if not window:
            window = list(day0_bars)
        hi = max(float(b["high"]) for b in window)
        lo = min(float(b["low"]) for b in window)
        last_close = float(window[-1]["close"])
        if hi > lo:
            close_strength = round((last_close - lo) / (hi - lo), 2)
    if close_strength is None:
        reasons.append("Close strength unavailable")
    elif close_strength < MIN_CARRY_CLOSE_STRENGTH:
        reasons.append(f"Close {int(round(close_strength * 100))}% < {int(MIN_CARRY_CLOSE_STRENGTH * 100)}%")

    if spot_entry > 0 and spot_eod > 0:
        if side == "CE" and spot_eod <= spot_entry:
            reasons.append("Spot below entry")
        elif side == "PE" and spot_eod >= spot_entry:
            reasons.append("Spot above entry")

    eligible = len(reasons) == 0
    event_note = "Verify no overnight event/earnings"
    if eligible:
        summary = (
            f"Exception C/F · {eod_pct:+.1f}% EOD · {dte} DTE · "
            f"top {max(1, int(round((1.0 - close_strength) * 100)))}% close · "
            f"½ size or debit spread ({event_note})"
        )
    else:
        summary = f"Intraday exit @ {EOD_EXIT_HHMM} — {', '.join(reasons)}"

    return {
        "carry_eligible": eligible,
        "carry_size_factor": CARRY_SIZE_FACTOR if eligible else 0.0,
        "carry_structure": "half_size_or_debit_spread" if eligible else "intraday_eod_exit",
        "carry_dte": dte,
        "carry_eod_pct": eod_pct,
        "carry_close_strength": close_strength,
        "carry_event_checked": False,
        "carry_event_note": event_note,
        "carry_reason": summary,
    }


def expand_carry_forward_signals(
    origin_signal: dict[str, Any],
    opt_bars_by_day: Mapping[str, Sequence[dict[str, Any]]],
    *,
    today_iso: str = "",
    market_open: bool = False,
    spot_by_day: Mapping[str, float] | None = None,
    exception_only: bool = True,
) -> list[dict[str, Any]]:
    """Carry forward only exception-qualifying ``EOD_EXIT`` signals onto subsequent days.

    Default policy is strictly intraday (``15:15 IST`` exit). When
    ``exception_only=True`` (production default), an unresolved ``EOD_EXIT`` row
    is carried forward ONLY if :func:`evaluate_overnight_carry_exception` passes
    (>=4 DTE, >=+10% EOD, top-25% strong close, spot aligned), tagged with
    half-size / debit-spread guidance and a manual event-risk reminder.
    """
    chain: list[dict[str, Any]] = [origin_signal]
    if origin_signal.get("status") != "EOD_EXIT":
        return chain

    origin_date = str(origin_signal["session_date"])
    carry_meta = evaluate_overnight_carry_exception(origin_signal, opt_bars_by_day.get(origin_date))
    origin_signal.update(carry_meta)
    if exception_only and not carry_meta["carry_eligible"]:
        return chain

    entry_px = float(origin_signal["entry_price"])
    init_sl = float(origin_signal.get("initial_stop_loss") or origin_signal["stop_loss"])
    active_sl = float(origin_signal.get("trailing_stop") or init_sl)
    active_peak = float(origin_signal.get("peak_price") or entry_px)
    active_stage = str(origin_signal.get("stop_stage") or "INITIAL")
    tgt_px = float(origin_signal["target"])
    lot_size = int(origin_signal.get("lot_size") or 1)
    expiry = str(origin_signal.get("expiry") or "")[:10]
    future_days = sorted(
        d
        for d in opt_bars_by_day.keys()
        if d > origin_date and opt_bars_by_day[d] and (not expiry or d <= expiry)
    )

    for offset, next_day in enumerate(future_days, start=1):
        day_bars = opt_bars_by_day[next_day]
        is_live_today = bool(today_iso and next_day == today_iso and market_open)
        outcome = _eval_carry_day_bars(
            day_bars,
            active_sl,
            tgt_px,
            is_live_today=is_live_today,
            entry_price=entry_px,
            initial_stop=init_sl,
            peak_price=active_peak,
            stop_stage=active_stage,
        )
        active_sl = float(outcome["trailing_stop"])
        active_peak = float(outcome["peak_price"])
        active_stage = str(outcome["stop_stage"])
        cur_px = float(outcome["current_price"])
        pts_diff = _r2(cur_px - entry_px)
        pts_pct = _r2((pts_diff / entry_px) * 100.0) if entry_px > 0 else 0.0
        cf_id = f"{origin_signal['id']}-cf-{next_day}"

        prev = chain[-1]
        prev["carried_to_date"] = next_day
        prev["carried_to_id"] = cf_id

        cf_row = {
            **origin_signal,
            "id": cf_id,
            "session_date": next_day,
            "signal_time": f"{day_bars[0]['hhmm']} IST",
            "current_price": cur_px,
            "points_diff": pts_diff,
            "points_pct": pts_pct,
            "pnl_per_lot_inr": _r2(pts_diff * lot_size),
            "initial_stop_loss": _r2(init_sl),
            "trailing_stop": _r2(active_sl),
            "stop_stage": active_stage,
            "peak_price": _r2(active_peak),
            "exit_reason": outcome["exit_reason"],
            "r_multiple": outcome["r_multiple"],
            "exit_price": outcome["exit_price"],
            "exit_time": f"{outcome['exit_time']} IST" if outcome["exit_time"] else None,
            "status": outcome["status"],
            "spot_current": _r2(spot_by_day[next_day]) if spot_by_day and next_day in spot_by_day else origin_signal["spot_current"],
            "carried_forward": True,
            "days_held": offset + 1,
            "origin_id": origin_signal["id"],
            "origin_date": origin_date,
            "origin_time": origin_signal["signal_time"],
            "origin_entry_price": origin_signal["entry_price"],
            "origin_price_eod": origin_signal["current_price"],
            "origin_status": origin_signal["status"],
            "origin_spot": origin_signal["spot_at_entry"],
            "origin_reason": origin_signal["reason"],
            "carried_to_date": None,
            "carried_to_id": None,
            "historical": not (is_live_today and outcome["status"] == "ACTIVE"),
            "order_eligible": False,
        }
        chain.append(cf_row)
        if outcome["status"] in ("STOP_HIT", "TARGET_HIT"):
            break

    return chain


def scan_archive_sessions(
    *,
    raw_path: Path = _RAW_ARCHIVE_PATH,
    lot_size: int = NIFTY_LOT_SIZE,
) -> list[dict[str, Any]]:
    """Generate deterministic PDF-filtered BUY CE / BUY PE signals from real archive candles."""
    if not raw_path.is_file():
        return []
    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    spot_bars_15m = _aggregate_15m(payload.get("spot_candles", []))
    options_map: Mapping[str, Sequence[Sequence[Any]]] = payload.get("options", {})
    expiry = str(payload.get("expiry", ""))
    available_keys = set(options_map.keys())
    opt_by_key = {k: _build_option_lookup(v) for k, v in options_map.items()}

    # Continuous EMA9 / EMA21 across multi-day 15m spot tape (no look-ahead).
    closes = [b["close"] for b in spot_bars_15m]
    ema9 = _ema_series(closes, 9)
    ema21 = _ema_series(closes, 21)

    day_indices: dict[str, list[int]] = defaultdict(list)
    for idx, b in enumerate(spot_bars_15m):
        day_indices[b["date"]].append(idx)

    spot_by_day = {d: spot_bars_15m[idxs_d[-1]]["close"] for d, idxs_d in day_indices.items()}
    signals: list[dict[str, Any]] = []
    for day in sorted(day_indices.keys(), reverse=True):
        idxs = day_indices[day]
        # Opening Range = first two 15m bars (09:15–09:45 IST)
        or_bars = [spot_bars_15m[i] for i in idxs if spot_bars_15m[i]["hhmm"] in ("09:15", "09:30")]
        if len(or_bars) < 2:
            continue
        or_high = max(b["high"] for b in or_bars)
        or_low = min(b["low"] for b in or_bars)
        or_range = max(or_high - or_low, 1.0)
        eod_spot = spot_bars_15m[idxs[-1]]["close"]

        taken_today = 0
        last_entry_pos = -999
        used_sides: set[str] = set()

        for pos, i in enumerate(idxs):
            if taken_today >= MAX_SIGNALS_PER_DAY or (pos - last_entry_pos) < MIN_COOLDOWN_BARS:
                continue
            bar = spot_bars_15m[i]
            if bar["hhmm"] < ENTRY_START_HHMM or bar["hhmm"] > ENTRY_END_HHMM:
                continue

            prev_bar = spot_bars_15m[i - 1] if i > 0 else bar
            bar_range = bar["high"] - bar["low"]
            avg_range = sum(spot_bars_15m[j]["high"] - spot_bars_15m[j]["low"] for j in range(max(0, i - 6), i)) / max(1, min(6, i))
            range_ok = bar_range >= 0.55 * avg_range

            side: str | None = None
            setup_name = ""
            reason = ""
            concepts = ["01/20", "04/20", "15/20", "20/20"]

            bullish_break = bar["close"] > or_high and ema9[i] > ema21[i] and bar["close"] > bar["open"]
            bearish_break = bar["close"] < or_low and ema9[i] < ema21[i] and bar["close"] < bar["open"]
            prev_bull_ok = prev_bar["close"] <= or_high or "CE" not in used_sides
            prev_bear_ok = prev_bar["close"] >= or_low or "PE" not in used_sides

            if bullish_break and range_ok and prev_bull_ok and "CE" not in used_sides:
                side = "CE"
                setup_name = "OR Breakout Long"
                reason = f"Closed > OR high ({or_high:.0f}) with EMA9>EMA21 · Defined 2:1 R:R"
                concepts.extend(["10/20", "11/20"])
            elif bearish_break and range_ok and prev_bear_ok and "PE" not in used_sides:
                side = "PE"
                setup_name = "OR Breakdown Long"
                reason = f"Closed < OR low ({or_low:.0f}) with EMA9<EMA21 · Defined 2:1 R:R"
                concepts.extend(["11/20", "12/20"])

            if side is None:
                continue

            opt_key = _pick_strike_key(bar["close"], side, available_keys)
            if not opt_key:
                continue
            day_opt_bars = opt_by_key[opt_key].get(day, [])
            entry_bar = next((ob for ob in day_opt_bars if ob["hhmm"] == bar["hhmm"]), None)
            if not entry_bar or entry_bar["close"] <= 5.0:
                continue

            entry_px = _r2(entry_bar["close"])
            strike = int(opt_key[:-2])
            dte_gate = evaluate_entry_time_and_dte_gate(
                session_date=day,
                hhmm=bar["hhmm"],
                expiry=expiry,
                asset_class="index",
            )
            if not dte_gate["allowed"]:
                continue
            rvol_gate = evaluate_spot_rvol_gate(spot_bars_15m, i, asset_class="index")
            if not rvol_gate["allowed"]:
                continue
            plan = compute_dynamic_trade_plan(
                entry_price=entry_px,
                lot_size=lot_size,
                dte=dte_gate["dte"],
                dte_size_factor=dte_gate["size_factor"],
            )
            sl_px = plan["stop_loss"]
            tgt_px = plan["target"]
            life = _evaluate_trade_lifecycle(day_opt_bars, bar["hhmm"], entry_px, sl_px, tgt_px, is_live_session=False)
            cur_px = float(life["current_price"])
            pts_diff = _r2(cur_px - entry_px)
            pts_pct = _r2((pts_diff / entry_px) * 100.0)
            feasibility = min(92, max(62, int(round(68 + (bar_range / max(or_range, 1.0)) * 22))))

            origin_sig = {
                "id": f"archive-{day}-{bar['hhmm'].replace(':', '')}-{opt_key}",
                "session_date": day,
                "signal_time": f"{bar['hhmm']} IST",
                "symbol": f"NIFTY{expiry.replace('-', '')[2:]}{strike}{side}",
                "display_contract": f"NIFTY {strike} {side}",
                "underlying": "NIFTY",
                "asset_class": "index",
                "strike": strike,
                "side": side,
                "action": "BUY",
                "expiry": expiry,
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
                "entry_dte": dte_gate["dte"],
                "dte_tier": dte_gate["dte_tier"],
                "rvol": rvol_gate["rvol"],
                "rvol_status": rvol_gate["status"],
                "spread_pct": None,
                "spread_status": "n/a_historical",
                "spread_checked": False,
                "vix": None,
                "vix_checked": False,
                "iv_checked": False,
                "event_checked": False,
                "exit_price": life["exit_price"],
                "exit_time": f"{life['exit_time']} IST" if life["exit_time"] else None,
                "status": life["status"],
                "spot_at_entry": _r2(bar["close"]),
                "spot_current": _r2(eod_spot),
                "feasibility_score": feasibility,
                "setup_name": setup_name,
                "pdf_concepts": concepts,
                "reason": reason,
                "data_source": "archive_raw_json",
                "historical": True,
                "order_eligible": False,
            }
            signals.extend(
                expand_carry_forward_signals(origin_sig, opt_by_key[opt_key], spot_by_day=spot_by_day)
            )
            taken_today += 1
            last_entry_pos = pos
            used_sides.add(side)

    return signals


def build_pdf_baseline_watch_signals() -> list[dict[str, Any]]:
    """Derive 2 feasible breakout watch setups from the 30 Dec 2026 PDF baseline.

    Marked ``BASELINE_REF`` / ``historical=True`` / ``order_eligible=False``
    because premiums are Black-76 modeled off static 30 Dec 2026 bhavcopy inputs,
    NOT live executable quotes.
    """
    b = BASELINE_INPUTS
    atm = int(round(b.forward / 100.0) * 100)  # 25100
    ce_snap = black76_snapshot(
        forward=b.forward,
        strike=atm,
        dte=b.dte,
        sigma=b.atm_iv,
        risk_free_rate=b.risk_free_rate,
        side="CE",
    )
    pe_snap = black76_snapshot(
        forward=b.forward,
        strike=atm,
        dte=b.dte,
        sigma=b.atm_iv,
        risk_free_rate=b.risk_free_rate,
        side="PE",
    )
    ce_px = float(ce_snap["price"])
    pe_px = float(pe_snap["price"])

    return [
        {
            "id": "pdf-2026-12-30-25100CE",
            "session_date": b.as_of_date,
            "signal_time": "15:30 IST (Watch)",
            "symbol": f"NIFTY27105{atm}CE",
            "display_contract": f"NIFTY {atm} CE",
            "underlying": "NIFTY",
            "asset_class": "index",
            "strike": atm,
            "side": "CE",
            "action": "BUY",
            "expiry": b.weekly_expiry,
            "lot_size": b.lot_size,
            "entry_price": _r2(ce_px),
            "current_price": _r2(ce_px),
            "points_diff": 0.0,
            "points_pct": 0.0,
            "pnl_per_lot_inr": 0.0,
            "stop_loss": _r2(ce_px * (1.0 - SL_PCT)),
            "target": _r2(ce_px * (1.0 + TGT_PCT)),
            "exit_price": None,
            "exit_time": None,
            "status": "BASELINE_REF",
            "spot_at_entry": _r2(b.call_wall),
            "spot_current": _r2(b.spot),
            "feasibility_score": 74,
            "setup_name": "Call Wall Squeeze",
            "pdf_concepts": ["01/20", "06/20", "10/20", "19/20"],
            "reason": f"Trigger if spot clears {int(b.call_wall)} CE wall · Low IVR 22.5% · 2:1 R:R",
            "data_source": "pdf_baseline_2026_12_30",
            "historical": True,
            "order_eligible": False,
        },
        {
            "id": "pdf-2026-12-30-25100PE",
            "session_date": b.as_of_date,
            "signal_time": "15:30 IST (Watch)",
            "symbol": f"NIFTY27105{atm}PE",
            "display_contract": f"NIFTY {atm} PE",
            "underlying": "NIFTY",
            "asset_class": "index",
            "strike": atm,
            "side": "PE",
            "action": "BUY",
            "expiry": b.weekly_expiry,
            "lot_size": b.lot_size,
            "entry_price": _r2(pe_px),
            "current_price": _r2(pe_px),
            "points_diff": 0.0,
            "points_pct": 0.0,
            "pnl_per_lot_inr": 0.0,
            "stop_loss": _r2(pe_px * (1.0 - SL_PCT)),
            "target": _r2(pe_px * (1.0 + TGT_PCT)),
            "exit_price": None,
            "exit_time": None,
            "status": "BASELINE_REF",
            "spot_at_entry": _r2(b.gamma_flip),
            "spot_current": _r2(b.spot),
            "feasibility_score": 81,
            "setup_name": "Gamma Flip Break",
            "pdf_concepts": ["01/20", "11/20", "12/20", "17/20"],
            "reason": f"Trigger if spot breaks < {int(b.gamma_flip)} flip (-Γ flow) · PCR 0.53",
            "data_source": "pdf_baseline_2026_12_30",
            "historical": True,
            "order_eligible": False,
        },
    ]


def build_signals_feed(
    *,
    session_date: str | None = None,
    scope: str | None = None,
    live_signals: Sequence[dict[str, Any]] | None = None,
    source_label: str = "historical_archive",
    source_note: str | None = None,
    market_open: bool = False,
    as_of: str | None = None,
    include_watch: bool = False,
    scan_state: str = "fallback",
    scanned_count: int = 0,
    universe_count: int = 0,
    total_fno_underlyings: int = 0,
    include_archive: bool = True,
    regime_context: Mapping[str, Any] | None = None,
    gate_stats: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Combine live/recent Kite signals (if supplied) with optional archive history.

    Static PDF baseline watch levels (``BASELINE_REF``) are excluded by default
    so every row shown is a real triggered trade with entry, stop-loss, target,
    and outcome/live tracking. Live routes pass ``include_archive=False`` so
    disconnected, scanning, errored, or genuinely empty states never silently
    fall back to stale August 2026 sample trades.
    """
    combined: list[dict[str, Any]] = []
    if live_signals:
        combined.extend(live_signals)
    elif include_archive:
        if include_watch:
            combined.extend(build_pdf_baseline_watch_signals())
        combined.extend(scan_archive_sessions())

    # Sort newest session first, then latest signal time first.
    combined.sort(key=lambda s: (s["session_date"], s["signal_time"], s.get("underlying", "")), reverse=True)

    index_count = sum(1 for s in combined if s.get("asset_class", "index") == "index")
    stock_count = sum(1 for s in combined if s.get("asset_class") == "stock")

    if scope == "indices":
        scoped = [s for s in combined if s.get("asset_class", "index") == "index"]
    elif scope == "stocks":
        scoped = [s for s in combined if s.get("asset_class") == "stock"]
    else:
        scoped = combined

    counts: dict[str, int] = defaultdict(int)
    for row in scoped:
        counts[row["session_date"]] += 1
    sessions = [
        {"date": d, "count": counts[d], "label": d}
        for d in sorted(counts.keys(), reverse=True)
    ]

    filtered = [s for s in scoped if (not session_date or session_date == "all" or s["session_date"] == session_date)]
    terminal_closed = [
        s for s in filtered
        if s["status"] in ("TARGET_HIT", "STOP_HIT", "EOD_EXIT", "CARRIED")
        and not s.get("carried_to_date")
    ]
    wins = sum(1 for s in terminal_closed if float(s["points_diff"]) > 0)
    losses = sum(1 for s in terminal_closed if float(s["points_diff"]) < 0)
    net_pts = _r2(sum(float(s["points_diff"]) for s in terminal_closed))
    active_count = sum(1 for s in filtered if s["status"] == "ACTIVE")
    carried_count = sum(1 for s in filtered if s.get("carried_forward"))
    analytics = compute_feed_analytics(terminal_closed)

    return {
        "source": source_label,
        "source_note": source_note,
        "scan_state": scan_state,
        "scanned_count": scanned_count,
        "universe_count": universe_count,
        "total_fno_underlyings": total_fno_underlyings,
        "index_count": index_count,
        "stock_count": stock_count,
        "market_open": market_open,
        "as_of": as_of or datetime.now(timezone.utc).isoformat(),
        "total_signals": len(filtered),
        "active_count": active_count,
        "carried_count": carried_count,
        "closed_count": len(terminal_closed),
        "wins": wins,
        "losses": losses,
        "net_points": net_pts,
        "analytics": analytics,
        "regime_context": dict(regime_context) if regime_context else evaluate_market_regime_gate(),
        "gate_stats": dict(gate_stats) if gate_stats else empty_gate_stats(),
        "sessions": sessions,
        "signals": filtered,
        "rules_summary": {
            "style": "Intraday-first long-option defined-risk (BUY CE / BUY PE) — ≥2:1 R:R",
            "stop_loss_pct": int(SL_PCT * 100),
            "target_pct": int(TGT_PCT * 100),
            "dynamic_tiers": "<₹40: 25/50% · ₹40–200: 18/38% · >₹200: 14/30%",
            "trailing_policy": f"BE lock at +{BREAKEVEN_TRIGGER_R:.1f}R (+{int(BREAKEVEN_BUFFER_PCT * 100)}%) · Trail {TRAIL_DISTANCE_R:.2f}R behind peak from +{TRAIL_TRIGGER_R:.1f}R",
            "entry_gates": f"VIX < 26 (½ size ≥20) · DTE ≥{MIN_INDEX_ENTRY_DTE} idx / ≥{MIN_STOCK_ENTRY_DTE} stk · RVOL ≥{MIN_SPOT_RVOL:.1f}× (stk) · Live spread ≤1.5/2.0%",
            "entry_window": f"{ENTRY_START_HHMM}–{ENTRY_END_HHMM} IST",
            "eod_exit": f"{EOD_EXIT_HHMM} IST (hard intraday time stop)",
            "overnight_policy": (
                f"Exception C/F only: ≥{MIN_CARRY_DTE} DTE, ≥+{int(MIN_CARRY_RETURN_PCT)}% EOD, "
                f"top {int(round((1.0 - MIN_CARRY_CLOSE_STRENGTH) * 100))}% close & spot aligned "
                f"(½ size or debit spread; verify no overnight event)"
            ),
            "pdf_filters": "OR breakout + EMA9/EMA21 + range expansion + VIX/DTE/RVOL/spread gates + dynamic SL/Tgt + BE/trailing stop",
        },
        "read_only": True,
        "auto_execution": False,
        "disclaimer": "Manual review only — clicking Buy opens Sterling's order ticket for confirmation. Never places automatic orders.",
    }
