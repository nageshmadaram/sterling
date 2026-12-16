"""Bounded, research-only PHP source evidence for a contemporaneous Unified session.

No broker imports, no quote requests, no orders, no use of reference signals
as trading input. Preserve incomplete captures and stop on access restrictions.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError

from scripts.capture_stepup_reference import capture, IST, clock

MAX_BYTES = 128 * 1024**2
RESERVE = 2 * 1024**3


def guard(path, reserve):
    card = Path(os.environ["STERLING_CARD"])
    if not card.is_mount() or path.resolve() != path or not path.is_relative_to(card):
        raise ValueError("verified card required")
    parent = path
    while not parent.exists():
        parent = parent.parent
    if (parent.stat().st_dev != card.stat().st_dev
            or subprocess.check_output(["findmnt", "-rn", "-o", "TARGET", "-T", str(parent)],
                                       text=True).strip() != str(card)):
        raise ValueError("card mount mismatch")
    if shutil.disk_usage(parent).free < reserve + 4 * 1024**2:
        raise ValueError("card reserve reached")


def run(output, end, reserve, max_incomplete_streak=1, allow_partial_symbols=False):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0" or reserve < RESERVE:
        raise ValueError("read-only research and card reserve required")
    if not 1 <= max_incomplete_streak <= 20:
        raise ValueError("bounded incomplete-page retry required")
    now = datetime.now(IST)
    if end.utcoffset() is None or end.astimezone(IST).date() != now.date() or not 0 < (end-now).total_seconds() <= 8*3600:
        raise ValueError("same-session bounded capture required")
    guard(output, reserve)
    output.mkdir(mode=0o700, exist_ok=False)
    count = complete = streak = 0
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
                if row.get("complete") is False and not (allow_partial_symbols and row.get("layout_readable") is True):
                    streak += 1
                    if streak >= max_incomplete_streak:
                        reason = "REFERENCE_LAYOUT_INCOMPLETE"
                        break
                else:
                    streak = 0
                delay = min(15 - (time.monotonic()-tick), (end-datetime.now(IST)).total_seconds())
                if delay > 0:
                    time.sleep(delay)
    except BaseException as exc:
        reason = type(exc).__name__
        raise
    finally:
        # Failure metadata is tiny and may use the protected reserve; never
        # demand market-data headroom merely to record why capture stopped.
        guard(output, 0)
        with (output/"summary.json").open("x", encoding="utf-8") as f:
            json.dump({"started":started, "ended":clock(), "scheduled_end":end.isoformat(),
                       "snapshots":count, "complete_snapshots":complete, "allow_partial_symbols":allow_partial_symbols, "reason":reason,
                       "live_execution":False, "research_only":True,
                       "qualification":"Source observations only; not proof of comparable option fills."}, f)
            f.write("\n")
    print("UNIFIED_PHP_REFERENCE=" + reason, "SNAPSHOTS=" + str(count), flush=True)
    return reason == "SCHEDULED_END" and count > 0 and complete == count


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--minimum-free-bytes", type=int, required=True)
    p.add_argument("--allow-partial-symbols", action="store_true", help="Retain readable dynamic pages without claiming full symbol coverage")
    p.add_argument("--authorized", action="store_true")
    p.add_argument("--max-incomplete-streak", type=int, choices=range(1, 21), default=1)
    a = p.parse_args()
    if not a.authorized:
        p.error("authorized reference access required")
    if not run(a.output, datetime.fromisoformat(a.end), a.minimum_free_bytes, a.max_incomplete_streak, a.allow_partial_symbols):
        raise SystemExit(2)
