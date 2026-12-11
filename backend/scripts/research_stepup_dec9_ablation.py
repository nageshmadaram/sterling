"""December 9 matched-entry exit ablation, on existing frozen minute data.

The primary comparison preserves original two-bar delayed execution.
One-bar boundary opens are separately labelled timing sensitivities,
not executable quotes. No new entry selection or portfolio claim.
"""
import argparse
from collections import Counter
from math import isclose
import json
from pathlib import Path

from scripts.compare_stepup_dec9_options import DAY, bars, fee, replay
from scripts.diagnose_stepup_dec9_exits import geometry
from scripts.stepup_next_exit_ablation import protection, EXIT_MODES


def follow(t, u, o, c, bps, mode):
    entry = t["entry_bar"]
    premium, qty = t["entry_open_proxy"], c["lot_size"]
    direction, stop, target = geometry(u, t["symbol"], entry)
    if t["side"] != ("CE" if direction == "BUY" else "PE"):
        raise ValueError("inconsistent entry side")
    slip = bps / 10000
    if not isclose(premium, o[entry][0] * (1 + slip), abs_tol=1e-8):
        raise ValueError("frozen entry price differs")
    buy_fee = fee(c, "BUY", premium)
    up, pp = protection(mode, direction, u[entry-1][3], stop, target, premium, qty)
    marks = []
    for i in range(entry, 365):
        bid_proxy = o[i][3] * (1-slip)
        net = (bid_proxy-premium)*qty-buy_fee-fee(c, "SELL", bid_proxy)
        marks.append(net)
        up.premium_armed = bool(pp and pp.stage == "TRAILING")
        reason = "time_exit" if i >= 364 else up.observe(u[i][3])
        if not reason and pp:
            reason = pp.observe(net)
        if not reason:
            continue
        def exit_at(j):
            sell = o[j][0] * (1-slip)
            costs = buy_fee + fee(c, "SELL", sell)
            gross = (sell-premium)*qty
            return {"exit_bar": j, "exit_premium": sell, "charges": costs,
                    "gross": gross, "net": gross-costs}
        return {**exit_at(i+2), "symbol": t["symbol"], "side": t["side"],
                "contract": c["key"], "entry_bar": entry, "entry_premium": premium,
                "quantity": qty, "exit_reason": reason, "decision_bar": i,
                "peak_observed_net": max(marks), "worst_observed_net": min(marks),
                "decision_net": net, "boundary_open_proxy": exit_at(i+1),
                "target_extended": up.extended, "underlying_trail_armed": up.stage == "TRAILING",
                "premium_trail_armed": bool(pp and pp.stage == "TRAILING"),
                "final_underlying_stop": up.stop,
                "final_premium_stop": pp.stop_net_inr if pp else None}
    raise ValueError("no observed exit decision")


def summarize(rows):
    net = sum(r["net"] for r in rows)
    profits = sum(max(r["net"], 0) for r in rows)
    losses = sum(max(-r["net"], 0) for r in rows)
    return {"trades": len(rows), "net": round(net, 2),
            "profit_factor": round(profits/losses, 4) if losses else None,
            "wins": sum(r["net"] > 0 for r in rows),
            "losses": sum(r["net"] < 0 for r in rows),
            "target_extensions": sum(r["target_extended"] for r in rows),
            "underlying_trail_armed": sum(r["underlying_trail_armed"] for r in rows),
            "premium_trail_armed": sum(r["premium_trail_armed"] for r in rows),
            "exit_reasons": dict(Counter(r["exit_reason"] for r in rows)),
            "boundary_proxy_net": round(sum(r["boundary_open_proxy"]["net"] for r in rows), 2),
            "boundary_proxy_delta": round(sum(r["boundary_open_proxy"]["net"]-r["net"] for r in rows), 2)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--research", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    report = json.loads((a.research/"report.json").read_text())
    frozen = json.loads((a.research/"frozen-option-history.json").read_text())
    inputs = json.loads(a.inputs.read_text())
    if report["session"] != DAY:
        raise ValueError("wrong frozen session")
    u = {s: bars(inputs[s]["candles"]) for s in report["common_eligible_symbols"]}
    contracts = {(c["symbol"], c["side"]): c for c in frozen["contracts"].values() if c["symbol"] in u}
    o = {c["key"]: bars(frozen["candles"][c["key"]]) for c in contracts.values()}
    result = {"session": DAY, "promotion_eligible": False, "live_execution": False,
              "qualification": "Matched frozen entries; overlapping counterfactual exits not a funded portfolio. "
              "Minute-close proxies, boundary-open timing sensitivity not executable. "
              "Volatility parameters exploratory, not calibrated.", "slippage": {}}
    for bps_s, policies in report["results"].items():
        bps = int(bps_s)
        baseline = policies["confirmed_close"]["ledger"]
        rerun = replay("confirmed_close", u, o, contracts, report["capital_per_policy"], bps)
        if rerun["ledger"] != baseline:
            raise ValueError("frozen entry baseline not reproduced")
        variants = {mode: [] for mode in EXIT_MODES}
        for t in baseline:
            c = contracts[t["symbol"], t["side"]]
            for mode in EXIT_MODES:
                r = follow(t, u[t["symbol"]], o[c["key"]], c, bps, mode)
                if mode == "fixed" and (r["exit_bar"] != t["exit_bar"] or r["exit_reason"] != t["exit_reason"]
                                        or not isclose(r["net"], t["net"], abs_tol=1e-7)):
                    raise ValueError("fixed exit baseline mismatch")
                variants[mode].append(r)
        aggregates = {mode: summarize(rows) for mode, rows in variants.items()}
        for mode, rows in variants.items():
            deltas = [r["net"]-b["net"] for r,b in zip(rows, variants["fixed"])]
            aggregates[mode].update(delta_vs_fixed=round(sum(deltas),2),
                                    improved=sum(d > 1e-7 for d in deltas),
                                    worsened=sum(d < -1e-7 for d in deltas))
        result["slippage"][bps_s] = {"baseline_reproduced": True, "summary": aggregates, "trades": variants}
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(json.dumps({k:v["summary"] for k,v in result["slippage"].items()}, indent=2))
    print("EXIT_ABLATION_COMPLETE", a.output)


if __name__ == "__main__":
    main()
