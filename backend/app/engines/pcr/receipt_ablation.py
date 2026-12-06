"""Frozen matched-window continuation ablation with receipt-ordered liquidation.

Research only. The price arm shares the same verified chain admission universe
as all other arms; it is not an independent pure price-feed strategy.
Outcomes are displayed-depth counterfactuals, never actual execution.
"""
from itertools import groupby
from math import isfinite
from app.engines.pcr.continuation import discover
from app.engines.pcr.sampled_replay import ReplayError,day,selected_frame,nonnegative

VERSION="pcr-receipt-ordered-ablation-v2"
from app.engines.pcr.matched_retention import FEATURES, comparisons
ARMS={"price_only":(),"fresh_additions":("net_additions",),"fresh_reductions":("net_reductions",),
      "pcr_change":("pcr_change",),"premium_confirmation":("premium_confirmation",),
      "combined_continuation":FEATURES}
ARMS.update({"without_"+feature:tuple(k for k in FEATURES if k!=feature) for feature in FEATURES})


def costs(plan):
    low,base,high=(plan.get(k) for k in ("cost_low_rupees","cost_rupees","cost_high_rupees"))
    if not all(nonnegative(v) for v in (low,base,high)) or not low<base<high:
        raise ReplayError("Explicit distinct low < base < high round-trip costs required")
    return {"low":low,"base":base,"high":high}


def _receipt(frame,r,expiry,allowed):
    if (not isinstance(r,dict) or r.get("version")!=1 or r.get("origin")!="rest_payload_available_after_reader"
            or r.get("wire_receipt_known") is not False or r.get("oi_event_time_known") is not False):
        raise ReplayError("Server acquisition receipt unavailable")
    stamps=[r.get(k) for k in ("requested_ms","payload_available_ms","ready_ms","persisted_ms")]
    if not all(type(t) is int and 0<t<4102444800000 for t in stamps) or stamps!=sorted(stamps):
        raise ReplayError("Invalid acquisition chronology")
    q=[frame.get("spot_asof_ms")]
    expiries=[e for e in frame.get("expiries",[]) if e.get("expiry")==expiry]
    if len(expiries)!=1:
        raise ReplayError("Selected expiry unavailable")
    q.extend(row.get(side+"_asof_ms") for row in expiries[0]["rows"] for side in ("call","put"))
    if (len(q)<3 or not all(type(t) is int and 0<t<=stamps[1] and stamps[2]-t<=30000
                            and day(t)==day(stamps[2]) and allowed(t,frame["exchange"]) for t in q)
            or not allowed(stamps[2],frame["exchange"])):
        raise ReplayError("Missing, stale or future source quote relative to acquisition receipt")
    return stamps[0],stamps[2]


def _window(sample,expiry,allowed,max_gap):
    ready=[]
    for _,frame,receipt in sample:
        requested,r=_receipt(frame,receipt,expiry,allowed)
        if ready and (requested<ready[-1] or not 0<r-ready[-1]<=max_gap):
            raise ReplayError("Overlapping or discontinuous acquisition windows")
        ready.append(r)
    return ready


def _outcome(sample,ready,d,plan,cost,allowed):
    """Entry and exit require later observed depth after the prior decision.

    The final sample is a predeclared liquidation boundary, not a selected
    best historical quote. A stop/target trigger can only exit on a later book.
    """
    result={"status":"censored","reason":None,"net_pnl":None,"mfe":None,"mae":None,
            "target_achieved":None,"entry_ms":None,"exit_ms":None,"trigger":None}
    prior=entry=None
    trigger_ms=None
    marks=[]
    for i,(_,frame,_) in enumerate(sample[2:],2):
        try:
            book=selected_frame(frame,plan["expiry"],d["strike"],(d["side"],),plan["lots"],allowed)
        except ReplayError as exc:
            result["reason"]=str(exc);return result
        if prior is not None and (prior["identity"]!=book["identity"] or
                not 0<book["stamp"]-prior["stamp"]<=plan["max_gap_ms"] or
                any(a<=b for a,b in zip(book["leg_times"],prior["leg_times"]))):
            result["reason"]="Contract, source or per-leg continuity failed";return result
        prior=book
        if i==2:continue
        if entry is None:
            if book["stamp"]-ready[2]>plan["max_entry_delay_ms"]:
                result.update(status="missed",reason="Entry deadline exceeded");return result
            if min(book["leg_times"])-ready[2]<plan["min_delay_ms"]:continue
            if i==len(sample)-1:
                result.update(status="missed",reason="No later liquidation observation");return result
            entry=book
            result["entry_ms"]=book["stamp"]
            marks.append(book["sell"]-book["buy"]-cost)
            result.update(mfe=max(marks),mae=min(marks))
            # Predetermined last-observation liquidation, decided before it.
            if i==len(sample)-2:
                trigger_ms=ready[i];result["trigger"]="scheduled"
            continue
        pnl=book["sell"]-entry["buy"]-cost
        marks.append(pnl)
        result.update(mfe=max(marks),mae=min(marks))
        if trigger_ms is not None:
            if min(book["leg_times"])<=trigger_ms:
                result["reason"]="Liquidation book not later than trigger availability";return result
            result.update(status="completed",reason="later_displayed_book",net_pnl=pnl,
                          exit_ms=book["stamp"],target_achieved=pnl>=plan["target_rupees"])
            return result
        trailing=plan.get("trailing_exit")
        protected=(max(marks)>=trailing["activation_rupees"] and max(marks)-pnl>=trailing["giveback_rupees"]) if trailing else False
        target=not trailing and pnl>=plan["target_rupees"]
        if target or protected or pnl<=-plan["stop_rupees"] or i==len(sample)-2:
            trigger_ms=ready[i]
            result["trigger"]="target" if target else "trail" if protected else "stop" if pnl<=-plan["stop_rupees"] else "scheduled"
    result["reason"]="No causal later liquidation observation"
    return result


def _summary(windows,arm,cost_name):
    admitted=[w for w in windows if w["status"]=="eligible"]
    chosen=[w for w in admitted if w["arms"][arm]]
    outcomes=[w["outcomes"][cost_name] for w in chosen]
    complete=[o for o in outcomes if o["status"]=="completed"]
    pnls=[o["net_pnl"] for o in complete]
    profit=sum(p for p in pnls if p>0)
    loss=-sum(p for p in pnls if p<0)
    equity=peak=drawdown=0.0
    for pnl in pnls:
        equity+=pnl
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
    rejected=len(windows)-len(admitted)
    missed=sum(o["status"]=="missed" for o in outcomes)
    censored=sum(o["status"]=="censored" for o in outcomes)
    # No imputation for rejected or censored opportunities.
    return {"eligible_windows":len(admitted),"candidates":len(chosen),"completed":len(complete),
            "missed":missed,"censored":censored,"rejected":rejected,
            "observed_net_pnl":sum(pnls) if pnls else None,
            "mean_completed_pnl":sum(pnls)/len(pnls) if pnls else None,
            "win_rate":sum(p>0 for p in pnls)/len(pnls) if pnls else None,
            "profit_factor":profit/loss if loss else None,
            "completed_trade_drawdown":drawdown if pnls else None,
            "target_achieved_rate":sum(o["target_achieved"] for o in complete)/len(complete) if complete else None,
            "mean_mfe":sum(o["mfe"] for o in complete)/len(complete) if complete else None,
            "mean_mae":sum(o["mae"] for o in complete)/len(complete) if complete else None,
            "all_candidate_net_pnl":sum(pnls) if chosen and not (missed or censored or rejected) else None,
            "confidence_interval":None}


def evaluate(data,plan,session_allowed):
    if len(data)>120 or not 5<=plan["window_size"]<=20 or not callable(session_allowed):
        raise ReplayError("Bounded fixed ablation specification required")
    cost_map=costs(plan)
    windows=[]
    tails=0
    prior=None
    for session,group in groupby(data,key=lambda x:day(x[1]["asof_ms"])):
        rows=list(group)
        if prior is not None and session<=prior:
            raise ReplayError("Archive chronology failed")
        prior=session
        n=plan["window_size"]
        used=len(rows)//n*n
        tails+=len(rows)-used
        for i in range(0,used,n):
            sample=rows[i:i+n]
            w={"session":session,"snapshot_ids":[r[0] for r in sample],"status":"rejected",
               "reason":None,"arms":None,"outcomes":{}}
            try:
                ready=_window(sample,plan["expiry"],session_allowed,plan["max_gap_ms"])
                d=discover([r[1] for r in sample[:3]],expiry=plan["expiry"],min_spot_bps=plan["min_spot_bps"],
                           min_imbalance=plan["min_imbalance"],session_allowed=session_allowed)
                w["arms"]={name:bool(d["baseline_candidate"]) and all(d["checks"].get(k) is True for k in keys)
                           for name,keys in ARMS.items()}
                w.update(status="eligible",decision_ready_ms=ready[2],side=d["side"],strike=d["strike"])
                if d["baseline_candidate"]:
                    w["outcomes"]={label:_outcome(sample,ready,d,plan,c,session_allowed) for label,c in cost_map.items()}
            except ReplayError as exc:
                w.update(status="rejected",reason=str(exc),arms=None,outcomes={})
            windows.append(w)
    return {"version":VERSION,"qualified":False,"actual_net_pnl":None,"performance_verified":False,
            "receipt_order_required":True,"execution_causality_verified":False,
            "costs":cost_map,"arms":{k:list(v) for k,v in ARMS.items()},
            "captures":len(data),"unused_tail_captures":tails,"windows":windows,
            "summary":{c:{a:_summary(windows,a,c) for a in ARMS} for c in cost_map},
            "matched_retention":{c:comparisons(windows,c) for c in cost_map},
            "limitations":["Shared chain admission; partial continuation ablation, not the complete six-principle B0",
                           "Retention is combined candidate count divided by the corresponding omitted-feature candidate count; not profitability retention or a 90% result",
                           "Fixed observation-count horizon and later displayed-depth execution assumptions",
                           "No actual fills, out-of-sample independence, confidence bounds or qualification established"]}
