"""Archive-backed source-time alignment and conditional strike comparison.

No forecasts or live authorization. A same-expiry futures last price is a
conditional forward proxy, not a verified forward or executable futures quote.
"""
from dataclasses import dataclass
from math import exp, isfinite
from fractions import Fraction

from app.engines.pcr.archive_evidence import positive, units
from app.engines.pcr.sampled_replay import day, selected_frame, ReplayError
from app.engines.pcr.execution_economics import book_fill, scalar, EconomicsError
from app.engines.pcr.research_pricing import PricingInputs, quote_iv_band, premium, sensitivities
from app.engines.pcr.research_parity import parity_scenario

VERSION="pcr-archive-strike-comparison-v1"
YEAR_MS=365*86400000


@dataclass(frozen=True)
class Rules:
    lots: int
    cost_rupees: float
    target_rupees: float
    loss_budget: float
    max_spread_points: float
    annual_rate: float
    expiry_ms: int
    scenario_ms: int
    max_skew_ms: int
    up_bps: float
    down_bps: float
    iv_shift_pp: float


def bounded(x,a,b):
    return type(x) in (float,int) and isfinite(x) and a<=x<=b


def validate(r,expiry):
    if (not isinstance(r,Rules) or type(r.lots) is not int or not 1<=r.lots<=20
            or not all(bounded(v,.000001,1e9) for v in (r.target_rupees,r.loss_budget,r.max_spread_points))
            or not bounded(r.cost_rupees,0,1e9) or not bounded(r.annual_rate,-.1,.5)
            or not units(r.expiry_ms) or not units(r.scenario_ms)
            or day(r.expiry_ms)!=expiry or not r.scenario_ms<r.expiry_ms
            or type(r.max_skew_ms) is not int or not 1<=r.max_skew_ms<=30000
            or not bounded(r.up_bps,.000001,5000) or not bounded(r.down_bps,-5000,-.000001)
            or not bounded(r.iv_shift_pp,-100,100)):
        raise ReplayError("Explicit bounded comparison assumptions required")


def align(chain,curve,expiry,session_allowed,max_skew_ms):
    if (chain.get("kind")!="chain" or chain.get("provider")!="kite" or chain.get("quote_evidence_version")!=1
            or curve.get("kind")!="curve" or curve.get("source")!="authenticated_broker_master_and_quotes"
            or any(chain.get(k)!=curve.get(k) for k in ("underlying","exchange"))
            or chain.get("exchange") not in ("NFO","BFO")):
        raise ReplayError("Owned same-scope chain and authenticated futures curve required")
    matching=[x for x in curve.get("contracts",[]) if x.get("expiry")==expiry]
    if len(matching)!=1:
        raise ReplayError("Exact expiry futures proxy unavailable")
    future=matching[0]
    spot=curve.get("spot")
    if (not isinstance(spot,dict) or not isinstance(future.get("contract"),str)
            or not future["contract"] or not all(positive(x) for x in
                   (chain.get("spot"),spot.get("price"),future.get("price")))):
        raise ReplayError("Aligned observed spot and futures prices required")
    stamps=[chain.get("spot_asof_ms"),spot.get("asof_ms"),future.get("asof_ms")]
    if (not all(units(t) for t in stamps) or max(stamps)-min(stamps)>max_skew_ms
            or len({day(t) for t in stamps})!=1 or day(max(stamps))>expiry
            or not all(session_allowed(t,chain["exchange"]) for t in stamps)):
        raise ReplayError("Spot/futures source-time alignment unavailable")
    return {"chain_spot":chain["spot"],"curve_spot":spot["price"],
            "future":future["price"],"future_symbol":future["contract"],"future_expiry":expiry,
            "basis":future["price"]-spot["price"],"source_times_ms":stamps,
            "source_skew_ms":max(stamps)-min(stamps),"receipt_causality_verified":False}


def align_parity(chain,expiry,session_allowed,rules):
    """Explicit conditional parity proxy; never impersonate a futures quote."""
    if (chain.get("kind")!="chain" or chain.get("provider")!="kite" or chain.get("quote_evidence_version")!=1
            or chain.get("exchange") not in ("NFO","BFO") or not positive(chain.get("spot"))
            or not units(chain.get("spot_asof_ms"))):
        raise ReplayError("Versioned timestamped chain required for parity")
    slices=[e for e in chain.get("expiries",[]) if e.get("expiry")==expiry]
    if len(slices)!=1 or not 2<=len(slices[0]["rows"])<=200:
        raise ReplayError("Bounded parity strike universe unavailable")
    universe=slices[0]["rows"]
    strikes=[r.get("strike") for r in universe]
    if not all(positive(k) for k in strikes) or len(set(strikes))!=len(strikes):
        raise ReplayError("Invalid parity strikes")
    # Predeclared nearest-five selection, independent of profitability.
    rows=sorted(universe,key=lambda r:(abs(r["strike"]-chain["spot"]),r["strike"]))[:5]
    times=[chain["spot_asof_ms"]]+[r.get(side+"_asof_ms") for r in rows for side in ("call","put")]
    tokens=[r.get(side+"_token") for r in rows for side in ("call","put")]
    if (not all(units(t) for t in times+tokens) or len(set(tokens))!=len(tokens)
            or max(times)-min(times)>min(2000,rules.max_skew_ms)
            or len({day(t) for t in times})!=1 or day(max(times))>expiry
            or not all(session_allowed(t,chain["exchange"]) for t in times)
            or max(times)>=rules.expiry_ms):
        raise ReplayError("Parity identity or source-time alignment unavailable")
    years=(rules.expiry_ms-max(times[1:]))/YEAR_MS
    p=parity_scenario(rows,discount=exp(-rules.annual_rate*years),expiry_ms=rules.expiry_ms,
                      max_skew_ms=min(2000,rules.max_skew_ms))
    if p is None:
        raise ReplayError("Consistent conditional parity interval unavailable")
    return {"chain_spot":chain["spot"],"forward_proxy":p["forward_mid_scenario"],
            "forward_low":p["forward_low"],"forward_high":p["forward_high"],
            "forward_method":"conditional_put_call_parity","parity_strikes":[r["strike"] for r in rows],
            "source_times_ms":times,"source_skew_ms":max(times)-min(times),"receipt_causality_verified":False}


def compare(chain,curve,*,expiry,mode,rules,session_allowed,forward_method="futures"):
    validate(rules,expiry)
    if mode not in ("call","put","dual") or not callable(session_allowed):
        raise ReplayError("Explicit comparison mode and session policy required")
    if mode=="dual" and (chain.get("underlying"),chain.get("exchange")) not in {
            ("NIFTY","NFO"),("NIFTY 50","NFO"),("SENSEX","BFO")}:
        raise ReplayError("Dual comparison limited to index-option research")
    if forward_method=="futures":
        aligned=align(chain,curve,expiry,session_allowed,rules.max_skew_ms)
        forward=aligned["future"]
    elif forward_method=="parity":
        aligned=align_parity(chain,expiry,session_allowed,rules)
        forward=aligned["forward_proxy"]
    else:
        raise ReplayError("Unknown forward method")
    slices=[e for e in chain.get("expiries",[]) if e.get("expiry")==expiry]
    if len(slices)!=1 or not 1<=len(slices[0]["rows"])<=200:
        raise ReplayError("Exact bounded returned-strike universe required; no truncation")
    universe=slices[0]["rows"]
    strikes=[r.get("strike") for r in universe]
    if not all(positive(k) for k in strikes) or len(set(strikes))!=len(strikes):
        raise ReplayError("Duplicate or invalid strike universe")
    # Use one time basis for all strikes; no preferential timing.
    sides=("call","put") if mode=="dual" else (mode,)
    base_times=aligned["source_times_ms"]
    decision=max(base_times)
    anchor=min(base_times)
    for row in universe:
        for side in sides:
            stamp=row.get(side+"_asof_ms")
            if (units(stamp) and day(stamp)==day(anchor) and
                    max(base_times+[stamp])-min(base_times+[stamp])<=rules.max_skew_ms and
                    session_allowed(stamp,chain["exchange"])):
                decision=max(decision,stamp)
    tokens=[row.get(side+"_token") for row in universe for side in sides if units(row.get(side+"_token"))]
    symbols=[row.get(side+"_symbol") for row in universe for side in sides
             if isinstance(row.get(side+"_symbol"),str) and row.get(side+"_symbol")]
    if len(set(tokens))!=len(tokens) or len(set(symbols))!=len(symbols):
        raise ReplayError("Duplicate contract identity in comparison universe")
    if not decision<rules.scenario_ms<rules.expiry_ms:
        raise ReplayError("Scenario must follow aligned source observations and precede expiry")
    years=(rules.expiry_ms-decision)/YEAR_MS
    horizon=(rules.expiry_ms-rules.scenario_ms)/YEAR_MS
    fee=scalar(rules.cost_rupees,zero=True)
    target=scalar(rules.target_rupees)
    budget=scalar(rules.loss_budget)
    output=[]
    for row in sorted(universe,key=lambda x:x["strike"]):
        k=row["strike"]
        item={"strike":k,"status":"wait","reason":None,"qualified":False,"legs":[]}
        try:
            q=selected_frame(chain,expiry,k,sides,rules.lots,session_allowed)
            times=base_times+q["leg_times"]+[decision]
            if max(times)-min(times)>rules.max_skew_ms or len({day(t) for t in times})!=1:
                raise ReplayError("Selected legs and spot/future outside common source-time window")
            quantity=q["quantity"]
            debit=credit=Fraction(0)
            bands=[]
            for side in sides:
                tick=row[side+"_tick_size"]
                depth=row[side+"_depth"]
                buy=book_fill(depth["sell"],quantity,tick_size=tick,side="buy")
                sell=book_fill(depth["buy"],quantity,tick_size=tick,side="sell")
                if buy is None or sell is None:
                    raise ReplayError("Insufficient full-size depth")
                model=PricingInputs(forward,k,years,exp(-rules.annual_rate*years),"CE" if side=="call" else "PE")
                iv=quote_iv_band(model,row[side+"_bid"],row[side+"_ask"])
                if iv is None:
                    raise ReplayError("Conditional quote-implied IV unavailable")
                g=sensitivities(model,iv["iv_mid"])
                if g is None:
                    raise ReplayError("Conditional sensitivities unavailable")
                debit+=buy["amount"]
                credit+=sell["amount"]
                bands.append((side,iv["iv_mid"],tick,buy["worst_price"]))
                item["legs"].append({"side":side,"symbol":row[side+"_symbol"],"token":row[side+"_token"],
                                     "iv":iv,"greeks":g,"entry_vwap":float(buy["vwap"]),
                                     "exit_reference_vwap":float(sell["vwap"])})
            shocks=(rules.up_bps,rules.down_bps) if mode=="dual" else ((rules.up_bps,) if mode=="call" else (rules.down_bps,))
            scenarios=[]
            for shock in (*shocks,0):
                modeled=0.
                for side,iv,_,_ in bands:
                    sigma=iv+rules.iv_shift_pp/100
                    if not 0<=sigma<=10:
                        raise ReplayError("Conditional scenario volatility outside bounds")
                    model=PricingInputs(forward*(1+shock/10000),k,horizon,
                                        exp(-rules.annual_rate*horizon),"CE" if side=="call" else "PE")
                    p=premium(model,sigma)
                    if p is None or not isfinite(p) or p<0:
                        raise ReplayError("Conditional scenario unavailable")
                    modeled+=p*quantity
                scenarios.append({"shock_bps":shock,"model_credit":modeled,
                                  "model_net_pnl":modeled-float(debit+fee)})
            # Worst specified directional planning shock; zero-shock is reported
            # separately, not included in the directional selection objective.
            cap=max(Fraction(0),min(Fraction(str(min(s["model_credit"] for s in scenarios[:-1])))-fee-target,budget-fee))
            if len(bands)==1:
                step=scalar(bands[0][2])*quantity
                cap=(cap//step)*step
            checks={"spread":(debit-credit)/quantity<=scalar(rules.max_spread_points),
                    "budget":debit+fee<=budget,
                    "scenario_cap":cap>0 and debit<=cap and (len(bands)>1 or bands[0][3]*quantity<=cap)}
            passed=all(checks.values())
            worst=min(s["model_net_pnl"] for s in scenarios[:-1])
            item.update(status="candidate" if passed else "wait",reason=None if passed else "Economic gates failed",
                        checks=checks,quantity=quantity,entry_debit=float(debit),full_loss_reference=float(debit+fee),
                        entry_debit_cap=float(cap),max_single_leg_price=float(cap/quantity) if len(bands)==1 else None,
                        scenarios=scenarios,planning_worst_net_pnl=worst,
                        scenario_return_on_debit=worst/float(debit+fee))
        except (ReplayError,EconomicsError) as exc:
            item["reason"]=str(exc)
        output.append(item)
    candidates=sorted((x for x in output if x["status"]=="candidate"),
                      key=lambda x:(-x["scenario_return_on_debit"],x["full_loss_reference"],x["strike"]))
    return {"version":VERSION,"qualified":False,"mode":mode,"scope":{"underlying":chain["underlying"],"exchange":chain["exchange"],"expiry":expiry},
            "aligned_context":aligned,"decision_source_ms":decision,"rows":output,"returned_strikes":len(output),
            "candidate_count":len(candidates),"scenario_ranked_strikes":[x["strike"] for x in candidates],
            "coverage":"returned_strikes_only","objective":"conditional worst planning shock return on debit",
            "market_context":{"breadth":None,"opening_range":None,"relative_volume":None,"regime":None},
            "verified_forward":False,"verified_rate":False,"verified_expiry_cutoff":False,
            "atomic_fill_assumed":False,"performance_verified":False}
