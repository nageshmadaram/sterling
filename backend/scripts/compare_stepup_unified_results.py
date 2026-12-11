"""Consolidate all frozen research lanes across the same three cost scenarios.

Validate lifecycle and shared cash from the event ledger, not merely P&L.
Reports may describe partial sessions but cannot promote strategies.
No selecting the best in-sample lane as a validated winner.
"""
import argparse
from collections import Counter,defaultdict
from datetime import time
import json
from math import isclose,isfinite
from pathlib import Path
from scripts.evaluate_stepup_standalone import clock,fees
from scripts.stepup_next_reference_comparator import NAME
from scripts.stepup_next_portfolio import LANES as PORTFOLIO_LANES
from scripts.run_stepup_next_paper import digest

BPS=(10,25,50)
LEAD="exhaustion_initial_quote_v1"


def near(a,b,tol=1e-7):
    return type(a) in (int,float) and type(b) in (int,float) and isfinite(a) and isfinite(b) and isclose(a,b,abs_tol=tol,rel_tol=1e-10)


def require(ok,message):
    if not ok:
        raise ValueError(message)


def reconcile(policy,events,capital,lane):
    active={}
    closed=[]
    unresolved=set()
    net=0.
    max_slots=2 if lane in PORTFOLIO_LANES else 1
    peak_cash=peak_count=0
    last=-1
    for e in events:
        stamp=e["receipt_ms"]
        require(type(stamp) is int and stamp>=last and e.get("live_execution") is False,"invalid event chronology or authorization")
        last=stamp
        kind=e["kind"]
        if kind not in ("PAPER_OPEN","PAPER_CLOSED","PAPER_UNRESOLVED"):
            continue
        c=e["contract"]
        slot=e.get("slot",0)
        require(type(slot) is int and 0<=slot<max_slots,"invalid slot")
        if kind=="PAPER_OPEN":
            require(slot not in active and len(active)<max_slots,"overlapping slot positions")
            require(c["side"] in ("CE","PE") and type(c["lot_size"]) is int and c["lot_size"]>0,"invalid contract")
            require(not any(x["contract"]["symbol"]==c["symbol"] for x in active.values()),"duplicate underlying")
            require(type(e["premium"]) in (int,float) and isfinite(e["premium"]) and e["premium"]>0,"invalid premium")
            buy_fee=fees(c,"BUY",e["premium"])
            require(near(e["buy_fee"],buy_fee),"entry fee mismatch")
            cash=e["premium"]*c["lot_size"]+buy_fee
            committed=cash+sum(x["cash"] for x in active.values())
            require(committed<=min(capital,capital+net)+1e-7,"shared budget exceeded at entry")
            active[slot]={**e,"cash":cash}
            peak_cash=max(peak_cash,committed)
            peak_count=max(peak_count,len(active))
        elif kind=="PAPER_CLOSED":
            require(slot in active and slot not in unresolved,"exit without open position")
            o=active.pop(slot)
            t=e["trade"]
            require(c==o["contract"] and e["signal_id"]==o["signal_id"],"exit identity mismatch")
            require(t["contract"]==c["key"] and t["symbol"]==c["symbol"] and t["side"]==c["side"],"trade identity mismatch")
            require(t["quantity"]==c["lot_size"] and t["entry_action"]=="BUY "+c["side"] and t["exit_action"]=="SELL_TO_CLOSE "+c["side"],"invalid option action")
            require(t["entry_receipt_ms"]==o["receipt_ms"] and t["exit_receipt_ms"]==stamp and stamp>o["receipt_ms"],"trade chronology mismatch")
            require(near(t["buy_price_proxy"],o["premium"]) and type(t["sell_price_proxy"]) in (int,float) and isfinite(t["sell_price_proxy"]) and t["sell_price_proxy"]>0,"invalid trade prices")
            buy_fee=o["buy_fee"]
            sell_fee=fees(c,"SELL",t["sell_price_proxy"])
            gross=(t["sell_price_proxy"]-o["premium"])*c["lot_size"]
            require(near(t["buy_fee"],buy_fee) and near(t["sell_fee"],sell_fee) and near(t["fees"],buy_fee+sell_fee),"trade fee mismatch")
            require(near(t["gross"],gross) and near(t["net"],gross-buy_fee-sell_fee),"trade P&L mismatch")
            net+=t["net"]
            closed.append(t)
        else:
            require(slot in active and slot not in unresolved and active[slot]["contract"]==c
                    and active[slot]["signal_id"]==e["signal_id"],"unresolved position mismatch")
            unresolved.add(slot)
    require(set(active)==unresolved,"missing unresolved-position event")
    require(len(closed)==policy["closed_trades"] and len(unresolved)==policy["unresolved_positions"],"position count mismatch")
    canonical=lambda ts:sorted(json.dumps(t,sort_keys=True,allow_nan=False) for t in ts)
    require(canonical(closed)==canonical(policy["trades"]),"reported trades differ from events")
    require(near(round(net,2),policy["net_closed_pnl"]),"closed net mismatch")
    complete=policy["complete_net_pnl"]
    require((complete is None) if unresolved or not closed else near(complete,round(net,2)),"complete net mismatch")
    # Derive all comparison metrics from reconciled closed trades rather
    # than trusting the report's summary. Aggregate simultaneous portfolio
    # exits at the same receipt time; their arbitrary ordering is not risk.
    wins=sum(max(0,t["net"]) for t in closed)
    losses=sum(max(0,-t["net"]) for t in closed)
    if lane in PORTFOLIO_LANES:
        grouped=defaultdict(float)
        for t in closed:
            grouped[t["exit_receipt_ms"]]+=t["net"]
        deltas=[v for _,v in sorted(grouped.items())]
    else:
        deltas=[t["net"] for t in closed]
    equity=peak=drawdown=0.
    for delta in deltas:
        equity+=delta
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
    metrics={"profit_factor":round(wins/losses,4) if losses else None,
             "closed_trade_drawdown":round(drawdown,2),
             "net_expectancy":round(net/len(closed),2) if closed else None,
             "win_rate":sum(t["net"]>0 for t in closed)/len(closed) if closed else None}
    for key,value in metrics.items():
        if key in policy:
            require((policy[key] is None if value is None else near(policy[key],value)),
                    f"reported {key} mismatch")
    return {"closed_trades":len(closed),"unresolved_positions":len(unresolved),
            "net_closed_pnl":round(net,2),"complete_net_pnl":complete,
            "peak_cash_committed_inr":round(peak_cash,2),"peak_positions":peak_count,
            "gross_closed_pnl":round(sum(t["gross"] for t in closed),2),
            "total_closed_charges":round(sum(t["fees"] for t in closed),2),
            **metrics,"audit":policy["audit"]}


def complete_reference_coverage(benchmark):
    """A nonempty subset is not a qualified full-universe PHP comparator."""
    return (benchmark.get("premarket_baseline_symbols") == 42
            and benchmark.get("observed_session_symbols") == 42)


def summarize(directory,summary):
    all_results={}
    expected=None
    common=None
    issues=[]
    baseline_ok=True
    for bps in BPS:
        folder=directory/f"quote-{bps}"
        doc=json.loads((folder/"report.json").read_text())
        m=doc["manifest"]
        require(m["slippage_bps_per_side"]==bps and doc["live_execution"] is False and doc["promotion_eligible"] is False,"invalid scenario manifest")
        settings={k:v for k,v in m.items() if k!="slippage_bps_per_side"}
        require(common is None or common==settings,"scenario settings or input digest mismatch")
        common=settings
        require(type(m["capital_per_policy"]) in (int,float) and isfinite(m["capital_per_policy"]) and m["capital_per_policy"]>0,"invalid budget")
        policies=dict(doc["policies"])
        bench=doc.get("php_benchmark")
        if bench is not None:
            require(bench["policy"]==NAME,"wrong reference policy")
            policies[NAME]=bench["result"]
            if not complete_reference_coverage(bench):
                baseline_ok=False
                issues.append(f"{bps}:MISSING_PHP_BASELINE_OR_SESSION")
        require(LEAD in policies,"frozen primary challenger missing")
        require(expected is None or expected==set(policies),"different policy sets across friction scenarios")
        expected=set(policies)
        grouped=defaultdict(list)
        with (folder/"events.jsonl").open() as fh:
            for i,line in enumerate(fh,1):
                e=json.loads(line)
                require(e["sequence"]==i and e["day"]==m["day"] and e["policy"] in policies,"invalid ledger identity")
                grouped[e["policy"]].append(e)
        require(sum(map(len,grouped.values()))==doc["ledger_events"],"event count mismatch")
        cov=doc["capture_coverage"]
        if doc["integrity_status"]=="INPUT_ISSUES":
            issues.append(f"{bps}:INPUT_ISSUES")
        first,last=cov["first_regular_option_frame"],cov["last_regular_option_frame"]
        if not first or clock(first).time()>time(9,16):
            issues.append(f"{bps}:LATE_OR_MISSING_OPTION_START")
        if not last or clock(last).time()<time(15,20):
            issues.append(f"{bps}:EARLY_OR_MISSING_OPTION_END")
        if cov["max_regular_frame_gap_ms"]>30000:
            issues.append(f"{bps}:QUOTE_GAP_OVER_30S")
        if cov.get("primary_contracts")!=84:
            issues.append(f"{bps}:INCOMPLETE_PRIMARY_UNIVERSE")
        if cov["contracts_with_full_lot_depth"]<cov["selected_contracts"]:
            issues.append(f"{bps}:PARTIAL_FULL_LOT_DEPTH_COVERAGE")
        all_results[str(bps)]={"policies":{name:reconcile(p,grouped[name],m["capital_per_policy"],name) for name,p in policies.items()},
                               "coverage":cov,"input_audit":doc["input_audit"],
                               "events_sha256":digest(folder/"events.jsonl")}
    require(summary.get("live_execution") is False and not summary.get("probe") and summary.get("option_capture_requested") is True,"not a regular research capture")
    require(clock(summary["started"]).date().isoformat()==common["day"] and clock(summary["ended"]).date().isoformat()==common["day"],"wrong capture day")
    if clock(summary["started"]).time()>=time(9,15):
        issues.append("CAPTURE_STARTED_AFTER_OPEN")
    if clock(summary["ended"])<clock(summary["scheduled_end"]):
        issues.append("CAPTURE_ENDED_BEFORE_SCHEDULE")
    if common.get("account_scope_status")!="MATCHED_CAPTURE_METADATA_AND_TAPE_FILENAME" or not common.get("account_scope") or summary.get("account_scope")!=common.get("account_scope"):
        issues.append("ACCOUNT_SCOPE_NOT_RECONCILED")
    if summary.get("option_capture_disabled"):
        issues.append("OPTION_CAPTURE_DISABLED")
    if summary.get("incomplete_pairs",0)>0:
        issues.append("CAPTURE_INCOMPLETE_PAIRS")
    rows={}
    for name in sorted(expected):
        vals=[all_results[str(b)]["policies"][name]["complete_net_pnl"] for b in BPS]
        rows[name]={"net_by_bps":dict(zip(map(str,BPS),vals)),
                    "all_scenarios_closed":all(v is not None for v in vals),
                    "worst_complete_net":min(vals) if all(v is not None for v in vals) else None}
    # No winner selection or optimization on the evaluation session.
    return {"manifest":common,"scenarios":all_results,"cross_cost_results":rows,
            "capture_issues":issues,"php_comparison_qualified":NAME in expected and baseline_ok and not issues,
            "promotion_eligible":False,"live_execution":False,
            "qualification":"Descriptive research only; partial session or insufficient depth cannot establish outperformance. No automatic selection."}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--directory",type=Path,required=True)
    ap.add_argument("--capture-summary",type=Path,required=True)
    a=ap.parse_args()
    result=summarize(a.directory,json.loads(a.capture_summary.read_text()))
    with (a.directory/"unified-results.json").open("x") as fh:
        json.dump(result,fh,indent=2,allow_nan=False)
    print(json.dumps({"cross_cost_results":result["cross_cost_results"],"capture_issues":result["capture_issues"],
                      "promotion_eligible":False},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
