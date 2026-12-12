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


def _rank_key(r):
    return (-r["reward_risk"], -(r["momentum_r"] if finite(r.get("momentum_r")) else 0), r["economic_id"])


def _decision(stage, state, reason):
    return {"stage": stage, "state": state, "reason": reason}


def _original_gate(signal):
    """Explain existing ticker gate; never manufacture an observed transition."""
    reason = signal.get("reason") or "Original ticker evidence unavailable"
    if not signal.get("received_at") or not signal.get("data_eligible"):
        return _decision(None, "UNAVAILABLE", reason)
    if signal.get("direction") not in ("BUY", "SELL") or reason == "Awaiting observed ladder transition":
        return _decision(0, "WAIT", "No observed core ladder signal")
    stages = {
        "Awaiting persistent transition": (1, "WAIT"),
        "Directional momentum not confirmed": (2, "NOT_QUALIFIED"),
        "Insufficient remaining underlying reward/risk": (3, "NOT_QUALIFIED"),
    }
    if reason in stages:
        stage, state = stages[reason]
        return _decision(stage, state, reason)
    if signal.get("status") == "WATCH" and signal.get("original_outcome") != "PENDING":
        return _decision(None, "UNAVAILABLE", "Original watch no longer pending")
    return _decision(None, "UNAVAILABLE", reason)


def _context_gate(side, broad, sector, index, own_ready, own_aligned,
                  relative, accelerating, *, sectoral=False):
    if not own_ready:
        return _decision(4, "UNAVAILABLE", "Independent stock trend evidence unavailable")
    if not own_aligned:
        return _decision(4, "NOT_QUALIFIED", "Independent stock trend not aligned")
    if broad in ("UNKNOWN", "TRANSITION") or ((sectoral or not index) and sector in ("UNKNOWN", "TRANSITION")):
        return _decision(5, "UNAVAILABLE", "Market or sector context unavailable or transitioning")
    if sectoral:
        ok = sector == side and broad in (side, "MIXED", "SIDEWAYS")
        return _decision(5, "QUALIFIED" if ok else "NOT_QUALIFIED",
                         "Sector alignment" if ok else "Sector or market does not support the signal")
    ok, reason = admit("unified", side, broad, sector, index, relative, accelerating)
    conditional = reason in ("MARKET_LED_STOCK_ACCELERATION", "INDEPENDENT_STOCK_ACCELERATION")
    if conditional and not ok:
        missing = []
        if not relative:
            missing.append("Relative strength not confirmed")
        if not accelerating:
            missing.append("Price acceleration not confirmed")
        reason = "; ".join(missing)
    return _decision(6 if conditional else 5, "QUALIFIED" if ok else "NOT_QUALIFIED", reason)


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
    audit = []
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
        diagnostic = {"key": key, "symbol": signal.get("display_symbol") or key,
                      "economic_id": identity, "sector": name, "direction": side if (signal.get("transitions") or 0)>0 else None,
                      "reward_risk": signal.get("reward_risk") if finite(signal.get("reward_risk")) else None,
                      "momentum_r": signal.get("momentum_r") if finite(signal.get("momentum_r")) else None,
                      "market_state": broad["state"], "sector_state": sector["state"],
                      "received_at": signal.get("received_at"),
                      "provisional_rank": None, "unified_rank": None, "sectoral_rank": None,
                      "unified": _original_gate(signal), "sectoral": _original_gate(signal)}
        if not signal:
            diagnostic["unified"] = diagnostic["sectoral"] = _decision(None, "UNAVAILABLE", "Original ticker or ladder policy unavailable")
        audit.append(diagnostic)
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
            diagnostic["unified"] = diagnostic["sectoral"] = _decision(3, "NOT_QUALIFIED", "Invalid remaining entry, stop or target geometry")
            continue
        own = context_rows.get(key, {})
        own_ready = own.get("data_eligible") is True and own.get("trend_ready") is True
        own_aligned = own_ready and own.get("trend_direction") == side
        move, accel = own.get("trend_return"), own.get("trend_acceleration")
        peer = sector.get("median_return")
        relative = own_ready and finite(move) and finite(peer) and sign*(move-peer) > 0
        accelerating = own_ready and finite(accel) and sign*accel > 0
        index = identity.startswith("INDEX:")
        for mode in ("unified", "sectoral"):
            diagnostic[mode] = _context_gate(side, broad["state"], sector["state"], index,
                                             own_ready, own_aligned, relative, accelerating,
                                             sectoral=mode == "sectoral")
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
        return sorted(items, key=_rank_key)
    ranked = {p: rank(items) for p, items in lanes.items()}
    sectoral = {}
    sectoral_all = []
    for item in ranked["sector"]:
        if (item["sector"] is not None and item["market_state"] in
                (item["direction"], "MIXED", "SIDEWAYS")):
            group = sectoral.setdefault(item["sector"], [])
            annotated = {**item, "rank": len(sectoral_all)+1, "sector_rank": len(group)+1}
            annotated["highlighted"] = annotated["sector_rank"] <= 2
            group.append(annotated)
            sectoral_all.append(annotated)
    unified_all = [{**item, "rank": i+1, "highlighted": i<5}
                   for i, item in enumerate(ranked["unified"])]
    by_key = {r["key"]: r for r in audit}
    # A provisional rank is not a qualified rank. It uses the same comparator
    # only where actual current ticker evidence and finite geometry exist.
    provisional = [r for r in audit if r["direction"] in ("BUY", "SELL")
                   and r["reward_risk"] is not None and r["reward_risk"] > 0
                   and signal_rows[r["key"]].get("data_eligible") is True
                   and (signal_rows[r["key"]].get("transitions") or 0)>0]
    for i, row in enumerate(sorted(provisional, key=_rank_key)):
        row["provisional_rank"] = i+1
    for mode, items in (("unified", unified_all), ("sectoral", sectoral_all)):
        for item in items:
            by_key[item["key"]][mode+"_rank"] = item["rank"]
    # Diagnostics must reflect exactly the existing eligibility lanes.
    for row in audit:
        for mode in ("unified", "sectoral"):
            if row[mode]["state"] == "QUALIFIED" and row[mode+"_rank"] is None:
                row[mode] = _decision(5, "NOT_QUALIFIED", "Sector identity or context not eligible")
            elif row[mode+"_rank"] is not None and row[mode]["state"] != "QUALIFIED":
                # Authoritative membership, not a parallel diagnostic rule.
                row[mode] = _decision(5, "QUALIFIED", "Existing qualification policy passed")
    return {"source": "original_stepup_next_ticker", "raw_watches": rank(raw),
            "lanes": ranked, "unified": ranked["unified"][:5],
            "sectoral": [{k:v for k,v in r.items() if k not in ("rank","sector_rank","highlighted")} for name in sorted(sectoral) for r in sectoral[name][:2]],
            "qualified_all": {"unified": unified_all, "sectoral": sectoral_all},
            "audit": audit,
            "qualified_counts": {p: len(items) for p, items in ranked.items()},
            "live_execution": False, "profitability_verified": False}
