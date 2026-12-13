"""Compare reproduced real-data Unified sessions using identical research settings.

This is fixed-starting-capital daily paper accounting, not a compounded account
simulation. No ranking or recommendation is produced from incomplete evidence.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, time
from hashlib import sha256
import json
import os
from pathlib import Path

from scripts.run_stepup_unified_research import read, write, reproduce, clock, digest, source_commit
from app.services.stepup_unified_coverage import issues_for_coverage
from app.services.stepup_unified_paper import excursion_summary


def fingerprint(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def summarize(sources):
    days={}
    common=None
    for path in sources:
        source=path.resolve(strict=True)
        manifest=read(source/"manifest.json")
        original=read(source/"report.json")
        if original.get("capture_completed") is not True:
            raise ValueError("completed original report required")
        reproduced=reproduce(source,completed=True)
        if reproduced!=original:
            raise ValueError("capture report is not reproducible")
        if digest(source/"manifest.json")!=reproduced["manifest_sha256"]:
            raise ValueError("capture manifest changed")
        day=manifest["day"]
        if date.fromisoformat(day).isoformat()!=day or day in days:
            raise ValueError("duplicate or invalid market session")
        signature=(manifest["account_scope"],manifest["source_commit"],
                   fingerprint(manifest["settings"]),fingerprint(manifest["config"]),
                   manifest["interval_seconds"],manifest["schema"],
                   reproduced.get("underlying_exit_model","experimental_adaptive"),
                   reproduced.get("option_risk_model","experimental_adaptive"),tuple(sorted(reproduced["policies"])))
        if common is not None and common!=signature:
            raise ValueError("different account/source/settings/universe-policy/interval/lanes")
        common=signature
        issues=issues_for_coverage(reproduced)
        first=clock(reproduced["first_receipt"])
        last=clock(reproduced["last_receipt"])
        if first.time()>time(9,16):
            issues.append("LATE_CAPTURE_START")
        if last.time()<time(15,20):
            issues.append("EARLY_CAPTURE_END")
        prior=None
        max_gap=0.
        with (source/"frames.jsonl").open(encoding="utf-8") as f:
            for line in f:
                rec=json.loads(line)
                stamp=clock(rec["underlying_received"])
                if prior is not None:
                    max_gap=max(max_gap,(stamp-prior).total_seconds())
                prior=stamp
        if digest(source/"frames.jsonl")!=reproduced["frames_sha256"]:
            raise ValueError("capture frames changed during comparison")
        if max_gap>30:
            issues.append("OBSERVATION_GAP_OVER_30S")
        if manifest["classification"] is None:
            issues.append("SECTOR_CLASSIFICATION_UNAVAILABLE")
        if reproduced["missing_required_option_quotes"]:
            issues.append("MISSING_REQUIRED_OPTION_QUOTES")
        if any(p["unresolved_positions"] or p["missing_mark_frames"] for p in reproduced["policies"].values()):
            issues.append("UNRESOLVED_OR_INCOMPLETE_LIQUIDATION")
        days[day]={"report":reproduced,"issues":issues,"max_gap_seconds":max_gap}
    if not days:
        raise ValueError("no real capture sessions supplied")
    ordered=sorted(days)
    lanes={}
    for name in common[-1]:
        trades=[]
        daily=[]
        for day in ordered:
            p=days[day]["report"]["policies"][name]
            trades.extend((day,t) for t in p["trades"])
            daily.append({"day":day,"closed_trades":p["closed_trades"],
                          "unresolved_positions":p["unresolved_positions"],
                          "closed_net":p["net_closed_pnl"],"complete_net":p["complete_net_pnl"],
                          "mark_drawdown":p["observed_mark_drawdown"],
                          "complete_mark_drawdown":p["complete_mark_drawdown"],
                          "missing_mark_frames":p["missing_mark_frames"],
                          "entry_rejection_observations_by_side":p.get("entry_rejection_observations_by_side"),
                          "observed_excursions":p.get("observed_excursions")})
        net=sum(d["closed_net"] for d in daily)
        wins=sum(max(0,t["net"]) for _,t in trades)
        losses=sum(max(0,-t["net"]) for _,t in trades)
        realized=defaultdict(float)
        for day,t in trades:
            realized[(day,t["exit_at"])]+=t["net"]
        equity=peak=drawdown=0.
        for _,value in sorted(realized.items()):
            equity+=value
            peak=max(peak,equity)
            drawdown=max(drawdown,peak-equity)
        incomplete=any(d["complete_net"] is None or d["missing_mark_frames"] for d in daily)
        marks=[d["mark_drawdown"] for d in daily if d["mark_drawdown"] is not None]
        rejection_counts=None
        if all(d["entry_rejection_observations_by_side"] is not None for d in daily):
            rejection_counts={side:Counter() for side in ("CE","PE")}
            for d in daily:
                for side,counts in rejection_counts.items():
                    counts.update(d["entry_rejection_observations_by_side"][side])
            rejection_counts={side:dict(counts) for side,counts in rejection_counts.items()}
        lanes[name]={"sessions":len(daily),
                     "entry_rejection_observations_by_side":rejection_counts,
                     "observed_excursions":excursion_summary([t for _,t in trades]) if all(d["observed_excursions"] is not None for d in daily) else None,
                     "closed_trades":len(trades),
                     "unresolved_positions":sum(d["unresolved_positions"] for d in daily),
                     "closed_net":net,"complete_net":None if incomplete else net,
                     "gross_closed_pnl":sum(t["gross"] for _,t in trades),
                     "modeled_charges":sum(t["gross"]-t["net"] for _,t in trades),
                     "net_expectancy":net/len(trades) if trades else None,
                     "profit_factor":wins/losses if losses else None,
                     "win_rate":sum(t["net"]>0 for _,t in trades)/len(trades) if trades else None,
                     "positive_sessions":sum(d["complete_net"] is not None and d["complete_net"]>0 for d in daily),
                     "worst_closed_session":min(d["closed_net"] for d in daily),
                     "closed_trade_drawdown":drawdown,
                     "worst_observed_session_mark_drawdown":max(marks) if marks else None,
                     "mark_coverage_complete":not incomplete,"daily":daily}
    return {"schema":"stepup-unified-multi-session-v1","source_commit":common[1],
            "settings_sha256":common[2],"config_sha256":common[3],"interval_seconds":common[4],
            "days":ordered,"coverage":{d:{"issues":days[d]["issues"],
                "max_gap_seconds":days[d]["max_gap_seconds"],
                "frames":days[d]["report"]["frames"],"coverage":days[d]["report"]["coverage"],"requested_option_quotes":days[d]["report"]["requested_option_quotes"],
                "missing_required_option_quotes":days[d]["report"]["missing_required_option_quotes"]}
                for d in ordered},"policies":lanes,
            "capture_schema":common[5],"underlying_exit_model":common[6],"option_risk_model":common[7],
            "comparison_has_capture_issues":any(days[d]["issues"] for d in ordered),
            "qualification":"Fixed daily research capital; sums of closed paper returns, not compounded or actual account returns.",
            "research_only":True,"live_execution":False,"promotion_eligible":False}


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,action="append",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=summarize(args.capture)
    write(args.output,result)
    print(json.dumps({"sessions":len(result["days"]),"lanes":len(result["policies"]),
                      "output":str(args.output),"live_execution":False}))


if __name__=="__main__":
    main()
