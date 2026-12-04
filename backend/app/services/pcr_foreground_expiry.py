"""Conditional expiry-day current-market decision adapter; never an order.

The contract expiry is taken from the authenticated chain and the index cash
settlement scope from the existing research policy. Session cutoffs and rate
remain explicit assumptions. Availability is conservatively delayed to the
valuation decision, not promoted to exchange packet receipt evidence.
"""
from math import exp
from hashlib import sha256
import json
from dataclasses import replace

from app.engines.pcr import expiry_research as engine
from app.engines.pcr.btst_research import Observation,Valuation,Scenario,SCOPES,YEAR_MS
from app.engines.pcr.continuation import context
from app.engines.pcr.sampled_replay import ReplayError,day
from app.engines.pcr.strike_comparison import align,align_parity
from app.engines.pcr.research_pricing import PricingInputs,quote_iv_band


def evaluate(frames,receipts,curve,*,expiry,rules,expiry_rules,plan,mode,now,session_allowed,forward_method):
    out={"status":"wait","reason":"Collecting three fresh observations","card":None,"decision":None}
    if len(frames)<3:
        return out
    try:
        if len(receipts)!=3 or any(r is None for r in receipts):
            raise ReplayError("Three server availability timestamps required")
        f=frames[-1]
        c=context(f,expiry,session_allowed)
        if (c["scope"][1],c["scope"][2]) not in SCOPES or day(now)!=expiry:
            raise ReplayError("Expiry-day cash-settled index research only")
        strike=min(c["rows"],key=lambda k:(abs(k-c["spot"]),k))
        b=context(frames[-2],expiry,session_allowed)
        move=(c["spot"]/b["spot"]-1)*10000
        side="dual" if mode=="dual" else "call" if move>=expiry_rules.min_spot_bps else "put" if move<=-expiry_rules.min_spot_bps else None
        if side is None:
            raise ReplayError("Directional expiry move absent")
        sides=("call","put") if side=="dual" else (side,)
        a=align_parity(f,expiry,session_allowed,rules) if forward_method=="parity" else align(f,curve,expiry,session_allowed,rules.max_skew_ms)
        forward=a.get("forward_proxy",a.get("future"))
        row=next(r for e in f["expiries"] if e["expiry"]==expiry for r in e["rows"] if r["strike"]==strike)
        times=a["source_times_ms"]+[row[s+"_asof_ms"] for s in sides]
        if max(times)-min(times)>rules.max_skew_ms or not all(0<=now-t<=30000 for t in times):
            raise ReplayError("Expiry valuation alignment unavailable")
        if not now<plan.entry_cutoff_ms or not plan.exit_start_ms<=plan.scenario_ms<=plan.exit_cutoff_ms:
            raise ReplayError("Outside explicit expiry research timing")
        valuation_id=sha256(json.dumps({"alignment":a,"strike":strike,"sides":sides,"now":now,
            "rate":rules.annual_rate,"expiry_ms":rules.expiry_ms},sort_keys=True,allow_nan=False).encode()).hexdigest()
        values=[]
        years=(plan.expiry_cutoff_ms-now)/YEAR_MS
        for s in sides:
            band=quote_iv_band(PricingInputs(forward,strike,years,exp(-rules.annual_rate*years),
                               "CE" if s=="call" else "PE"),row[s+"_bid"],row[s+"_ask"])
            if band is None:
                raise ReplayError("Conditional expiry IV band unavailable")
            values.append(Valuation("kite",f["underlying"],f["exchange"],expiry,strike,s,forward,
                                    band["iv_mid"]*100,rules.annual_rate,max(times),now,valuation_id))
        scenarios=(Scenario("up",rules.up_bps,rules.iv_shift_pp),Scenario("down",rules.down_bps,rules.iv_shift_pp))
        planning=("up","down") if side=="dual" else ("up",) if side=="call" else ("down",)
        er=replace(expiry_rules,planning_scenarios=planning)
        obs=[Observation(x,r.ready_ms) for x,r in zip(frames,receipts)]
        if obs[-1].available_ms>now:
            raise ReplayError("Future observation availability")
        # The final valuation and chain must both be available before decision.
        obs[-1]=Observation(f,now)
        decision=engine.discover(obs,mode=mode,rules=er,plan=plan,valuations=values,scenarios=scenarios,
                                 calendar_allows=lambda scope,p:(scope[1],scope[2]) in SCOPES and p.expiry==day(now),
                                 session_allowed=session_allowed)
        out.update(status=decision["status"],reason=decision["reason"],decision=decision)
        if decision["status"]!="candidate":
            return out
        qty=decision["quantity"]
        out["card"]={"underlying":f["underlying"],"exchange":f["exchange"],"expiry":expiry,
            "strike":strike,"side":side,"symbol":" + ".join(row[s+"_symbol"] for s in sides),
            "signal_ms":now,"quote_ms":min(row[s+"_asof_ms"] for s in sides),"spot":f["spot"],
            "ltp":sum(row[s+"_price"] for s in sides),"bid":sum(row[s+"_bid"] for s in sides),
            "ask":sum(row[s+"_ask"] for s in sides),"entry_reference":decision["entry_reference_debit"]/qty,
            "max_entry":decision["entry_debit_cap"]/qty,"quantity":qty,"debit":decision["entry_reference_debit"],
            "full_loss_reference":decision["full_loss_reference"],"mode":mode,"context_source_id":None,
            "forward_method":forward_method,"forward_proxy":forward,"forward_low":a.get("forward_low"),
            "forward_high":a.get("forward_high"),"valuation_source_id":valuation_id}
        return out
    except ReplayError as exc:
        out.update(status="wait",reason=str(exc),card=None)
        return out
