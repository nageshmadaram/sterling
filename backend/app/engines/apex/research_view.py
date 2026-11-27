"""Bounded, read-only research presentation. Never grants admission authority."""
from hashlib import sha256
import json
import sqlite3
from threading import Lock

_lock = Lock()


def scope_key(owner,account):
    if not account:
        return None
    return sha256(json.dumps([owner,account],separators=(",",":")).encode()).hexdigest()


def blocked(status="EVIDENCE_BLOCKED",reason="INVALID_OR_INSUFFICIENT_SCOPED_EVIDENCE"):
    return {"status":status,"failures":[reason],"live_eligible":False,
            "calibrated":False,"portfolio_validated":False}


def summarize_report(report):
    """Allowlist aggregate fields. Do not return paths, identities or raw config."""
    result = {"status":report["status"],"failures":list(report["failures"]),
              "plan_digest":report.get("plan_digest"),
              "experiment_fingerprint":report.get("experiment_fingerprint"),
              "holdout_sessions":report.get("holdout_sessions",[]),
              "live_eligible":False,"calibrated":False,"portfolio_validated":False,
              "complete_exchange_coverage":False}
    if report["status"] not in {"DESCRIPTIVE_PASS","CRITERIA_NOT_MET"}:
        return result
    rows = (("Baseline",report["immediate_target_portfolio"]),
            ("Candidate",report["candidate_probability_portfolio"]["gated"]),
            ("Stress",report["stress_probability_portfolio"]["gated"]))
    fields = ("original_signals","admissions","closed","unresolved","risk_rejections",
              "rank_rejections","probability_rejections","complete_net_inr",
              "observed_net_inr","realized_drawdown_inr","sessions","zero_opportunity_sessions")
    result["portfolios"] = [{"label":label,**{k:row[k] for k in fields}} for label,row in rows]
    result["capture_coverage"] = [{k:row.get(k) for k in (
        "session","recorded_frames","admitted_frames","boundary_protocol_recorded","observed_disconnects",
        "window_start","entry_end","window_end","max_observed_gap_ms","window_coverage_matched")}
        for row in report.get("capture_coverage",[])]
    return result


def read_validation(path,db_path,owner,account):
    """One process-wide evaluation at a time, including abandoned HTTP requests."""
    from pathlib import Path
    if not path or not db_path:
        return blocked("NOT_CONFIGURED","SERVER_VALIDATION_DECLARATION_REQUIRED")
    if not _lock.acquire(blocking=False):
        return blocked("BUSY","VALIDATION_IN_PROGRESS")
    try:
        with Path(path).open("rb") as f:
            data = f.read(262145)
        if len(data)>262144:
            raise ValueError("validation declaration too large")
        raw = json.loads(data)
        if (not isinstance(raw,dict) or set(raw)!={"owner","account","plan","runs"}
                or raw["owner"]!=owner or str(raw["account"])!=account):
            raise ValueError("invalid scoped declaration")
        runs = raw["runs"]
        if (not isinstance(runs,list) or not 1<=len(runs)<=30
                or any(not isinstance(r,str) or not 1<=len(r)<=128 for r in runs)
                or len(set(runs))!=len(runs)):
            raise ValueError("invalid run list")
        from .validate_cli import ReadOnlyJournal
        from .validation_workflow import parse_plan,evaluate_runs
        plan = parse_plan(raw["plan"])
        return summarize_report(evaluate_runs(ReadOnlyJournal(db_path),runs,owner,account,plan))
    except (ValueError,KeyError,TypeError,OSError,ArithmeticError,sqlite3.Error):
        return blocked()
    finally:
        _lock.release()
