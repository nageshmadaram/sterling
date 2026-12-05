"""Predeclared PCR continuation hypothesis. Research only, no orders or signal authorization.

Three past observations define the decision. Future frames are passed only to
the outcome evaluator. Identical contract and cost rules in both experiment arms.
"""
from math import isfinite
from app.engines.pcr.archive_evidence import positive, units
from app.engines.pcr.sampled_replay import day, replay, ReplayError

VERSION = "pcr-continuation-ablation-v1"


def context(frame, expiry, session_allowed):
    if frame.get("kind") != "chain" or frame.get("provider") != "kite" or frame.get("quote_evidence_version") != 1:
        raise ReplayError("Versioned chain evidence required")
    scope = tuple(frame.get(k) for k in ("provider", "underlying", "exchange"))
    if not scope[1] or scope[2] not in ("NFO", "BFO"):
        raise ReplayError("Invalid research scope")
    spot, spot_time, asof = frame.get("spot"), frame.get("spot_asof_ms"), frame.get("asof_ms")
    if not positive(spot) or not units(spot_time) or not units(asof):
        raise ReplayError("Timestamped underlying observation required")
    slices = [x for x in frame.get("expiries", []) if x.get("expiry") == expiry]
    if len(slices) != 1 or not 1 <= len(slices[0]["rows"]) <= 1000:
        raise ReplayError("Exact expiry slice required")
    rows, tokens, symbols, stamps = {}, set(), set(), [spot_time]
    for row in slices[0]["rows"]:
        k = row.get("strike")
        if not positive(k) or k in rows:
            raise ReplayError("Invalid or duplicate strike")
        legs = {}
        for side in ("call", "put"):
            name, token, lot, stamp, oi, price = (row.get(side+"_"+key) for key in
                ("symbol","token","units","asof_ms","oi","price"))
            if (not isinstance(name,str) or not name or name in symbols or not units(token) or token in tokens
                    or not units(lot) or not units(stamp) or stamp < asof or type(oi) is not int
                    or not 0 <= oi <= 2**53-1 or not positive(price)):
                raise ReplayError("Incomplete or invalid identified option observations")
            tokens.add(token); symbols.add(name); stamps.append(stamp)
            legs[side] = {"identity":(name,token,lot),"stamp":stamp,"oi":oi,"price":price}
        rows[k] = legs
    if (max(stamps)-min(stamps)>30_000 or len({day(t) for t in stamps})!=1
            or day(max(stamps))>expiry or not all(session_allowed(t,scope[2]) for t in stamps)):
        raise ReplayError("Context timestamps are not aligned within the admitted session")
    return {"scope":scope,"spot":spot,"spot_time":spot_time,"time":max(stamps),"rows":rows}


def change(a, b):
    if (a["scope"]!=b["scope"] or set(a["rows"])!=set(b["rows"])
            or not 0<b["time"]-a["time"]<=180_000 or b["spot_time"]<=a["spot_time"]
            or day(a["time"])!=day(b["time"])):
        raise ReplayError("Context scope, contract universe or temporal continuity failed")
    additions, reductions = {"call":0,"put":0}, {"call":0,"put":0}
    for k, legs in b["rows"].items():
        for side, leg in legs.items():
            old=a["rows"][k][side]
            if leg["identity"]!=old["identity"] or leg["stamp"]<=old["stamp"]:
                raise ReplayError("Context leg identity or timestamp changed")
            delta=leg["oi"]-old["oi"]
            additions[side]+=max(delta,0)
            reductions[side]+=max(-delta,0)
    return additions,reductions


def imbalance(positive_side, negative_side):
    total=positive_side+negative_side
    return (positive_side-negative_side)/total if total else None


def discover(frames, *, expiry, min_spot_bps, min_imbalance, session_allowed):
    if (len(frames)!=3 or not callable(session_allowed) or not positive(min_spot_bps)
            or min_spot_bps>1000 or type(min_imbalance) not in (int,float)
            or not isfinite(min_imbalance) or not 0<=min_imbalance<=1):
        raise ReplayError("Explicit bounded continuation rules and three context frames required")
    a,b,c=[context(f,expiry,session_allowed) for f in frames]
    change(a,b)
    adds,reds=change(b,c)
    returns=[(b["spot"]/a["spot"]-1)*10000,(c["spot"]/b["spot"]-1)*10000]
    direction="call" if all(x>=min_spot_bps for x in returns) else "put" if all(x<=-min_spot_bps for x in returns) else None
    k=min(c["rows"],key=lambda strike:(abs(strike-c["spot"]),strike))
    ai=imbalance(adds["put"],adds["call"])
    ri=imbalance(reds["call"],reds["put"])
    def pcr(f):
        call=sum(r["call"]["oi"] for r in f["rows"].values())
        put=sum(r["put"]["oi"] for r in f["rows"].values())
        return put/call if call else None
    old_pcr,new_pcr=pcr(b),pcr(c)
    premium_change=None
    checks={}
    if direction:
        sign=1 if direction=="call" else -1
        premium_change=(c["rows"][k][direction]["price"]/b["rows"][k][direction]["price"]-1)*100
        checks={"net_additions":ai is not None and sign*ai>=min_imbalance,
                "net_reductions":ri is not None and sign*ri>=min_imbalance,
                "pcr_change":old_pcr is not None and new_pcr is not None and sign*(new_pcr-old_pcr)>0,
                "premium_confirmation":premium_change>0}
    return {"version":VERSION,"decision_evidence_ms":c["time"],"strike":k,"side":direction,
            "baseline_candidate":direction is not None,"challenger_candidate":bool(checks) and all(checks.values()),
            "checks":checks,"spot_returns_bps":returns,"addition_imbalance":ai,"reduction_imbalance":ri,
            "pcr_before":old_pcr,"pcr_after":new_pcr,"premium_change_pct":premium_change,
            "min_spot_bps":min_spot_bps,"min_imbalance":min_imbalance,
            "qualified":False}


def experiment(frames, *, expiry, min_spot_bps, min_imbalance, session_allowed, **rules):
    if not 5<=len(frames)<=120:
        raise ReplayError("Three context frames and at least two future observations required")
    decision=discover(frames[:3],expiry=expiry,min_spot_bps=min_spot_bps,
                      min_imbalance=min_imbalance,session_allowed=session_allowed)
    outcome=None
    if decision["baseline_candidate"]:
        try:
            outcome=replay(frames[2:],expiry=expiry,strike=decision["strike"],side=decision["side"],
                           session_allowed=session_allowed,decision_available_ms=decision["decision_evidence_ms"],**rules)
        except ReplayError as error:
            outcome={"status":"incomplete","reason":str(error),"net_pnl":None}
    return {"decision":decision,"shared_outcome":outcome,
            "baseline_status":"candidate" if decision["baseline_candidate"] else "no_candidate",
            "challenger_status":"candidate" if decision["challenger_candidate"] else "no_candidate",
            "interpretation":"Matched single research trial; no performance or qualification claim"}
