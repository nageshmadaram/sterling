"""Read-only matched-entry comparison of baseline and adaptive quote references."""
import argparse
from collections import Counter
from decimal import Decimal as D
import json

from .adaptive_reference import Policy
from .research_tape import replay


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape")
    parser.add_argument("--risk-budget-rupees",required=True,type=D)
    parser.add_argument("--cost-points",required=True,type=D)
    parser.add_argument("--minimum-stop-points",type=D,default=D("2"))
    parser.add_argument("--premium-fraction",type=D,default=D("0.02"))
    parser.add_argument("--noise-multiplier",type=D,default=D("3"))
    parser.add_argument("--horizon-ms",type=int,default=900_000)
    args = parser.parse_args()
    policy = Policy(args.risk_budget_rupees,args.cost_points,
                    minimum_stop_points=args.minimum_stop_points,
                    premium_fraction=args.premium_fraction,
                    noise_multiplier=args.noise_multiplier,
                    horizon_ms=args.horizon_ms)
    print(json.dumps(summarize(replay(args.tape,adaptive_policy=policy)),indent=2))


if __name__ == "__main__":
    main()
