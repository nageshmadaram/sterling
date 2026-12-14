"""Offline Snapback contract replay; no broker or runtime-env bootstrap.

Dataset is explicit, portable, and research-only. Contract checkpoints are
bound to exact input bytes, source commit and policy version. No aggregate
portfolio performance or promotion is inferred from independent contracts.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "sterling-snapback-offline-v1"
IST = timezone(timedelta(hours=5, minutes=30))
POLICY = "scalp-baseline-challenger-v1"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def atomic_json(path, obj):
    from app.core.storage_capacity import require_capacity
    encoded = json.dumps(obj, allow_nan=False, sort_keys=True)
    require_capacity(((path.parent, 2 * len(encoded.encode("utf-8")) + 1024**2),))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "w") as out:
            out.write(encoded)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def validate_rows(rows):
    if not isinstance(rows, list) or not rows or len(rows) > 375 * 366:
        raise ValueError("Invalid tape length")
    days = {}
    last = None
    for row in rows:
        if not isinstance(row, list) or len(row) != 6 or any(
            type(x) not in (int, float) or not math.isfinite(x) for x in row
        ):
            raise ValueError("Expected six finite numeric OHLCV fields")
        t, op, hi, lo, cl, vol = row
        if (last is not None and t <= last) or min(op, hi, lo, cl) <= 0 or hi < max(op, cl, lo) or lo > min(op, cl) or vol < 0:
            raise ValueError("Invalid OHLCV or duplicate/out-of-order candle")
        d = datetime.fromtimestamp(t, IST)
        if d.second or d.microsecond or not 555 <= d.hour * 60 + d.minute < 930:
            raise ValueError("Not an aligned NSE minute candle")
        days.setdefault(d.date(), []).append(d.hour * 60 + d.minute)
        last = t
    if any(minutes != list(range(555, 930)) for minutes in days.values()):
        raise ValueError("Incomplete full minute session")
    return [row[0] for row in rows]


def validate_dataset(data):
    if not isinstance(data, dict) or set(data) != {"schema", "source", "contracts", "omissions"} or data["schema"] != SCHEMA:
        raise ValueError("Unsupported dataset envelope")
    if data["source"] not in ("KITE_OBSERVED", "SYNTHETIC_TEST"):
        raise ValueError("Explicit source classification required")
    if not isinstance(data["omissions"], list) or any(type(x) is not str for x in data["omissions"]):
        raise ValueError("Invalid omission ledger")
    contracts = data["contracts"]
    if not isinstance(contracts, list) or not 1 <= len(contracts) <= 200:
        raise ValueError("Invalid contract count")
    ids = set()
    for c in contracts:
        if not isinstance(c, dict) or set(c) != {"underlying", "option_symbol", "option_type", "lot_size", "underlying_rows", "option_rows"}:
            raise ValueError("Invalid contract fields")
        for key in ("underlying", "option_symbol"):
            if not isinstance(c[key], str) or not re.fullmatch(r"[A-Z0-9&._-]{1,80}", c[key]):
                raise ValueError("Invalid symbol")
        if c["option_type"] not in ("CE", "PE") or type(c["lot_size"]) is not int or not 1 <= c["lot_size"] <= 100000:
            raise ValueError("Invalid contract metadata")
        if not c["option_symbol"].endswith(c["option_type"]):
            raise ValueError("Contract side mismatch")
        key = (c["underlying"], c["option_symbol"])
        if key in ids:
            raise ValueError("Duplicate contract")
        ids.add(key)
        if validate_rows(c["underlying_rows"]) != validate_rows(c["option_rows"]):
            raise ValueError("Unsynchronized tapes")
    return contracts


def source_commit():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    if git("status", "--porcelain", "--untracked-files=all", "--", "backend/app", "backend/scripts/offline_snapback_replay.py"):
        raise ValueError("Replay source is dirty")
    sha = git("rev-parse", "HEAD")
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Invalid commit")
    return sha


def research_config(path=None):
    """Explicit offline scenario; never reads or changes broker/live settings."""
    from app.engines.snapback import validate
    values = {}
    if path is not None:
        if path.stat().st_size > 64 * 1024:
            raise ValueError("Research configuration exceeds 64 KiB")
        values = json.loads(path.read_text())
        allowed = {"capital_inr", "scalp_risk_pct", "scalp_round_trip_cost_points",
                   "scalp_fixed_cost_inr", "scalp_target_points", "scalp_stop_points",
                   "scalp_trail_points", "scalp_lock_points", "lots", "max_lots"}
        if not isinstance(values, dict) or set(values) - allowed:
            raise ValueError("Only explicit offline risk, quantity and cost settings are allowed")
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in values.values()):
            raise ValueError("Finite numeric research settings required")
    return validate({**values, "trading_mode": "scalp", "scalp_timeframe_minutes": 1,
                     "hedge_mode": "none", "auto_execute": False, "sizing_mode": "LOTS"})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--research-config", type=Path,
                   help="Explicit offline capital/risk/cost/quantity JSON; never broker account configuration")
    p.add_argument("--max-new-checkpoints", type=int, default=0,
                   help="Yield with exit 75 after this many new checkpoints (0 = unlimited)")
    args = p.parse_args()
    if not 0 <= args.max_new_checkpoints <= 400:
        p.error("max-new-checkpoints must be between 0 and 400")
    os.umask(0o077)
    if args.dataset.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("Dataset exceeds 512 MiB")
    raw = args.dataset.read_bytes()
    data = json.loads(raw)
    contracts = validate_dataset(data)
    from app.core.storage_capacity import require_capacity
    require_capacity(((args.output, max(64 * 1024**2, 2 * len(raw))),))
    sha = source_commit()
    from dataclasses import asdict
    import numpy as np
    from app.engines.snapback import Bars
    from app.engines.snapback.challenger import CHALLENGER_ID
    from app.engines.snapback.intraday import replay_intraday
    cfg = research_config(args.research_config)
    identity = {"dataset_sha256": digest(raw), "source_commit": sha, "policy": POLICY,
                "config": json.loads(json.dumps(asdict(cfg))), "numpy": np.__version__,
                "python": sys.version, "source_classification": data["source"]}
    job = args.output / digest(json.dumps(identity, sort_keys=True).encode())
    job.mkdir(parents=True, exist_ok=True, mode=0o700)
    # A single writer per job. Interrupted process releases the advisory lock.
    import fcntl
    with (job / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        results = []
        created = 0
        def bars(rows):
            return Bars(*np.asarray(rows, dtype=np.float64).T)
        for i, c in enumerate(contracts):
            for policy in ("baseline", CHALLENGER_ID):
                name = f"{i:04d}-{policy}.json"
                if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
                    raise ValueError("Invalid policy identifier")
                dest = job / name
                key = {"identity": identity, "index": i, "contract": c["option_symbol"], "candidate": policy}
                if dest.exists():
                    saved = json.loads(dest.read_text())
                    if saved.get("key") != key or not isinstance(saved.get("result"), dict):
                        raise ValueError("Checkpoint mismatch")
                    result = saved["result"]
                else:
                    require_capacity(((job, 64 * 1024**2),))
                    if args.max_new_checkpoints and created >= args.max_new_checkpoints:
                        print(f"CHECKPOINT_BATCH_COMPLETE={created}", flush=True)
                        return 75
                    result = replay_intraday(bars(c["underlying_rows"]), bars(c["option_rows"]),
                        cfg, c["underlying"], option_type=c["option_type"], lot_size=c["lot_size"],
                        option_symbol=c["option_symbol"], candidate_policy=policy)
                    atomic_json(dest, {"key": key, "result": result})
                    created += 1
                results.append({"checkpoint": name, "contract": c["option_symbol"], "policy": policy,
                    "complete": result["complete"], "trade_count": result["trade_count"],
                    "net_pnl_inr": result["net_pnl_inr"]})
        report = {"identity": identity, "contracts": len(contracts), "omissions": data["omissions"],
                  "all_contract_replays_closed": all(r["complete"] for r in results),
                  "results": results, "research_only": True, "promotion_eligible": False,
                  "live_trading_authorized": False, "portfolio_pnl_inr": None}
        atomic_json(job / "summary.json", report)
        print(job / "summary.json")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "backend"))
    sys.exit(main())
