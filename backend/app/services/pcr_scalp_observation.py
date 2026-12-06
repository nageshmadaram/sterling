"""Compact scalp observation evidence; never a live quote, order or replay fill."""
from math import isfinite

VERSION = "pcr-scalp-observation-v1"


def _finite(value):
    return type(value) in (float, int) and isfinite(value)


def evidence(ticks, decision):
    """Project the last two of the first three already-evaluated decision ticks.

    Use callback chronology, not a presumed exchange packet sequence. Do not
    infer option-chain OI/IV or use later ticks to revise a decision.
    """
    if len(ticks) < 3 or decision.get("status") != "candidate":
        return None
    prior, current = ticks[1:3]
    if (prior.contract != current.contract or prior.stream_id != current.stream_id
            or current.sequence != prior.sequence + 1
            or decision.get("decision_receipt_ms") != current.receipt_ms
            or not 0 < prior.receipt_ms < current.receipt_ms
            or not 0 < prior.source_ms <= current.source_ms <= current.receipt_ms
            or prior.source_ms > prior.receipt_ms):
        return None
    values = (prior.spot, current.spot, prior.bid, current.bid, prior.ask,
              current.ask, decision.get("decision_ask_vwap"), decision.get("entry_cap"),
              decision.get("bid_velocity_points_per_second"),
              decision.get("bid_acceleration_points_per_second2"))
    if (not all(_finite(x) for x in values) or not all(x > 0 for x in values[:8])
            or prior.bid > prior.ask or current.bid > current.ask
            or not current.ask <= values[6] <= values[7] or values[8] <= 0 or values[9] < 0):
        return None
    return {
        "version": VERSION, "prior_source_ms": prior.source_ms,
        "prior_callback_ms": prior.receipt_ms, "prior_spot": prior.spot,
        "prior_bid": prior.bid, "prior_ask": prior.ask,
        "entry_reference": values[6], "sell_vwap_velocity": values[8],
        "sell_vwap_acceleration": values[9],
    }
