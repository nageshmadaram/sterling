"""Dynamic risk controls, entry gates, and trade-management helpers for Nifty Regime.

Pure stdlib module (zero pydantic/numpy dependency) so it runs identically in
production, background scan lanes, and lightweight unit-test environments.

Strictly read-only decision-support analytics — never places or authorizes orders.
"""
from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Any, Mapping, Sequence

# Bump whenever entry/exit/SL/target/gate logic changes so signal_store
# automatically discards stale rows from older rule sets instead of mixing them.
RULES_VERSION = "v2-intraday-dynamic"

# --- Hard intraday time & DTE entry gates ---
ENTRY_START_HHMM = "09:45"
ENTRY_END_HHMM = "14:00"  # Tightened from 14:30 to avoid late-day theta chop
EOD_EXIT_HHMM = "15:15"   # Hard intraday time stop (exception C/F handled separately)

MIN_INDEX_ENTRY_DTE = 1   # Block 0-DTE expiry-day gamma/theta lottery entries
MIN_STOCK_ENTRY_DTE = 2   # Avoid final-day liquidity / physical settlement risk

# --- Market regime / VIX / IV gates ---
VIX_CAUTION_LEVEL = 20.0  # Matches engine.py PB4_STRESS_DEFENSIVE threshold
VIX_BLOCK_LEVEL = 26.0    # Matches engine.py EXTREME_VOL_STRESS_CASH_PREFERRED
MAX_INDEX_IV = 0.65       # 65% annualized decimal IV cap
MAX_STOCK_IV = 0.90       # 90% annualized decimal IV cap
MAX_IV_RV_SPREAD_PTS = 10.0

# --- Spot volume (RVOL) & live option spread gates ---
MIN_SPOT_RVOL = 1.20
MAX_INDEX_SPREAD_PCT = 1.50
MAX_STOCK_SPREAD_PCT = 2.00

# --- Dynamic sizing reference (advisory only) ---
DEFAULT_RISK_BUDGET_INR = 5000.0

# --- Trailing stop & breakeven lock (in multiples of initial risk R) ---
BREAKEVEN_TRIGGER_R = 1.0
BREAKEVEN_BUFFER_PCT = 0.01  # +1% over entry helps offset round-trip costs
TRAIL_TRIGGER_R = 1.5
TRAIL_DISTANCE_R = 0.75


def _r2(v: float) -> float:
    return round(float(v), 2)


def _finite_pos(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if isfinite(f) and f > 0 else None


def compute_dte(session_date: str, expiry: str) -> int | None:
    s = str(session_date or "")[:10]
    e = str(expiry or "")[:10]
    if not s or not e:
        return None
    try:
        return (datetime.strptime(e, "%Y-%m-%d").date() - datetime.strptime(s, "%Y-%m-%d").date()).days
    except ValueError:
        return None


def evaluate_entry_time_and_dte_gate(
    *,
    session_date: str,
    hhmm: str,
    expiry: str,
    asset_class: str = "index",
) -> dict[str, Any]:
    """Enforce hard intraday entry cutoff and minimum DTE rules."""
    t = str(hhmm or "")[:5]
    if t < ENTRY_START_HHMM or t > ENTRY_END_HHMM:
        return {
            "allowed": False,
            "gate": "time_window",
            "dte": compute_dte(session_date, expiry),
            "size_factor": 0.0,
            "reason": f"Outside entry window ({ENTRY_START_HHMM}–{ENTRY_END_HHMM} IST)",
        }

    dte = compute_dte(session_date, expiry)
    min_dte = MIN_STOCK_ENTRY_DTE if asset_class == "stock" else MIN_INDEX_ENTRY_DTE
    if dte is not None and dte < min_dte:
        return {
            "allowed": False,
            "gate": "dte",
            "dte": dte,
            "size_factor": 0.0,
            "reason": f"DTE {dte} < {min_dte} min ({'stock' if asset_class == 'stock' else 'index'})",
        }

    near_expiry = dte is not None and dte <= (2 if asset_class == "stock" else 1)
    return {
        "allowed": True,
        "gate": "ok",
        "dte": dte,
        "dte_tier": "near_expiry" if near_expiry else ("unknown" if dte is None else "normal"),
        "size_factor": 0.5 if near_expiry else 1.0,
        "reason": f"Near expiry ({dte} DTE) — ½ size" if near_expiry else f"{dte} DTE" if dte is not None else "DTE unknown",
    }


def evaluate_market_regime_gate(
    *,
    vix: float | None = None,
    iv_decimal: float | None = None,
    rv20_decimal: float | None = None,
    asset_class: str = "index",
) -> dict[str, Any]:
    """Gate long-option entries on live India VIX and optional IV/VRP readings.

    Never fabricates a pass when live VIX/IV inputs are absent — records explicit
    ``*_checked`` flags so callers and UI stay honest.
    """
    vix_val = _finite_pos(vix)
    iv_val = _finite_pos(iv_decimal)
    rv_val = _finite_pos(rv20_decimal)

    regime_label = "Unknown"
    status = "ALLOW"
    size_factor = 1.0
    reasons: list[str] = []

    if vix_val is not None:
        if vix_val >= VIX_BLOCK_LEVEL:
            regime_label = "Extreme Stress"
            status = "BLOCK"
            size_factor = 0.0
            reasons.append(f"India VIX {vix_val:.2f} ≥ {VIX_BLOCK_LEVEL:.0f} (cash preferred)")
        elif vix_val >= VIX_CAUTION_LEVEL:
            regime_label = "Elevated Vol"
            status = "CAUTION"
            size_factor = 0.5
            reasons.append(f"India VIX {vix_val:.2f} ≥ {VIX_CAUTION_LEVEL:.0f} (½ size)")
        elif vix_val < 15.5:
            regime_label = "Low Vol Trend"
            reasons.append(f"India VIX {vix_val:.2f} (calm debit backdrop)")
        else:
            regime_label = "Normal Vol"
            reasons.append(f"India VIX {vix_val:.2f}")

    iv_checked = iv_val is not None
    iv_cap = MAX_STOCK_IV if asset_class == "stock" else MAX_INDEX_IV
    vrp_pts: float | None = None
    if iv_val is not None:
        if iv_val > iv_cap:
            status = "BLOCK"
            size_factor = 0.0
            reasons.append(f"IV {iv_val * 100:.1f}% > {iv_cap * 100:.0f}% cap")
        if rv_val is not None:
            vrp_pts = _r2((iv_val - rv_val) * 100.0)
            if vrp_pts > MAX_IV_RV_SPREAD_PTS:
                status = "BLOCK"
                size_factor = 0.0
                reasons.append(f"VRP {vrp_pts:+.1f} pts > +{MAX_IV_RV_SPREAD_PTS:.0f} (expensive vol)")

    if not reasons:
        reasons.append("Live VIX/IV unavailable")

    return {
        "allowed": status != "BLOCK",
        "gate": "regime_vix" if vix_val is not None and status == "BLOCK" else ("iv" if iv_checked and status == "BLOCK" else "ok"),
        "status": status,
        "regime_label": regime_label,
        "vix": _r2(vix_val) if vix_val is not None else None,
        "vix_checked": vix_val is not None,
        "iv_pct": _r2(iv_val * 100.0) if iv_val is not None else None,
        "iv_checked": iv_checked,
        "vrp_pts": vrp_pts,
        "event_checked": False,
        "event_note": "Verify no earnings/macro event",
        "size_factor": size_factor,
        "reason": " · ".join(reasons),
    }


def evaluate_spot_rvol_gate(
    bars: Sequence[Mapping[str, Any]],
    index: int,
    *,
    asset_class: str = "index",
    min_rvol: float = MIN_SPOT_RVOL,
) -> dict[str, Any]:
    """Check relative spot volume (RVOL) against the prior 6 bars.

    NSE index spot feeds report ``volume = 0``, so indices with zero trailing
    volume are honestly marked ``n/a_index`` instead of being falsely blocked.
    """
    if index < 0 or index >= len(bars):
        return {"allowed": True, "rvol": None, "status": "n/a", "checked": False}
    cur_vol = float(bars[index].get("volume") or 0.0)
    prev_vols = [float(bars[j].get("volume") or 0.0) for j in range(max(0, index - 6), index)]
    pos_prev = [v for v in prev_vols if v > 0]

    if not pos_prev:
        status = "n/a_index" if asset_class == "index" else "n/a_no_vol"
        return {"allowed": True, "rvol": None, "status": status, "checked": False}

    avg_vol = sum(prev_vols) / max(1, len(prev_vols))
    if avg_vol <= 0:
        return {"allowed": True, "rvol": None, "status": "n/a_no_vol", "checked": False}

    rvol = round(cur_vol / avg_vol, 2)
    allowed = rvol >= min_rvol
    return {
        "allowed": allowed,
        "rvol": rvol,
        "status": "pass" if allowed else "blocked",
        "checked": True,
        "reason": f"RVOL {rvol:.2f}× ({'≥' if allowed else '<'} {min_rvol:.2f}×)",
    }


def evaluate_bid_ask_spread_gate(
    quote: Mapping[str, Any] | None,
    *,
    asset_class: str = "index",
    historical: bool = False,
) -> dict[str, Any]:
    """Check top-of-book bid-ask spread % from a live Kite quote dict.

    Historical bars have no L2 depth snapshot, so they are honestly tagged
    ``n/a_historical`` instead of faking a spread check.
    """
    if historical:
        return {"allowed": True, "spread_pct": None, "status": "n/a_historical", "checked": False}
    if not isinstance(quote, Mapping):
        return {"allowed": True, "spread_pct": None, "status": "n/a_no_quote", "checked": False}

    depth = quote.get("depth") if isinstance(quote.get("depth"), Mapping) else {}
    buys = depth.get("buy") if isinstance(depth.get("buy"), list) else []
    sells = depth.get("sell") if isinstance(depth.get("sell"), list) else []
    bid = _finite_pos(buys[0].get("price")) if buys and isinstance(buys[0], Mapping) else None
    ask = _finite_pos(sells[0].get("price")) if sells and isinstance(sells[0], Mapping) else None

    if bid is None or ask is None:
        return {"allowed": True, "spread_pct": None, "status": "n/a_no_depth", "checked": False}
    if ask < bid:
        return {
            "allowed": False,
            "spread_pct": None,
            "status": "crossed",
            "checked": True,
            "bid": _r2(bid),
            "ask": _r2(ask),
            "reason": "Crossed quote book (ask < bid)",
        }

    mid = (bid + ask) / 2.0
    spread_pct = _r2(((ask - bid) / mid) * 100.0) if mid > 0 else 0.0
    max_pct = MAX_STOCK_SPREAD_PCT if asset_class == "stock" else MAX_INDEX_SPREAD_PCT
    allowed = spread_pct <= max_pct
    return {
        "allowed": allowed,
        "spread_pct": spread_pct,
        "status": "pass" if allowed else "blocked",
        "checked": True,
        "bid": _r2(bid),
        "ask": _r2(ask),
        "max_spread_pct": max_pct,
        "reason": f"Spread {spread_pct:.2f}% ({'≤' if allowed else '>'} {max_pct:.2f}%)",
    }


def compute_dynamic_trade_plan(
    *,
    entry_price: float,
    lot_size: int,
    dte: int | None = None,
    regime_size_factor: float = 1.0,
    dte_size_factor: float = 1.0,
    risk_budget_inr: float = DEFAULT_RISK_BUDGET_INR,
) -> dict[str, Any]:
    """Premium-tier & DTE-aware SL/Target (always >= 2:1 R:R) plus advisory sizing.

    Replaces flat one-size-fits-all -20% / +40% across ₹15 vs ₹450 premiums:
      - Low premium (< ₹40):      25% SL / 50% Target (2.00R — absorbs tick noise)
      - Standard (₹40 – ₹200):    18% SL / 38% Target (2.11R)
      - High premium (> ₹200):    14% SL / 30% Target (2.14R — protects ₹ capital)
    """
    entry = max(0.05, float(entry_price))
    qty = max(1, int(lot_size or 1))

    if entry < 40.0:
        tier = "low"
        sl_pct, tgt_pct = 0.25, 0.50
    elif entry <= 200.0:
        tier = "standard"
        sl_pct, tgt_pct = 0.18, 0.38
    else:
        tier = "high"
        sl_pct, tgt_pct = 0.14, 0.30

    # In elevated vol / near-expiry regimes, scale advisory budget down.
    size_mult = round(max(0.0, min(1.0, float(regime_size_factor) * float(dte_size_factor))), 2)
    stop_loss = _r2(max(0.05, entry * (1.0 - sl_pct)))
    target = _r2(entry * (1.0 + tgt_pct))
    initial_risk_pts = _r2(max(0.05, entry - stop_loss))
    reward_risk = _r2((target - entry) / initial_risk_pts)

    eff_budget = float(risk_budget_inr) * (size_mult if size_mult > 0 else 1.0)
    risk_per_lot = _r2(initial_risk_pts * qty)
    oversized_lot = risk_per_lot > eff_budget
    suggested_lots = 0 if oversized_lot else max(1, int(eff_budget // risk_per_lot))

    return {
        "premium_tier": tier,
        "sl_pct": _r2(sl_pct * 100.0),
        "tgt_pct": _r2(tgt_pct * 100.0),
        "stop_loss": stop_loss,
        "target": target,
        "initial_risk_pts": initial_risk_pts,
        "reward_risk": reward_risk,
        "dte": dte,
        "size_factor": size_mult,
        "risk_budget_inr": _r2(eff_budget),
        "risk_per_lot_inr": risk_per_lot,
        "suggested_lots": suggested_lots,
        "oversized_lot": oversized_lot,
    }


def compute_feed_analytics(terminal_closed: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute honest win-rate, expectancy, profit factor, avg R, and max drawdown."""
    total = len(terminal_closed)
    if total == 0:
        return {
            "win_rate_pct": None,
            "profit_factor": None,
            "expectancy_pts": 0.0,
            "avg_r": None,
            "max_drawdown_pts": 0.0,
            "breakeven_stops": 0,
            "trailing_stops": 0,
        }

    # Chronological order for accurate peak-to-trough drawdown curve.
    ordered = sorted(
        terminal_closed,
        key=lambda s: (str(s.get("session_date") or ""), str(s.get("signal_time") or "")),
    )
    wins = 0
    gross_win = 0.0
    gross_loss = 0.0
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    r_vals: list[float] = []
    be_stops = 0
    trail_stops = 0

    for row in ordered:
        pts = float(row.get("points_diff") or 0.0)
        if pts > 0:
            wins += 1
            gross_win += pts
        elif pts < 0:
            gross_loss += abs(pts)
        cum += pts
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd = dd

        r_mult = row.get("r_multiple")
        if isinstance(r_mult, (int, float)) and isfinite(float(r_mult)):
            r_vals.append(float(r_mult))
        exit_reason = str(row.get("exit_reason") or "")
        if exit_reason == "BREAKEVEN_STOP":
            be_stops += 1
        elif exit_reason == "TRAILING_STOP":
            trail_stops += 1

    profit_factor = _r2(gross_win / gross_loss) if gross_loss > 0 else (None if gross_win == 0 else None)
    return {
        "win_rate_pct": _r2((wins / total) * 100.0),
        "profit_factor": profit_factor,
        "expectancy_pts": _r2((gross_win - gross_loss) / total),
        "avg_r": _r2(sum(r_vals) / len(r_vals)) if r_vals else None,
        "max_drawdown_pts": _r2(max_dd),
        "breakeven_stops": be_stops,
        "trailing_stops": trail_stops,
    }


def empty_gate_stats() -> dict[str, int]:
    return {
        "total_candidates": 0,
        "blocked_time": 0,
        "blocked_dte": 0,
        "blocked_rvol": 0,
        "blocked_spread": 0,
        "blocked_regime": 0,
        "blocked_iv": 0,
        "passed": 0,
    }
