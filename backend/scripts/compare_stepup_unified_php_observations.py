"""Descriptive overlap of original Unified qualifications and observed PHP rows.

This is not the legacy paper comparator. The independent PHP page is not a
broker feed, and its observation clock is not a fill clock. Do not infer a
profitability difference from directional agreement or unavailable contracts.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from datetime import date, datetime, time
import hashlib
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.stepup_unified_reconstructed_history import validate
from scripts.capture_stepup_unified_php import guard, RESERVE, MAX_BYTES
from scripts.stepup_research_storage import validate as validate_storage
from scripts.capture_stepup_reference import SYMBOLS
from scripts.evaluate_stepup_standalone import ReferenceBook

IST = ZoneInfo("Asia/Kolkata")
ALIASES = {"NIFTY 50":"NIFTY", "NIFTY BANK":"BANKNIFTY", "BSE SENSEX":"SENSEX"}


def stamp(raw):
    dt = datetime.fromisoformat(raw)
    if dt.utcoffset() is None:
        raise ValueError("timezone-aware observation required")
    return dt.astimezone(IST)


def compare(doc, snapshots, summary):
    day = doc["session_date"]
    validate(doc, day, doc["scope"])
    if summary.get("live_execution") is not False or summary.get("research_only") is not True:
        raise ValueError("research-only PHP reference required")
    times, data = [], []
    for row in snapshots:
        received = stamp(row["response_received"])
        if received.date().isoformat()!=day or (times and received<times[-1]):
            raise ValueError("reference clock/day mismatch")
        times.append(received)
        data.append(row)
    if len(data)!=summary["snapshots"] or sum(r.get("complete") is True for r in data)!=summary["complete_snapshots"]:
        raise ValueError("reference counts do not reconcile")
    counts = Counter()
    by_side = {"CE":Counter(), "PE":Counter()}
    reference=ReferenceBook(date.fromisoformat(day))
    cursor=0
    for q in sorted(doc["rows"], key=lambda q:stamp(q["qualified_at"])):
        if q["mode"]!="unified":
            continue
        symbol = ALIASES.get(q["symbol"], q["symbol"])
        side = q["watch_side"]
        at = stamp(q["qualified_at"])
        while cursor<len(data) and times[cursor]<=at:
            if data[cursor].get("complete") is True:
                reference.observe(data[cursor])
            else:
                reference.latest.clear()
            cursor+=1
        counts["unified_qualifications"] += 1
        by_side[side]["unified_qualifications"] += 1
        if symbol not in SYMBOLS or not q["key"].startswith("BSE:" if symbol=="SENSEX" else "NSE:"):
            key = "outside_php_universe"
        else:
            i = bisect_right(times, at)-1
            if i < 0 or (at-times[i]).total_seconds()>30:
                key = "no_causal_fresh_reference"
            elif data[i].get("complete") is not True:
                key = "incomplete_reference"
            else:
                php=reference.rows({symbol:{"ltp":q["ltp"],"data_eligible":True}},at)[symbol]
                direction=php.get("direction")
                if symbol not in reference.baseline:
                    key="reference_preopen_baseline_missing"
                elif php.get("data_eligible") is not True or direction not in ("BUY","SELL"):
                    key="no_valid_observed_php_transition"
                else:
                    key="direction_agrees" if side==("CE" if direction=="BUY" else "PE") else "direction_differs"
        counts[key] += 1
        by_side[side][key] += 1
    return {"schema":"stepup-unified-php-observation-overlap-v1",
            "session_date":day, "source_commit":doc["source_commit"],
            "reference_snapshots":len(data), "reference_complete_snapshots":summary["complete_snapshots"],
            "reference_end_reason":summary["reason"], "max_reference_age_seconds":30,
            "counts":dict(counts), "by_side":{k:dict(v) for k,v in by_side.items()},
            "unified_capture_issues":doc["capture_issues"],
            "profitability_comparison":None, "profitability_verified":False,
            "promotion_eligible":False, "live_execution":False,
            "qualification":"Causal valid-transition overlap on common PHP reference instruments only; no matched PHP paper lifecycle or comparable net P&L established."}


def read_bounded(path, max_bytes):
    with path.open("rb") as f:
        raw=f.read(max_bytes+1)
    if len(raw)>max_bytes:
        raise ValueError("oversized input")
    return raw


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history",type=Path,required=True)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--minimum-free-bytes",type=int,required=True)
    a=p.parse_args()
    if a.minimum_free_bytes<RESERVE:
        raise ValueError("card reserve required")
    for path in (a.history,a.reference):
        validate_storage(path, exists=True)
    guard(a.output,a.minimum_free_bytes)
    raw=read_bounded(a.history,4*1024**2)
    refs=read_bounded(a.reference/"snapshots.jsonl",MAX_BYTES)
    summary_raw=read_bounded(a.reference/"summary.json",65536)
    if refs and not refs.endswith(b"\n"):
        raise ValueError("incomplete reference line")
    result=compare(json.loads(raw),[json.loads(line) for line in refs.splitlines()],json.loads(summary_raw))
    result["history_sha256"]=hashlib.sha256(raw).hexdigest()
    result["reference_sha256"]=hashlib.sha256(refs).hexdigest()
    result["reference_summary_sha256"]=hashlib.sha256(summary_raw).hexdigest()
    guard(a.output,a.minimum_free_bytes)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,sort_keys=True,allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    print("UNIFIED_PHP_OVERLAP=COMPLETE PROFITABILITY_VERIFIED=FALSE",flush=True)


if __name__=="__main__":
    main()
