"""Separate intraday hypotheses, offline and unqualified.

Three aligned option-chain observations are the decision window. Opening range,
VWAP, relative underlying volume, breadth and regime must come from an aligned
external market-context adapter, not be invented from option prices. The
adapter and its causal provenance are not yet implemented.
"""
from dataclasses import dataclass
from math import isfinite
from app.engines.pcr.continuation import context, change, imbalance, discover as continuation
from app.engines.pcr.sampled_replay import day, replay, ReplayError

VERSION = "pcr-intraday-hypotheses-v1"


@dataclass(frozen=True)
class MarketContext:
    provider: str
    underlying: str
    exchange: str
    asof_ms: int
    opening_range_end_ms: int
    opening_low: float
    opening_high: float
    vwap: float
    relative_volume: float
    advancing_fraction: float
    regime: str
    source_id: str


@dataclass(frozen=True)
class Rules:
    min_spot_bps: float
    min_imbalance: float
    min_relative_volume: float
    min_directional_breadth: float
    min_wall_reduction_fraction: float
    max_context_age_ms: int
    breakout_buffer_bps: float


def bounded(x, low, high):
    return type(x) in (int,float) and isfinite(x) and low <= x <= high


def validate(r):
    if (not isinstance(r,Rules) or not bounded(r.min_spot_bps,0.000001,1000)
            or not bounded(r.min_imbalance,0,1)
            or not bounded(r.min_relative_volume,0.000001,1000)
            or not bounded(r.min_directional_breadth,.5,1)
            or not bounded(r.min_wall_reduction_fraction,0.000001,1)
            or not bounded(r.breakout_buffer_bps,0,1000)
            or type(r.max_context_age_ms) is not int or not 1<=r.max_context_age_ms<=180000):
        raise ReplayError("Explicit bounded intraday hypothesis parameters required")


def context_reason(m,b,c,r,session_allowed):
    if not isinstance(m,MarketContext):
        return "Aligned market context unavailable"
    if (c["scope"]!=(m.provider,m.underlying,m.exchange)
            or not isinstance(m.source_id,str) or not 0<len(m.source_id)<=128):
        return "Market context scope or provenance mismatch"
    if (type(m.asof_ms) is not int or type(m.opening_range_end_ms) is not int
            or not 0<m.opening_range_end_ms<=b["spot_time"]
            or not m.opening_range_end_ms<=m.asof_ms<=c["time"]
            or c["time"]-m.asof_ms>r.max_context_age_ms
            or day(m.asof_ms)!=day(c["time"]) or day(m.opening_range_end_ms)!=day(c["time"])
            or not session_allowed(m.asof_ms,c["scope"][2])
            or not session_allowed(m.opening_range_end_ms,c["scope"][2])):
        return "Market context is stale, future, or from another session"
    if (not all(bounded(v,0.000001,1e12) for v in (m.opening_low,m.opening_high,m.vwap))
            or m.opening_low>=m.opening_high
            or not bounded(m.relative_volume,0,1000)
            or not bounded(m.advancing_fraction,0,1)
            or m.regime not in ("trend_up","trend_down","range","transition")):
        return "Invalid market context fields"
    return None


def wall(b,c,side):
    # Prior maximum OI on the opposing option side. Preserve ties; report
    # reductions at each, without identifying writers or position transfers.
    opposing="call" if side=="call" else "put"
    peak=max(v[opposing]["oi"] for v in b["rows"].values())
    if not peak:
        return []
    return [{"strike":k,"prior_oi":peak,
             "reduction_fraction":max(0,peak-c["rows"][k][opposing]["oi"])/peak,
             "crossed":b["spot"]<=k<c["spot"] if side=="call" else c["spot"]<k<=b["spot"]}
            for k,v in sorted(b["rows"].items()) if v[opposing]["oi"]==peak]


def discover(frames, *, mode, expiry, rules, market_context, session_allowed):
    validate(rules)
    if mode not in ("continuation","breakout","reversal") or len(frames)!=3 or not callable(session_allowed):
        raise ReplayError("Three decision frames and one explicit intraday hypothesis required")
    a,b,c=[context(f,expiry,session_allowed) for f in frames]
    change(a,b)
    adds,reds=change(b,c)
    ret0=(b["spot"]/a["spot"]-1)*10000
    ret1=(c["spot"]/b["spot"]-1)*10000
    if mode=="continuation":
        old=continuation(frames,expiry=expiry,min_spot_bps=rules.min_spot_bps,
                         min_imbalance=rules.min_imbalance,session_allowed=session_allowed)
        side=old["side"]
    elif mode=="breakout":
        side="call" if ret1>=rules.min_spot_bps else "put" if ret1<=-rules.min_spot_bps else None
    else:
        side=("call" if ret0<=-rules.min_spot_bps and ret1>=rules.min_spot_bps else
              "put" if ret0>=rules.min_spot_bps and ret1<=-rules.min_spot_bps else None)
    k=min(c["rows"],key=lambda strike:(abs(strike-c["spot"]),strike))
    ai=imbalance(adds["put"],adds["call"])
    ri=imbalance(reds["call"],reds["put"])
    reason=context_reason(market_context,b,c,rules,session_allowed)
    out={"version":VERSION,"mode":mode,"qualified":False,"status":"wait",
         "side":side,"strike":k,"decision_evidence_ms":c["time"],
         "spot_returns_bps":[ret0,ret1],"addition_imbalance":ai,"reduction_imbalance":ri,
         "market_context_available":reason is None,"reason":reason,"checks":{},
         "wall_observations":[],"price_pattern":None,"candidate":False,
         "causal_receipt_verified":False,"market_adapter_verified":False}
    if reason:
        return out
    if side is None:
        out["reason"]="Directional price pattern absent"
        return out
    m=market_context
    sign=1 if side=="call" else -1
    boundary=m.opening_high if side=="call" else m.opening_low
    opposite_boundary=m.opening_low if side=="call" else m.opening_high
    buffer=rules.breakout_buffer_bps/10000
    if mode=="continuation":
        pattern=True  # direction already established by the original baseline
        regime=m.regime==("trend_up" if side=="call" else "trend_down")
    elif mode=="breakout":
        pattern=(b["spot"]<=boundary and c["spot"]>boundary*(1+buffer) if side=="call"
                 else b["spot"]>=boundary and c["spot"]<boundary*(1-buffer))
        regime=m.regime in (("trend_up" if side=="call" else "trend_down"),"transition")
    else:
        pattern=(b["spot"]<opposite_boundary*(1-buffer) and opposite_boundary<=c["spot"]<=m.opening_high
                 if side=="call" else b["spot"]>opposite_boundary*(1+buffer) and m.opening_low<=c["spot"]<=opposite_boundary)
        regime=m.regime in ("range","transition")
    walls=wall(b,c,side)
    stress=any(w["reduction_fraction"]>=rules.min_wall_reduction_fraction
               and (w["crossed"] or mode!="breakout") for w in walls)
    checks={
        "price_pattern":pattern,
        "market_regime":regime,
        "vwap_alignment":sign*(c["spot"]-m.vwap)>0,
        "relative_volume":m.relative_volume>=rules.min_relative_volume,
        "breadth":(m.advancing_fraction if side=="call" else 1-m.advancing_fraction)>=rules.min_directional_breadth,
        "net_additions":ai is not None and sign*ai>=rules.min_imbalance,
        "net_reductions":ri is not None and sign*ri>=rules.min_imbalance,
        "premium_confirmation":c["rows"][k][side]["price"]>b["rows"][k][side]["price"],
        "opposing_oi_concentration_reduction":stress,
    }
    if mode=="continuation":
        checks["original_pcr_challenger"]=old["challenger_candidate"]
    candidate=all(checks.values())
    out.update(status="candidate" if candidate else "wait",candidate=candidate,
               reason=None if candidate else "One or more contextual hypothesis gates failed",
               checks=checks,wall_observations=walls,price_pattern=pattern,
               context_source_id=m.source_id,context_asof_ms=m.asof_ms)
    return out


def experiment(frames, *, mode, expiry, rules, market_context, session_allowed, replay_rules):
    if not 5<=len(frames)<=120:
        raise ReplayError("Three decision observations and at least two later observations required")
    allowed={"lots","cost_rupees","target_rupees","stop_rupees","max_gap_ms","min_delay_ms","max_entry_delay_ms"}
    if not isinstance(replay_rules,dict) or set(replay_rules)!=allowed:
        raise ReplayError("Explicit replay rules only; decision scope cannot be overridden")
    decision=discover(frames[:3],mode=mode,expiry=expiry,rules=rules,
                      market_context=market_context,session_allowed=session_allowed)
    outcome=None
    if decision["candidate"]:
        try:
            outcome=replay(frames[2:],expiry=expiry,strike=decision["strike"],side=decision["side"],
                           session_allowed=session_allowed,decision_available_ms=decision["decision_evidence_ms"],
                           **replay_rules)
        except ReplayError as exc:
            outcome={"status":"incomplete","reason":str(exc),"net_pnl":None}
    return {"version":VERSION,"qualified":False,"decision":decision,"outcome":outcome,
            "limitations":["Caller-supplied context provenance is not independently verified",
                           "Fixed ATM sampled-book research only; no fill or price-cap guarantee",
                           "No receipt-time causality, calibrated performance or execution authorization"]}
