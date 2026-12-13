"""Prepare a bounded, non-actionable summary from a reproduced real capture.

The destination is explicit. To display it in Sterling an operator installs
the summary under data/stepup-unified/<account_scope>/<day>.json.
No credentials, order submission, or automatic production publication.
"""
import argparse
from hashlib import sha256
from statistics import median
from datetime import time
import json
import os
from pathlib import Path
from scripts.run_stepup_unified_research import reproduce, read, write, clock, digest, write_capture_document
from app.services.stepup_unified_history import validate_summary, COUNTS, METRICS
from app.services.stepup_unified_coverage import issues_for_coverage


def prepare(source, output, *, minimum_free_bytes=None):
    source=source.resolve()
    # Verify exact replay in memory rather than writing the entire detailed
    # event ledger to the system temporary filesystem.
    original=read(source/"report.json")
    if original.get("capture_completed") is not True:
        raise ValueError("completed capture report required")
    result=reproduce(source,completed=True)
    if result!=original:
        raise ValueError("replay does not reproduce frozen capture report")
    manifest=read(source/"manifest.json")
    if digest(source/"manifest.json")!=result["manifest_sha256"]:
        raise ValueError("manifest changed after replay")
    first,last=None,None
    max_gap=0.
    prior=None
    frames=source/"frames.jsonl"
    with frames.open(encoding="utf-8") as f:
        for line in f:
            rec=json.loads(line)
            stamp=clock(rec["underlying_received"])
            if first is None:
                first=stamp
            if prior is not None:
                max_gap=max(max_gap,(stamp-prior).total_seconds())
            prior=last=stamp
    if first is None or digest(frames)!=result["frames_sha256"]:
        raise ValueError("capture frames changed or empty")
    issues=issues_for_coverage(result)
    if first.time()>time(9,16):
        issues.append("LATE_CAPTURE_START")
    if last.time()<time(15,20):
        issues.append("EARLY_CAPTURE_END")
    if max_gap>30:
        issues.append("OBSERVATION_GAP_OVER_30S")
    if result["missing_required_option_quotes"]:
        issues.append("MISSING_REQUIRED_OPTION_QUOTES")
    if manifest["classification"] is None:
        issues.append("SECTOR_CLASSIFICATION_UNAVAILABLE")
    if any(p["unresolved_positions"] for p in result["policies"].values()):
        issues.append("UNRESOLVED_PAPER_POSITIONS")
    if any(p["missing_mark_frames"] for p in result["policies"].values()):
        issues.append("MISSING_LIQUIDATION_MARKS")
    summary={"schema":"stepup-unified-summary-v2","day":result["day"],
             "account_scope":manifest["account_scope"],"source_commit":manifest["source_commit"],
             "settings_sha256":sha256(json.dumps(manifest["settings"],sort_keys=True,
                 separators=(",",":"),allow_nan=False).encode()).hexdigest(),
             "research_controls":{k:manifest["settings"]["friction"][k]
                 for k in ("entry_controls","trailing_controls") if k in manifest["settings"]["friction"]},
             "frames_sha256":result["frames_sha256"],"frames":result["frames"],
             "missing_required_option_quotes":result["missing_required_option_quotes"],
             "requested_option_quotes":result["requested_option_quotes"],"coverage":result["coverage"],
             "first_observation":first.isoformat(),"last_observation":last.isoformat(),
             "max_observation_gap_seconds":max_gap,"capture_issues":issues,
             "policies":{name:{k:p[k] for k in (*COUNTS,*METRICS,"slippage_bps")}
                         for name,p in result["policies"].items()},
             "research_only":True,"actionable":False,"live_execution":False,"promotion_eligible":False,
             "qualification":"Reproduced paper quote proxies, not actual fills or validated returns."}
    if result.get("signal_source")=="original":
        summary.update({k:result[k] for k in ("signal_source","underlying_exit_model","option_risk_model","ticker_supported","ticker_seeded",
            "ticker_observations","ticker_rejected","ticker_blocked_frames","ticker_unsupported",
            "ticker_invalid_seeded","ticker_invalid_paths")})
    else:
        summary["signal_source"]="experimental"
    for name,p in result["policies"].items():
        latencies=[t["exit_latency_ms"] for t in p["trades"] if "exit_latency_ms" in t]
        if latencies and len(latencies)==len(p["trades"]):
            summary["policies"][name]["exit_latency_ms"]={"count":len(latencies),
                "median":median(latencies),"maximum":max(latencies)}
    validate_summary(summary,summary["day"],summary["account_scope"])
    if minimum_free_bytes is None:
        write(output,summary)
    else:
        if type(minimum_free_bytes) is not int or minimum_free_bytes<=0:
            raise ValueError("positive summary storage reserve required")
        write_capture_document(output,summary,minimum_free_bytes)
    print(json.dumps({"summary":str(output),"day":summary["day"],
                      "capture_issues":issues,"live_execution":False}))


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--minimum-free-bytes",type=int)
    args=p.parse_args()
    prepare(args.capture,args.output,minimum_free_bytes=args.minimum_free_bytes)


if __name__=="__main__":
    main()
