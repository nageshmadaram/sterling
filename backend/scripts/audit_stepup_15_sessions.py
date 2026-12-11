"""Read-only inventory for the 15-session StepUp research window.

Counts evidence; does NOT certify completeness, run policies, or access broker.
No credentials or account identifiers in report. No production imports.
"""
import argparse
import json
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
HOLIDAYS = {date(2026, 11, 24)}
END = date(2026, 12, 11)
NAMES = {"paired.jsonl", "option-universe.json", "capture-summary.json"}
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}

def sessions():
    d, out = END, []
    while len(out) < 15:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return list(reversed(out))

def stamp(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError("missing timezone")
    return t.astimezone(IST)

def load(path):
    with path.open() as f:
        return json.load(f)

def captures(root, report):
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [x for x in dirs if x not in SKIP]
        p = Path(base)
        if not NAMES.issubset(files):
            continue
        try:
            s, u = load(p/"capture-summary.json"), load(p/"option-universe.json")
            start, end, selected = map(stamp, (s["started"], s["ended"], u["selected_at"]))
            day = start.date().isoformat()
            if day not in report:
                continue
            scopes = s.get("account_scope"), u.get("account_scope")
            meta = ("MATCHED" if all(scopes) and scopes[0] == scopes[1] else
                    "CONFLICT" if all(scopes) else "MISSING")
            frames = option_frames = bad_lines = 0
            first = last = None
            contracts = set()
            before = (p/"paired.jsonl").stat()
            with (p/"paired.jsonl").open() as f:
                for line in f:
                    try:
                        frame = json.loads(line).get("kite")
                        if not frame:
                            continue
                        t = stamp(frame["response_received"])
                        q = stamp(frame["request_started"])
                        if q > t or (last is not None and t < last) or t.date() != start.date():
                            bad_lines += 1
                            continue
                        if not time(9,15) <= t.time() < time(15,30):
                            continue
                        first = t if first is None else first
                        last = t
                        frames += 1
                        opts = frame.get("options") or {}
                        if not isinstance(opts, dict):
                            bad_lines += 1
                            continue
                        if opts:
                            option_frames += 1
                            contracts.update(opts)
                    except (ValueError, TypeError, AttributeError, KeyError):
                        bad_lines += 1
            after = (p/"paired.jsonl").stat()
            changed = (before.st_size,before.st_mtime_ns) != (after.st_size,after.st_mtime_ns)
            report[day]["paired_captures"].append({
                "path":str(p.relative_to(root)), "scope_metadata":meta,
                "start":start.isoformat(), "end":end.isoformat(),
                "metadata_order_ok":start <= selected <= end and end.date()==start.date(),
                "options_requested":s.get("option_capture_requested") is True,
                "live_disabled":s.get("live_execution") is False,
                "probe":bool(s.get("probe")), "frames":frames, "option_frames":option_frames,
                "option_keys_observed":len(contracts), "malformed_or_noncausal_lines":bad_lines,
                "first_receipt":first.isoformat() if first else None,
                "last_receipt":last.isoformat() if last else None,
                "changed_during_scan":changed,
                "qualification":"INVENTORY_ONLY; may be duplicate, partial or unqualified"
            })
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            report["_errors"] += 1

def candles(db, days):
    if not db.is_file():
        return None
    result = {}
    try:
        with sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=3) as c:
            c.execute("PRAGMA query_only=ON")
            for day in days:
                d = date.fromisoformat(day)
                lo = int(datetime.combine(d,time(9,15),IST).timestamp())
                hi = int(datetime.combine(d,time(15,30),IST).timestamp())
                rows = c.execute("SELECT resolution, COUNT(*), COUNT(DISTINCT symbol) FROM ohlcv WHERE time >= ? AND time < ? AND resolution IN ('1m','3m','5m') GROUP BY resolution",(lo,hi)).fetchall()
                result[day] = {r:{"rows":n,"symbols":s} for r,n,s in rows}
        return result
    except sqlite3.Error:
        return {"error":"OHLCV_UNREADABLE_OR_SCHEMA_MISSING"}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,required=True)
    ap.add_argument("--state-root",type=Path)
    ap.add_argument("--db",type=Path,action="append",default=[])
    a=ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("offline guard required")
    root=a.root.resolve()
    if not (root/"backend").is_dir():
        raise SystemExit("Sterling root not found")
    days=sessions()
    r={d:{"paired_captures":[], "ticker_tape_files":0} for d in days}
    r["_errors"]=0
    for p in (root/".runtime",):
        if p.is_dir():
            captures(p,r)
            # Capture paths are relative to scanned runtime root.
    state=a.state_root or Path(os.environ.get("STERLING_STATE_ROOT") or root)
    for d in days:
        r[d]["ticker_tape_files"]=sum(p.is_file() and p.stat().st_size>0 for p in (state/"data/stepup").glob(d+"_*.jsonl"))
    dbs=a.db+[root/"backend/sterling_paper.db",root/"sterling_paper.db",state/"sterling_paper.db",state/"backend/sterling_paper.db"]
    if os.environ.get("STERLING_DB_PATH"):
        dbs.append(Path(os.environ["STERLING_DB_PATH"]))
    db_reports={}
    for p in dict.fromkeys(p.resolve() for p in dbs):
        v=candles(p,days)
        if v is not None:
            db_reports["db_"+str(len(db_reports)+1)]=v
    print(json.dumps({"sessions":days,"evidence":r,"ohlcv":db_reports,
        "live_execution":False,"backtest_run":False,
        "qualification":"Coverage inventory only. No verified session count or profitability inferred."},indent=2))
if __name__=="__main__":
    main()
