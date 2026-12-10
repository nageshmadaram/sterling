"""Consolidate a predeclared paired quote comparison, without claiming live viability.

Refuse missing, mismatched or unreconciled ledgers. The two strategies use
the same input fingerprints, simulated initial capital and conditional
execution rules; differences in directional admission are intentional.
Capture account and coverage must still be independently verified.
"""
import argparse
import json
from math import isclose, isfinite
from pathlib import Path
from datetime import time

from scripts.evaluate_stepup_standalone import clock
from scripts.stepup_next_reference_comparator import NAME

LEAD="exhaustion_initial_quote_v1"
BPS=(10,25,50)


def audit_policy(policy,capital):
    trades=policy["trades"]
    if len(trades)!=policy["closed_trades"]:
        raise ValueError("trade count mismatch")
    net=0.
    last_exit=-1
    for t in trades:
        if t["entry_receipt_ms"]<last_exit or t["exit_receipt_ms"]<=t["entry_receipt_ms"]:
            raise ValueError("noncausal or overlapping trade")
        if t["side"] not in ("CE","PE") or t["entry_action"]!="BUY "+t["side"] or t["exit_action"]!="SELL_TO_CLOSE "+t["side"]:
            raise ValueError("not a long-option trade")
        if type(t["quantity"]) is not int or t["quantity"]<=0:
            raise ValueError("invalid quantity")
        values=[t[k] for k in ("buy_price_proxy","sell_price_proxy","gross","fees","net")]
        if not all(type(v) in (int,float) and isfinite(v) for v in values) or min(values[:2])<=0 or t["fees"]<0:
            raise ValueError("invalid trade economics")
        gross=(t["sell_price_proxy"]-t["buy_price_proxy"])*t["quantity"]
        if not isclose(gross,t["gross"],abs_tol=1e-7) or not isclose(gross-t["fees"],t["net"],abs_tol=1e-7):
            raise ValueError("trade economics mismatch")
        if t["buy_price_proxy"]*t["quantity"]>min(capital,capital+net)+1e-7:
            raise ValueError("premium exceeds cash")
        last_exit=t["exit_receipt_ms"]
        net+=t["net"]
    if not isclose(round(net,2),policy["net_closed_pnl"],abs_tol=1e-7):
        raise ValueError("net reconciliation failed")
    if policy["unresolved_positions"] or not trades:
        if policy["complete_net_pnl"] is not None:
            raise ValueError("incomplete result represented as complete")
    elif not isclose(round(net,2),policy["complete_net_pnl"],abs_tol=1e-7):
        raise ValueError("complete result mismatch")


def compare(reports,summary):
    if set(reports)!=set(BPS):
        raise ValueError("all three predeclared friction scenarios required")
    first=reports[10]["manifest"]
    if summary.get("probe") or summary.get("live_execution") is not False or not summary.get("option_capture_requested"):
        raise ValueError("not a regular paper option capture")
    common={"day":first["day"],"capital_per_policy":first["capital_per_policy"],"input_sha256":first["input_sha256"]}
    issues=[]
    if summary.get("option_capture_disabled"):
        issues.append("OPTION_CAPTURE_DISABLED")
    if clock(summary["ended"])<clock(summary["scheduled_end"]):
        issues.append("CAPTURE_ENDED_BEFORE_SCHEDULE")
    if clock(summary["ended"]).time()<time(15,30):
        issues.append("CAPTURE_ENDED_BEFORE_CLOSE")
    out={}
    for bps,doc in reports.items():
        m=doc["manifest"]
        if any(m[k]!=v for k,v in common.items()) or m["slippage_bps_per_side"]!=bps or m["input_mode"]!="PAIRED_BENCHMARK_ISOLATED":
            raise ValueError("inconsistent comparison manifest")
        if doc.get("live_execution") is not False or doc.get("promotion_eligible") is not False:
            raise ValueError("unexpected execution authorization")
        bench=doc["php_benchmark"]
        if bench["policy"]!=NAME:
            raise ValueError("wrong PHP comparator")
        if not bench["premarket_baseline_symbols"] or not bench["observed_session_symbols"]:
            issues.append(f"{bps}:NO_PHP_SIGNAL_EVIDENCE")
        if doc["integrity_status"]=="INPUT_ISSUES":
            issues.append(f"{bps}:INPUT_ISSUES")
        cov=doc["capture_coverage"]
        if not cov["first_regular_option_frame"] or not cov["last_regular_option_frame"] or not cov["contracts_with_full_lot_depth"]:
            issues.append(f"{bps}:MISSING_USABLE_OPTION_COVERAGE")
        else:
            if clock(cov["first_regular_option_frame"]).time()>time(9,16):
                issues.append(f"{bps}:LATE_OPTION_CAPTURE")
            if clock(cov["last_regular_option_frame"]).time()<time(15,20):
                issues.append(f"{bps}:EARLY_LAST_OPTION_FRAME")
            if cov["max_regular_frame_gap_ms"]>30000:
                issues.append(f"{bps}:QUOTE_GAP_OVER_30S")
        a,b=doc["policies"][LEAD],bench["result"]
        for p in (a,b):
            audit_policy(p,common["capital_per_policy"])
        comparable=all(p["complete_net_pnl"] is not None for p in (a,b))
        delta=round(a["complete_net_pnl"]-b["complete_net_pnl"],2) if comparable else None
        out[str(bps)]={"next":a,"php":b,"net_difference":delta,
                      "comparable_closed_ledgers":comparable,
                      "capture_coverage":cov,"source_audit":bench["source_audit"],
                      "input_audit":doc["input_audit"],
                      "other_next_policies":{k:v for k,v in doc["policies"].items() if k!=LEAD}}
    return {**common,"slippage":out,"capture_issues":issues,
            "promotion_eligible":False,"live_execution":False,
            "qualification":"Single session, observed PHP comparator with shared conditional initial-only execution. "
            "No original PHP source proof, broker fills, independently verified account or multi-session profitability. "
            "Positive delta is descriptive even when coverage checks pass."}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--directory",type=Path,required=True)
    ap.add_argument("--capture-summary",type=Path,required=True)
    a=ap.parse_args()
    docs={b:json.loads((a.directory/f"quote-{b}"/"report.json").read_text()) for b in BPS}
    result=compare(docs,json.loads(a.capture_summary.read_text()))
    path=a.directory/"results.json"
    with path.open("x") as fh:
        json.dump(result,fh,indent=2,allow_nan=False)
    for b,row in result["slippage"].items():
        print(b,"bps","NEXT",row["next"]["complete_net_pnl"],"PHP",row["php"]["complete_net_pnl"],"DELTA",row["net_difference"])
    print("CAPTURE_ISSUES",result["capture_issues"])
    print("REPORT",path)


if __name__=="__main__":
    main()
