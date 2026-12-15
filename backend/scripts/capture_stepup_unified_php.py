"""Bounded, research-only PHP source evidence for a contemporaneous Unified session.

No broker imports, no quote requests, no orders, no use of reference signals
as trading input. Preserve incomplete captures and stop on access restrictions.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError

from scripts.capture_stepup_reference import capture, IST, clock

from scripts.stepup_research_storage import guard_write, select_new

MAX_BYTES = 128 * 1024**2
RESERVE = 2 * 1024**3


def guard(path, reserve):
    guard_write(path, reserve, 4 * 1024**2)


def run(output, end, reserve):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0" or reserve < RESERVE:
        raise ValueError("read-only research and card reserve required")
    now = datetime.now(IST)
    if end.utcoffset() is None or end.astimezone(IST).date() != now.date() or not 0 < (end-now).total_seconds() <= 8*3600:
        raise ValueError("same-session bounded capture required")
    guard(output, reserve)
    output.mkdir(mode=0o700, exist_ok=False)
    count = complete = 0
    reason = "SCHEDULED_END"
    started = clock()
    try:
        with (output/"snapshots.jsonl").open("x", encoding="utf-8") as log:
            while datetime.now(IST) < end:
                guard(output, reserve)
                used = sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
                if used >= MAX_BYTES - 4*1024**2:
                    reason = "REFERENCE_CAPACITY_REACHED"
                    break
                tick = time.monotonic()
                try:
                    row = capture(output)
                except HTTPError as exc:
                    reason = "HTTP_" + str(exc.code)
                    break
                except (OSError, ValueError, LookupError) as exc:
                    row = {"response_received": clock(), "error": type(exc).__name__}
                guard(output, reserve)
                log.write(json.dumps(row, allow_nan=False) + "\n")
                log.flush()
                count += 1
                complete += row.get("complete") is True
                # A layout change is evidence, not a source of invented signals.
                if row.get("complete") is False:
                    reason = "REFERENCE_LAYOUT_INCOMPLETE"
                    break
                delay = min(15 - (time.monotonic()-tick), (end-datetime.now(IST)).total_seconds())
                if delay > 0:
                    time.sleep(delay)
    except BaseException as exc:
        reason = type(exc).__name__
        raise
    finally:
        guard(output, reserve)
        with (output/"summary.json").open("x", encoding="utf-8") as f:
            json.dump({"started":started, "ended":clock(), "scheduled_end":end.isoformat(),
                       "snapshots":count, "complete_snapshots":complete, "reason":reason,
                       "live_execution":False, "research_only":True,
                       "qualification":"Source observations only; not proof of comparable option fills."}, f)
            f.write("\n")
    print("UNIFIED_PHP_REFERENCE=" + reason, "SNAPSHOTS=" + str(count), flush=True)
    return reason == "SCHEDULED_END" and count > 0 and complete == count


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    destination = p.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--auto-output", type=Path, help="relative new research destination; SD first, root fallback")
    p.add_argument("--end", required=True)
    p.add_argument("--minimum-free-bytes", type=int, required=True)
    p.add_argument("--authorized", action="store_true")
    a = p.parse_args()
    if not a.authorized:
        p.error("authorized reference access required")
    if a.auto_output is not None:
        if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
            p.error("read-only research required")
        a.output = select_new(a.auto_output, expected_bytes=MAX_BYTES, reserve=a.minimum_free_bytes)
        print("UNIFIED_PHP_STORAGE=" + str(a.output), flush=True)
    if not run(a.output, datetime.fromisoformat(a.end), a.minimum_free_bytes):
        raise SystemExit(2)
