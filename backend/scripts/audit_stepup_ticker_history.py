"""Read-only evidence audit of deployed StepUp Next ticker history.

A recorded qualification is not an executed trade. Replay-only records are
not proof of historical live emission. No broker access or state writes.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from app.engines.stepup import STEPUP_UNIVERSE_42
from app.services.stepup_next import StepUpNextBook, IST, POLICY
from app.services.stepup_tape import read_session_tape

ROOT = Path(__file__).resolve().parents[2]
IDENTITY_FIELDS = ("symbol", "watch_side", "qualified_at", "ltp", "entry", "stop", "target", "transitions")


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def audit(day, tape):
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid session day")
    if not re.fullmatch(re.escape(day) + r"_[a-f0-9]{24}\.jsonl", tape.name):
        raise ValueError("tape name must identify session and account scope")
    if not tape.is_file() or not tape.stat().st_size:
        raise ValueError("missing tape evidence")
    before = fingerprint(tape)
    raw = Counter()
    with tape.open(encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
                if not isinstance(rec, dict):
                    raise ValueError("record is not an object")
                kind = rec.get("kind")
                if kind not in ("open", "tick", "next_signal"):
                    raw["unknown_records"] += 1
                else:
                    raw[kind] += 1
            except (ValueError, TypeError):
                raw["invalid_json_or_shape"] += 1
    loaded = read_session_tape(tape, day, strict_io=True)
    replay = StepUpNextBook(day)
    replay.restore_history(replace(loaded, signal_records={}))
    recovered = StepUpNextBook(day)
    recovered.restore_history(loaded)
    persisted = loaded.signal_records
    regenerated = replay.signal_ledger
    common = set(persisted) & set(regenerated)
    mismatch = sorted(k for k in common if any(
        persisted[k].get(field) != regenerated[k].get(field)
        for field in IDENTITY_FIELDS))
    outcome_mismatch = sorted(k for k in common if
        persisted[k].get("outcome") not in (None, "PENDING") and
        any(persisted[k].get(field) != regenerated[k].get(field)
            for field in ("outcome", "outcome_at", "outcome_price")))
    close = datetime.fromisoformat(day + "T15:31:00+05:30").astimezone(IST)
    snapshot = recovered.snapshot(close, market_open=False)
    if snapshot["watch_count"] or snapshot["live_execution"] is not False:
        raise ValueError("closed history unexpectedly actionable")
    if any(r.get("data_eligible") is not False for r in snapshot["signal_ledger"]):
        raise ValueError("historical signal unexpectedly actionable")
    if fingerprint(tape) != before:
        raise ValueError("tape changed during audit")
    cov = snapshot["replay_coverage"]
    issues = []
    if raw["invalid_json_or_shape"] or raw["unknown_records"]:
        issues.append("UNRECOGNIZED_TAPE_ROWS")
    if raw["tick"] != loaded.tick_count:
        issues.append("TICK_ROWS_REJECTED_BY_READER")
    if cov["seeded_symbols"] != len(STEPUP_UNIVERSE_42):
        issues.append("INCOMPLETE_OPENING_COVERAGE")
    if cov["invalid_symbols"]:
        issues.append("REPLAY_SYMBOL_BLOCKERS")
    if mismatch or outcome_mismatch:
        issues.append("PERSISTED_REPLAY_DISAGREEMENT")
    if set(persisted) - set(regenerated):
        issues.append("PERSISTED_SIGNALS_WITHOUT_REPLAY_MATCH")
    if set(regenerated) - set(persisted):
        issues.append("REPLAY_ONLY_SIGNALS_NOT_LIVE_EMISSION")
    return {
        "session_date": day, "policy": POLICY, "tape_sha256": before,
        "raw_record_counts": dict(raw), "accepted_tick_rows": loaded.tick_count,
        "coverage": cov,
        "persisted_signal_count": len(persisted),
        "replayed_signal_count": len(regenerated),
        "matched_identity_count": len(common) - len(mismatch),
        "persisted_only_count": len(set(persisted) - set(regenerated)),
        "replay_only_count": len(set(regenerated) - set(persisted)),
        "identity_mismatch_count": len(mismatch),
        "resolved_outcome_mismatch_count": len(outcome_mismatch),
        "historical_signal_count": len(snapshot["signal_ledger"]),
        "historical_outcomes": dict(Counter(r.get("outcome", "UNKNOWN") for r in snapshot["signal_ledger"])),
        "closed_session_watches": snapshot["watch_count"],
        "issues": issues,
        "live_execution": False, "profitability_verified": False,
        "live_market_validation": False,
        "qualification": "Retained ticker observations only; not a current live-market test, minute-candle validation or fill proof."
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day", required=True)
    ap.add_argument("--tape", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--commit", required=True)
    args = ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise ValueError("offline execution guard required")
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    def git(*parts):
        return subprocess.check_output(["git", "-C", str(ROOT), *parts], env=env, text=True).strip()
    if git("rev-parse", "HEAD") != args.commit or git("status", "--porcelain"):
        raise ValueError("source identity mismatch or dirty worktree")
    output = args.output.resolve()
    if output.is_relative_to(ROOT) or output == args.tape.resolve():
        raise ValueError("output must be outside checkout and distinct from tape")
    result = audit(args.day, args.tape.resolve())
    result["source_commit"] = args.commit
    with output.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print("TICKER_AUDIT=" + str(output))
    print(json.dumps({k: result[k] for k in ("persisted_signal_count", "replayed_signal_count", "matched_identity_count", "issues")}, indent=2))


if __name__ == "__main__":
    main()
