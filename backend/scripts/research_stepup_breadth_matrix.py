"""Run frozen StepUp breadth matrix on a completed, local capture.

Every lane has its own capital, quote fills and costs. The matrix is exploratory:
do not select or promote a winner on the same session.
"""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path

from scripts.research_stepup_snapshot_recovery import run, verify_commit, ROOT

GRID = ((50,5),(60,5),(70,5),(80,5),(60,3),(70,3),(80,3),(60,1),(70,1),(80,1))


def plans():
    yield "baseline", {"filter_mode":"baseline"}
    yield "next_watch_top5", {"filter_mode":"next_top5"}
    for mode in ("php_top5","persistent_top5"):
        for threshold, top in GRID:
            yield f"{mode}_{threshold}_{top}", dict(filter_mode=mode, threshold=threshold, top_n=top)
        base = dict(filter_mode=mode, threshold=60, top_n=5)
        for seconds in (60,180,300):
            yield f"{mode}_60_5_p{seconds}", dict(base, persistence_seconds=seconds)
        yield f"{mode}_60_5_premium", dict(base, premium_gate=True)
        yield f"{mode}_60_5_initial", dict(base, exit_mode="initial_only")


def matrix(day, capture, output, capital, commit, allow_unverified_legacy):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise ValueError("offline execution guard required")
    verify_commit(commit)
    if output.exists() or output.is_relative_to(ROOT) or output.is_relative_to(capture):
        raise ValueError("new output directory outside source and capture required")
    output.mkdir(mode=0o700)
    results = {}
    common = None
    for name, config in plans():
        print("MATRIX_LANE="+name, flush=True)
        with (output/f"{name}.log").open("x") as log, redirect_stdout(log):
            report = run(day, capture, output/name, capital, commit,
                         allow_unverified_legacy=allow_unverified_legacy, **config)
        evidence = report["evidence_sha256"]
        if common is not None and common != evidence:
            raise ValueError("matrix input changed across lanes")
        common = evidence
        costs = {}
        for bps, r in report["results"].items():
            m = r["metrics"]
            costs[bps] = {k:m[k] for k in ("closed_trades","unresolved_positions",
                           "complete_net_pnl","net_closed_pnl","gross_closed_pnl",
                           "total_closed_charges","profit_factor","net_expectancy",
                           "win_rate","closed_trade_drawdown")}
            costs[bps].update(breadth_audit=r["breadth_audit"], frame_audit=r["frame_audit"],
                              entry_audit=m["audit"])
        results[name] = {"config": config, "costs": costs}
    result = {"day":day, "capital_per_lane":capital, "source_commit":commit,
              "evidence_sha256":common, "lanes":results, "live_execution":False,
              "promotion_eligible":False, "php_comparison_qualified":False,
              "strike_mode":"FROZEN_ATM_AT_CAPTURE_SELECTION",
              "capture_provenance":report["capture_provenance"],
              "qualification":"Exploratory same-session ablation; no automatic winner selection or dynamic ATM evidence."}
    with (output/"matrix-results.json").open("x") as fh:
        json.dump(result, fh, indent=2, allow_nan=False)
    print("MATRIX_COMPLETE=YES")
    print("REPORT="+str(output/"matrix-results.json"))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--day", required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--capital", type=float, default=20000)
    p.add_argument("--commit", required=True)
    p.add_argument("--allow-unverified-legacy", action="store_true")
    a = p.parse_args()
    matrix(a.day, a.capture.resolve(), a.output.resolve(), a.capital, a.commit, a.allow_unverified_legacy)
