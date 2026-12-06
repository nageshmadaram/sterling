"""Explicit six-principle policy over matched receipt-ordered observations.

No fitted/default directional rules. The registrant supplies a predicate for
EACH principle and direction. Missing evidence rejects the shared window,
including the price comparator; it is never an implicit negative or zero.
"""
from copy import deepcopy
from math import isfinite
from app.engines.pcr import receipt_ablation as receipt, six_principles as six
from app.engines.pcr.sampled_replay import ReplayError

VERSION = "pcr-six-principle-b0-v1"
# Each selector has a fixed interpretation from six_principles.evaluate.
FIELDS = {
    "price_oi": {"premium_change_pct", "relative_oi_change", "delta_oi"},
    "fresh_positioning": {"addition_imbalance", "reduction_imbalance"},
    "relative_positioning": {"oi_pcr", "prior_oi_pcr", "atm_oi_pcr"},
    "pcr_iv_dynamics": {"pcr_velocity_per_minute", "pcr_acceleration_per_minute2",
                        "reported_atm_skew_pp", "reported_atm_call_change_pp", "reported_atm_put_change_pp"},
    "concentrations_max_pain": {"opposing_prior_share", "opposing_current_share", "listed_min", "listed_max"},
    "price_action": {"prior_return_bps", "current_return_bps"},
}
FEATURES = tuple(FIELDS)
OPS = {"gte": lambda x,y:x>=y, "lte":lambda x,y:x<=y}


def validate(policy):
    if not isinstance(policy,dict) or set(policy)!={"version","missing_policy","call","put"} or policy["version"]!=VERSION or policy["missing_policy"]!="reject_shared_window":
        raise ReplayError("Explicit versioned six-principle policy and shared missing-data rejection required")
    for side in ("call","put"):
        groups=policy[side]
        if not isinstance(groups,dict) or set(groups)!=set(FIELDS):
            raise ReplayError("All six principle definitions required for both directions")
        for group,rules in groups.items():
            if not isinstance(rules,list) or not 1<=len(rules)<=8:
                raise ReplayError("Each principle requires one to eight explicit predicates")
            for r in rules:
                if (not isinstance(r,dict) or set(r)!={"field","op","value"}
                        or not isinstance(r["field"],str) or not isinstance(r["op"],str)
                        or r["field"] not in FIELDS[group] or r["op"] not in OPS
                        or type(r["value"]) not in (int,float) or not isfinite(r["value"]) or abs(r["value"])>1e12):
                    raise ReplayError("Invalid frozen B0 evidence predicate")
    return policy


def values(evidence, side, strike):
    row=next(r for r in evidence["price_oi"]["rows"] if r["strike"]==strike)
    p=evidence["pcr_iv"]
    concentration=evidence["oi_dynamics"]["concentration"]["put" if side=="call" else "call"]
    pain=evidence["max_pain"] or {}
    returns=evidence["price_action"]["spot_returns_bps"]
    return {
        "price_oi":row[side],
        "fresh_positioning":evidence["fresh_oi"],
        "relative_positioning":p,
        "pcr_iv_dynamics":{**p,**evidence["oi_dynamics"]},
        "concentrations_max_pain":{"opposing_prior_share":concentration["prior"]["share"],
                                   "opposing_current_share":concentration["current"]["share"],
                                   "listed_min":pain.get("listed_min"),"listed_max":pain.get("listed_max")},
        "price_action":{"prior_return_bps":returns[0],"current_return_bps":returns[1]},
    }


def arms():
    result={"price_only":(),"b0":FEATURES}
    result.update({"plus_"+f:FEATURES[:i+1] for i,f in enumerate(FEATURES)})
    result.update({"without_"+f:tuple(k for k in FEATURES if k!=f) for f in FEATURES})
    return result


def validate_comparisons(spec):
    if (not isinstance(spec,dict) or set(spec)!={"alternative_strike","activation_rupees","giveback_rupees"}
            or spec["alternative_strike"]!="one_step_itm"
            or any(type(spec[k]) not in (int,float) or not isfinite(spec[k]) or not 0<spec[k]<=1e12
                   for k in ("activation_rupees","giveback_rupees"))):
        raise ReplayError("Explicit one-step ITM comparison and positive trailing assumptions required")
    return spec


def _comparative(sample, ready, w, plan, allowed):
    spec=validate_comparisons(plan["b0_comparisons"])
    d={"strike":w["strike"],"side":w["side"]}
    frame=sample[2][1]
    rows=next(e["rows"] for e in frame["expiries"] if e["expiry"]==plan["expiry"])
    strikes=sorted(r["strike"] for r in rows)
    candidates=[k for k in strikes if k<d["strike"]] if d["side"]=="call" else [k for k in strikes if k>d["strike"]]
    alternative=(max(candidates) if d["side"]=="call" else min(candidates)) if candidates else None
    result={}
    for c,cost in receipt.costs(plan).items():
        outcomes={}
        for name,k,trailing in (("atm_fixed",d["strike"],False),("itm_fixed",alternative,False),
                                 ("atm_trailing",d["strike"],True),("itm_trailing",alternative,True)):
            if k is None:
                outcomes[name]={"status":"censored","reason":"No ex-ante one-step ITM strike", "net_pnl":None}
                continue
            rules={**plan}
            if trailing:rules["trailing_exit"]={key:spec[key] for key in ("activation_rupees","giveback_rupees")}
            outcomes[name]=receipt._outcome(sample,ready,{**d,"strike":k},rules,cost,allowed)
        result[c]=outcomes
    return {"selected_at_decision_ms":w["decision_ready_ms"],"atm_strike":d["strike"],
            "alternative_strike":alternative,"outcomes":result}


def evaluate(data, plan, allowed):
    policy=validate(plan["b0_policy"])
    if "b0_comparisons" in plan:validate_comparisons(plan["b0_comparisons"])
    # This established evaluator already freezes decision contract and outcomes
    # before applying feature eligibility. Reuse its causal execution model.
    result=deepcopy(receipt.evaluate(data,plan,allowed))
    definitions=arms()
    frames={i:f for i,f,_ in data}
    captures={i:(i,f,r) for i,f,r in data}
    for w in result["windows"]:
        if w["status"]!="eligible":continue
        baseline=w["arms"]["price_only"]
        w["features"]=None
        try:
            if baseline:
                evidence=six.evaluate([frames[i] for i in w["snapshot_ids"][:3]],expiry=plan["expiry"],session_allowed=allowed)
                observed=values(evidence,w["side"],w["strike"])
                checked={}
                for group,rules in policy[w["side"]].items():
                    checks=[]
                    for rule in rules:
                        v=observed[group].get(rule["field"])
                        if type(v) not in (int,float) or not isfinite(v):
                            raise ReplayError("Missing B0 evidence: "+group+"."+rule["field"])
                        checks.append(OPS[rule["op"]](v,rule["value"]))
                    checked[group]=all(checks)
                w["features"]=checked
            else:checked={f:False for f in FEATURES}
            w["arms"]={name:baseline and all(checked[f] for f in features) for name,features in definitions.items()}
            if baseline and "b0_comparisons" in plan:
                sample=[captures[i] for i in w["snapshot_ids"]]
                ready=receipt._window(sample,plan["expiry"],allowed,plan["max_gap_ms"])
                w["comparison"]=_comparative(sample,ready,w,plan,allowed)
        except ReplayError as exc:
            w.update(status="rejected",reason=str(exc),arms=None,outcomes={})
    result.update(version=VERSION,policy=deepcopy(policy),arms={k:list(v) for k,v in definitions.items()})
    result["summary"]={c:{a:receipt._summary(result["windows"],a,c) for a in definitions} for c in result["costs"]}
    result["matched_retention"]={}
    for cost in result["costs"]:
        rows={}
        for feature in FEATURES:
            eligible=[w for w in result["windows"] if w["status"]=="eligible"]
            full=[w for w in eligible if w["arms"]["b0"]]
            omitted=[w for w in eligible if w["arms"]["without_"+feature]]
            extra=[w["outcomes"][cost] for w in omitted if not w["arms"]["b0"]]
            completed=[o["net_pnl"] for o in extra if o["status"]=="completed"]
            rows[feature]={"full_candidates":len(full),"omitted_candidates":len(omitted),
                           "candidate_retention":len(full)/len(omitted) if omitted else None,
                           "additional_candidates":len(extra),"additional_completed":len(completed),
                           "additional_missed":sum(o["status"]=="missed" for o in extra),
                           "additional_censored":sum(o["status"]=="censored" for o in extra),
                           "additional_completed_net":sum(completed) if completed else None}
        result["matched_retention"][cost]=rows
    if "b0_comparisons" in plan:
        result["comparison_spec"]=deepcopy(plan["b0_comparisons"])
        summary={}
        for cost in result["costs"]:
            summary[cost]={}
            for variant in ("atm_fixed","itm_fixed","atm_trailing","itm_trailing"):
                copied=deepcopy(result["windows"])
                for w in copied:
                    if w["status"]=="eligible" and w["arms"]["b0"]:
                        w["outcomes"][cost]=w["comparison"]["outcomes"][cost][variant]
                        # Summary also expects excursion and target fields for
                        # complete outcomes; unavailable alternative is censored.
                summary[cost][variant]=receipt._summary(copied,"b0",cost)
        result["selection_exit_summary"]=summary
    result["limitations"]=["Explicit uncalibrated B0 policy; no empirically optimal rules or 90% retention claim",
        "Optional ex-ante one-step ITM and receipt-causal trailing comparisons; no optimized strike, expiry or calibrated exit claim",
        "Shared admitted chain windows; missing selected evidence rejects every arm",
        "No actual fills, representative history, prospective holdout independence or confidence bounds established"]
    return result
