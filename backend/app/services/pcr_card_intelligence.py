"""Compact, observation-only evidence for the Extended PCR signal card."""
from math import isfinite
from app.engines.pcr import six_principles as six
from app.engines.pcr.continuation import context
from app.engines.pcr.sampled_replay import ReplayError

VERSION = "pcr-card-intelligence-v1"


def build(frames, card, *, session_allowed):
    """Project existing six-principle evidence; no extra provider reads or admission rules."""
    expiry, strike, side = (card[k] for k in ("expiry", "strike", "side"))
    if side not in ("call", "put", "dual"):
        raise ReplayError("Unsupported card side")
    sides=("call","put") if side=="dual" else (side,)
    report = six.evaluate(frames, expiry=expiry, session_allowed=session_allowed)
    prior, current = [context(f, expiry, session_allowed) for f in frames[-2:]]
    if (current["scope"][1:] != (card["underlying"], card["exchange"])
            or current["spot"] != card["spot"] or strike not in current["rows"]):
        raise ReplayError("Card evidence scope mismatch")
    old = [prior["rows"][strike][s] for s in sides]
    new = [current["rows"][strike][s] for s in sides]
    if (" + ".join(v["identity"][0] for v in new) != card["symbol"]
            or min(v["stamp"] for v in new) != card["quote_ms"]
            or sum(v["price"] for v in new) != card["ltp"] or current["time"] > card["signal_ms"]):
        raise ReplayError("Card evidence observation mismatch")
    fresh, dynamics, iv = (report[k] for k in ("fresh_oi", "oi_dynamics", "pcr_iv"))
    result = {
        "version": VERSION, "qualified": False,
        "scope": {k: card[k] for k in ("underlying", "exchange", "expiry", "symbol", "strike", "side")},
        "source_ms": current["time"], "prior_ms": prior["time"],
        "strike_count": report["strike_count"],
        "premium_change": sum(v["price"] for v in new) - sum(v["price"] for v in old),
        "oi": sum(v["oi"] for v in new),
        "oi_change": sum(v["oi"] for v in new)-sum(v["oi"] for v in old),
        "spot_change": current["spot"] - prior["spot"],
        "additions": fresh["additions"], "reductions": fresh["reductions"],
        "totals": dynamics["totals"], "prior_totals": dynamics["prior_totals"],
        "atm_strike": iv["atm_strike"],
        "call_iv": iv["reported_atm_call_iv_pct"], "put_iv": iv["reported_atm_put_iv_pct"],
        "call_iv_change": iv["reported_atm_call_change_pp"], "put_iv_change": iv["reported_atm_put_change_pp"],
        "call_walls": dynamics["concentration"]["call"]["current"]["strikes"],
        "put_walls": dynamics["concentration"]["put"]["current"]["strikes"],
        "max_pain": report["max_pain"]["minimizing_listed_strikes"] if report["max_pain"] else [],
    }
    if (any(not isfinite(result[k]) for k in ("premium_change", "spot_change"))
            or any(sum(result[k].values())>2**53-1 for k in ("totals","prior_totals","additions","reductions"))):
        raise ReplayError("Nonfinite card changes")
    return result
