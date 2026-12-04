"""Read-only matched-entry comparison of baseline and adaptive quote references."""
import argparse
from collections import Counter
from decimal import Decimal as D
import json

from .adaptive_reference import Policy
from .research_tape import replay


def protection_metrics(rows, cost):
    admitted = [r for r in rows if r["state"] != "NOT_ADMITTED"]
    resolved = [r for r in admitted if "net_points" in r]
    reached = [r for r in admitted if r["target_observed"]]
    reached_resolved = [r for r in reached if "net_points" in r]
    giveback = [D(r["peak_bid"])-D(r["entry"])-cost-D(r["net_points"])
                for r in reached_resolved]
    return {"target_observed":len(reached),
            "target_observed_but_unresolved":len(reached)-len(reached_resolved),
            "target_observed_then_negative_exit":sum(D(r["net_points"])<0 for r in reached_resolved),
            "target_observed_then_below_one_net":sum(D(r["net_points"])<1 for r in reached_resolved),
            "net_one_point_exits":sum(D(r["net_points"])>=1 for r in resolved),
            "mean_observed_giveback_points":str(sum(giveback,D(0))/len(giveback)) if giveback else None,
            "coverage_end_reasons":dict(Counter(r.get("reason") or "UNSPECIFIED"
                for r in admitted if r["state"]=="COVERAGE_INTERRUPTED"))}


def summarize(result):
    research = result["adaptive_reference"]
    policy = research["parameters"]
    cost = D(policy["cost_points"])
    signals = {r["signal_id"]:r for r in result["signals"]}
    progress = {r["signal_id"]:r for r in result["progress"]}
    rows = research["outcomes"]
    if (len(rows) != len(signals) or
            {r["signal_id"] for r in rows} != signals.keys()):
        raise ValueError("unmatched shadow accounting")
    matched, baseline_net, adaptive_net = [], [], []
    states, skipped, expiry_groups = Counter(), Counter(), {}
    admitted = target_observed = baseline_resolved = adaptive_resolved = 0
    # Baseline realized quote proxy uses the trailing reference, not peak bid
    # nor the later T4 observation if a trail already fired.
    for row in rows:
        sid = row["signal_id"]
        states[row["state"]] += 1
        if row["state"] == "NOT_ADMITTED":
            skipped[row["reason"]] += 1
            continue
        admitted += 1
        target_observed += int(row["target_observed"])
        dte = row["days_to_expiry"]
        band = "1-7" if dte <= 7 else "8-14" if dte <= 14 else "15+"
        group = expiry_groups.setdefault(band, Counter())
        group["admitted"] += 1
        group["target_observed"] += int(row["target_observed"])
        baseline = progress.get(sid,{}).get("trailing_reference",{})
        b = None
        if baseline.get("state") in {"INITIAL_STOP_OBSERVED","TRAIL_STOP_OBSERVED","T4_CAP_OBSERVED"}:
            b = D(baseline["exit_reference"])-D(signals[sid]["entry"])-cost
            baseline_resolved += 1
        a = D(row["net_points"]) if "net_points" in row else None
        adaptive_resolved += int(a is not None)
        group["exit_observed"] += int(a is not None)
        group["paired_exit_observed"] += int(b is not None and a is not None)
        if b is not None and a is not None:
            baseline_net.append(b)
            adaptive_net.append(a)
            matched.append(a-b)
    def mean(values):
        return str(sum(values,D("0"))/len(values)) if values else None
    return {"mode":"MATCHED_ENTRY_QUOTE_RESEARCH",
            "policy":policy,"events":result["events"],
            "recorded_universe_min_lot":research["recorded_universe_min_lot"],
            "unrestricted_lot_coverage":research["unrestricted_lot_coverage"],
            "baseline_signals":len(signals),"adaptive_admitted":admitted,
            "adaptive_states":dict(states),"rejections":dict(skipped),
            "net_one_point_target_observed":target_observed,
            "days_to_expiry_cohorts":expiry_groups,
            "greeks":"NOT_OBSERVED_OR_ESTIMATED",
            "profit_protection":protection_metrics(rows,cost),
            "baseline_exit_observed_in_admitted":baseline_resolved,
            "adaptive_exit_observed":adaptive_resolved,
            "both_exits_observed":len(matched),
            "admitted_without_paired_exit":admitted-len(matched),
            "paired_baseline_mean_net_points":mean(baseline_net),
            "paired_adaptive_mean_net_points":mean(adaptive_net),
            "paired_difference_mean_points":mean(matched),
            "paired_improved":sum(v>0 for v in matched),
            "paired_worse":sum(v<0 for v in matched),
            "paired_equal":sum(v==0 for v in matched),
            "execution":"NOT_MODELED",
            "inference":"DESCRIPTIVE_RESOLVED_SUBSET_ONLY",
            "warning":"Censoring, selected entries and shared market shocks prevent a profitability claim."}


def summarize_independent(result):
    research = result["adaptive_reference"]
    if research["entry_scope"] != "INDEPENDENT_RECORDED_UNIVERSE":
        raise ValueError("not an independent entry replay")
    costs = D(research["parameters"]["cost_points"])
    signals = {r["signal_id"]:r for r in result["signals"]}
    progress = {r["signal_id"]:r for r in result["progress"]}
    def stats(values, admitted, target_hits):
        return {"admitted":admitted,"exits_observed":len(values),
                "unresolved":admitted-len(values),
                "observed_target_hits":target_hits,
                "resolved_mean_net_points":str(sum(values,D(0))/len(values)) if values else None,
                "resolved_positive":sum(v>0 for v in values),
                "resolved_negative":sum(v<0 for v in values)}
    base_values, base_hits = [], 0
    for sid,row in signals.items():
        p = progress.get(sid,{})
        peak = p.get("max_observed_bid")
        base_hits += int(peak is not None and D(peak)-D(row["entry"])-costs >= 1)
        trail = p.get("trailing_reference",{})
        if trail.get("state") in {"INITIAL_STOP_OBSERVED","TRAIL_STOP_OBSERVED","T4_CAP_OBSERVED"}:
            base_values.append(D(trail["exit_reference"])-D(row["entry"])-costs)
    admitted = [r for r in research["outcomes"] if r["state"]!="NOT_ADMITTED"]
    values = [D(r["net_points"]) for r in admitted if "net_points" in r]
    return {"mode":"INDEPENDENT_ENTRY_QUOTE_RESEARCH","events":result["events"],
            "parameters":research["parameters"],"minimum_score":research["minimum_score"],
            "score_semantics":research["score_semantics"],
            "recorded_universe_min_lot":research["recorded_universe_min_lot"],
            "unrestricted_lot_coverage":research["unrestricted_lot_coverage"],
            "baseline":stats(base_values,len(signals),base_hits),
            "challenger":stats(values,len(admitted),sum(r["target_observed"] for r in admitted)),
            "challenger_states":dict(Counter(r["state"] for r in research["outcomes"])),
            "challenger_diagnostics":research["diagnostics"],
            "entry_rejections":dict(Counter(r["reason"] for r in research["outcomes"]
                                             if r["state"]=="NOT_ADMITTED")),
            "delayed_entries_admitted":sum("entry_decision_ms" in r for r in admitted),
            "profit_protection":protection_metrics(research["outcomes"],costs),
            "execution":"NOT_MODELED",
            "inference":"UNMATCHED_DESCRIPTIVE_QUOTE_REFERENCES_ONLY",
            "warning":"Different entries, censoring, no fill model or shared capital budget; do not interpret as portfolio returns."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape")
    parser.add_argument("--risk-budget-rupees",required=True,type=D)
    parser.add_argument("--cost-points",required=True,type=D)
    parser.add_argument("--minimum-stop-points",type=D,default=D("2"))
    parser.add_argument("--premium-fraction",type=D,default=D("0.02"))
    parser.add_argument("--noise-multiplier",type=D,default=D("3"))
    parser.add_argument("--horizon-ms",type=int,default=900_000)
    parser.add_argument("--independent-entry-score",type=D,default=None,
                        help="Opt in to independent entry discovery at the given research score")
    parser.add_argument("--profit-mode",choices=("wide_trail","net_floor","target_delayed"),
                        default="wide_trail")
    parser.add_argument("--target-exit-delay-ms",type=int,default=1000)
    parser.add_argument("--entry-delay-ms",type=int,default=0)
    parser.add_argument("--entry-deadline-ms",type=int,default=5000)
    parser.add_argument("--max-entry-chase-points",type=D,default=D("0.25"))
    parser.add_argument("--minimum-movement-to-risk",type=D,default=D("0"))
    args = parser.parse_args()
    if args.independent_entry_score is None and (args.entry_delay_ms or args.minimum_movement_to_risk):
        parser.error("entry sensitivity requires --independent-entry-score")
    policy = Policy(args.risk_budget_rupees,args.cost_points,
                    minimum_stop_points=args.minimum_stop_points,
                    premium_fraction=args.premium_fraction,
                    noise_multiplier=args.noise_multiplier,
                    horizon_ms=args.horizon_ms,profit_mode=args.profit_mode,
                    target_exit_delay_ms=args.target_exit_delay_ms,
                    entry_delay_ms=args.entry_delay_ms,
                    entry_deadline_ms=args.entry_deadline_ms,
                    max_entry_chase_points=args.max_entry_chase_points,
                    minimum_movement_to_risk=args.minimum_movement_to_risk)
    result = replay(args.tape,adaptive_policy=policy,
                    independent_entry_score=args.independent_entry_score)
    report = (summarize(result) if args.independent_entry_score is None
              else summarize_independent(result))
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
