"""Read-only, sampled historical book replay for long CE/PE and equal-unit pairs.

No orders, signal generation, synthetic market data, or claim of tick-level
execution. The first capture is a decision reference, never an entry fill.
The caller supplies a fixed sequence, explicit cost/exit rules and time limits.
"""
from datetime import datetime, timezone, timedelta
from math import isfinite
from app.engines.pcr.archive_evidence import positive, units, quote_evidence

IST = timezone(timedelta(hours=5, minutes=30))
VERSION = "pcr-sampled-book-replay-v1"


class ReplayError(ValueError):
    pass


def nonnegative(value):
    return type(value) in (int, float) and isfinite(value) and 0 <= value <= 1e12


def day(stamp):
    if not units(stamp) or stamp > 4_102_444_800_000:
        raise ReplayError("Invalid recorded source time")
    return datetime.fromtimestamp(stamp/1000, IST).date().isoformat()


def sweep(levels, size):
    remaining, cost = size, 0.0
    for level in levels:
        take = min(remaining, level["quantity"])
        remaining -= take
        cost += take * level["price"]
        if remaining == 0:
            return cost / size if isfinite(cost) else None
    return None


def selected_frame(snapshot, expiry, strike, sides, lots, session_allowed):
    if (snapshot.get("kind") != "chain" or snapshot.get("provider") != "kite"
            or snapshot.get("quote_evidence_version") != 1):
        raise ReplayError("Versioned Kite chain evidence required")
    expiry_rows = [e for e in snapshot.get("expiries", []) if e.get("expiry") == expiry]
    if len(expiry_rows) != 1:
        raise ReplayError("Selected expiry missing or duplicated")
    rows = [r for r in expiry_rows[0]["rows"] if r.get("strike") == strike]
    if len(rows) != 1:
        raise ReplayError("Selected strike missing or duplicated")
    row = rows[0]
    identity, quotes = [], []
    for side in sides:
        symbol, token, lot = (row.get(side+"_"+key) for key in ("symbol", "token", "units"))
        stamp = row.get(side+"_asof_ms")
        if not isinstance(symbol, str) or not symbol or not units(token) or not units(lot):
            raise ReplayError("Verified contract identity and lot size required")
        if not units(stamp) or stamp < snapshot["asof_ms"] or day(stamp) > expiry:
            raise ReplayError("Invalid or expired leg timestamp")
        if not session_allowed(stamp, snapshot.get("exchange")):
            raise ReplayError("Quote outside admitted research session")
        size = lot * lots
        if size > 1_000_000:
            raise ReplayError("Research quantity exceeds bound")
        identity.append((symbol, token, lot))
        evidence = quote_evidence({"quote_timestamp_ms": stamp, "bid":row.get(side+"_bid"),
                                   "ask":row.get(side+"_ask"), "depth":row.get(side+"_depth"),
                                   "tick_size":row.get(side+"_tick_size")}, stamp, True)
        book = evidence["depth"]
        if book is None or evidence["tick_size"] is None:
            raise ReplayError("Valid recorded depth and tick size required")
        buy, sell = sweep(book["sell"], size), sweep(book["buy"], size)
        if buy is None or sell is None or buy < sell:
            raise ReplayError("Recorded book cannot cover requested quantity")
        quotes.append({"stamp":stamp, "quantity":size, "buy":buy, "sell":sell})
    if len({i[0] for i in identity}) != len(identity) or len({i[1] for i in identity}) != len(identity):
        raise ReplayError("Duplicate contract identity")
    if len({q["quantity"] for q in quotes}) != 1:
        raise ReplayError("Pair quantities must match")
    stamps = [q["stamp"] for q in quotes]
    if max(stamps)-min(stamps) > 2000 or len({day(t) for t in stamps}) != 1:
        raise ReplayError("Selected leg quotes are not synchronized")
    return {"identity":identity,"stamp":max(stamps),"leg_times":stamps,
            "buy":sum(q["buy"]*q["quantity"] for q in quotes),
            "sell":sum(q["sell"]*q["quantity"] for q in quotes),
            "quantity":quotes[0]["quantity"]}


def replay(snapshots, *, expiry, strike, side, lots, cost_rupees, target_rupees,
           stop_rupees, max_gap_ms, min_delay_ms, max_entry_delay_ms, session_allowed, decision_available_ms=None):
    if (not callable(session_allowed) or not isinstance(snapshots, list) or not 3 <= len(snapshots) <= 120
            or side not in ("call","put","dual") or not positive(strike)
            or type(lots) is not int or not 1 <= lots <= 20
            or not nonnegative(cost_rupees) or not positive(target_rupees)
            or not positive(stop_rupees) or not units(max_gap_ms)
            or not 1 <= max_gap_ms <= 180_000 or not units(min_delay_ms)
            or not units(max_entry_delay_ms) or min_delay_ms > max_entry_delay_ms
            or max_entry_delay_ms > max_gap_ms):
        raise ReplayError("Invalid bounded replay specification")
    if not isinstance(expiry,str) or len(expiry)!=10:
        raise ReplayError("Exact expiry required")
    sides = ("call","put") if side=="dual" else (side,)
    first = snapshots[0]
    scope = tuple(first.get(k) for k in ("provider","underlying","exchange"))
    if scope[0] != "kite" or not scope[1] or scope[2] not in ("NFO","BFO"):
        raise ReplayError("Unverified research scope")
    if side=="dual" and scope[1].upper() not in ("NIFTY","NIFTY 50","SENSEX"):
        raise ReplayError("Dual research currently limited to NIFTY/SENSEX")
    decision = selected_frame(first,expiry,strike,sides,lots,session_allowed)
    decision_time = decision["stamp"] if decision_available_ms is None else decision_available_ms
    if not units(decision_time) or decision_time < decision["stamp"] or day(decision_time) != day(decision["stamp"]):
        raise ReplayError("Invalid decision evidence timestamp")
    session = day(decision_time)
    if side=="dual" and session!=expiry:
        raise ReplayError("Dual replay currently restricted to expiry session")
    out = {"version":VERSION,"status":"incomplete","reason":None,"decision_ms":decision_time,
           "entry_ms":None,"exit_ms":None,"entry_debit":None,"exit_credit":None,"net_pnl":None,
           "sampled_mfe":None,"sampled_mae":None,"observations":0,
           "cost_rupees":cost_rupees,"target_rupees":target_rupees,"stop_rupees":stop_rupees,
           "side":side,"lots":lots,"quantity_per_leg":decision["quantity"],
           "min_delay_ms":min_delay_ms,"max_entry_delay_ms":max_entry_delay_ms,"max_gap_ms":max_gap_ms}
    last, entry, values = decision, None, []
    def incomplete(reason):
        out["reason"]=reason
        return out
    for index,s in enumerate(snapshots[1:],1):
        if tuple(s.get(k) for k in ("provider","underlying","exchange")) != scope:
            return incomplete("Source or underlying changed")
        try:
            f=selected_frame(s,expiry,strike,sides,lots,session_allowed)
        except ReplayError as error:
            return incomplete(str(error))
        if (f["identity"] != decision["identity"] or day(f["stamp"]) != session
                or f["stamp"]<=last["stamp"] or any(x<=y for x,y in zip(f["leg_times"],last["leg_times"]))):
            return incomplete("Contract, session or per-leg time continuity failed")
        if f["stamp"]-last["stamp"] > max_gap_ms:
            return incomplete("Observation gap exceeded limit")
        last=f
        if entry is None:
            if min(f["leg_times"])-decision_time < min_delay_ms:
                continue
            if f["stamp"]-decision_time > max_entry_delay_ms:
                return incomplete("No observed entry inside specified delay window")
            entry=f
            out.update(entry_ms=f["stamp"],entry_debit=f["buy"])
            values.append(f["sell"]-entry["buy"]-cost_rupees)
            out.update(sampled_mfe=max(values),sampled_mae=min(values),observations=len(values))
            # No same-observation exit: a later quote is needed.
            continue
        pnl=f["sell"]-entry["buy"]-cost_rupees
        values.append(pnl)
        out.update(sampled_mfe=max(values),sampled_mae=min(values),observations=len(values))
        reason="target_observed" if pnl>=target_rupees else "stop_observed" if pnl<=-stop_rupees else None
        if reason or index==len(snapshots)-1:
            out.update(status="completed",reason=reason or "last_observation_exit",exit_ms=f["stamp"],
                       exit_credit=f["sell"],net_pnl=pnl)
            return out
    return incomplete("No later exit observation after eligible entry")
