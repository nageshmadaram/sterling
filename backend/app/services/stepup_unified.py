"""StepUp Next Unified qualification hypotheses; no trading or broker access.

The comparison lanes receive identical observed watches and use the same
ranking. Missing evidence is distinct from neutral evidence. A candidate
never votes for its own supporting market or sector context.
"""
from math import isfinite
from app.services.stepup_market_breadth import summarize_breadth, FRESH_FRACTION

POLICIES = ("stock", "market", "sector", "strict", "divergence", "unified")
SIDES = ("BUY", "SELL")
VERSION = "stepup-next-unified-v1"


def finite(x):
    return type(x) in (int, float) and isfinite(x)


def context(rows, refs, regime, identity, minimum):
    peers = {k: v for k, v in refs.items() if k != identity}
    b = summarize_breadth(rows, peers, min_members=minimum)
    if len(peers) < minimum or (b["coverage"] or 0) < FRESH_FRACTION:
        state = "UNKNOWN"
    elif b["candidate"]:
        state = b["candidate"] if regime.get("admitted_side") == b["candidate"] else "TRANSITION"
    elif b["reason"] == "BREADTH_PARTICIPATION_LOW":
        state = "SIDEWAYS"
    else:
        state = "MIXED"
    return {**b, "state": state}


def admit(policy, side, broad, sector, is_index, relative, accelerating):
    if policy == "stock":
        return True, "STOCK_WATCH"
    if policy == "market":
        return broad == side, "MARKET_ALIGNMENT"
    if policy == "sector":
        return sector == side, "SECTOR_ALIGNMENT"
    if policy == "strict":
        return broad == side and (is_index or sector == side), "STRICT_ALIGNMENT"
    if broad in ("UNKNOWN", "TRANSITION") or (not is_index and sector in ("UNKNOWN", "TRANSITION")):
        return False, "CONTEXT_UNAVAILABLE_OR_TRANSITIONING"
    if is_index:
        return broad == side, "INDEX_MARKET_ALIGNMENT"
    if broad == side and sector == side:
        return True, "MARKET_SECTOR_ALIGNMENT"
    if broad == side and sector in ("MIXED", "SIDEWAYS"):
        return relative and accelerating, "MARKET_LED_STOCK_ACCELERATION"
    if broad in ("MIXED", "SIDEWAYS") and sector == side:
        return True, "SECTOR_LEADERSHIP"
    if broad in ("MIXED", "SIDEWAYS") and sector in ("MIXED", "SIDEWAYS"):
        return relative and accelerating, "INDEPENDENT_STOCK_ACCELERATION"
    if policy == "divergence" and sector == side and broad in SIDES and broad != side:
        return relative and accelerating, "COUNTER_MARKET_RESEARCH"
    return False, "CONTEXT_CONFLICT"


def evaluate(rows, plan, sectors, market, sector_results, *, top_n=5):
    """Return raw watches and comparable ranked hypothesis lanes.

    Top N is a display maximum, not a trade quota or position allocation.
    The independent stock lane intentionally does not require context.
    No missing sector is substituted with a guessed label.
    """
    sector_by_id = {i: s for s, refs in sectors["references"].items() for i in refs}
    sector_regimes = {s["sector"]: {**s, "admitted_side": s.get("observed_admitted_side")} for s in sector_results}
    lanes = {p: [] for p in POLICIES}
    raw = []
    mapping_ok = (sectors["coverage"] or 0) >= FRESH_FRACTION
    for identity, key in plan["candidates"].items():
        r = rows.get(key, {})
        side = r.get("direction")
        rr, strength = r.get("reward_risk"), r.get("trend_strength")
        if not (r.get("data_eligible") and r.get("status") == "WATCH" and
                side in SIDES and r.get("trend_direction") == side and
                finite(rr) and rr >= 1.5 and finite(strength) and strength > 0):
            continue
        broad = context(rows, plan["references"], market, identity, 2)
        if (market.get("coverage") or 0) < FRESH_FRACTION:
            broad["state"] = "UNKNOWN"
        is_index = identity.startswith("INDEX:")
        name = sector_by_id.get(identity)
        sector = context(rows, sectors["references"][name],
                         sector_regimes.get(name, {}), identity, 2) if name and mapping_ok else {"state": "UNKNOWN", "median_return": None}
        sign = 1 if side == "BUY" else -1
        move = r.get("trend_return")
        acceleration = r.get("trend_acceleration")
        peer_move = sector.get("median_return")
        relative = finite(move) and finite(peer_move) and sign*(move-peer_move) > 0
        accelerating = finite(acceleration) and sign*acceleration > 0
        decisions = {}
        item = {**r, "economic_id": identity, "sector": name,
                "market_state": broad["state"], "sector_state": sector["state"],
                "relative_strength_confirmed": relative, "acceleration_confirmed": accelerating}
        for p in POLICIES:
            allowed, reason = admit(p, side, broad["state"], sector["state"], is_index, relative, accelerating)
            decisions[p] = {"qualified": bool(allowed), "reason": reason}
            if allowed:
                lanes[p].append({**item, "qualification_reason": reason})
        raw.append({**item, "decisions": decisions})
    def rank(items):
        # Remaining geometry takes precedence over a move already completed.
        return sorted(items, key=lambda r: (-r["reward_risk"], -r["trend_strength"], r["economic_id"]))
    ranked = {p: [{**r, "rank": i+1} for i,r in enumerate(rank(items)[:top_n])]
              for p,items in lanes.items()}
    return {"version": VERSION, "raw_watches": rank(raw), "lanes": ranked,
            "qualified_counts": {p: len(items) for p,items in lanes.items()},
            "research_only": True, "live_execution": False,
            "option_economics_verified": False, "profitability_verified": False}
