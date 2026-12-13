#!/usr/bin/env python3
"""Run only a synthetic or explicitly approved digest-pinned historical dataset."""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[3]
MAX_DATASET = 128 * 1024 * 1024
POLICIES = ("baseline", "snapback_intraday_cost_feasible_v1")

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("unsafe research directory")
    return path

def private_read(path, max_bytes):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(src.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or not 0 < info.st_size <= max_bytes):
            raise ValueError("unsafe or oversized research input")
        raw = src.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ValueError("oversized input")
        return raw

def synthetic_dataset():
    start = datetime(2026, 12, 10, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30))).timestamp()
    rows = [[start+i*60, 100, 101, 99, 100, 100] for i in range(375)]
    # Six policy checkpoints force a real batch yield and recovery.
    return {"schema":"sterling-snapback-offline-v1", "source":"SYNTHETIC_TEST",
            "omissions":[], "contracts":[
        {"underlying":"SYNTHETIC", "option_symbol":f"SYNTHETIC26DEC{strike}PE",
         "option_type":"PE", "lot_size":25, "underlying_rows":rows, "option_rows":rows}
        for strike in (100, 110, 120)]}

def approved_dataset(research, digest):
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("invalid dataset digest")
    inputs = private_dir(research/"inputs")
    approval = json.loads(private_read(inputs/(digest+".approval.json"), 4096))
    if approval != {"dataset_sha256":digest, "allow_remote_replay":True,
                    "allow_aggregate_publication":True} or any(
            approval.get(k) is not True for k in ("allow_remote_replay", "allow_aggregate_publication")):
        raise ValueError("explicit local data permission required")
    raw = private_read(inputs/(digest+".json"), MAX_DATASET)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("approved dataset digest mismatch")
    if json.loads(raw).get("source") != "KITE_OBSERVED":
        raise ValueError("real replay requires KITE_OBSERVED classification")
    return raw

def aggregate(report, classification, digest, sha):
    identity = report["identity"]
    if (identity["source_classification"] != classification or
            identity["dataset_sha256"] != digest or identity["source_commit"] != sha or
            report.get("research_only") is not True or report.get("promotion_eligible") is not False or
            report.get("live_trading_authorized") is not False or report.get("portfolio_pnl_inr") is not None):
        raise ValueError("invalid report identity or authorization")
    n = report["contracts"]
    if type(n) is not int or n < 1:
        raise ValueError("invalid contract count")
    rows = report["results"]
    if len(rows) != 2*n or any(r["policy"] not in POLICIES for r in rows):
        raise ValueError("incomplete replay coverage")
    result = {"source_classification":classification, "dataset_sha256":digest,
              "source_commit":sha, "contract_count":n, "omission_count":len(report["omissions"]),
              "research_only":True, "promotion_eligible":False, "live_trading_authorized":False,
              "portfolio_pnl_inr":None, "policies":{}}
    for policy in POLICIES:
        group = [r for r in rows if r["policy"] == policy]
        if len(group) != n or len({r["checkpoint"] for r in group}) != n:
            raise ValueError("incomplete policy coverage")
        for row in group:
            if type(row["complete"]) is not bool or type(row["trade_count"]) is not int or row["trade_count"] < 0:
                raise ValueError("invalid replay metrics")
        closed = [r for r in group if r["complete"]]
        # Do not mix incomplete contract P&L with closed contract P&L.
        amounts = [r["net_pnl_inr"] for r in closed]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in amounts):
            raise ValueError("nonfinite closed-contract result")
        total = math.fsum(amounts)
        if not math.isfinite(total):
            raise ValueError("nonfinite aggregate")
        result["policies"][policy] = {"closed_contracts":len(closed),
            "incomplete_contracts":n-len(closed),
            "closed_contract_trade_count":sum(r["trade_count"] for r in closed),
            "independent_closed_contract_net_sum_inr":total if closed else None}
    return result

def main(action, job_id, requested, research, receipt):
    os.umask(0o077)
    research = private_dir(Path(research))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", job_id):
        raise ValueError("invalid job id")
    if action == "snapback_synthetic" and requested == "-":
        raw = json.dumps(synthetic_dataset(), sort_keys=True, allow_nan=False).encode()
        classification = "SYNTHETIC_TEST"
    elif action == "snapback_replay":
        raw = approved_dataset(research, requested)
        classification = "KITE_OBSERVED"
    else:
        raise ValueError("unsupported replay request")
    digest = hashlib.sha256(raw).hexdigest()
    worker = module("offline_replay", ROOT/"backend/scripts/offline_snapback_replay.py")
    data = json.loads(raw)
    expected = [c["option_symbol"] for c in worker.validate_dataset(data)]
    transport = module("replay_transport", ROOT/"tools/instabox-qa/scripts/run-snapback.py")
    sha = transport.checkout_sha()
    jobs = private_dir(research/"jobs")
    job = private_dir(jobs/job_id)
    output = private_dir(job/"results")
    with tempfile.TemporaryDirectory(dir=job, prefix=".input-") as temp:
        dataset = Path(temp)/"dataset.json"
        dataset.write_bytes(raw)
        del raw, data
        rc = transport.local(dataset, output, True)
        if rc:
            return rc
    archive = output/(sha+"-"+digest)/"checkpoints.tar"
    transport.verify_final_summary(archive, sha, digest, expected)
    summaries = [json.loads(raw) for name,raw in transport.archive_members(archive,sha,digest)
                 if name.endswith("/summary.json")]
    if len(summaries) != 1:
        raise ValueError("expected one verified report")
    result = aggregate(summaries[0], classification, digest, sha)
    result["archive_sha256"] = transport.sha_file(archive)
    Path(receipt).write_text(json.dumps(result, sort_keys=True, allow_nan=False)+"\n")
    print("REPLAY_AGGREGATE_VERIFIED", flush=True)
    return 0

if __name__ == "__main__":
    try:
        if len(sys.argv) != 6:
            raise ValueError("invalid replay arguments")
        sys.exit(main(*sys.argv[1:]))
    except Exception as exc:
        # Only exception type is logged; no inputs, credentials or raw data.
        print("REPLAY_BLOCKED="+type(exc).__name__, file=sys.stderr)
        sys.exit(2)
