#!/usr/bin/env python3
"""Bounded SSH transport for the offline Snapback research worker.

Run only against a dedicated, clean InstaBox checkout at ~/sterling.
The dataset is the only research input transferred; no production env or DB.
"""
from __future__ import annotations
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
REL = "tools/instabox-qa/scripts/run-snapback.py"
MAX_BYTES = 512 * 1024 * 1024
MAX_DATASET = 128 * 1024 * 1024
MAX_MEMBER = 64 * 1024 * 1024
MAX_FILES = 1000
MAX_BATCHES = 100
BATCH_CHECKPOINTS = 4
BATCH_YIELD = 75
POLICIES = r"(?:baseline|snapback_intraday_cost_feasible_v1)"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
MEMBER = re.compile(r"[0-9a-f]{64}/(?:summary|[0-9]{4}-" + POLICIES + r")\.json")
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "LogLevel=QUIET",
       "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=20",
       "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
       "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
       "-o", "ClearAllForwardings=yes", "sterling-instabox"]


def sha_file(path):
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("File exceeds transport limit")
            h.update(chunk)
    return h.hexdigest()


def checkout_sha():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    if git("status", "--porcelain", "--untracked-files=all", "--",
           "backend/app", "backend/scripts/offline_snapback_replay.py", REL):
        raise ValueError("Research source is dirty")
    sha = git("rev-parse", "HEAD")
    if not SHA.fullmatch(sha):
        raise ValueError("Invalid checkout SHA")
    return sha


def check_id(sha, digest):
    if not SHA.fullmatch(sha) or not DIGEST.fullmatch(digest):
        raise ValueError("Invalid transport identity")


def state_dir():
    return Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "sterling/instabox/research"


@contextlib.contextmanager
def lock_job(job):
    job.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (job / ".transport.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def bounded_copy(src, dst, limit=MAX_BYTES):
    n = 0
    while chunk := src.read(1024 * 1024):
        n += len(chunk)
        if n > limit:
            raise ValueError("Stream exceeds transfer limit")
        dst.write(chunk)
    return n


def receive_dataset(job, expected):
    path = job / "dataset.json"
    fd, name = tempfile.mkstemp(dir=job, prefix=".input-")
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            bounded_copy(sys.stdin.buffer, out, MAX_DATASET)
            out.flush()
            os.fsync(out.fileno())
        if sha_file(temp) != expected:
            raise ValueError("Dataset checksum mismatch")
        if path.exists() and sha_file(path) != expected:
            raise ValueError("Stored dataset mismatch")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def validate_member(name, raw, sha, digest):
    if not MEMBER.fullmatch(name):
        raise ValueError("Unexpected checkpoint archive member")
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("Malformed result")
    identity = obj.get("identity") if name.endswith("/summary.json") else obj.get("key", {}).get("identity")
    if not isinstance(identity, dict) or identity.get("source_commit") != sha or identity.get("dataset_sha256") != digest:
        raise ValueError("Checkpoint identity mismatch")
    folder = name.split("/")[0]
    expected = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    if expected != folder:
        raise ValueError("Checkpoint directory identity mismatch")
    if not name.endswith("/summary.json"):
        key = obj["key"]
        if not isinstance(obj.get("result"), dict) or type(key.get("index")) is not int:
            raise ValueError("Invalid checkpoint content")
        if name.split("/")[1] != f"{key['index']:04d}-{key.get('candidate')}.json":
            raise ValueError("Checkpoint filename mismatch")
    elif obj.get("promotion_eligible") is not False or obj.get("live_trading_authorized") is not False:
        raise ValueError("Unexpected authorization in summary")


def archive_members(path, sha, digest):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Archive exceeds transport limit")
    seen = set()
    total = 0
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            if (not member.isfile() or not MEMBER.fullmatch(member.name)
                    or member.name in seen or not 0 < member.size <= MAX_MEMBER):
                raise ValueError("Unsafe or duplicate checkpoint archive member")
            seen.add(member.name)
            total += member.size
            if len(seen) > MAX_FILES or total > MAX_BYTES:
                raise ValueError("Archive exceeds member budget")
            with archive.extractfile(member) as source:
                raw = source.read()
            validate_member(member.name, raw, sha, digest)
            yield member.name, raw


def restore_archive(path, results, sha, digest):
    # Validate the entire archive before restoring any immutable checkpoints.
    for _ in archive_members(path, sha, digest):
        pass
    for name, raw in archive_members(path, sha, digest):
        if name.endswith("/summary.json"):
            continue  # summaries are regenerated by the worker
        dest = results.joinpath(*PurePosixPath(name).parts)
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if dest.exists():
            if dest.read_bytes() != raw:
                raise ValueError("Conflicting checkpoint; refusing overwrite")
            continue
        fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".restore-")
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            os.link(tmp, dest)
        finally:
            os.unlink(tmp)


def emit_archive(results, sha, digest):
    files = []
    size = 0
    for folder in sorted(results.glob("*")):
        if not folder.is_dir() or folder.is_symlink() or not DIGEST.fullmatch(folder.name):
            continue
        for path in sorted(folder.glob("*.json")):
            name = folder.name + "/" + path.name
            if not MEMBER.fullmatch(name) or path.is_symlink() or not path.is_file():
                raise ValueError("Unexpected result file")
            raw = path.read_bytes()
            validate_member(name, raw, sha, digest)
            size += len(raw)
            if len(raw) > MAX_MEMBER or size > MAX_BYTES - 2 * 1024 * 1024:
                raise ValueError("Result archive exceeds transfer limit")
            files.append((name, raw))
            if len(files) > MAX_FILES:
                raise ValueError("Too many result files")
    # Emit exact validated bytes, avoiding a time-of-check/time-of-use race.
    import io
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
        for name, raw in files:
            member = tarfile.TarInfo(name)
            member.size = len(raw)
            member.mode = 0o600
            archive.addfile(member, io.BytesIO(raw))


def remote(action, sha, digest):
    check_id(sha, digest)
    if checkout_sha() != sha:
        raise ValueError("Remote checkout differs from submitted commit")
    job = state_dir() / (sha + "-" + digest)
    results = job / "results"
    with lock_job(job):
        if action == "upload":
            receive_dataset(job, digest)
        elif action == "restore":
            with tempfile.TemporaryDirectory(dir=job) as temp:
                path = Path(temp) / "checkpoints.tar"
                with path.open("wb") as out:
                    bounded_copy(sys.stdin.buffer, out)
                restore_archive(path, results, sha, digest)
        elif action == "download":
            emit_archive(results, sha, digest)
        elif action == "run":
            dataset = job / "dataset.json"
            if sha_file(dataset) != digest:
                raise ValueError("Missing or mismatched dataset")
            python = ROOT / "backend/.venv/bin/python"
            if not python.is_file():
                raise ValueError("Dedicated backend/.venv is not provisioned")
            # No inherited broker/production environment. Up to four bounded
            # processes within one job; cap BLAS thread fan-out.
            env = {"PATH": "/usr/bin:/bin", "HOME": str(job), "LANG": "C.UTF-8",
                   "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
                   "MKL_NUM_THREADS": "1", "STERLING_LIVE_EXECUTION": "0"}
            # Instance-wide lock, not only a per-job lock; no oversubscription.
            with (state_dir() / '.compute.lock').open('a') as compute:
                fcntl.flock(compute, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return subprocess.call(["timeout", "--kill-after=15s", "10m", str(python),
                "-I", str(ROOT / "backend/scripts/offline_snapback_replay.py"),
                    str(dataset), str(results), "--max-new-checkpoints", str(BATCH_CHECKPOINTS),
                    "--workers", "4"], cwd=job, env=env)
        else:
            raise ValueError("Unsupported remote action")
    return 0


def ssh_action(action, sha, digest, **kwargs):
    check_id(sha, digest)
    command = ('cd "$HOME/sterling" && test "$(git rev-parse HEAD)" = ' + sha
               + ' && python3 -I ' + REL + ' --remote ' + action + ' ' + sha + ' ' + digest)
    # No shell interpolation of credentials, filenames or dataset contents.
    return subprocess.run(SSH + [command], check=False, **kwargs).returncode


def local(dataset, output, allow_transfer):
    if not allow_transfer:
        raise ValueError("Explicit --allow-market-data-transfer is required")
    # Reject unrelated files, unexpected credential fields and malformed candles
    # before any network request. The remote worker validates again.
    import importlib.util
    if dataset.stat().st_size > MAX_DATASET:
        raise ValueError('Dataset exceeds 128 MiB transport limit')
    spec = importlib.util.spec_from_file_location('offline_snapback_replay', ROOT / 'backend/scripts/offline_snapback_replay.py')
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    raw = dataset.read_bytes()
    expected_contracts = worker.validate_dataset(json.loads(raw))
    expected_symbols = [contract["option_symbol"] for contract in expected_contracts]
    del expected_contracts
    sha, digest = checkout_sha(), hashlib.sha256(raw).hexdigest()
    job = output / (sha + "-" + digest)
    with lock_job(job):
        archive = job / "checkpoints.tar"
        # Send the same bytes that were validated; never reopen a mutable input.
        if ssh_action("upload", sha, digest, input=raw, timeout=300):
            raise RuntimeError("Dataset upload failed")
        del raw
        if archive.exists():
            for _ in archive_members(archive, sha, digest):
                pass
            with archive.open("rb") as source:
                if ssh_action("restore", sha, digest, stdin=source, timeout=300):
                    raise RuntimeError("Checkpoint restore failed")
        log = job / "execution.log"
        for batch in range(1, MAX_BATCHES + 1):
            print(f"Remote research batch {batch}/{MAX_BATCHES}", flush=True)
            run_rc = 1
            try:
                with log.open("ab") as out:
                    run_rc = ssh_action("run", sha, digest, stdout=out, stderr=out, timeout=12 * 60)
            finally:
                old, new = sync_checkpoints(job, sha, digest)
            if run_rc == BATCH_YIELD:
                old_count = sum(not n.endswith("/summary.json") for n in old)
                new_count = sum(not n.endswith("/summary.json") for n in new)
                if new_count <= old_count:
                    raise RuntimeError("Batch yielded without new durable checkpoints")
                continue
            if run_rc == 0:
                verify_final_summary(job / "checkpoints.tar", sha, digest, expected_symbols)
            print("Checkpoint archive:", archive)
            print("Execution log:", log)
            return run_rc
        print("Batch budget reached; rerun to resume from synchronized checkpoints.")
        return BATCH_YIELD


def sync_checkpoints(job, sha, digest):
    archive = job / "checkpoints.tar"
    fd, name = tempfile.mkstemp(dir=job, prefix=".download-")
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            dl = ssh_action("download", sha, digest, stdout=out, timeout=300)
            out.flush()
            os.fsync(out.fileno())
        if dl:
            raise RuntimeError("Checkpoint retrieval failed; prior local archive retained")
        new = {n: hashlib.sha256(r).hexdigest() for n, r in archive_members(temp, sha, digest)}
        old = {n: hashlib.sha256(r).hexdigest() for n, r in archive_members(archive, sha, digest)} if archive.exists() else {}
        if any(new.get(n) != h for n, h in old.items() if not n.endswith("/summary.json")):
            raise RuntimeError("Remote checkpoint regression; prior archive retained")
        if not new:
            raise RuntimeError("No remote checkpoint evidence")
        os.replace(temp, archive)
        return old, new
    finally:
        temp.unlink(missing_ok=True)


def verify_final_summary(archive, sha, digest, expected_symbols=None):
    checkpoints = {}
    summaries = []
    for name, raw in archive_members(archive, sha, digest):
        obj = json.loads(raw)
        if name.endswith("/summary.json"):
            summaries.append((name, obj))
        else:
            checkpoints[name] = obj
    if len(summaries) != 1:
        raise RuntimeError("Expected exactly one final summary")
    name, report = summaries[0]
    folder = name.split("/")[0]
    rows = report.get("results")
    count = report.get("contracts")
    if type(count) is not int or count < 1 or not isinstance(rows, list) or len(rows) != 2 * count:
        raise RuntimeError("Incomplete final summary")
    if expected_symbols is not None and count != len(expected_symbols):
        raise RuntimeError("Summary contract count differs from submitted dataset")
    expected = {f"{folder}/{i:04d}-{policy}.json" for i in range(count)
                for policy in ("baseline", "snapback_intraday_cost_feasible_v1")}
    if set(checkpoints) != expected:
        raise RuntimeError("Summary checkpoint coverage mismatch")
    seen = set()
    for row in rows:
        key = folder + "/" + row["checkpoint"]
        if key not in expected or key in seen:
            raise RuntimeError("Unexpected or duplicate summary checkpoint")
        seen.add(key)
        cp = checkpoints[key]
        result = cp["result"]
        if expected_symbols is not None and cp["key"]["contract"] != expected_symbols[cp["key"]["index"]]:
            raise RuntimeError("Checkpoint contract differs from submitted dataset")
        if (row["policy"] != cp["key"]["candidate"] or row["contract"] != cp["key"]["contract"]
                or any(row[k] != result[k] for k in ("complete", "trade_count", "net_pnl_inr"))):
            raise RuntimeError("Summary does not match durable checkpoint")
    if report.get("research_only") is not True or report.get("portfolio_pnl_inr") is not None:
        raise RuntimeError("Invalid research summary flags")



def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--remote", choices=("upload", "restore", "download", "run"))
    p.add_argument("--allow-market-data-transfer", action="store_true")
    p.add_argument("first")
    p.add_argument("second")
    a = p.parse_args()
    if a.remote:
        return remote(a.remote, a.first, a.second)
    return local(Path(a.first).resolve(), Path(a.second).resolve(), a.allow_market_data_transfer)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print("BLOCKED:", exc, file=sys.stderr)
        sys.exit(2)
