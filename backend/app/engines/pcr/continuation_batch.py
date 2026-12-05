"""Bounded chronological, non-overlapping sample-window ablation.

Not a portfolio backtest, statistical significance test, or signal promotion.
One fixed expiry, single provider, one underlying and explicit unchanged rules.
"""
from itertools import groupby
from math import isfinite
from app.engines.pcr.continuation import experiment
from app.engines.pcr.sampled_replay import ReplayError, day

VERSION = "pcr-continuation-batch-v1"


def summarize(windows, arm):
    selected = [w for w in windows if w.get(arm) is True]
    completed = [w["net_pnl"] for w in selected if w["status"] == "completed"]
    wins = sum(v > 0 for v in completed)
    losses = sum(v < 0 for v in completed)
    gross_win = sum(v for v in completed if v > 0)
    gross_loss = -sum(v for v in completed if v < 0)
    missing = len(selected)-len(completed)
    return {"candidates":len(selected),"completed":len(completed),"incomplete":missing,
            "wins":wins,"losses":losses,"breakeven":len(completed)-wins-losses,
            "observed_net_pnl":sum(completed) if completed else None,
            "observed_mean_pnl":sum(completed)/len(completed) if completed else None,
            "observed_win_rate":wins/len(completed) if completed else None,
            "observed_profit_factor":gross_win/gross_loss if gross_loss else None,
            "all_candidate_net_pnl":sum(completed) if selected and not missing else None}


def evaluate(frames, *, window_size, expiry, min_spot_bps, min_imbalance, session_allowed, **rules):
    if type(window_size) is not int or not 5<=window_size<=20 or not 0<=len(frames)<=120:
        raise ReplayError("Bounded batch requires 5–20 observations per window and at most 120 captures")
    if not callable(session_allowed):
        raise ReplayError("Session admission required")
    if not frames:
        return {"version":VERSION,"windows":[],"sessions":[],"captures":0,"unused_tail_captures":0,
                "context_rejected":0,"no_candidate":0,"baseline":summarize([], "baseline"),
                "challenger":summarize([], "challenger"),"matched_observed_delta":None,
                "matched_completed_windows":0,"complete_comparison":False,"qualified":False}
    scope=tuple(frames[0].get(k) for k in ("provider","underlying","exchange"))
    if scope[0]!="kite" or not scope[1] or scope[2] not in ("NFO","BFO"):
        raise ReplayError("Invalid batch source scope")
    stamps=[f.get("asof_ms") for f in frames]
    days=[day(t) for t in stamps]
    if any(tuple(f.get(k) for k in ("provider","underlying","exchange"))!=scope for f in frames):
        raise ReplayError("Batch source or underlying changed")
    if any(b<a for a,b in zip(stamps,stamps[1:])):
        raise ReplayError("Archive sequence is not chronological")
    windows,sessions=[],[]
    for session, group in groupby(zip(days,frames),key=lambda x:x[0]):
        observations=[f for _,f in group]
        used=len(observations)//window_size*window_size
        sessions.append({"date":session,"captures":len(observations),"windows":used//window_size,
                         "unused_tail_captures":len(observations)-used})
        for offset in range(0,used,window_size):
            sample=observations[offset:offset+window_size]
            result={"session":session,"first_ms":sample[0]["asof_ms"],"last_ms":sample[-1]["asof_ms"],
                    "baseline":None,"challenger":None,"status":"context_rejected","reason":None,
                    "side":None,"strike":None,"net_pnl":None}
            try:
                if any(b["asof_ms"]<=a["asof_ms"] for a,b in zip(sample,sample[1:])):
                    raise ReplayError("Duplicate or nonadvancing source time in window")
                trial=experiment(sample,expiry=expiry,min_spot_bps=min_spot_bps,
                                 min_imbalance=min_imbalance,session_allowed=session_allowed,**rules)
                decision=trial["decision"]
                result.update(baseline=decision["baseline_candidate"],challenger=decision["challenger_candidate"],
                              side=decision["side"],strike=decision["strike"],checks=decision["checks"])
                outcome=trial["shared_outcome"]
                if not result["baseline"]:
                    result["status"]="no_candidate"
                elif outcome and outcome.get("status")=="completed" and type(outcome.get("net_pnl")) in (int,float) and isfinite(outcome["net_pnl"]):
                    result.update(status="completed",net_pnl=outcome["net_pnl"],reason=outcome.get("reason"))
                else:
                    result.update(status="incomplete",reason=outcome.get("reason") if outcome else "No outcome")
            except ReplayError as error:
                result["reason"]=str(error)
            windows.append(result)
    baseline,challenger=summarize(windows,"baseline"),summarize(windows,"challenger")
    matched=[w for w in windows if w["status"]=="completed"]
    # A skipped, observed baseline trade contributes zero to challenger P&L
    # only on that matched completed window; censored trades stay unknown.
    delta=sum(0 if w["challenger"] else -w["net_pnl"] for w in matched) if matched else None
    rejected=sum(w["status"]=="context_rejected" for w in windows)
    tail=sum(s["unused_tail_captures"] for s in sessions)
    return {"version":VERSION,"windows":windows,"sessions":sessions,"captures":len(frames),
            "unused_tail_captures":tail,"context_rejected":rejected,
            "no_candidate":sum(w["status"]=="no_candidate" for w in windows),
            "baseline":baseline,"challenger":challenger,"matched_observed_delta":delta,
            "matched_completed_windows":len(matched),
            "complete_comparison":bool(matched) and not rejected and not baseline["incomplete"] and not tail,
            "qualified":False}
