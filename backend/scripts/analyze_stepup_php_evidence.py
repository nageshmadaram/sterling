"""Read-only PHP evidence audit. Reference rows are never engine inputs.

Snapshot geometry is conditional on displayed direction/rung. Consecutive
snapshots constrain, but do not identify, the intervening intrabar path.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, time
from decimal import Decimal
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from app.engines.stepup import compute_level, compute_stop_distance, parse_level_index, resolve_instrument_type
from scripts.capture_stepup_reference import parse

IST = ZoneInfo("Asia/Kolkata")
STOP = re.compile(r"^\s*(buy|sell)\s*/?\s*stoploss\s+at\s*(\d+(?:\.\d+)?)\s*$", re.I)
LEVEL = re.compile(r"\((open|high\d+|low\d+)\)", re.I)
OPEN = re.compile(r"\bO\s*:\s*(\d+(?:\.\d+)?)", re.I)
CORE = ("direction", "entry", "exit", "stoploss")


def dec(value):
    result = Decimal(str(value))
    if not result.is_finite() or result <= 0:
        raise ValueError("invalid price")
    return result


def clock(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("receipt clock must be timezone aware")
    return dt.astimezone(IST)


def status(row):
    return " ".join(row["raw_cells"][7].split())


def fingerprint(row):
    return tuple(row.get(k) for k in CORE) + (row.get("signal_time"), status(row))


def geometry(row):
    """Validate displayed geometry; no direction prediction is implied."""
    cells = row["raw_cells"]
    symbol = row["symbol"]
    opening = dec(OPEN.search(cells[6]).group(1))
    entry_index = parse_level_index(LEVEL.search(cells[3]).group(1))
    target_index = parse_level_index(LEVEL.search(cells[4]).group(1))
    direction = row["direction"]
    if direction not in ("BUY", "SELL"):
        raise ValueError("unknown direction")
    sign = 1 if direction == "BUY" else -1
    entry = compute_level(opening, entry_index, resolve_instrument_type(symbol))
    target = compute_level(opening, target_index, resolve_instrument_type(symbol))
    distance = compute_stop_distance(symbol, entry)
    stop = entry - sign * distance
    return {"entry": dec(row["entry"]) == entry,
            "target": dec(row["exit"]) == target,
            "stop": dec(row["stoploss"]) == stop,
            "adjacent": target_index == entry_index + sign}


def reversal_snapshot(row):
    """Check a same-entry, symmetric-stop hypothesis, not the actual prior state."""
    match = STOP.fullmatch(status(row))
    if match is None:
        return None
    old_side = match.group(1).upper()
    direction = row["direction"]
    if old_side == direction or direction not in ("BUY", "SELL"):
        return None
    entry, stop, trigger = map(dec, (row["entry"], row["stoploss"], match.group(2)))
    assumed_threshold = 2 * entry - stop
    # A BUY stop is hit downward; a SELL stop is hit upward.
    margin = trigger - assumed_threshold if old_side == "SELL" else assumed_threshold - trigger
    return {"symbol": row["symbol"], "old_side": old_side, "trigger": float(trigger),
            "assumed_previous_stop": float(assumed_threshold), "signed_crossing_margin": float(margin),
            "consistent": margin >= 0, "equality": margin == 0}


def observed_reversal(previous, current):
    """Test against the preceding observed stop, not a reconstructed prior stop."""
    reversal = reversal_snapshot(current)
    if reversal is None or previous["direction"] != reversal["old_side"]:
        return None
    if dec(previous["entry"]) != dec(current["entry"]):
        return {"classification": "DIFFERENT_ENTRY_OR_SKIPPED_TRANSITION"}
    stop = dec(previous["stoploss"])
    trigger = dec(reversal["trigger"])
    margin = trigger - stop if previous["direction"] == "SELL" else stop - trigger
    return {"classification": "OBSERVED_SAME_RUNG_CONSISTENT" if margin >= 0 else
            "OBSERVED_SAME_RUNG_INCONSISTENT", "previous_displayed_stop": float(stop),
            "trigger": float(trigger), "signed_crossing_margin": float(margin),
            "qualification": "Adjacent captured frames can conceal intermediate transitions."}


def snapshot_report(source):
    counts = Counter()
    anomalies = []
    reversals = []
    clusters = Counter()
    for row in source["rows"].values():
        counts["rows"] += 1
        clusters[row["signal_time"]] += 1
        try:
            checks = geometry(row)
        except (KeyError, ValueError, ArithmeticError, AttributeError):
            counts["geometry_unavailable"] += 1
            continue
        for key, valid in checks.items():
            counts[key + "_matches"] += int(valid)
        if not all(checks.values()):
            anomalies.append({"symbol": row["symbol"], "checks": checks})
        result = reversal_snapshot(row)
        if result is not None:
            reversals.append(result)
    return {"counts": dict(counts), "complete": source.get("complete") is True,
            "geometry_anomalies": anomalies, "reversal_count": len(reversals),
            "same_rung_hypothesis_consistent": sum(r["consistent"] for r in reversals),
            "same_rung_hypothesis_anomalies": [r for r in reversals if not r["consistent"]],
            "boundary_equalities": [r for r in reversals if r["equality"]],
            "post_close_labels": sum(n for t, n in clusters.items() if t >= "15:30:00"),
            "shared_signal_labels": {t: n for t, n in sorted(clusters.items()) if n > 1},
            "meta_refresh": source.get("meta_refresh"), "page_update_times": source.get("page_update_times"),
            "qualification": "One rendered snapshot; displayed direction and rung are inputs, not independent predictions."}


def paired_report(records, day):
    baseline, previous, confirmed = {}, {}, set()
    counts, clocks = Counter(), Counter()
    observations = []
    last_receipt = None
    for pair in records:
        source = pair.get("source")
        if not isinstance(source, dict) or source.get("complete") is not True:
            counts["incomplete_source_frames"] += 1
            # Do not bridge missing frames as if they were adjacent.
            previous.clear()
            continue
        receipt = clock(source["response_received"])
        if receipt.date().isoformat() != day:
            counts["wrong_date_frames"] += 1
            previous.clear()
            continue
        if last_receipt is not None and receipt < last_receipt:
            raise ValueError("nonmonotonic source receipt")
        gap = (receipt - last_receipt).total_seconds() if last_receipt else None
        if gap is not None and gap > 30:
            counts["receipt_gaps_gt_30s"] += 1
            previous.clear()
        last_receipt = receipt
        counts["complete_frames"] += 1
        for sym, row in source["rows"].items():
            fp = fingerprint(row)
            if receipt.time() < time(9, 15):
                baseline[sym] = fp
                continue
            if sym in baseline and fp != baseline[sym]:
                confirmed.add(sym)
            if sym not in confirmed:
                counts["session_unconfirmed_rows"] += 1
                continue
            prior = previous.get(sym)
            previous[sym] = (row, receipt)
            if prior is None:
                counts["first_observations"] += 1
                continue
            old, old_receipt = prior
            if fp == fingerprint(old):
                continue
            counts["changed_fingerprints"] += 1
            if tuple(row[k] for k in CORE) == tuple(old[k] for k in CORE):
                counts["label_only_changes"] += 1
                continue
            counts["core_changes"] += 1
            clocks[row["signal_time"]] += 1
            result = observed_reversal(old, row)
            if result is not None:
                counts[result["classification"]] += 1
                observations.append({"symbol": sym, "previous_receipt": old_receipt.isoformat(),
                    "current_receipt": receipt.isoformat(), "previous_core": {k: old[k] for k in CORE},
                    "current_core": {k: row[k] for k in CORE}, "source_label": row["signal_time"], **result})
    return {"day": day, "counts": dict(counts), "baseline_symbols": len(baseline),
            "session_confirmed_symbols": len(confirmed), "observed_reversals": observations,
            "shared_changed_core_labels": {t: n for t, n in sorted(clocks.items()) if n > 1},
            "qualification": "Receipt order only; a changed premarket baseline is required, not proof of source session identity. No missing tick path inferred."}


def header_report(headers, page_times):
    match = re.search(r"^date:\s*(.+)$", headers, re.I | re.M)
    if match is None:
        return None
    dt = parsedate_to_datetime(match.group(1).strip())
    if dt.tzinfo is None:
        return None
    local = dt.astimezone(IST)
    return {"http_date_ist": local.isoformat(), "page_clock_matches_http_date": [t == local.strftime("%H:%M:%S") for t in page_times],
            "qualification": "Page clock agreement does not imply market data freshness."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--html", type=Path)
    inputs.add_argument("--paired", type=Path)
    parser.add_argument("--headers", type=Path)
    parser.add_argument("--day")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.html:
        source = parse(args.html.read_text(encoding="utf-8"))
        result = snapshot_report(source)
        if args.headers:
            result["header"] = header_report(args.headers.read_text(encoding="utf-8"), source["page_update_times"])
    else:
        if not args.day:
            parser.error("--day required with --paired")
        with args.paired.open(encoding="utf-8") as fh:
            result = paired_report((json.loads(line) for line in fh), args.day)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, allow_nan=False)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
