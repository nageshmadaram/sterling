"""Per-trade risk sizing for Kite option auto-exec (workstream F).

Pure functions — no I/O. The caller supplies the live inputs (entry premium,
stop premium, available FO capital, lot size); this module decides how many lots
to buy so the premium-at-risk stays within a percentage of capital, then floors
and caps the result. Isolating the arithmetic here keeps it trivially testable
and free of broker/network concerns.

Premium-at-risk (NOT notional) is the right risk basis for long options: the most
you lose if the stop is hit is ``(entry_premium − stop_premium) × qty``. We size
lots against that, never against the full premium outlay.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Optional

from app.core.logging import get_logger

log = get_logger(__name__)

#: Exchange quantity-freeze limits (max units in ONE order) for index derivatives.
#: An order above the freeze quantity is rejected outright by the exchange, so the
#: sizer must never return more. Stocks have per-scrip limits that this module does
#: not know; for those the caller may pass ``freeze_qty`` explicitly.
FREEZE_QTY: dict[str, int] = {
    "NIFTY": 1800,
    "BANKNIFTY": 900,
    "FINNIFTY": 1800,
    "MIDCPNIFTY": 2800,
    "SENSEX": 1000,
    "BANKEX": 900,
}

_FREEZE_ALIASES = {
    "NIFTY 50": "NIFTY",
    "NIFTY BANK": "BANKNIFTY",
    "NIFTY FIN SERVICE": "FINNIFTY",
    "NIFTY MID SELECT": "MIDCPNIFTY",
}


def freeze_qty_for(underlying: Optional[str]) -> Optional[int]:
    """Per-order freeze quantity for a known index underlying, else None."""
    key = str(underlying or "").strip().upper()
    key = _FREEZE_ALIASES.get(key, key)
    return FREEZE_QTY.get(key)


def freeze_refusal(underlying: Optional[str], qty: int) -> str:
    """Why ``qty`` cannot go as one order, or "" when it can (or the limit is unknown).

    Snapback and Gamma send each entry and exit as a single order; the exchange
    rejects one above the freeze quantity outright, and on an exit that leaves the
    position open. Refusing the oversized entry keeps every later exit sendable.
    """
    limit = freeze_qty_for(underlying)
    if limit and int(qty) > int(limit):
        return f"{int(qty)} units exceed the {str(underlying).upper()} freeze quantity {limit} for one order"
    return ""


def _apply_freeze_cap(result: "SizingResult", *, lot_size: int, underlying: Optional[str],
                      freeze_qty: Optional[int], per_lot_outlay: float) -> "SizingResult":
    """Clamp ``result`` so ``qty`` never exceeds the exchange freeze quantity."""
    limit = freeze_qty if freeze_qty is not None else freeze_qty_for(underlying)
    if not limit or result.blocked or result.lots <= 0 or result.qty <= int(limit):
        return result
    capped = int(limit) // int(lot_size)
    name = str(underlying or "contract")
    if capped < 1:
        reason = f"one lot ({lot_size}) exceeds {name} freeze qty {limit}"
        log.warning("kite-engine sizing blocked: %s", reason)
        return SizingResult(0, 0, result.risk_per_lot, 0.0, 0.0, reason, blocked=True)
    reason = (f"{result.reason}; clamped {result.lots}→{capped} lots so qty "
              f"{capped * lot_size} ≤ {name} freeze qty {limit}")
    log.info("kite-engine sizing freeze clamp: %s", reason)
    return SizingResult(
        capped, capped * lot_size, result.risk_per_lot, result.risk_per_lot * capped,
        per_lot_outlay * capped, reason)


@dataclass
class SizingResult:
    lots: int
    qty: int                 # lots × lot_size (what actually gets ordered)
    risk_per_lot: float      # (entry − stop) × lot_size, in INR
    est_risk: float          # risk_per_lot × lots
    est_cost: float          # entry × qty (margin/outlay needed)
    reason: str              # human-readable explanation of the sizing decision
    #: True when the smallest tradable size would break the risk budget and the
    #: override is off — i.e. there is no size that honours the cap, so the trade must
    #: not be placed at all. Distinct from ``qty == 0`` for a missing lot size, which
    #: is a data problem rather than a risk decision. Callers MUST check this: they
    #: fall back to a default order size when ``qty`` is 0, so a blocked result that
    #: only zeroed the quantity would place the *unsized* order instead of none.
    blocked: bool = False


def size_position(
    *,
    entry_premium: float,
    stop_premium: float,
    lot_size: int,
    available_capital: float,
    risk_pct: float,
    max_lots: int,
    allow_min_lot_over_risk: bool = False,
    underlying: Optional[str] = None,
    freeze_qty: Optional[int] = None,
) -> SizingResult:
    """Decide lots for one option BUY.

    Target: ``risk_per_lot × lots ≤ risk_pct% × available_capital``, capped by both
    ``max_lots`` and what the margin can afford.

    When even ONE lot breaks that budget there is no size that honours the cap, so the
    result is ``blocked`` and the caller must not trade. It used to floor to a single
    lot and place the order anyway, which quietly turned ``risk_pct`` into a
    suggestion — on a lot-size-50 index option a 1% setting could commit well over ten
    times that. ``allow_min_lot_over_risk`` restores the old behaviour for anyone who
    would rather take the minimum size than miss the signal; it is a deliberate choice
    rather than the default.

    Invalid or unknown inputs and unaffordable minimum lots always block.
    The explicit minimum-lot risk override never overrides affordability.

    The result never exceeds the exchange freeze quantity (``freeze_qty``, or the
    known limit for ``underlying``): an order above it is rejected by the exchange.
    """
    values = (entry_premium, stop_premium, available_capital, risk_pct, max_lots, lot_size)
    if any(v is None or not isfinite(float(v)) or float(v) <= 0 for v in values):
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "invalid or unknown sizing input", blocked=True)
    if int(lot_size) != lot_size or int(max_lots) != max_lots:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "lot sizes must be integers", blocked=True)
    lot_size = int(lot_size or 0)
    if lot_size <= 0:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "no lot size — cannot size")
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "no lot size — cannot size", blocked=True)

    entry = float(entry_premium or 0.0)
    stop = float(stop_premium or 0.0)
    risk_per_unit = entry - stop  # per-share premium at risk
    risk_per_lot = risk_per_unit * lot_size

    if risk_per_unit <= 0:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "stop must be below entry", blocked=True)

    budget = max(0.0, float(available_capital or 0.0)) * (float(risk_pct) / 100.0)
    by_risk = int(budget // risk_per_lot) if risk_per_lot > 0 else 0

    # Margin affordability: never order more than the outlay we can pay for.
    cost_per_lot = entry * lot_size
    by_margin = int(float(available_capital or 0.0) // cost_per_lot) if cost_per_lot > 0 else 0

    if by_margin < 1:
        return SizingResult(0, 0, risk_per_lot, 0.0, 0.0,
                            "capital cannot afford one lot", blocked=True)

    if by_risk < 1 and not allow_min_lot_over_risk:
        return SizingResult(
            0, 0, risk_per_lot, 0.0, 0.0,
            f"risk/lot ₹{risk_per_lot:.0f} > budget ₹{budget:.0f} "
            f"({risk_pct:.1f}% of ₹{available_capital:.0f}) — no size honours the cap",
            blocked=True)

    lots = max(1, by_risk)                 # floor at 1 lot
    lots = min(lots, int(max_lots))        # ceiling
    if by_margin >= 1:
        lots = min(lots, by_margin)        # affordability (only if we can afford ≥1)

    qty = lots * lot_size
    est_risk = risk_per_lot * lots

    if by_risk < 1:
        reason = (f"risk/lot ₹{risk_per_lot:.0f} > budget ₹{budget:.0f} "
                  f"({risk_pct:.1f}% of ₹{available_capital:.0f}) — floored to 1 lot")
    elif lots == int(max_lots) and by_risk > int(max_lots):
        reason = f"risk allows {by_risk} lots, capped at max_lots={max_lots}"
    elif by_margin >= 1 and lots == by_margin and by_margin < max(1, by_risk):
        reason = f"margin affords {by_margin} lots (risk allowed {by_risk})"
    else:
        reason = (f"{lots} lot(s): risk ₹{est_risk:.0f} ≤ budget ₹{budget:.0f} "
                  f"({risk_pct:.1f}% of ₹{available_capital:.0f})")

    return _apply_freeze_cap(
        SizingResult(lots, qty, risk_per_lot, est_risk, entry * qty, reason),
        lot_size=lot_size, underlying=underlying, freeze_qty=freeze_qty,
        per_lot_outlay=entry * lot_size)


def size_future_position(
    *,
    entry_price: float,
    stop_price: float,
    lot_size: int,
    available_capital: float,
    risk_pct: float,
    max_lots: int,
    allow_min_lot_over_risk: bool = False,
    underlying: Optional[str] = None,
    freeze_qty: Optional[int] = None,
) -> SizingResult:
    """Decide lots for one futures position (directional mode).

    Risk basis is ``(entry − stop) × lot_size`` (notional loss at stop). Same rules as
    the options sizer, including blocking when one lot already breaks the budget —
    which bites harder here, since a single index-futures lot carries the full
    notional and its stop distance is measured in index points.
    """
    values = (entry_price, stop_price, available_capital, risk_pct, max_lots, lot_size)
    if any(v is None or not isfinite(float(v)) or float(v) <= 0 for v in values):
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "invalid or unknown sizing input", blocked=True)
    if int(lot_size) != lot_size or int(max_lots) != max_lots:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "lot sizes must be integers", blocked=True)
    lot_size = int(lot_size or 0)
    if lot_size <= 0:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "no lot size — cannot size")
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "no lot size — cannot size", blocked=True)

    entry = float(entry_price or 0.0)
    stop = float(stop_price or 0.0)
    risk_per_unit = abs(entry - stop)
    risk_per_lot = risk_per_unit * lot_size

    if risk_per_unit <= 0:
        return SizingResult(0, 0, 0.0, 0.0, 0.0, "stop must differ from entry", blocked=True)

    budget = max(0.0, float(available_capital or 0.0)) * (float(risk_pct) / 100.0)
    by_risk = int(budget // risk_per_lot) if risk_per_lot > 0 else 0

    # Margin affordability: SPAN margin ≈ 15% of contract value.
    margin_per_lot = entry * lot_size * 0.15
    by_margin = int(float(available_capital or 0.0) // margin_per_lot) if margin_per_lot > 0 else 0

    if by_margin < 1:
        return SizingResult(0, 0, risk_per_lot, 0.0, 0.0,
                            "capital cannot afford one lot", blocked=True)

    if by_risk < 1 and not allow_min_lot_over_risk:
        return SizingResult(
            0, 0, risk_per_lot, 0.0, 0.0,
            f"risk/lot ₹{risk_per_lot:.0f} > budget ₹{budget:.0f} "
            f"({risk_pct:.1f}% of ₹{available_capital:.0f}) — no size honours the cap",
            blocked=True)

    lots = max(1, by_risk)
    lots = min(lots, int(max_lots))
    if by_margin >= 1:
        lots = min(lots, by_margin)

    qty = lots * lot_size
    est_risk = risk_per_lot * lots

    if by_risk < 1:
        reason = (f"risk/lot ₹{risk_per_lot:.0f} > budget ₹{budget:.0f} "
                  f"({risk_pct:.1f}% of ₹{available_capital:.0f}) — floored to 1 lot")
    elif lots == int(max_lots) and by_risk > int(max_lots):
        reason = f"risk allows {by_risk} lots, capped at max_lots={max_lots}"
    elif by_margin >= 1 and lots == by_margin and by_margin < max(1, by_risk):
        reason = f"margin affords {by_margin} lots (risk allowed {by_risk})"
    else:
        reason = (f"{lots} lot(s): risk ₹{est_risk:.0f} ≤ budget ₹{budget:.0f} "
                  f"({risk_pct:.1f}% of ₹{available_capital:.0f})")

    return _apply_freeze_cap(
        SizingResult(lots, qty, risk_per_lot, est_risk, margin_per_lot * lots, reason),
        lot_size=lot_size, underlying=underlying, freeze_qty=freeze_qty,
        per_lot_outlay=margin_per_lot)



def fill_envelope_refusal(price: float, stop: float, qty: int,
                          capital: float, risk_pct: float, *, direction: str) -> str:
    """Validate actual executable stop distance against effective risk budget.

    This is planned stop risk, not a guarantee against gaps or slippage.
    """
    if direction not in {"long", "short"}:
        return "invalid_direction"
    values = (price, stop, qty, capital, risk_pct)
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not isfinite(v) or v <= 0 for v in values) or int(qty) != qty:
        return "invalid_risk_evidence"
    distance = price - stop if direction == "long" else stop - price
    if distance <= 0:
        return "invalid_stop_direction"
    if distance * qty > capital * risk_pct / 100:
        return "exceeds_risk_budget"
    return ""
