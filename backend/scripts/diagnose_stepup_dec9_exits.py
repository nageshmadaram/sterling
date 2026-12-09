"""Matched-entry diagnosis of the frozen Dec 9 experiment.

No network, credentials, order calls, or policy fitting. Each observed
confirmed-close proxy entry is held fixed while exit rules are changed.
Overlapping counterfactual trades are NOT a capital-constrained portfolio.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import timedelta
import json
from math import isclose
from pathlib import Path

from app.engines.stepup import StepUpLadderEngine
from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection
from scripts.compare_stepup_dec9_options import DAY, bars, clock, fee, replay

VARIANTS = ("fixed", "underlying_only", "premium_only", "combined")


def geometry(tape, sym, entry_bar):
    e = StepUpLadderEngine()
    start = clock(DAY + "T09:15:00+05:30")
    e.seed_from_open_bar(symbol=sym, session_date=DAY, session_open=tape[0][0],
                        bar0_close=tape[0][3], ts="09:16:00")
    for i in range(1, entry_bar):
        e.on_tick(symbol=sym, session_date=DAY, session_open=tape[0][0],
                  ltp=tape[i][3], ts=(start + timedelta(minutes=i + 1)).strftime("%H:%M:%S"))
    st = e.get_state(sym)
    if not st or not st.active:
        raise ValueError("Entry state not reproducible: " + sym)
    return st.direction, float(st.initial_stop), float(st.target_price)


def follow(trade, underlying, option, contract, bps, variant):
    entry_bar = trade["entry_bar"]
    direction, stop, target = geometry(underlying, trade["symbol"], entry_bar)
    expected_side = "CE" if direction == "BUY" else "PE"
    if trade["side"] != expected_side or trade["entry_action"] != "BUY " + expected_side:
        raise ValueError("Long-only invariant violated")
    premium = trade["entry_open_proxy"]
    qty = contract["lot_size"]
    slip = bps / 10000
    buy_fee = fee(contract, "BUY", premium)
    if not isclose(premium, option[entry_bar][0] * (1 + slip), abs_tol=1e-8):
        raise ValueError("Entry premium differs from frozen evidence")
    up = UnderlyingProtection.start(direction, underlying[entry_bar - 1][3], stop, target)
    op = LongPremiumProtection.start(premium, qty)
    sign = 1 if direction == "BUY" else -1
    marks = []
    reason = None
    for i in range(entry_bar, 365):
        px = underlying[i][3]
        bid_proxy = option[i][3] * (1 - slip)
        mark = (bid_proxy - premium) * qty - buy_fee - fee(contract, "SELL", bid_proxy)
        marks.append(mark)
        if i >= 364:
            reason = "time_exit"
        elif variant in ("underlying_only", "combined"):
            reason = up.observe(px)
        else:
            if sign * (px - stop) <= 0:
                reason = "underlying_stop"
            elif sign * (target - px) <= 0:
                reason = "underlying_target"
        if not reason and variant in ("premium_only", "combined"):
            reason = op.observe(mark)
        if reason:
            fill = i + 2
            sell = option[fill][0] * (1 - slip)
            net = (sell - premium) * qty - buy_fee - fee(contract, "SELL", sell)
            # Boundary open is a sensitivity proxy, not a guaranteed executable
            # quote: its timestamp coincides with completed-bar availability.
            early_sell = option[i + 1][0] * (1 - slip)
            early_net = (early_sell - premium) * qty - buy_fee - fee(contract, "SELL", early_sell)
            return {"net": net, "exit_bar": fill, "decision_bar": i, "reason": reason,
                    "boundary_open_net_proxy": early_net,
                    "boundary_vs_delayed_delta": early_net - net,
                    "decision_net_proxy": mark, "exit_latency_net_delta": net - mark,
                    "peak_net_close_proxy": max(marks), "worst_net_close_proxy": min(marks),
                    "final_underlying_stop": up.stop, "final_net_stop": op.stop_net_inr}
    raise ValueError("No exit decision")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--research", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    report = json.loads((args.research / "report.json").read_text())
    frozen = json.loads((args.research / "frozen-option-history.json").read_text())
    underlying = json.loads(args.inputs.read_text())
    assert report["session"] == DAY
    u = {s: bars(underlying[s]["candles"]) for s in report["common_eligible_symbols"]}
    contracts = {(c["symbol"], c["side"]): c for c in frozen["contracts"].values() if c["symbol"] in u}
    options = {c["key"]: bars(frozen["candles"][c["key"]]) for c in contracts.values()}
    result = {"session": DAY, "promotion_eligible": False, "live_execution": False,
              "qualification": "Matched-entry retrospective minute proxies; not a portfolio result. "
              "Exit delay and modeled charges preserved. No exact ticker or bid/ask replay, "
              "no held-out validation. No threshold search. Boundary-open sensitivity uses a coincident-time price proxy, not an executable fill. Delayed baseline is unchanged.", "slippage": {}}
    for bps_s, policies in report["results"].items():
        bps = int(bps_s)
        reference = policies["confirmed_close"]
        # Ensure the frozen inputs and current replay reproduce the original run.
        rerun = replay("confirmed_close", u, options, contracts, report["capital_per_policy"], bps)
        if rerun["ledger"] != reference["ledger"]:
            raise ValueError("Confirmed baseline ledger reproduction failed")
        rows = []
        for t in reference["ledger"]:
            c = contracts[(t["symbol"], t["side"])]
            vals = {v: follow(t, u[t["symbol"]], options[c["key"]], c, bps, v) for v in VARIANTS}
            base = vals["fixed"]
            if (base["exit_bar"] != t["exit_bar"] or base["reason"] != t["exit_reason"]
                    or not isclose(base["net"], t["net"], abs_tol=1e-7)):
                raise ValueError("Matched fixed exit does not reproduce original ledger")
            rows.append({"symbol": t["symbol"], "contract": t["contract"],
                         "entry_action": t["entry_action"], "entry_bar": t["entry_bar"],
                         "entry_proxy": t["entry_open_proxy"], "exits": vals})
        aggregates = {}
        for v in VARIANTS:
            deltas = [r["exits"][v]["net"] - r["exits"]["fixed"]["net"] for r in rows]
            aggregates[v] = {"matched_entries": len(rows), "net_sum": round(sum(r["exits"][v]["net"] for r in rows), 2),
                             "delta_vs_fixed": round(sum(deltas), 2),
                             "improved": sum(d > 1e-7 for d in deltas),
                             "worsened": sum(d < -1e-7 for d in deltas),
                             "unchanged": sum(abs(d) <= 1e-7 for d in deltas),
                             "exit_reasons": dict(Counter(r["exits"][v]["reason"] for r in rows)),
                             "decision_to_fill_delta_sum": round(sum(r["exits"][v]["exit_latency_net_delta"] for r in rows),2),
                             "boundary_open_net_sum": round(sum(r["exits"][v]["boundary_open_net_proxy"] for r in rows),2),
                             "boundary_vs_delayed_delta_sum": round(sum(r["exits"][v]["boundary_vs_delayed_delta"] for r in rows),2),
                             "boundary_improved": sum(r["exits"][v]["boundary_vs_delayed_delta"] > 1e-7 for r in rows),
                             "boundary_worsened": sum(r["exits"][v]["boundary_vs_delayed_delta"] < -1e-7 for r in rows)}
        result["slippage"][bps_s] = {"baseline_reproduced": True, "aggregates": aggregates, "rows": rows}
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(json.dumps({k:v["aggregates"] for k,v in result["slippage"].items()},indent=2))
    for bps_s, comparison in result["slippage"].items():
        print("PER_TRADE_DIAGNOSTIC", bps_s, flush=True)
        for row in comparison["rows"]:
            v = row["exits"]["fixed"]
            print(json.dumps({"symbol": row["symbol"], "entry_action": row["entry_action"],
                "entry_bar": row["entry_bar"], "exit_reason": v["reason"],
                "decision_net": round(v["decision_net_proxy"], 2),
                "boundary_open_net": round(v["boundary_open_net_proxy"], 2),
                "delayed_net": round(v["net"], 2),
                "peak_net_before_exit": round(v["peak_net_close_proxy"], 2),
                "worst_net_before_exit": round(v["worst_net_close_proxy"], 2),
                "combined_net": round(row["exits"]["combined"]["net"], 2)}, allow_nan=False))
    print("MATCHED_EXIT_DIAGNOSTIC=COMPLETE")


if __name__ == "__main__":
    main()
