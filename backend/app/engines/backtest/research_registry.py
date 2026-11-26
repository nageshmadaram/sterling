"""Durable owner-scoped research exposure ledger, not promotion authority.

Conservative date overlap detects reuse despite parameter, timeframe, dataset or
provider changes. STARTED and FAILED rows remain exposure evidence. This cannot
observe external research, other owners, or the pre-registry historical runs.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date
import hashlib
import json
import re
import time
from uuid import uuid4

from app.services import db
from app.services.lot_sizes import canonical_underlying


@contextmanager
def _transaction():
    if not db.is_available():
        raise RuntimeError("research_registry_unavailable")
    with db._conn() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def _overlaps(conn, owner, symbol, dates, *, exclude=""):
    if not dates:
        return 0
    rows = conn.execute("""SELECT exposure_start, exposure_end
        FROM unified_research_experiments
        WHERE owner_uid=? AND symbol=? AND experiment_id<>?
          AND exposure_start<=? AND exposure_end>=?""",
        (owner, symbol, exclude, max(dates), min(dates))).fetchall()
    return sum(any(row["exposure_start"] <= d <= row["exposure_end"] for d in dates)
               for row in rows)


def start(owner: str, symbol: str, *, plan_hash: str, data_hash: str,
          start: str, end: str, holdout_dates: list[str]) -> str:
    symbol = canonical_underlying(symbol)
    if not owner or not symbol or not all(re.fullmatch(r"[a-f0-9]{64}", h)
                                        for h in (plan_hash, data_hash)):
        raise ValueError("Invalid research experiment identity")
    dates = sorted(set(holdout_dates))
    if (not dates or any(date.fromisoformat(d).isoformat() != d for d in [start, end, *dates])
            or not start <= dates[0] <= dates[-1] <= end):
        raise ValueError("Invalid research exposure boundary")
    experiment_id = uuid4().hex
    with _transaction() as conn:
        overlaps = _overlaps(conn, owner, symbol, dates)
        conn.execute("""INSERT INTO unified_research_experiments
            (experiment_id,owner_uid,symbol,plan_sha256,dataset_sha256,exposure_start,
             exposure_end,holdout_dates_json,state,prior_overlap_count,started_ms)
            VALUES (?,?,?,?,?,?,?,?,'STARTED',?,?)""",
            (experiment_id, owner, symbol, plan_hash, data_hash, start, end,
             json.dumps(dates), overlaps, int(time.time()*1000)))
    return experiment_id


def complete(owner: str, experiment_id: str, report: dict) -> None:
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    summary = {
        "report_sha256": hashlib.sha256(encoded.encode()).hexdigest(),
        "candidate_count": report["candidate_count"],
        "selection_counts": report["selection_counts"],
        "selection_eligible_folds": report["selection_eligible_folds"],
        "dominant_selection_fraction": report["dominant_selection_fraction"],
        "economic_diagnostics": report.get("economic_diagnostics"),
        "folds": [{"fold": f["fold"], "selected_candidate_index": f["selected_candidate_index"],
                   "validation": f["validation"],
                   "holdout_metrics": f["holdout"]["metrics"] if f["holdout"] is not None else None}
                  for f in report["folds"]],
    }
    with _transaction() as conn:
        if conn.execute("""UPDATE unified_research_experiments
            SET state='COMPLETED', finished_ms=?, summary_json=?
            WHERE owner_uid=? AND experiment_id=? AND state='STARTED'
              AND plan_sha256=? AND dataset_sha256=?""",
            (int(time.time()*1000), json.dumps(summary, allow_nan=False), owner, experiment_id,
             report["plan_sha256"], report["dataset_sha256"])).rowcount != 1:
            raise RuntimeError("research_completion_identity_conflict")


def fail(owner: str, experiment_id: str) -> None:
    with _transaction() as conn:
        conn.execute("""UPDATE unified_research_experiments
            SET state='FAILED', finished_ms=?
            WHERE owner_uid=? AND experiment_id=? AND state='STARTED'""",
            (int(time.time()*1000), owner, experiment_id))


def status(owner: str, experiment_id: str) -> dict:
    if not db.is_available():
        raise RuntimeError("research_registry_unavailable")
    with db._conn() as conn:
        conn.execute("BEGIN")
        row = conn.execute("""SELECT * FROM unified_research_experiments
            WHERE owner_uid=? AND experiment_id=?""", (owner, experiment_id)).fetchone()
        if row is None:
            raise KeyError(experiment_id)
        overlaps = _overlaps(conn, owner, row["symbol"], json.loads(row["holdout_dates_json"]),
                             exclude=experiment_id)
        count = conn.execute("""SELECT COUNT(*) FROM unified_research_experiments
            WHERE owner_uid=? AND symbol=?""", (owner, row["symbol"])).fetchone()[0]
        out = dict(row)
    out.pop("owner_uid")
    out["holdout_dates"] = json.loads(out.pop("holdout_dates_json"))
    out["summary"] = json.loads(out.pop("summary_json") or "null")
    out["overlapping_experiments"] = overlaps
    out["tracked_experiments_for_symbol"] = count
    out["holdout_reuse_detected"] = overlaps > 0
    out["holdout_independence_attested"] = False
    out["promotion_authorized"] = False
    return out
