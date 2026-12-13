"""Compare reproduced real-data Unified sessions using identical research settings.

This is fixed-starting-capital daily paper accounting, not a compounded account
simulation. No ranking or recommendation is produced from incomplete evidence.
"""
import argparse
from collections import defaultdict
from datetime import date, time
from hashlib import sha256
import json
import os
from pathlib import Path

from scripts.run_stepup_unified_research import read, write, reproduce, clock, digest, source_commit
from app.services.stepup_unified_coverage import issues_for_coverage


def fingerprint(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def validate_challenger_settings(baseline, challenger):
    """Only entry and trailing controls may differ in a paired comparison."""
    if not isinstance(challenger,dict) or set(challenger)!=set(baseline):
        raise ValueError("challenger must match baseline settings schema")
    if not isinstance(challenger.get("friction"),dict):
        raise ValueError("challenger friction settings required")
    controls={"entry_controls","trailing_controls"}
    def fixed(settings):
        return {**settings,"friction":{k:v for k,v in settings["friction"].items() if k not in controls}}
    if fingerprint(fixed(baseline))!=fingerprint(fixed(challenger)):
        raise ValueError("challenger must preserve capital, costs and other risk settings")
    if fingerprint(baseline)==fingerprint(challenger):
        raise ValueError("challenger settings identical to baseline")


def paired_session(original, alternate, issues):
    """A retrospective difference is descriptive, never promotion evidence."""
    if (original["frames"]!=alternate["frames"]
            or original["frames_sha256"]!=alternate["frames_sha256"]
            or original["manifest_sha256"]!=alternate["manifest_sha256"]
            or original["first_receipt"]!=alternate["first_receipt"]
            or original["last_receipt"]!=alternate["last_receipt"]
            or set(original["policies"])!=set(alternate["policies"])):
        raise ValueError("challenger replay evidence does not match baseline")
    warnings=list(issues)+issues_for_coverage(alternate)
    missing=alternate["unobserved_alternative_contract_requests"]
    if type(missing) is not int or missing<0:
        raise ValueError("invalid alternate request count")
    if missing:
        warnings.append("UNOBSERVED_CHALLENGER_CONTRACTS")
    if alternate["missing_required_option_quotes"]:
        warnings.append("MISSING_CHALLENGER_OPTION_QUOTES")
    lanes={}
    for name,base in original["policies"].items():
        if name.split("@",1)[0]!="unified":
            continue
        trial=alternate["policies"][name]
        if base["slippage_bps"]!=trial["slippage_bps"]:
            raise ValueError("challenger slippage mismatch")
        lane_issues=list(warnings)
        if any(p["unresolved_positions"] or p["missing_mark_frames"]
               or p["complete_net_pnl"] is None or p["complete_mark_drawdown"] is None
               for p in (base,trial)):
            lane_issues.append("INCOMPLETE_MATCHED_LIQUIDATION")
        delta=trial["net_closed_pnl"]-base["net_closed_pnl"]
        lanes[name]={"baseline_closed_trades":base["closed_trades"],
            "challenger_closed_trades":trial["closed_trades"],
            "baseline_closed_net":base["net_closed_pnl"],
            "challenger_closed_net":trial["net_closed_pnl"],
            "observed_closed_net_delta":delta,
            "complete_matched_net_delta":None if lane_issues else delta,
            "baseline_mark_drawdown":base["complete_mark_drawdown"],
            "challenger_mark_drawdown":trial["complete_mark_drawdown"],
            "baseline_modeled_charges":base["modeled_charges"],
            "challenger_modeled_charges":trial["modeled_charges"],
            "issues":sorted(set(lane_issues))}
    if not lanes:
        raise ValueError("no matched Unified lanes")
    return {"unobserved_challenger_contract_requests":missing,"lanes":lanes}


def prospective_session(report, controls, issues):
    """Compare only the independently maintained Unified lanes in this capture."""
    trial=report.get("prospective_challenger")
    if (not isinstance(trial,dict) or trial.get("controls")!=controls
            or trial.get("research_only") is not True
            or trial.get("profitability_verified") is not False
            or trial.get("promotion_eligible") is not False):
        raise ValueError("missing or inconsistent prospective challenger report")
    expected={k for k in report["policies"] if k.split("@",1)[0]=="unified"}
    if not expected or set(trial["policies"])!=expected:
        raise ValueError("prospective challenger lane mismatch")
    alternate={**report,"policies":{**report["policies"],**trial["policies"]},
               "unobserved_alternative_contract_requests":0}
    return paired_session(report,alternate,issues)


def summarize_paired(days, challenger_settings, *, prospective=False):
    ordered=sorted(days)
    names=tuple(sorted(days[ordered[0]]["lanes"]))
    if any(tuple(sorted(days[d]["lanes"]))!=names for d in ordered):
        raise ValueError("challenger lane mismatch across sessions")
    lanes={}
    for name in names:
        daily=[{"day":d,**days[d]["lanes"][name]} for d in ordered]
        complete=all(r["complete_matched_net_delta"] is not None for r in daily)
        base_trades=sum(r["baseline_closed_trades"] for r in daily)
        trial_trades=sum(r["challenger_closed_trades"] for r in daily)
        base_net=sum(r["baseline_closed_net"] for r in daily)
        trial_net=sum(r["challenger_closed_net"] for r in daily)
        lanes[name]={"sessions":len(daily),"complete_sessions":sum(r["complete_matched_net_delta"] is not None for r in daily),
            "baseline_closed_trades":base_trades,"challenger_closed_trades":trial_trades,
            "baseline_closed_net":base_net,"challenger_closed_net":trial_net,
            "baseline_observed_net_expectancy":base_net/base_trades if base_trades else None,
            "challenger_observed_net_expectancy":trial_net/trial_trades if trial_trades else None,
            "observed_closed_net_delta":trial_net-base_net,
            "complete_matched_net_delta":trial_net-base_net if complete else None,
            "worst_baseline_mark_drawdown":max(r["baseline_mark_drawdown"] for r in daily) if complete else None,
            "worst_challenger_mark_drawdown":max(r["challenger_mark_drawdown"] for r in daily) if complete else None,
            "baseline_modeled_charges":sum(r["baseline_modeled_charges"] for r in daily),
            "challenger_modeled_charges":sum(r["challenger_modeled_charges"] for r in daily),
            "daily":daily}
    return {"settings_sha256":fingerprint(challenger_settings),
            "settings":challenger_settings,"days":ordered,"lanes":lanes,
            "unobserved_challenger_contract_requests":sum(days[d]["unobserved_challenger_contract_requests"] for d in ordered),
            "retrospective_only":not prospective,"predeclared_at_capture":prospective,
            "profitability_verified":False,"promotion_eligible":False,
            "qualification":("Concurrent predeclared paper lanes; independent holdout not established."
                             if prospective else
                             "Matched recorded observations; no independent out-of-sample evidence.")}


def summarize(sources, *, challenger_settings=None):
    days={}
    paired={}
    prospective={}
    prospective_settings=None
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
        controls=manifest["settings"]["friction"].get("prospective_challenger")
        if controls is not None:
            if challenger_settings is not None:
                raise ValueError("cannot combine retrospective and prospective comparisons")
            prospective_settings=manifest["settings"]
            prospective[day]=prospective_session(reproduced,controls,issues)
        elif "prospective_challenger" in reproduced:
            raise ValueError("unconfigured prospective challenger report")
        if challenger_settings is not None:
            validate_challenger_settings(manifest["settings"],challenger_settings)
            trial=reproduce(source,completed=True,alternative_settings=challenger_settings)
            paired[day]=paired_session(reproduced,trial,issues)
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
                          "missing_mark_frames":p["missing_mark_frames"]})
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
        lanes[name]={"sessions":len(daily),"closed_trades":len(trades),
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
            **({"matched_challenger":summarize_paired(paired,challenger_settings)}
               if challenger_settings is not None else {}),
            **({"matched_prospective_challenger":summarize_paired(prospective,
                  prospective_settings,prospective=True)} if prospective else {}),
            "research_only":True,"live_execution":False,"promotion_eligible":False}


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",type=Path,action="append",required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--challenger-settings",type=Path)
    args=parser.parse_args()
    challenger=None
    if args.challenger_settings is not None:
        challenger=read(args.challenger_settings)
        if not isinstance(challenger,dict):
            raise ValueError("challenger settings must be a JSON object")
    result=summarize(args.capture,challenger_settings=challenger)
    write(args.output,result)
    print(json.dumps({"sessions":len(result["days"]),"lanes":len(result["policies"]),
                      "output":str(args.output),"live_execution":False}))


if __name__=="__main__":
    main()
