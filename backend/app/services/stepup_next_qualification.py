"""Qualify original ticker watches against independent observed context.

The original watch, entry, stop and target are not recomputed here. The
rolling snapshot book supplies context only. All output remains read-only.
"""
from math import isfinite
from app.services.stepup_unified import ContextTracker, context, admit
from app.services.stepup_market_breadth import FRESH_FRACTION

POLICIES = ("stock", "market", "sector", "strict", "divergence", "unified")


def finite(x):
    return type(x) in (int, float) and isfinite(x)


def select_original(signal_rows, context_rows, plan, sectors, market, *, trackers, at):
    """Independent qualification lanes, Unified top five, Sectoral top two.

    Only original eligible WATCH rows enter the comparison. Context never
    changes the original direction or geometry. Missing context is not neutral.
    """
    sector_by_id = {identity: name for name, refs in sectors["references"].items()
                    for identity in refs}
    mapping_ok = (sectors["coverage"] or 0) >= FRESH_FRACTION
    lanes = {p: [] for p in POLICIES}
    raw = []
    for identity, key in plan["candidates"].items():
        broad = context(context_rows, plan["references"],
                        trackers.setdefault(("market", identity), ContextTracker()),
                        identity, 2, at, enabled=(market.get("coverage") or 0) >= FRESH_FRACTION)
        name = sector_by_id.get(identity)
        sector = context(context_rows, sectors["references"].get(name, {}),
                         trackers.setdefault(("sector", identity), ContextTracker()),
                         identity, 2, at, enabled=bool(name and mapping_ok))
        signal = signal_rows.get(key, {})
        side = signal.get("direction")
        if not (signal.get("symbol") == key and signal.get("data_eligible") is True
                and signal.get("status") == "WATCH" and signal.get("original_outcome") == "PENDING"
                and side in ("BUY", "SELL")
                and signal.get("watch_side") == ("CE" if side == "BUY" else "PE")):
            continue
        sign = 1 if side == "BUY" else -1
        price, entry, stop, target, rr = (signal.get(k) for k in ("ltp", "entry", "stop", "target", "reward_risk"))
        if not (all(finite(v) and v > 0 for v in (price, entry, stop, target, rr))
                and sign*(price-stop) > 0 and sign*(target-price) > 0
                and sign*(entry-stop) > 0 and sign*(target-entry) > 0):
            continue
        own = context_rows.get(key, {})
        own_ready = own.get("data_eligible") is True and own.get("trend_ready") is True
        own_aligned = own_ready and own.get("trend_direction") == side
        move, accel = own.get("trend_return"), own.get("trend_acceleration")
        peer = sector.get("median_return")
        relative = own_ready and finite(move) and finite(peer) and sign*(move-peer) > 0
        accelerating = own_ready and finite(accel) and sign*accel > 0
        index = identity.startswith("INDEX:")
        item = {**signal, "key": key, "economic_id": identity, "sector": name,
                "market_state": broad["state"], "sector_state": sector["state"],
                "own_trend_confirmed": own_aligned, "relative_strength_confirmed": relative,
                "acceleration_confirmed": accelerating}
        decisions = {}
        for p in POLICIES:
            if p == "stock":
                allowed, reason = True, "ORIGINAL_WATCH_CONTROL"
            elif not own_aligned:
                allowed, reason = False, "OWN_CONTEXT_UNCONFIRMED"
            else:
                allowed, reason = admit(p, side, broad["state"], sector["state"], index,
                                        relative, accelerating)
            decisions[p] = {"qualified": bool(allowed), "reason": reason}
            if allowed:
                lanes[p].append({**item, "qualification_reason": reason})
        raw.append({**item, "decisions": decisions})
    def rank(items):
        return sorted(items, key=lambda r: (-r["reward_risk"],
                      -(r["momentum_r"] if finite(r.get("momentum_r")) else 0), r["economic_id"]))
    ranked = {p: rank(items) for p, items in lanes.items()}
    sectoral = {}
    for item in ranked["sector"]:
        if (item["sector"] is not None and item["market_state"] in
                (item["direction"], "MIXED", "SIDEWAYS")):
            group = sectoral.setdefault(item["sector"], [])
            if len(group) < 2:
                group.append(item)
    return {"source": "original_stepup_next_ticker", "raw_watches": rank(raw),
            "lanes": ranked, "unified": ranked["unified"][:5],
            "sectoral": [r for name in sorted(sectoral) for r in sectoral[name]],
            "qualified_counts": {p: len(items) for p, items in ranked.items()},
            "live_execution": False, "profitability_verified": False}
