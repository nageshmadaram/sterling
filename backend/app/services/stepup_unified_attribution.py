"""Matched paper-policy attribution, never hypothetical fills for rejected signals."""
from collections import defaultdict
from datetime import time
from math import isclose, isfinite

from app.services.stepup_dynamic_book import clock
from app.services.stepup_unified_coverage import issues_for_coverage

OVERLAYS = {"premium_entry_filter", "premium_trailing", "target_extension"}


def isolated_change(original, alternative):
    """Only one overlay can change; budget, cost and other settings must match."""
    if (not isinstance(original,dict) or not isinstance(alternative,dict)
            or {k:v for k,v in original.items() if k!="friction"}
            != {k:v for k,v in alternative.items() if k!="friction"}):
        return None
    a, b = original.get("friction"), alternative.get("friction")
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    changed = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    # Ranking is an independent ablation, not an adopted premium overlay.
    # An omitted baseline setting has the existing frozen top-five semantics.
    if changed == {"unified_rank_limit"} and a.get("unified_rank_limit",5)==5 and b.get("unified_rank_limit")=="all":
        return "unified_rank_limit"
    if len(changed) != 1 or not changed <= OVERLAYS:
        return None
    return next(iter(changed))


def ledger(lane):
    rows = defaultdict(lambda: {"trade":None,"unresolved":False,"reasons":set(),"opened":False})
    for event in lane["events"]:
        ident = tuple(event["signal_id"])
        if len(ident)!=2 or not isinstance(ident[0],str) or type(ident[1]) is not int:
            raise ValueError("invalid paper signal identity")
        row=rows[ident]
        kind=event["kind"]
        if kind=="PAPER_OPEN":
            if row["opened"]:
                raise ValueError("duplicate paper open")
            row["opened"]=True
        elif kind=="PAPER_CLOSED":
            if not row["opened"] or row["trade"] is not None or row["unresolved"]:
                raise ValueError("invalid paper close lifecycle")
            row["trade"]=event["trade"]
        elif kind=="PAPER_UNRESOLVED":
            if not row["opened"] or row["trade"] is not None or row["unresolved"]:
                raise ValueError("invalid unresolved lifecycle")
            row["unresolved"]=True
        elif kind in ("ENTRY_REJECTED_OBSERVED","PORTFOLIO_REJECTED","ENTRY_CANCELLED"):
            if isinstance(event.get("reason"),str):
                row["reasons"].add(event["reason"])
    closed=[r["trade"] for r in rows.values() if r["trade"] is not None]
    if (len(closed)!=lane["closed_trades"] or
            sum(r["unresolved"] for r in rows.values())!=lane["unresolved_positions"] or
            any(r["opened"] and r["trade"] is None and not r["unresolved"] for r in rows.values()) or
            not isclose(sum(t["net"] for t in closed),lane["net_closed_pnl"],rel_tol=1e-9,abs_tol=1e-7)):
        raise ValueError("paper lifecycle totals do not reconcile")
    return rows


def outcome(row):
    if row is None:
        return {"status":"NO_RECORDED_LIFECYCLE","net":None,"reasons":[]}
    trade=row["trade"]
    status=("CLOSED" if trade is not None else "UNRESOLVED" if row["unresolved"]
            else "NO_CLOSED_POSITION")
    result={"status":status,"net":trade["net"] if trade is not None else None,
            "reasons":sorted(row["reasons"])}
    if trade is not None:
        result.update({k:trade[k] for k in ("contract","side","quantity","entry_at","exit_at","exit_reason")})
        if not isfinite(result["net"]):
            raise ValueError("nonfinite paper net")
    return result


def compare_lane(baseline, challenger):
    a,b=ledger(baseline),ledger(challenger)
    groups={k:[] for k in ("both_closed","baseline_only_closed","challenger_only_closed","unresolved")}
    for key in sorted(a.keys() | b.keys()):
        left,right=outcome(a.get(key)),outcome(b.get(key))
        if "UNRESOLVED" in (left["status"],right["status"]):
            group="unresolved"
        elif left["status"]==right["status"]=="CLOSED":
            group="both_closed"
        elif left["status"]=="CLOSED":
            group="baseline_only_closed"
        elif right["status"]=="CLOSED":
            group="challenger_only_closed"
        else:
            continue
        matched=group=="both_closed"
        groups[group].append({"signal_id":list(key),"baseline":left,"challenger":right,
                              "same_contract_and_quantity":(all(left[k]==right[k] for k in
                                    ("contract","side","quantity")) if matched else None),
                              "paired_closed_net_delta":right["net"]-left["net"] if matched else None})
    summary={}
    for name,rows in groups.items():
        summary[name]={"signals":len(rows),
                       "baseline_closed_net":sum(r["baseline"]["net"] for r in rows if r["baseline"]["net"] is not None),
                       "challenger_closed_net":sum(r["challenger"]["net"] for r in rows if r["challenger"]["net"] is not None),
                       "baseline_positive_closed_count":sum(r["baseline"]["net"] is not None and r["baseline"]["net"]>0 for r in rows),
                       "challenger_positive_closed_count":sum(r["challenger"]["net"] is not None and r["challenger"]["net"]>0 for r in rows),
                       "paired_closed_net_delta":sum(r["paired_closed_net_delta"] for r in rows) if name=="both_closed" else None,
                       "rows":rows}
    closed_delta=challenger["net_closed_pnl"]-baseline["net_closed_pnl"]
    decomposition=sum(g["challenger_closed_net"]-g["baseline_closed_net"] for g in summary.values())
    if not isclose(closed_delta,decomposition,rel_tol=1e-9,abs_tol=1e-7):
        raise ValueError("closed P&L attribution mismatch")
    return {"groups":summary,"closed_net_delta":closed_delta,
            "complete_net_delta":(challenger["complete_net_pnl"]-baseline["complete_net_pnl"]
                if baseline["complete_net_pnl"] is not None and challenger["complete_net_pnl"] is not None
                and not baseline["missing_mark_frames"] and not challenger["missing_mark_frames"] else None),
            "baseline_missing_mark_frames":baseline["missing_mark_frames"],
            "challenger_missing_mark_frames":challenger["missing_mark_frames"]}


def compare_replays(original, alternative, original_settings, alternative_settings, *, max_gap_seconds, classification_available):
    overlay=isolated_change(original_settings,alternative_settings)
    if overlay is None:
        return {"status":"UNAVAILABLE","reason":"REQUIRES_ONE_ISOLATED_OVERLAY_CHANGE"}
    if overlay=="unified_rank_limit" and (original.get("signal_source")!="original" or alternative.get("signal_source")!="original" or alternative.get("unified_rank_limit")!="all"):
        raise ValueError("rank comparison requires matched original-source evidence")
    if (original["day"]!=alternative["day"] or original["frames_sha256"]!=alternative["frames_sha256"]
            or original["manifest_sha256"]!=alternative["manifest_sha256"]
            or original["frames"]!=alternative["frames"]
            or set(original["policies"])!=set(alternative["policies"])):
        raise ValueError("unmatched replay evidence or policy lanes")
    if type(max_gap_seconds) not in (int,float) or not isfinite(max_gap_seconds) or max_gap_seconds<0:
        raise ValueError("invalid capture observation gap")
    if type(classification_available) is not bool:
        raise ValueError("explicit classification availability required")
    issues={}
    for label,report in (("baseline",original),("challenger",alternative)):
        reasons=issues_for_coverage(report)
        if clock(report["first_receipt"]).time()>time(9,16):
            reasons.append("LATE_CAPTURE_START")
        if clock(report["last_receipt"]).time()<time(15,20):
            reasons.append("EARLY_CAPTURE_END")
        if max_gap_seconds>30:
            reasons.append("OBSERVATION_GAP_OVER_30S")
        if not classification_available:
            reasons.append("SECTOR_CLASSIFICATION_UNAVAILABLE")
        if report["missing_required_option_quotes"]:
            reasons.append("MISSING_REQUIRED_OPTION_QUOTES")
        if any(p["unresolved_positions"] or p["missing_mark_frames"] for p in report["policies"].values()):
            reasons.append("UNRESOLVED_OR_INCOMPLETE_LIQUIDATION")
        issues[label]=reasons
    if alternative["unobserved_alternative_contract_requests"]:
        issues["challenger"].append("UNOBSERVED_ALTERNATIVE_CONTRACT_REQUESTS")
    return {"status":"DESCRIPTIVE_ONLY","overlay":overlay,"day":original["day"],
            "coverage_issues":issues,"max_observation_gap_seconds":max_gap_seconds,
            "policies":{name:compare_lane(original["policies"][name],alternative["policies"][name])
                        for name in sorted(original["policies"])},
            "qualification":"Observed paper outcomes only. Untraded signals have unknown trade P&L. Recorded reasons are not sole causal attribution; portfolio interactions and coverage may differ.",
            "promotion_eligible":False,"live_execution":False}
