"""Offline, unqualified BTST research. No broker or order path.

Caller-supplied calendar, receipt, daily context and valuation provenance are
not independently verified. Initially restrict carry to cash-settled index
options strictly before expiry. Never simulate an overnight stop fill.
"""
from dataclasses import dataclass
from datetime import date
from math import exp, isfinite
from app.engines.pcr.continuation import context, discover as continuation
from app.engines.pcr.sampled_replay import day, selected_frame, ReplayError
from app.engines.pcr.execution_economics import book_fill, entry_cap, scalar, EconomicsError
from app.engines.pcr.research_pricing import PricingInputs, premium

VERSION = "pcr-btst-hypothesis-v1"
YEAR_MS = 365*86400000
SCOPES = {("NIFTY","NFO"),("NIFTY 50","NFO"),("SENSEX","BFO")}


@dataclass(frozen=True)
class Observation:
    frame: dict
    available_ms: int


@dataclass(frozen=True)
class SessionPlan:
    entry_date: str
    next_date: str
    entry_start_ms: int
    entry_cutoff_ms: int
    exit_start_ms: int
    exit_cutoff_ms: int
    expiry_cutoff_ms: int
    calendar_id: str


@dataclass(frozen=True)
class DailyContext:
    provider: str
    underlying: str
    exchange: str
    asof_ms: int
    available_ms: int
    day_open: float
    day_high: float
    day_low: float
    vwap: float
    sector_advancing_fraction: float
    market_advancing_fraction: float
    event_status: str
    event_coverage_through_ms: int | None
    source_id: str
    vwap_origin: str = "spot"
    vwap_comparison_price: float | None = None


@dataclass(frozen=True)
class Scenario:
    name: str
    forward_gap_bps: float
    iv_shift_pp: float


@dataclass(frozen=True)
class Valuation:
    provider: str
    underlying: str
    exchange: str
    expiry: str
    strike: float
    side: str
    forward: float
    iv_pct: float
    annual_rate: float
    asof_ms: int
    available_ms: int
    source_id: str


@dataclass(frozen=True)
class Rules:
    lots: int
    round_trip_cost: float
    target_points: float
    loss_budget: float
    max_spread_points: float
    min_spot_bps: float
    min_imbalance: float
    min_close_location: float
    min_breadth: float
    max_context_age_ms: int
    max_receipt_lag_ms: int
    max_entry_delay_ms: int
    max_calendar_nights: int
    allow_nonconsecutive_dates: bool
    planning_scenario: str


def bounded(x,lo,hi):
    return type(x) in (int,float) and isfinite(x) and lo<=x<=hi


def timestamp(x):
    return type(x) is int and 0<x<4102444800000


def label(x):
    return isinstance(x,str) and 0<len(x)<=128


def validate_rules(r):
    if (not isinstance(r,Rules) or type(r.lots) is not int or not 1<=r.lots<=20
            or not all(bounded(x,.000001,1e12) for x in (r.target_points,r.loss_budget,r.max_spread_points))
            or not bounded(r.round_trip_cost,0,1e12)
            or not bounded(r.min_spot_bps,.000001,1000) or not bounded(r.min_imbalance,0,1)
            or not bounded(r.min_close_location,.5,1) or not bounded(r.min_breadth,.5,1)
            or not all(type(x) is int and 1<=x<=180000 for x in
                       (r.max_context_age_ms,r.max_receipt_lag_ms,r.max_entry_delay_ms))
            or type(r.max_calendar_nights) is not int or not 1<=r.max_calendar_nights<=7
            or type(r.allow_nonconsecutive_dates) is not bool or not label(r.planning_scenario)):
        raise ReplayError("Explicit bounded BTST rules required")


def check_plan(p,expiry,exchange,r,next_session,session_allowed):
    if not isinstance(p,SessionPlan) or not label(p.calendar_id):
        raise ReplayError("Calendar and session plan unavailable")
    stamps=(p.entry_start_ms,p.entry_cutoff_ms,p.exit_start_ms,p.exit_cutoff_ms,p.expiry_cutoff_ms)
    if not all(timestamp(t) for t in stamps) or not all(a<b for a,b in zip(stamps,stamps[1:])):
        raise ReplayError("Invalid session window order")
    if ([day(t) for t in stamps]!=[p.entry_date,p.entry_date,p.next_date,p.next_date,expiry]
            or not p.entry_date<p.next_date<expiry
            or not all(session_allowed(t,exchange) for t in stamps[:4])):
        raise ReplayError("Carry or expiry outside admitted calendar")
    try:
        nights=(date.fromisoformat(p.next_date)-date.fromisoformat(p.entry_date)).days
        actual=next_session(p.entry_date,exchange)
    except (ValueError,LookupError) as exc:
        raise ReplayError("Next session calendar unavailable") from exc
    if actual!=p.next_date or not 1<=nights<=r.max_calendar_nights or (nights>1 and not r.allow_nonconsecutive_dates):
        raise ReplayError("Next session or nonconsecutive-date carry not permitted")
    return nights


def quote(obs,expiry,strike,side,r,session_allowed):
    if not isinstance(obs,Observation) or not timestamp(obs.available_ms):
        raise ReplayError("Explicit observation availability required")
    f=obs.frame
    if not isinstance(f,dict):
        raise ReplayError("Invalid chain observation")
    q=selected_frame(f,expiry,strike,(side,),r.lots,session_allowed)
    spot,st=f.get("spot"),f.get("spot_asof_ms")
    if (not bounded(spot,.000001,1e12) or not timestamp(st)
            or not all(0<=obs.available_ms-t<=r.max_receipt_lag_ms for t in (q["stamp"],st))
            or day(st)!=day(q["stamp"]) or day(obs.available_ms)!=day(q["stamp"])
            or not session_allowed(st,f.get("exchange")) or not session_allowed(obs.available_ms,f.get("exchange"))):
        raise ReplayError("Stale or misaligned quote availability")
    row=next(x for e in f["expiries"] if e["expiry"]==expiry for x in e["rows"] if x["strike"]==strike)
    tick=row[side+"_tick_size"]
    depth=row[side+"_depth"]
    try:
        buy=book_fill(depth["sell"],q["quantity"],tick_size=tick,side="buy")
        sell=book_fill(depth["buy"],q["quantity"],tick_size=tick,side="sell")
    except EconomicsError as exc:
        raise ReplayError(str(exc)) from exc
    if buy is None or sell is None:
        raise ReplayError("Full-size displayed quote unavailable")
    return {**q,"buy_exact":buy,"sell_exact":sell,"tick":tick,"spot":spot,"spot_time":st,
            "available":obs.available_ms,"scope":tuple(f.get(k) for k in ("provider","underlying","exchange"))}


def scenario_values(v,scenarios,decision,plan,strike,side,r,scope,expiry):
    if (not isinstance(v,Valuation) or not label(v.source_id)
            or (v.provider,v.underlying,v.exchange)!=scope or v.expiry!=expiry
            or v.strike!=strike or v.side!=side
            or not bounded(v.forward,.000001,1e12) or not bounded(v.iv_pct,.000001,500)
            or not bounded(v.annual_rate,-.1,.5)
            or not timestamp(v.asof_ms) or not timestamp(v.available_ms)
            or not 0<=v.available_ms-v.asof_ms<=r.max_receipt_lag_ms
            or not 0<=decision-v.available_ms<=r.max_context_age_ms
            or day(v.asof_ms)!=plan.entry_date):
        raise ReplayError("Aligned explicit forward/IV/rate valuation unavailable")
    if not isinstance(scenarios,(tuple,list)) or not 1<=len(scenarios)<=64:
        raise ReplayError("Explicit bounded scenario set required")
    names=set()
    values=[]
    def value(f,iv,t):
        years=(plan.expiry_cutoff_ms-t)/YEAR_MS
        return premium(PricingInputs(f,strike,years,exp(-v.annual_rate*years),"CE" if side=="call" else "PE"),iv/100)
    original=value(v.forward,v.iv_pct,decision)
    elapsed=value(v.forward,v.iv_pct,plan.exit_start_ms)
    if original is None or elapsed is None:
        raise ReplayError("Valuation outside model bounds")
    for s in scenarios:
        if (not isinstance(s,Scenario) or not label(s.name) or s.name in names
                or not bounded(s.forward_gap_bps,-5000,5000) or not bounded(s.iv_shift_pp,-500,500)
                or not 0<=v.iv_pct+s.iv_shift_pp<=500):
            raise ReplayError("Invalid or duplicate valuation scenario")
        names.add(s.name)
        f=v.forward*(1+s.forward_gap_bps/10000)
        g=value(f,v.iv_pct,plan.exit_start_ms)
        end=value(f,v.iv_pct+s.iv_shift_pp,plan.exit_start_ms)
        if g is None or end is None or not isfinite(end) or end<0:
            raise ReplayError("Scenario outside model bounds")
        values.append({"name":s.name,"forward_gap_bps":s.forward_gap_bps,"iv_shift_pp":s.iv_shift_pp,
                       "model_exit_price":end,"elapsed_time_component":elapsed-original,
                       "forward_component":g-elapsed,"iv_component":end-g})
    if r.planning_scenario not in names:
        raise ReplayError("Planning scenario must be explicitly identified")
    return values


def discover(observations,*,expiry,rules,plan,daily,valuation,scenarios,next_session,session_allowed,partial_research=False):
    validate_rules(rules)
    if not callable(next_session) or not callable(session_allowed) or len(observations)!=3:
        raise ReplayError("Three observations and explicit session policies required")
    out={"version":VERSION,"qualified":False,"status":"wait","reason":None,"checks":{},
         "scenarios":[],"entry_cap":None,"side":None,"strike":None}
    try:
        frames=[x.frame for x in observations if isinstance(x,Observation)]
        if len(frames)!=3:
            raise ReplayError("Three explicit availability observations required")
        ctx=[context(f,expiry,session_allowed) for f in frames]
        scope=ctx[-1]["scope"]
        if (scope[1],scope[2]) not in SCOPES:
            raise ReplayError("Initial BTST scope is cash-settled NIFTY/SENSEX only")
        nights=check_plan(plan,expiry,scope[2],rules,next_session,session_allowed)
        for o,c in zip(observations,ctx):
            if (not timestamp(o.available_ms) or not 0<=o.available_ms-c["time"]<=rules.max_receipt_lag_ms
                    or day(o.available_ms)!=plan.entry_date or not session_allowed(o.available_ms,scope[2])):
                raise ReplayError("Invalid decision availability")
        if not all(a.available_ms<b.available_ms for a,b in zip(observations,observations[1:])):
            raise ReplayError("Decision availability order failed")
        decision=observations[-1].available_ms
        if not plan.entry_start_ms<=decision<plan.entry_cutoff_ms:
            raise ReplayError("Decision outside closing entry window")
        d=continuation(frames,expiry=expiry,min_spot_bps=rules.min_spot_bps,
                       min_imbalance=rules.min_imbalance,session_allowed=session_allowed)
        out.update(side=d["side"],strike=d["strike"],decision_available_ms=decision,calendar_nights=nights)
        if not d["challenger_candidate"]:
            raise ReplayError("Directional PCR continuation evidence absent")
        partial=(partial_research is True and isinstance(daily,DailyContext)
                 and daily.event_status=="partial" and daily.event_coverage_through_ms is None)
        if (not isinstance(daily,DailyContext) or (daily.provider,daily.underlying,daily.exchange)!=scope
                or not label(daily.source_id) or not timestamp(daily.asof_ms) or not timestamp(daily.available_ms)
                or not 0<=daily.available_ms-daily.asof_ms<=rules.max_receipt_lag_ms
                or not 0<=decision-daily.available_ms<=rules.max_context_age_ms
                or day(daily.asof_ms)!=plan.entry_date
                or (not partial and not timestamp(daily.event_coverage_through_ms))
                or not all(bounded(x,.000001,1e12) for x in (daily.day_open,daily.day_high,daily.day_low,daily.vwap))
                or not daily.day_low<=daily.day_open<=daily.day_high or daily.day_low>=daily.day_high
                or not daily.day_low<=ctx[-1]["spot"]<=daily.day_high
                or not all(bounded(x,0,1) for x in (daily.sector_advancing_fraction,daily.market_advancing_fraction))):
            raise ReplayError("Aligned daily structure, sector and breadth context unavailable")
        if (daily.vwap_origin not in ("spot","futures_quote")
                or (daily.vwap_origin=="spot" and daily.vwap_comparison_price is not None)
                or (daily.vwap_origin=="futures_quote" and not bounded(daily.vwap_comparison_price,.000001,1e12))):
            raise ReplayError("Explicit same-instrument VWAP comparison required")
        side=d["side"]
        sign=1 if side=="call" else -1
        spot=ctx[-1]["spot"]
        loc=(spot-daily.day_low)/(daily.day_high-daily.day_low)
        q=quote(observations[-1],expiry,d["strike"],side,rules,session_allowed)
        values=scenario_values(valuation,scenarios,decision,plan,d["strike"],side,rules,scope,expiry)
        exit_scenario=next(x["model_exit_price"] for x in values if x["name"]==rules.planning_scenario)
        cap=entry_cap(exit_scenario=exit_scenario,target_points=rules.target_points,
                      round_trip_cost=rules.round_trip_cost,size=q["quantity"],tick_size=q["tick"],loss_budget=rules.loss_budget)
        checks={"closing_location":(loc if sign==1 else 1-loc)>=rules.min_close_location,
                "daily_direction":sign*(spot-daily.day_open)>0,
                "vwap":sign*((spot if daily.vwap_origin=="spot" else daily.vwap_comparison_price)-daily.vwap)>0,
                "sector_breadth":(daily.sector_advancing_fraction if sign==1 else 1-daily.sector_advancing_fraction)>=rules.min_breadth,
                "market_breadth":(daily.market_advancing_fraction if sign==1 else 1-daily.market_advancing_fraction)>=rules.min_breadth,
                "event_coverage":daily.event_status=="clear" and daily.event_coverage_through_ms>=plan.exit_cutoff_ms,
                "spread":q["buy_exact"]["vwap"]-q["sell_exact"]["vwap"]<=scalar(rules.max_spread_points),
                "entry_cap":cap>0 and q["buy_exact"]["worst_price"]<=cap}
        for x in values:
            x["scenario_net_pnl"]=(x["model_exit_price"]-float(q["buy_exact"]["vwap"]))*q["quantity"]-rules.round_trip_cost
        passed=all(value or (partial and key=="event_coverage") for key,value in checks.items())
        reason="Overnight events unverified" if partial else None
        out.update(status="candidate" if passed else "wait",checks=checks,
                   reason=reason if passed else "BTST context or economics gate failed",
                   scenarios=values,entry_cap=float(cap),quantity=q["quantity"],decision_spot=spot,
                   contract_identity=q["identity"],tick_size=q["tick"],scope=q["scope"],
                   model_only=True,calendar_id=plan.calendar_id,vwap_origin=daily.vwap_origin)
        return out
    except (ReplayError,EconomicsError) as exc:
        out["reason"]=str(exc)
        return out


def evaluate(observations,*,expiry,rules,plan,daily,valuation,scenarios,next_session,session_allowed):
    if not isinstance(observations,list) or not 5<=len(observations)<=2000:
        raise ReplayError("Decision observations, later entry and next-session quote required")
    d=discover(observations[:3],expiry=expiry,rules=rules,plan=plan,daily=daily,
               valuation=valuation,scenarios=scenarios,next_session=next_session,session_allowed=session_allowed)
    out={"version":VERSION,"qualified":False,"decision":d,"status":"no_candidate","reason":d["reason"],
         "entry_ms":None,"entry_debit":None,"exit_ms":None,"exit_credit":None,"net_pnl":None,
         "sampled_spot_gap_bps":None,"overnight_stop_guaranteed":False}
    if d["status"]!="candidate":
        return out
    def finish(status,reason):
        out.update(status=status,reason=reason)
        return out
    last=quote(observations[2],expiry,d["strike"],d["side"],rules,session_allowed)
    planned=next(x['model_exit_price'] for x in d['scenarios'] if x['name']==rules.planning_scenario)
    cap=entry_cap(exit_scenario=planned,target_points=rules.target_points,
                  round_trip_cost=rules.round_trip_cost,size=d['quantity'],tick_size=d['tick_size'],loss_budget=rules.loss_budget)
    entry=None
    for o in observations[3:]:
        try:
            q=quote(o,expiry,d["strike"],d["side"],rules,session_allowed)
        except ReplayError as exc:
            return finish("incomplete",str(exc))
        if (q["scope"]!=last["scope"] or q["identity"]!=last["identity"] or q["tick"]!=last["tick"]
                or q["available"]<=last["available"] or q["stamp"]<=last["stamp"] or q["spot_time"]<last["spot_time"]):
            return finish("incomplete","Contract or observation continuity failed")
        last=q
        session=day(q["available"])
        if entry is None:
            if session!=plan.entry_date or q["available"]>plan.entry_cutoff_ms or q["available"]-d["decision_available_ms"]>rules.max_entry_delay_ms:
                return finish("missed_entry","No observed admissible closing entry")
            if q["stamp"]<=d["decision_available_ms"]:
                continue
            if (q["buy_exact"]["worst_price"]>cap
                    or q["buy_exact"]["vwap"]-q["sell_exact"]["vwap"]>scalar(rules.max_spread_points)):
                continue
            entry=q
            out.update(entry_ms=q["available"],entry_debit=float(q["buy_exact"]["amount"]))
            continue
        if session==plan.entry_date:
            continue
        if session!=plan.next_date or q["available"]>plan.exit_cutoff_ms:
            return finish("incomplete","Next-session exit evidence missing or late")
        if q["available"]<plan.exit_start_ms or q["stamp"]<plan.exit_start_ms:
            continue
        # The first eligible next-session book is used, not the best later quote.
        pnl=q["sell_exact"]["amount"]-entry["buy_exact"]["amount"]-scalar(rules.round_trip_cost,zero=True)
        out.update(exit_ms=q["available"],exit_credit=float(q["sell_exact"]["amount"]),net_pnl=float(pnl),
                   sampled_spot_gap_bps=(q["spot"]/entry["spot"]-1)*10000)
        return finish("completed","First admissible next-session sampled exit")
    return finish("incomplete","No observed next-session exit or closing entry; no imputed P&L")
