"""Compare entry confirmation on identical observed Snapback candles.

Exploratory only. Reuse the pinned original replay and its previous limit
experiment; no order placement or production modifications.
"""
from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from app.engines.snapback import intraday
from app.engines.snapback.research_reporting import (
    research_variant_row, write_research_report_once,
)
from scripts import replay_snapback_frozen as runner

LIMIT = "limit_open_only_v1"
MOMENTUM = "limit_premium_momentum_v1"
EMA = "limit_ema9_v1"
ORIGINAL = "baseline"


def limit_engine():
    # The runner is loaded from the same immutable source as the prior replay.
    # Match an exact anchor, rather than silently altering unrelated versions.
    source = inspect.getsource(intraday.replay_intraday)
    signature = 'candidate_policy: str = "baseline")'
    anchor = """            plan = make_plan(float(premium_bars.open[i]), lot_size,
                             replace(cfg, capital_inr=capital, scalp_risk_pct=bounded_risk_pct))"""
    replacement = """            limit_price = float(premium_bars.close[i-1])
            plan = make_plan(
                limit_price, lot_size,
                replace(cfg, capital_inr=capital, scalp_risk_pct=bounded_risk_pct)
            )
            if plan["accepted"] and require_momentum and (
                i < session_start_index + 2 or
                float(premium_bars.close[i-1]) <= float(premium_bars.close[i-2])
            ):
                plan = {**plan, "accepted": False,
                        "rejection_reasons": ["PREMIUM_MOMENTUM_NOT_CONFIRMED"]}
            if plan["accepted"] and float(premium_bars.open[i]) > limit_price:
                reason = (
                    "LIMIT_INTRABAR_TOUCH_UNCERTAIN"
                    if float(premium_bars.low[i]) <= limit_price
                    else "LIMIT_NOT_REACHED"
                )
                plan = {**plan, "accepted": False, "rejection_reasons": [reason]}"""
    if source.count(signature) != 1 or source.count(anchor) != 1:
        raise RuntimeError("Pinned replay source mismatch")
    source = source.replace(signature, 'candidate_policy: str = "baseline", require_momentum: bool = False)', 1)
    source = source.replace(anchor, replacement, 1)
    source = source.replace("Next-bar open entries;", "Prior-close limit, next-open eligibility;")
    namespace = dict(vars(intraday))
    exec(compile(source, "<research_limit_entry>", "exec"), namespace)
    return namespace["replay_intraday"]


def economics(rows):
    if len(rows) != 12 or any(r.get("replay_complete") is not True or
                             r.get("error") or r.get("skipped") for r in rows):
        raise RuntimeError("Incomplete contract comparison")
    trades = [t for r in rows for t in r["closed_trade_audit"]["records"]]
    gains = sum(t["net_pnl_inr"] for t in trades if t["net_pnl_inr"] > 0)
    losses = -sum(t["net_pnl_inr"] for t in trades if t["net_pnl_inr"] < 0)
    net = gains - losses
    qty = sum(t["quantity"] for t in trades)
    exits = Counter(t["exit_reason"] for t in trades)
    stops = exits["stop"] + exits["gap_stop"]
    by_day = Counter()
    for t in trades:
        day = datetime.fromtimestamp(t["exit_time"], runner.base.IST).date().isoformat()
        by_day[day] += t["net_pnl_inr"]
    if abs(net-sum(r["net_inr_exact"] for r in rows)) > .01:
        raise RuntimeError("Trade audit P&L mismatch")
    return {
        "trades": len(trades),
        "net_inr": round(net, 6),
        "win_rate_pct": round(100*sum(t["net_pnl_inr"] > 0 for t in trades)/len(trades), 4) if trades else None,
        "profit_factor": round(gains/losses, 6) if losses else None,
        "net_per_trade_inr": round(net/len(trades), 6) if trades else None,
        "initial_and_gap_stops": stops,
        "initial_and_gap_stop_pct": round(100*stops/len(trades), 4) if trades else None,
        "exit_counts": dict(exits),
        "worst_individual_close_mark_dd_inr": max(r["option_close_mark_dd_inr"] for r in rows),
        "worst_individual_low_stress_dd_inr": max(r["option_intrabar_low_stress_dd_inr"] for r in rows),
        "modeled_cost_inr": round(sum(t["estimated_cost_inr"] for t in trades), 6),
        "total_quantity": qty,
        "observed_subset_extra_cost_break_even_points": round(net/qty, 6) if qty else None,
        "observed_subset_extra_cost_0_5_points_net_inr": round(net-.5*qty, 6),
        "observed_subset_extra_cost_1_point_net_inr": round(net-qty, 6),
        "by_exit_day_net_inr": {k:round(v,6) for k,v in sorted(by_day.items())},
        "complete_contract_sessions": sum(r["coverage"]["complete_sessions"] for r in rows),
        "requested_contract_sessions": sum(r["coverage"]["requested_sessions"] for r in rows),
    }


def verify_reference(actual, reference, label):
    indexed = {r["option"]: r for r in reference}
    if len(indexed) != 12 or len(actual) != 12:
        raise RuntimeError(label+" contract count mismatch")
    for row in actual:
        old = indexed[row["option"]]
        if (row["paired_tape_sha256"] != old["paired_tape_sha256"] or
            row["closed_trade_audit"]["sha256"] != old["closed_trade_audit"]["sha256"] or
            abs(row["net_inr_exact"]-old["net_inr_exact"]) > .01):
            raise RuntimeError(label+" tape or trade audit mismatch: "+row["option"])


async def main(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Live execution must be disabled")
    old = json.loads(args.reference.read_text())
    old_limit = json.loads(args.limit_reference.read_text())
    original = intraday.replay_intraday
    limited = limit_engine()
    extra = {}
    real_history = runner.base.history
    cache_dir = args.out/"observed-candles"
    cache_dir.mkdir(mode=0o700, exist_ok=False)

    async def capture(client, token, interval, start, end, span_days, **kwargs):
        rows = await real_history(client, token, interval, start, end, span_days, **kwargs)
        # Keep the actual fetched rows for future offline work; no credentials.
        write_research_report_once(cache_dir/f"{int(token)}-{interval}.json", {
            "token": int(token), "interval": interval,
            "start": start.isoformat(), "end": end.isoformat(), "rows": rows,
        })
        return rows

    def compare(ub, ob, cfg, symbol="", *, candidate_policy=ORIGINAL, **kwargs):
        if candidate_policy == ORIGINAL:
            return original(ub, ob, cfg, symbol, candidate_policy=ORIGINAL, **kwargs)
        if candidate_policy != LIMIT:
            raise RuntimeError("Unexpected candidate")
        def run(policy):
            settings = replace(cfg, use_ema_confirmation=True) if policy == EMA else cfg
            result = limited(ub, ob, settings, symbol, candidate_policy=ORIGINAL,
                             require_momentum=policy == MOMENTUM, **kwargs)
            result["candidate_policy"] = policy
            result["candidate_policy_is_independent"] = False
            return result
        if cfg.trading_mode == "scalp":
            name = kwargs["option_symbol"]
            extra[name] = {
                policy: research_variant_row(lambda p=policy: run(p), metadata={}, policy=policy)
                for policy in (MOMENTUM, EMA)
            }
        return run(LIMIT)

    runner.base.history = capture
    runner.base.replay_intraday = compare
    runner.base.CHALLENGER_ID = LIMIT
    raw = args.out/"paired-reference-replay.json"
    await runner.main(argparse.Namespace(
        frozen_report=args.frozen_report, start=date(2026,11,9), end=date(2026,12,7),
        output=raw, account_id=args.account_id, ce_experiment=True, option_only=True
    ))
    result = json.loads(raw.read_text())
    rows = result["rows"]["scalp"]
    arms = {ORIGINAL: rows, LIMIT: [r["cost_feasible_challenger"] for r in rows]}
    verify_reference(arms[ORIGINAL], old["rows"]["scalp"], "Original")
    verify_reference(arms[LIMIT], [r["cost_feasible_challenger"]
                                  for r in old_limit["rows"]["scalp"]], "Limit")
    for policy in (MOMENTUM, EMA):
        arms[policy] = [{**extra[r["option"]][policy],
                         **{k:r[k] for k in ("underlying", "option", "option_type",
                                             "coverage", "paired_tape_sha256")}}
                        for r in rows]
    metrics = {policy:economics(arm) for policy,arm in arms.items()}
    report = {"research_only": True, "promotion_eligible": False,
              "baseline_and_limit_reproduced": True,
              "limitations": ["same retrospective incomplete dataset; no untouched holdout",
                 "independent per-contract cash allocations, not portfolio returns",
                 "same prior-close limit reference fill and stop-first candle model as earlier experiment",
                 "momentum uses strictly earlier completed premium closes; EMA uses existing underlying EMA9 rule",
                 "extra costs are hypothetical stresses on observed subset, not observed broker charges"],
              "metrics":metrics,"arms":arms}
    output = args.out/"entry-confirmation-results.json"
    write_research_report_once(output, report)
    print("BASELINE_AND_LIMIT_REPRODUCED=PASS")
    print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk != "by_exit_day_net_inr"} for k,v in metrics.items()},indent=2))
    print("REPORT="+str(output))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frozen-report", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--limit-reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--account-id")
    asyncio.run(main(p.parse_args()))
