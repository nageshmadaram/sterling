"""Offline expiry hypotheses. All candidates and results are unqualified.

Calendar, instrument, settlement and availability evidence are supplied by an
adapter that is not yet implemented. No order or broker path. Pair depth is a
joint hypothetical observation, not an atomic fill or partial-fill simulator.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import exp, isfinite
from app.engines.pcr.btst_research import (
    Observation, Valuation, Scenario, bounded, timestamp, label, quote, SCOPES, YEAR_MS,
)
from app.engines.pcr.continuation import context, change, imbalance
from app.engines.pcr.sampled_replay import day, ReplayError
from app.engines.pcr.execution_economics import scalar, EconomicsError
from app.engines.pcr.research_pricing import PricingInputs, premium, sensitivities

VERSION = "pcr-expiry-hypotheses-v1"


@dataclass(frozen=True)
class Plan:
    expiry: str
    entry_cutoff_ms: int
    exit_start_ms: int
    exit_cutoff_ms: int
    expiry_cutoff_ms: int
    scenario_ms: int
    calendar_id: str
    settlement_kind: str


@dataclass(frozen=True)
class Rules:
    lots: int
    round_trip_cost: float
    target_rupees: float
    stop_rupees: float
    loss_budget: float
    max_spread_points: float
    max_receipt_lag_ms: int
    max_gap_ms: int
    min_entry_delay_ms: int
    max_entry_delay_ms: int
    min_minutes_to_expiry: float
    max_minutes_to_expiry: float
    min_spot_bps: float
    min_imbalance: float
    min_wall_reduction: float
    min_gamma: float
    max_theta_cost_per_day: float
    max_hero_premium: float
    planning_scenarios: tuple


@dataclass(frozen=True)
class Settlement:
    provider: str
    underlying: str
    exchange: str
    expiry: str
    price: float
    published_ms: int
    source_id: str


def validate(r,mode):
    if (mode not in ("directional","dual","hero_zero") or not isinstance(r,Rules)
            or type(r.lots) is not int or not 1<=r.lots<=20
            or not all(bounded(x,.000001,1e12) for x in
                       (r.target_rupees,r.stop_rupees,r.loss_budget,r.max_spread_points,
                        r.min_minutes_to_expiry,r.max_minutes_to_expiry,r.min_gamma,
                        r.max_theta_cost_per_day,r.max_hero_premium))
            or not bounded(r.round_trip_cost,0,1e12)
            or not bounded(r.min_spot_bps,.000001,1000)
            or not bounded(r.min_imbalance,0,1) or not bounded(r.min_wall_reduction,.000001,1)
            or not all(type(x) is int and 1<=x<=180000 for x in
                       (r.max_receipt_lag_ms,r.max_gap_ms,r.min_entry_delay_ms,r.max_entry_delay_ms))
            or not r.min_entry_delay_ms<=r.max_entry_delay_ms<=r.max_gap_ms
            or not r.min_minutes_to_expiry<=r.max_minutes_to_expiry<=1440
            or not isinstance(r.planning_scenarios,tuple)
            or len(r.planning_scenarios)!=(2 if mode=="dual" else 1)
            or not all(label(x) for x in r.planning_scenarios)
            or len(set(r.planning_scenarios))!=len(r.planning_scenarios)
            or (mode=="hero_zero" and r.lots!=1)):
        raise ReplayError("Explicit bounded expiry rules required; Hero Zero limited to one lot")


def pair_book(obs,expiry,strike,sides,r,session_allowed):
    legs=[quote(obs,expiry,strike,s,r,session_allowed) for s in sides]
    first=legs[0]
    if (len({x["quantity"] for x in legs})!=1 or len({x["identity"][0][0] for x in legs})!=len(legs)
            or len({x["identity"][0][1] for x in legs})!=len(legs)
            or max(x["stamp"] for x in legs)-min(x["stamp"] for x in legs)>2000):
        raise ReplayError("Equal units, unique contracts and synchronized legs required")
    buy=sum(x["buy_exact"]["amount"] for x in legs)
    sell=sum(x["sell_exact"]["amount"] for x in legs)
    return {"scope":first["scope"],"identity":tuple(x["identity"][0] for x in legs),
            "ticks":tuple(x["tick"] for x in legs),"quantity":first["quantity"],
            "available":first["available"],"times":tuple(x["stamp"] for x in legs),
            "spot":first["spot"],"spot_time":first["spot_time"],
            "buy":buy,"sell":sell,
            "worst_prices":tuple(x["buy_exact"]["worst_price"] for x in legs)}


def pricing(valuations,scenarios,sides,scope,strike,plan,decision,r,book,mode):
    if not isinstance(valuations,(tuple,list)) or len(valuations)!=len(sides):
        raise ReplayError("Every selected leg requires explicit scoped valuation")
    if not isinstance(scenarios,(tuple,list)) or not 1<=len(scenarios)<=64:
        raise ReplayError("Bounded explicit scenario set required")
    greeks=[]
    for side,v in zip(sides,valuations):
        if (not isinstance(v,Valuation) or (v.provider,v.underlying,v.exchange)!=scope
                or v.expiry!=plan.expiry or v.strike!=strike or v.side!=side or not label(v.source_id)
                or not bounded(v.forward,.000001,1e12) or not bounded(v.iv_pct,.000001,500)
                or not bounded(v.annual_rate,-.1,.5) or not timestamp(v.asof_ms) or not timestamp(v.available_ms)
                or not 0<=v.available_ms-v.asof_ms<=r.max_receipt_lag_ms
                or not 0<=decision-v.available_ms<=r.max_receipt_lag_ms or day(v.asof_ms)!=plan.expiry):
            raise ReplayError("Aligned contract valuation unavailable")
        years=(plan.expiry_cutoff_ms-decision)/YEAR_MS
        g=sensitivities(PricingInputs(v.forward,strike,years,exp(-v.annual_rate*years),
                                    "CE" if side=="call" else "PE"),v.iv_pct/100)
        if g is None:
            raise ReplayError("Greeks unavailable")
        greeks.append({"side":side,**g})
    if len({(v.forward,v.annual_rate) for v in valuations})!=1:
        raise ReplayError("Selected legs require the same forward and rate scenario basis")
    names=set()
    results=[]
    for s in scenarios:
        if (not isinstance(s,Scenario) or not label(s.name) or s.name in names
                or not bounded(s.forward_gap_bps,-5000,5000) or not bounded(s.iv_shift_pp,-500,500)):
            raise ReplayError("Invalid or duplicate scenario")
        names.add(s.name)
        prices=[]
        for side,v in zip(sides,valuations):
            iv=v.iv_pct+s.iv_shift_pp
            if not 0<=iv<=500:
                raise ReplayError("Scenario IV outside bounds")
            years=(plan.expiry_cutoff_ms-plan.scenario_ms)/YEAR_MS
            f=v.forward*(1+s.forward_gap_bps/10000)
            p=premium(PricingInputs(f,strike,years,exp(-v.annual_rate*years),
                                    "CE" if side=="call" else "PE"),iv/100)
            if p is None or not isfinite(p) or p<0:
                raise ReplayError("Scenario repricing unavailable")
            prices.append(p)
        credit=sum(prices)*book["quantity"]
        results.append({"name":s.name,"gap_bps":s.forward_gap_bps,"iv_shift_pp":s.iv_shift_pp,
                        "leg_prices":prices,"model_credit":credit,
                        "model_net_pnl":credit-float(book["buy"])-r.round_trip_cost})
    chosen=[x for x in results if x["name"] in r.planning_scenarios]
    if len(chosen)!=len(r.planning_scenarios):
        raise ReplayError("Planning scenarios missing")
    if mode=="dual" and not min(x["gap_bps"] for x in chosen)<0<max(x["gap_bps"] for x in chosen):
        raise ReplayError("Dual hypothesis requires explicit up and down planning shocks")
    if mode!="dual" and (chosen[0]["gap_bps"]*(1 if sides[0]=="call" else -1)<=0):
        raise ReplayError("Directional planning shock must agree with selected side")
    # Total debit cap; each observed leg still has to clear its own tick grid.
    # No claim that this pair can be filled atomically.
    cap=max(Fraction(0),min(min(Fraction(str(x["model_credit"])) for x in chosen)
                     -scalar(r.target_rupees)-scalar(r.round_trip_cost,zero=True),
                     scalar(r.loss_budget)-scalar(r.round_trip_cost,zero=True)))
    if mode!="dual":
        tick=scalar(book["ticks"][0])
        cap=(cap//(tick*book["quantity"]))*tick*book["quantity"]
    return greeks,results,cap


def discover(observations,*,mode,rules,plan,valuations,scenarios,calendar_allows,session_allowed):
    validate(rules,mode)
    if len(observations)!=3 or not callable(calendar_allows) or not callable(session_allowed):
        raise ReplayError("Three observations and explicit calendar policies required")
    out={"version":VERSION,"mode":mode,"qualified":False,"status":"wait","reason":None,
         "checks":{},"scenarios":[],"entry_debit_cap":None,"side":None,"strike":None,
         "atomic_fill_assumed":False,"empirical_probability":None}
    try:
        if not isinstance(plan,Plan) or not label(plan.calendar_id) or plan.settlement_kind!="cash":
            raise ReplayError("Cash-settlement calendar plan required")
        times=(plan.entry_cutoff_ms,plan.exit_start_ms,plan.exit_cutoff_ms,plan.expiry_cutoff_ms,plan.scenario_ms)
        if (not all(timestamp(x) and day(x)==plan.expiry for x in times)
                or not plan.entry_cutoff_ms<plan.exit_start_ms<=plan.exit_cutoff_ms<plan.expiry_cutoff_ms
                or not plan.exit_start_ms<=plan.scenario_ms<=plan.exit_cutoff_ms):
            raise ReplayError("Invalid expiry cutoffs")
        if not all(isinstance(o,Observation) for o in observations):
            raise ReplayError("Observation availability required")
        a,b,c=[context(o.frame,plan.expiry,session_allowed) for o in observations]
        scope=c["scope"]
        if (scope[1],scope[2]) not in SCOPES or calendar_allows(scope,plan) is not True:
            raise ReplayError("Contract-specific index expiry policy unavailable")
        if not all(session_allowed(t,scope[2]) for t in (plan.entry_cutoff_ms,plan.exit_start_ms,plan.exit_cutoff_ms,plan.scenario_ms)):
            raise ReplayError("Expiry entry or exit outside admitted session")
        change(a,b)
        adds,reds=change(b,c)
        for o,x in zip(observations,(a,b,c)):
            if (not timestamp(o.available_ms) or not 0<=o.available_ms-x["time"]<=rules.max_receipt_lag_ms
                    or day(o.available_ms)!=plan.expiry or not session_allowed(o.available_ms,scope[2])):
                raise ReplayError("Expiry availability missing or stale")
        if not all(0<y.available_ms-x.available_ms<=rules.max_gap_ms for x,y in zip(observations,observations[1:])):
            raise ReplayError("Decision availability continuity failed")
        decision=observations[-1].available_ms
        minutes=(plan.expiry_cutoff_ms-decision)/60000
        if not decision<plan.entry_cutoff_ms or not rules.min_minutes_to_expiry<=minutes<=rules.max_minutes_to_expiry:
            raise ReplayError("Decision outside explicit expiry window")
        strike=min(c["rows"],key=lambda k:(abs(k-c["spot"]),k))
        move=(c["spot"]/b["spot"]-1)*10000
        side="dual" if mode=="dual" else "call" if move>=rules.min_spot_bps else "put" if move<=-rules.min_spot_bps else None
        out.update(side=side,strike=strike,minutes_to_expiry=minutes,decision_available_ms=decision)
        if side is None:
            raise ReplayError("Directional expiry move absent")
        sides=("call","put") if side=="dual" else (side,)
        book=pair_book(observations[-1],plan.expiry,strike,sides,rules,session_allowed)
        greeks,values,cap=pricing(valuations,scenarios,sides,scope,strike,plan,decision,rules,book,mode)
        sign=1 if side=="call" else -1
        ai,ri=imbalance(adds["put"],adds["call"]),imbalance(reds["call"],reds["put"])
        checks={"gamma":sum(x["forward_gamma"] for x in greeks)>=rules.min_gamma,
                "theta_cost":max(0,-sum(x["theta_per_day_fixed_forward"] for x in greeks))*book["quantity"]<=rules.max_theta_cost_per_day,
                "spread":(book["buy"]-book["sell"])/book["quantity"]<=scalar(rules.max_spread_points),
                "debit_cap":cap>0 and book["buy"]<=cap and (mode=="dual" or book["worst_prices"][0]*book["quantity"]<=cap)}
        walls=[]
        if side!="dual":
            peak=max(row[side]["oi"] for row in b["rows"].values())
            walls=[{"strike":k,"reduction":(peak-c["rows"][k][side]["oi"])/peak}
                   for k,row in b["rows"].items() if peak>0 and row[side]["oi"]==peak
                   and (b["spot"]<=k<c["spot"] if sign==1 else c["spot"]<k<=b["spot"])]
            checks.update(failed_concentration=any(w["reduction"]>=rules.min_wall_reduction for w in walls),
                          additions=ai is not None and sign*ai>=rules.min_imbalance,
                          reductions=ri is not None and sign*ri>=rules.min_imbalance,
                          premium_confirmation=c["rows"][strike][side]["price"]>b["rows"][strike][side]["price"])
        else:
            # Combined executable debit, not a sum of directional LTP signals.
            old=pair_book(observations[1],plan.expiry,strike,sides,rules,session_allowed)
            checks["combined_bid_expansion"]=book["sell"]>old["sell"]
        if mode=="hero_zero":
            checks["restricted_premium"]=book["worst_prices"][0]<=scalar(rules.max_hero_premium)
        passed=all(checks.values())
        out.update(status="candidate" if passed else "wait",reason=None if passed else "Expiry hypothesis gates failed",
                   checks=checks,scenarios=values,greeks=greeks,wall_observations=walls,
                   entry_debit_cap=float(cap),quantity=book["quantity"],scope=scope,
                   entry_reference_debit=float(book["buy"]),full_loss_reference=float(book["buy"])+rules.round_trip_cost)
        return out
    except (ReplayError,EconomicsError) as exc:
        out["reason"]=str(exc)
        return out


def evaluate(observations,*,mode,rules,plan,valuations,scenarios,calendar_allows,session_allowed):
    if not isinstance(observations,list) or not 5<=len(observations)<=2000:
        raise ReplayError("Three decision observations plus later entry/exit observations required")
    d=discover(observations[:3],mode=mode,rules=rules,plan=plan,valuations=valuations,
               scenarios=scenarios,calendar_allows=calendar_allows,session_allowed=session_allowed)
    out={"version":VERSION,"mode":mode,"qualified":False,"decision":d,"status":"no_candidate",
         "reason":d["reason"],"entry_ms":None,"entry_debit":None,"exit_ms":None,
         "exit_credit":None,"net_pnl":None,"last_mark":None,"full_loss_bound":None,
         "partial_fill_modeled":False,"joint_fill_verified":False}
    if d["status"]!="candidate":
        return out
    sides=("call","put") if d["side"]=="dual" else (d["side"],)
    last=pair_book(observations[2],plan.expiry,d["strike"],sides,rules,session_allowed)
    _,_,cap=pricing(valuations,scenarios,sides,d["scope"],d["strike"],plan,
                    d["decision_available_ms"],rules,last,mode)
    entry=None
    def finish(status,reason):
        out.update(status=status,reason=reason)
        return out
    for o in observations[3:]:
        try:
            q=pair_book(o,plan.expiry,d["strike"],sides,rules,session_allowed)
        except (ReplayError,EconomicsError) as exc:
            return finish("incomplete","Joint quote unavailable: "+str(exc))
        if (q["scope"]!=last["scope"] or q["identity"]!=last["identity"] or q["ticks"]!=last["ticks"]
                or not 0<q["available"]-last["available"]<=rules.max_gap_ms
                or any(x<=y for x,y in zip(q["times"],last["times"])) or q["spot_time"]<last["spot_time"]
                or day(q["available"])!=plan.expiry):
            return finish("incomplete","Expiry contract or quote continuity failed")
        last=q
        if entry is None:
            elapsed=q["available"]-d["decision_available_ms"]
            if elapsed>rules.max_entry_delay_ms or q["available"]>plan.entry_cutoff_ms:
                return finish("missed_entry","Entry deadline exceeded")
            if elapsed<rules.min_entry_delay_ms or min(q["times"])<=d["decision_available_ms"]:
                continue
            if (q["buy"]>cap or (mode!="dual" and q["worst_prices"][0]*q["quantity"]>cap)
                    or (q["buy"]-q["sell"])/q["quantity"]>scalar(rules.max_spread_points)
                    or (mode=="hero_zero" and q["worst_prices"][0]>scalar(rules.max_hero_premium))):
                continue
            entry=q
            out.update(entry_ms=q["available"],entry_debit=float(q["buy"]),
                       full_loss_bound=-float(q["buy"]+scalar(rules.round_trip_cost,zero=True)))
            continue
        if q["available"]>plan.exit_cutoff_ms:
            return finish("incomplete","Exit cutoff passed; no invented fill or settlement")
        pnl=q["sell"]-entry["buy"]-scalar(rules.round_trip_cost,zero=True)
        out["last_mark"]=float(pnl)
        reason=("net_target" if pnl>=scalar(rules.target_rupees) else "observed_stop"
                if pnl<=-scalar(rules.stop_rupees) else "cutoff_observed"
                if q["available"]>=plan.exit_start_ms and min(q["times"])>=plan.exit_start_ms else None)
        if reason:
            out.update(exit_ms=q["available"],exit_credit=float(q["sell"]),net_pnl=float(pnl))
            return finish("completed",reason)
    return finish("incomplete","No observed rule exit; terminal mark is not realized P&L")


def hero_settlement_scenario(*,entry_debit,quantity,strike,side,cost,scope,expiry,cutoff_ms,settlement):
    """Separate hold-to-settlement counterfactual, never repairs censored replay."""
    from app.engines.pcr.execution_economics import quantity as valid_quantity
    if (not isinstance(settlement,Settlement) or scope!=(settlement.provider,settlement.underlying,settlement.exchange)
            or not isinstance(scope,tuple) or len(scope)!=3 or scope[0]!="kite" or (scope[1],scope[2]) not in SCOPES or settlement.expiry!=expiry
            or not timestamp(cutoff_ms) or day(cutoff_ms)!=expiry
            or not timestamp(settlement.published_ms) or settlement.published_ms<cutoff_ms
            or not label(settlement.source_id) or side not in ("call","put")):
        raise ReplayError("Explicit matching final settlement evidence required")
    qty=valid_quantity(quantity)
    debit=scalar(entry_debit)
    fees=scalar(cost,zero=True)
    spot=scalar(settlement.price)
    k=scalar(strike)
    credit=max(Fraction(0),(spot-k)*(1 if side=="call" else -1))*qty
    return {"qualified":False,"mode":"hero_zero_hold_to_settlement_counterfactual",
            "net_pnl":float(credit-debit-fees),"worthless":credit==0,
            "full_loss":credit==0,"source_id":settlement.source_id,
            "settlement_provenance_verified":False}


def loss_summary(outcomes):
    """Complete-case empirical summary with explicit censored count, not a probability model."""
    if not isinstance(outcomes,list) or len(outcomes)>10000:
        raise ReplayError("Bounded research outcomes required")
    values=[]
    censored=missed=0
    for o in outcomes:
        if not isinstance(o,dict) or o.get("qualified") is not False:
            raise ReplayError("Unqualified research outcomes required")
        if o.get("status")=="completed":
            v=o.get("net_pnl")
            if not bounded(v,-1e18,1e18):
                raise ReplayError("Completed outcome requires finite net P&L")
            values.append(v)
        elif o.get("status")=="incomplete":
            censored+=1
        elif o.get("status") in ("no_candidate","missed_entry"):
            missed+=1
        else:
            raise ReplayError("Unknown outcome status")
    ordered=sorted(values)
    tail=ordered[:max(1,(len(ordered)+19)//20)]
    return {"qualified":False,"observed_completed":len(values),"censored":censored,
            "no_trade_or_missed":missed,"observed_net_pnl":sum(values) if values else None,
            "observed_losses":sum(v<0 for v in values),"worst_observed":min(values) if values else None,
            "observed_worst_5pct_mean":sum(tail)/len(tail) if tail else None,
            "distribution_complete":False,"all_candidate_net_pnl":None}


def pair_partial_fill_scenario(*,requested_units,call_filled,put_filled,call_entry,put_entry,
                               call_unwind,put_unwind,cost):
    """Explicit legging stress, not an execution model or automatic recovery.

    A missing unwind price leaves the actual outcome unknown. Zero unwind is
    an explicitly supplied stress case, never inferred from a missing quote.
    """
    from app.engines.pcr.execution_economics import quantity as valid_quantity
    size=valid_quantity(requested_units)
    if not all(type(n) is int and 0<=n<=size for n in (call_filled,put_filled)):
        raise EconomicsError("Invalid hypothetical partial quantities")
    fees=scalar(cost,zero=True)
    debit=Fraction(0)
    credit=Fraction(0)
    missing=False
    for filled,entry,unwind in ((call_filled,call_entry,call_unwind),(put_filled,put_entry,put_unwind)):
        if filled:
            debit+=scalar(entry)*filled
            if unwind is None:
                missing=True
            else:
                credit+=scalar(unwind,zero=True)*filled
    return {"qualified":False,"mode":"dual_partial_fill_stress","requested_units":size,
            "call_filled":call_filled,"put_filled":put_filled,
            "unmatched_units":abs(call_filled-put_filled),
            "matched_units":min(call_filled,put_filled),
            "debit":float(debit),"full_loss_bound":-float(debit+fees),
            "hypothetical_unwind_pnl":None if missing else float(credit-debit-fees),
            "actual_fills_verified":False,"automatic_retry":False}
