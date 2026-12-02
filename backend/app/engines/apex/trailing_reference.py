"""Prospective quote-only trailing reference; not an order or fill model."""
from decimal import Decimal, ROUND_FLOOR

DISTANCE = Decimal("1")
POLICY = "T1_ACTIVATED_ONE_POINT_TRAIL_T4_CAP_V1"


def initial(stop, bid):
    return {"policy": POLICY, "state": "OBSERVING", "activated": False,
            "peak_bid": str(bid), "trail_stop": str(stop)}


def observe(previous, bid, tick, targets, quote_ms):
    """Use the current valid bid only; no interpolation across missing quotes."""
    if previous["state"] != "OBSERVING":
        return previous
    out = dict(previous)
    if bid <= Decimal(out["trail_stop"]):
        out.update(state="TRAIL_STOP_OBSERVED" if out["activated"] else "INITIAL_STOP_OBSERVED",
                   exit_reference=str(bid), outcome_at_ms=quote_ms)
        return out
    peak = max(Decimal(out["peak_bid"]), bid)
    out["peak_bid"] = str(peak)
    if bid >= Decimal(targets[-1]):
        out.update(state="T4_CAP_OBSERVED", exit_reference=str(bid), outcome_at_ms=quote_ms)
        return out
    if bid >= Decimal(targets[0]) or out["activated"]:
        if not out["activated"]:
            out.update(activated=True, activated_at_ms=quote_ms)
        proposed = ((peak - DISTANCE) / tick).to_integral_value(rounding=ROUND_FLOOR) * tick
        out["trail_stop"] = str(max(Decimal(out["trail_stop"]), proposed))
    return out


def censor(previous, state, now_ms, reason=None):
    if previous["state"] != "OBSERVING":
        return previous
    return {**previous, "state": state, "outcome_at_ms": now_ms,
            "coverage_end_reason": reason}
