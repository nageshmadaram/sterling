"""Recover complete-universe qualification history from a verified original capture.

Run with the exact pinned source and interpreter that produced the capture.
Never access a broker or generate simulated ticks from candles.
"""
import argparse
from datetime import time
import json
import inspect
import importlib.util
import os
from pathlib import Path
import shutil

from app.services import stepup_next_observed_history as observed
from app.services.stepup_unified_coverage import issues_for_coverage
from scripts.run_stepup_unified_research import ORIGINAL_VERSION, clock, digest, read, reproduce, make_session, source_commit

# When launched by absolute path with PYTHONPATH set to an older exact
# capture pin, import only this new archive schema from the exporter checkout.
# All actual strategy evaluation remains in the frozen capture's modules.
try:
    from app.services import stepup_unified_reconstructed_history as archive
except ImportError as exc:
    if exc.name not in ("app.services","app.services.stepup_unified_reconstructed_history"):
        raise
    path=Path(__file__).resolve().parents[1]/"app/services/stepup_unified_reconstructed_history.py"
    spec=importlib.util.spec_from_file_location("_unified_reconstruction_archive",path)
    archive=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(archive)


def replay_with_qualifications(capture,manifest,collect):
    if "qualification_sink" in inspect.signature(reproduce).parameters:
        return reproduce(capture,completed=True,qualification_sink=collect)
    # Older original-source pins do not expose an observer hook. First
    # reproduce their complete report with their exact source, then perform
    # a second read-only pass using the same frozen session class.
    report=reproduce(capture,completed=True)
    master_path=capture/"master.json"
    manifest_hash=digest(capture/"manifest.json")
    frames_hash=digest(capture/"frames.jsonl")
    master_hash=digest(master_path)
    if (manifest_hash!=report["manifest_sha256"] or frames_hash!=report["frames_sha256"]
            or master_hash!=manifest["master_sha256"] or source_commit()!=manifest["source_commit"]
            or read(capture/"manifest.json")!=manifest):
        raise ValueError("capture or pinned source changed")
    session,_=make_session(manifest,read(master_path))
    known=clock(manifest["master_received"])
    if session.original is None:
        raise ValueError("original Unified engine required")
    with (capture/"frames.jsonl").open(encoding="utf-8") as handle:
        for i,line in enumerate(handle,1):
            if not line.endswith("\n"):
                raise ValueError("truncated capture")
            frame=json.loads(line)
            if frame["sequence"]!=i:
                raise ValueError("capture sequence mismatch")
            started,receipt=clock(frame["underlying_started"]),clock(frame["underlying_received"])
            option_started,option_received=clock(frame["option_started"]),clock(frame["option_received"])
            if not known<=started<=receipt<=option_started<=option_received:
                raise ValueError("capture clock mismatch")
            usable=(receipt-started).total_seconds()<=10
            if frame["underlying_usable"] is not usable:
                raise ValueError("capture usability mismatch")
            requested=session.observe_underlyings(
                frame["underlyings"] if usable else {},receipt,**frame["underlying_ticker"])
            recorded=frame["requested_options"]
            if not isinstance(recorded,list) or len(recorded)!=len(set(recorded)) or requested!=recorded:
                raise ValueError("frozen option request mismatch")
            collect(session,receipt)
            recorded=set(frame["requested_options"])
            quotes={k:v for k,v in frame["options"].items() if k in recorded}
            session.receive_options(quotes,option_started,option_received,**frame["option_ticker"])
    replay=session.finish()
    replay.update(capture_completed=True,manifest_sha256=manifest_hash,frames_sha256=frames_hash)
    if (replay!=report or digest(master_path)!=master_hash
            or digest(capture/"manifest.json")!=manifest_hash
            or digest(capture/"frames.jsonl")!=frames_hash or source_commit()!=manifest["source_commit"]):
        raise ValueError("qualification pass failed exact capture reconciliation")
    return report


def recover(capture):
    capture=Path(capture).resolve(strict=True)
    manifest=read(capture/"manifest.json")
    original=read(capture/"report.json")
    if manifest.get("schema")!=ORIGINAL_VERSION or original.get("capture_completed") is not True:
        raise ValueError("completed original-source Unified capture required")
    if original.get("signal_source")!="original" or manifest.get("live_execution") is not False:
        raise ValueError("original-source read-only evidence required")
    rows={}
    coverage={}
    used=0
    capped=False
    prior=None
    max_gap=0.
    def collect(session,receipt):
        nonlocal used,capped,prior,max_gap
        if prior is not None:
            max_gap=max(max_gap,(receipt-prior).total_seconds())
        prior=receipt
        coverage["candidate_count"]=len(session.plan["candidates"])
        if session.original is None or not session.ticker_connected or not time(9,15)<=receipt.time()<time(15,0):
            return
        _,_,evaluated,_,_=session.pending_frame
        # Capture the original full qualification list, independent of the
        # frozen paper ranking restriction or option fill outcome.
        full={}
        for mode in observed.MODES:
            full[mode]=[]
            for row in evaluated["qualified_all"][mode]:
                item=session.catalog[row["key"]]
                full[mode].append({**row,"symbol":item["symbol"],"broker_token":item["instrument_token"]})
        evidence={"session_date":manifest["day"],"signal_source":"original","market_open":True,
                  "live_execution":False,"evaluated_at":receipt.isoformat(),
                  "original_ticker":{"feed_blocked":False},"unified":{"qualified_all":full}}
        for row in observed.observation_rows(evidence,"reconstructed:"+manifest["source_commit"]):
            ident=row["observation_id"]
            if ident in rows:
                continue
            increment=len(json.dumps(row,separators=(",",":"),allow_nan=False).encode())+1
            if len(rows)>=archive.MAX_ROWS or used+increment>archive.MAX_BYTES-65536:
                capped=True
                continue
            rows[ident]=row
            used+=increment
    report=replay_with_qualifications(capture,manifest,collect)
    if report!=original:
        raise ValueError("capture does not reproduce its frozen report")
    if (digest(capture/"manifest.json")!=report["manifest_sha256"]
            or digest(capture/"frames.jsonl")!=report["frames_sha256"]
            or digest(capture/"master.json")!=manifest["master_sha256"]
            or read(capture/"report.json")!=original):
        raise ValueError("capture changed during recovery")
    issues=issues_for_coverage(report)
    if clock(report["first_receipt"]).time()>time(9,16):
        issues.append("LATE_CAPTURE_START")
    if clock(report["last_receipt"]).time()<time(15,20):
        issues.append("EARLY_CAPTURE_END")
    if max_gap>30:
        issues.append("OBSERVATION_GAP_OVER_30S")
    if manifest.get("classification") is None:
        issues.append("SECTOR_CLASSIFICATION_UNAVAILABLE")
    if report["missing_required_option_quotes"]:
        issues.append("MISSING_REQUIRED_OPTION_QUOTES")
    if capped:
        issues.append("RECONSTRUCTION_ARCHIVE_CAPACITY_REACHED")
    doc={"schema":archive.SCHEMA,"source":archive.SOURCE,"scope":manifest["account_scope"],
         "session_date":manifest["day"],"source_commit":manifest["source_commit"],
         "frames_sha256":report["frames_sha256"],"manifest_sha256":report["manifest_sha256"],
         "candidate_count":coverage["candidate_count"],"ticker_supported":report["ticker_supported"],
         "ticker_seeded":report["ticker_seeded"],"frames":report["frames"],
         "rows":sorted(rows.values(),key=lambda r:(r["qualified_at"],r["observation_id"])),
         "capture_issues":sorted(set(issues)),"capacity_reached":capped,
         "research_only":True,"actionable":False,"live_execution":False}
    return archive.validate(doc,manifest["day"],manifest["account_scope"])


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--minimum-free-bytes",type=int,required=True)
    p.add_argument("--publish-state-root",type=Path)
    args=p.parse_args()
    os.umask(0o077)
    doc=recover(args.capture)
    data=(json.dumps(doc,separators=(",",":"),allow_nan=False)+"\n").encode()
    reserve=args.minimum_free_bytes
    if reserve<observed.MIN_FREE or len(data)>archive.MAX_BYTES or shutil.disk_usage(args.output.parent).free<reserve+len(data):
        raise ValueError("insufficient reconstruction storage reserve")
    with args.output.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    if args.publish_state_root is not None:
        archive.publish(args.publish_state_root,doc,reserve)
    print(json.dumps({"reconstructed_rows":len(doc["rows"]),"candidate_count":doc["candidate_count"],
                      "capture_issues":doc["capture_issues"],"live_execution":False}))


if __name__=="__main__":
    main()
