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
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(obj, out, allow_nan=False, sort_keys=True)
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


def worker_limit(requested):
    """Conservative admission limit, not a hard memory guarantee."""
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    # Account for remaining memory after loading the dataset in the parent.
    try:
        available = next(int(line.split()[1]) * 1024 for line in
                         Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:"))
        # Honor cgroup v2 limits when visible. Fall back to one worker on
        # unknown host memory, rather than assuming a large machine.
        for line in Path("/proc/self/cgroup").read_text().splitlines():
            if line.startswith("0::"):
                group = Path("/sys/fs/cgroup") / line[3:].lstrip("/")
                while group.is_relative_to(Path("/sys/fs/cgroup")):
                    limit = group / "memory.max"
                    current = group / "memory.current"
                    if limit.is_file() and current.is_file():
                        value = limit.read_text().strip()
                        if value != "max":
                            available = min(available, int(value)-int(current.read_text()))
                    if group == Path("/sys/fs/cgroup"):
                        break
                    group = group.parent
        memory_workers = max(1, (available - 1024**3) // (1024**3))
    except (OSError, ValueError, StopIteration):
        memory_workers = 1
    return max(1, min(requested, cpus, memory_workers, 4))


def compute_checkpoint(contract, policy):
    # Spawned workers must be importable in isolated Python mode.
    sys.path.insert(0, str(ROOT / "backend"))
    import numpy as np
    from app.engines.snapback import Bars, validate
    from app.engines.snapback.intraday import replay_intraday
    cfg = validate({"trading_mode": "scalp", "scalp_timeframe_minutes": 1,
                    "hedge_mode": "none", "auto_execute": False})
    def bars(rows):
        return Bars(*np.asarray(rows, dtype=np.float64).T)
    return replay_intraday(bars(contract["underlying_rows"]), bars(contract["option_rows"]),
        cfg, contract["underlying"], option_type=contract["option_type"],
        lot_size=contract["lot_size"], option_symbol=contract["option_symbol"],
        candidate_policy=policy)


def execute_pending(pending, workers):
    """Parent alone commits results; bounded waves avoid unbounded IPC buffers."""
    if workers == 1:
        for dest, key, contract, policy in pending:
            atomic_json(dest, {"key":key, "result":compute_checkpoint(contract, policy)})
        return
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from multiprocessing import get_context
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        for start in range(0, len(pending), workers):
            wave = pending[start:start+workers]
            tasks = {pool.submit(compute_checkpoint, contract, policy):(dest, key)
                     for dest, key, contract, policy in wave}
            failure = None
            for future in as_completed(tasks):
                dest, key = tasks[future]
                try:
                    result = future.result()
                    atomic_json(dest, {"key":key, "result":result})
                except Exception as exc:
                    failure = exc
            if failure is not None:
                raise RuntimeError("Replay worker failed; completed checkpoints preserved") from failure


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--max-new-checkpoints", type=int, default=0,
                   help="Yield with exit 75 after this many new checkpoints (0 = unlimited)")
    p.add_argument("--workers", type=int, choices=range(1,5), default=1)
    args = p.parse_args()
    if not 0 <= args.max_new_checkpoints <= 400:
        p.error("max-new-checkpoints must be between 0 and 400")
    os.umask(0o077)
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    if args.dataset.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("Dataset exceeds 512 MiB")
    raw = args.dataset.read_bytes()
    data = json.loads(raw)
    contracts = validate_dataset(data)
    sha = source_commit()
    from dataclasses import asdict
    import numpy as np
    from app.engines.snapback import validate
    from app.engines.snapback.challenger import CHALLENGER_ID
    cfg = validate({"trading_mode": "scalp", "scalp_timeframe_minutes": 1,
                    "hedge_mode": "none", "auto_execute": False})
    identity = {"dataset_sha256": digest(raw), "source_commit": sha, "policy": POLICY,
                "config": json.loads(json.dumps(asdict(cfg))), "numpy": np.__version__,
                "python": sys.version, "source_classification": data["source"]}
    job = args.output / digest(json.dumps(identity, sort_keys=True).encode())
    job.mkdir(parents=True, exist_ok=True, mode=0o700)
    # A single writer per job. Interrupted process releases the advisory lock.
    import fcntl
    with (job / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        entries = []
        pending = []
        for i, c in enumerate(contracts):
            for policy in ("baseline", CHALLENGER_ID):
                name = f"{i:04d}-{policy}.json"
                if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
                    raise ValueError("Invalid policy identifier")
                dest = job / name
                key = {"identity": identity, "index": i, "contract": c["option_symbol"], "candidate": policy}
                entries.append((dest, key))
                if dest.exists():
                    saved = json.loads(dest.read_text())
                    if saved.get("key") != key or not isinstance(saved.get("result"), dict):
                        raise ValueError("Checkpoint mismatch")
                else:
                    pending.append((dest, key, c, policy))
        selected = pending[:args.max_new_checkpoints] if args.max_new_checkpoints else pending
        workers = min(worker_limit(args.workers), max(1, len(selected)))
        print(f"REPLAY_WORKERS={workers} NEW_CHECKPOINTS={len(selected)}", flush=True)
        execute_pending(selected, workers)
        if len(selected) < len(pending):
            print(f"CHECKPOINT_BATCH_COMPLETE={len(selected)}", flush=True)
            return 75
        results = []
        for dest, key in entries:
            saved = json.loads(dest.read_text())
            if saved.get("key") != key or not isinstance(saved.get("result"), dict):
                raise ValueError("Checkpoint mismatch")
            result = saved["result"]
            results.append({"checkpoint": dest.name, "contract": key["contract"], "policy": key["candidate"],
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
