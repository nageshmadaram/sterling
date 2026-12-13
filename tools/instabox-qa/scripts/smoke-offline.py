#!/usr/bin/env python3
"""Synthetic-only integration smoke; no market data or broker connections."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / "backend/scripts/offline_snapback_replay.py"


def checked(*args):
    subprocess.run([sys.executable, "-I", *map(str, args)], check=True)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    checked("-m", "unittest", "discover", "-s", ROOT / "backend/tests", "-p", "test_offline_snapback_dataset.py")
    checked("-m", "unittest", "discover", "-s", ROOT / "tools/instabox-qa/tests", "-p", "test_transport.py")
    start = datetime(2026, 12, 10, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30))).timestamp()
    rows = [[start + i * 60, 100, 101, 99, 100, 100] for i in range(375)]
    data = {"schema": "sterling-snapback-offline-v1", "source": "SYNTHETIC_TEST", "omissions": [],
            "contracts": [{"underlying": "SYNTHETIC", "option_symbol": "SYNTHETIC26DEC100PE",
                           "option_type": "PE", "lot_size": 25,
                           "underlying_rows": rows, "option_rows": rows}]}
    with tempfile.TemporaryDirectory(prefix="sterling-instabox-smoke-") as temp:
        path = Path(temp)
        dataset = path / "dataset.json"
        dataset.write_text(json.dumps(data, allow_nan=False))
        out = path / "results"
        first = subprocess.run([sys.executable, "-I", str(WORKER), str(dataset),
                                str(out), "--max-new-checkpoints", "1"], check=False)
        require(first.returncode == 75, "Expected a resumable batch yield")
        partial = list(out.glob("*/*.json"))
        require(len(partial) == 1 and partial[0].name == "0000-baseline.json",
                "Batch must save exactly one checkpoint and no summary")
        before_partial = (hashlib.sha256(partial[0].read_bytes()).hexdigest(), partial[0].stat().st_mtime_ns)
        checked(WORKER, dataset, out, "--max-new-checkpoints", "1")
        require(before_partial == (hashlib.sha256(partial[0].read_bytes()).hexdigest(), partial[0].stat().st_mtime_ns),
                "Batch resume overwrote completed checkpoint")
        summaries = list(out.glob("*/summary.json"))
        require(len(summaries) == 1, "Expected one research summary")
        report = json.loads(summaries[0].read_text())
        require(report["research_only"] is True and report["promotion_eligible"] is False
                and report["live_trading_authorized"] is False, "Unsafe report flags")
        require(report["identity"]["dataset_sha256"] == hashlib.sha256(dataset.read_bytes()).hexdigest(), "Dataset identity mismatch")
        require(report["identity"]["source_classification"] == "SYNTHETIC_TEST", "Incorrect data classification")
        require(report["all_contract_replays_closed"] is True and report["contracts"] == 1, "Incomplete smoke replay")
        require({r["policy"] for r in report["results"]} == {"baseline", "snapback_intraday_cost_feasible_v1"}
                and len(report["results"]) == 2, "Expected both research policies")
        files = [p for p in summaries[0].parent.glob("*.json") if p.name != "summary.json"]
        require(len(files) == 2, "Expected two immutable checkpoints")
        before = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in files}
        checked(WORKER, dataset, out)
        after = {p: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in files}
        require(before == after, "Checkpoint recovery rewrote completed work")
        # Run independent sequential and parallel replays against identical
        # non-flat deterministic input. Compare every checkpoint and summary.
        varied = [[r[0], 100+(i%31)/10, 101+(i%31)/10,
                   99+(i%31)/10, 100.2+(i%31)/10, 100+i]
                  for i,r in enumerate(rows)]
        data["contracts"] = [
            dict(data["contracts"][0], option_symbol=f"SYNTHETIC26DEC{k}PE",
                 underlying_rows=varied, option_rows=varied)
            for k in (100,110,120)]
        dataset.write_text(json.dumps(data, allow_nan=False))
        serial = path / "serial"
        parallel = path / "parallel"
        checked(WORKER, dataset, serial, "--workers", "1")
        first = subprocess.run([sys.executable, "-I", str(WORKER), str(dataset),
                                str(parallel), "--workers", "4", "--max-new-checkpoints", "4"],
                                capture_output=True, text=True)
        print(first.stdout, end="")
        require(first.returncode == 75, "Parallel batch did not yield")
        # CI must exercise actual multi-process computation, not just a fallback.
        import re
        match = re.search(r"REPLAY_WORKERS=(\d+)", first.stdout)
        require(match is not None, "Missing worker count")
        if __import__("os").environ.get("STERLING_REQUIRE_PARALLEL_SMOKE") == "1":
            require(int(match.group(1)) >= 2, "CI did not exercise parallel computation")
        partial = {p: (p.read_bytes(),p.stat().st_mtime_ns) for p in parallel.glob("*/*.json")}
        require(len(partial) == 4, "Parallel batch checkpoint count mismatch")
        checked(WORKER, dataset, parallel, "--workers", "4", "--max-new-checkpoints", "4")
        require(all((p.read_bytes(),p.stat().st_mtime_ns)==old for p,old in partial.items()),
                "Parallel recovery rewrote completed checkpoints")
        def outputs(folder):
            return {str(p.relative_to(folder)):json.loads(p.read_text()) for p in folder.glob("*/*.json")}
        require(outputs(serial) == outputs(parallel), "Parallel results differ from sequential reference")
        print("PARALLEL_SEQUENTIAL_PARITY=PASS")
    print("OFFLINE_SYNTHETIC_SMOKE=PASS; profitability and live trading remain unverified")


if __name__ == "__main__":
    main()
