"""Explicit local publication of reconciled scoped historical paper evidence."""
import argparse,json,os,tempfile
from pathlib import Path
from app.services.stepup_paper_history import validate_report,MAX_BYTES
from scripts.run_stepup_next_paper import digest
from scripts.stepup_paper_cards import export_cards
from scripts.compare_stepup_unified_results import summarize


def publish(run,capture,destination,tape):
    result=json.loads((run/"unified-results.json").read_text())
    summary_path=capture/"capture-summary.json"
    universe_path=capture/"option-universe.json"
    summary=json.loads(summary_path.read_text())
    universe=json.loads(universe_path.read_text())
    m=result["manifest"]
    scope=m.get("account_scope")
    day=m["day"]
    if (not scope or m.get("account_scope_status")!="MATCHED_CAPTURE_METADATA_AND_TAPE_FILENAME"
            or summary.get("account_scope")!=scope or universe.get("account_scope")!=scope
            or result.get("test_status")!="PASSED"
            or result.get("live_execution") is not False or result.get("promotion_eligible") is not False
            or digest(summary_path)!=result["capture_summary_sha256"]
            or digest(universe_path)!=m["input_sha256"]["universe"]
            or digest(capture/"paired.jsonl")!=m["input_sha256"]["kite"]
            or tape.name!=f"{day}_{scope}.jsonl"
            or digest(tape)!=m["input_sha256"]["tape"]):
        raise ValueError("reconciled scoped evidence required")
    recomputed=summarize(run,summary)
    if any(result.get(k)!=v for k,v in recomputed.items()):
        raise ValueError("unified report reconciliation changed")
    doc=export_cards(run/"quote-25"/"events.jsonl",day)
    doc.update(account_scope=scope,source_commit=m["source_commit"],slippage_bps_per_side=25,
               capture_issues=result["capture_issues"],profitability_verified=False)
    validate_report(doc,day,scope)
    raw=json.dumps(doc,allow_nan=False,separators=(",",":")).encode()
    if len(raw)>MAX_BYTES:
        raise ValueError("paper report too large")
    root=destination/"data"
    if not root.is_dir() or root.is_symlink():
        raise ValueError("invalid persistent state directory")
    for name in ("stepup-paper",scope):
        root=root/name
        root.mkdir(mode=0o700,exist_ok=True)
        if root.is_symlink() or not root.is_dir():
            raise ValueError("invalid publication directory")
    final=root/(day+".json")
    fd,tmp=tempfile.mkstemp(prefix=".paper-",dir=root)
    try:
        with os.fdopen(fd,"wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.link(tmp,final)
    finally:
        os.unlink(tmp)
    return final


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run",type=Path,required=True)
    ap.add_argument("--capture",type=Path,required=True)
    ap.add_argument("--state-root",type=Path,required=True)
    ap.add_argument("--tape",type=Path,required=True)
    a=ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        ap.error("STERLING_LIVE_EXECUTION=0 required")
    print("PUBLISHED_PAPER_REPORT",publish(a.run.resolve(),a.capture.resolve(),a.state_root.resolve(),a.tape.resolve()))


if __name__=="__main__":
    main()
