"""Read-only StepUp Next data preflight; never repairs prices or creates quotes.

Run against a captured Kite JSONL and its frozen option master plus an independently
recorded, dated expected-universe JSON: {"day": ISO date, "symbols": [...]}.
The expected universe must come from the actual dated exchange/broker listing,
not from the observed subset. Missing observations remain missing.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, time
import hashlib
import json
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def stamp(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("naive timestamp")
    return dt.astimezone(IST)


def number(v):
    return type(v) in (int, float) and isfinite(v) and v > 0


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key: " + k)
        result[k] = v
    return result


def load(text):
    return json.loads(text, object_pairs_hook=unique_object)


def audit(expected_path, master_path, capture_path, *, max_gap_seconds, max_quote_age_seconds):
    if not number(max_gap_seconds) or not number(max_quote_age_seconds):
        raise ValueError("explicit positive coverage and quote freshness limits required")
    paths = {"expected": expected_path, "master": master_path, "capture": capture_path}
    hashes = {k: fingerprint(p) for k, p in paths.items()}
    expected = load(expected_path.read_text())
    day = date.fromisoformat(expected["day"])
    names = expected["symbols"]
    if not isinstance(names, list) or not names or any(not isinstance(s, str) or not s.strip() or s != s.strip() for s in names) or len(set(names)) != len(names):
        raise ValueError("invalid dated expected universe")
    symbols = set(names)
    doc = load(master_path.read_text())
    selected = stamp(doc["selected_at"])
    underlying_receipt = stamp(doc["underlying_receipt"])
    if selected.date() != day or underlying_receipt.date() != day or underlying_receipt > selected:
        raise ValueError("noncausal contract selection")
    contracts = doc["contracts"]
    if not isinstance(contracts, dict) or not contracts:
        raise ValueError("missing contract master")
    issues = Counter()
    primary = {}
    tokens = set()
    for key, c in contracts.items():
        if not isinstance(c, dict) or key != c.get("key") or key.split(":")[0] not in ("NFO", "BFO"):
            raise ValueError("invalid contract identity")
        sym, side = c.get("symbol"), c.get("side")
        token, lot = c.get("instrument_token"), c.get("lot_size")
        offset = c.get("strike_offset", 0)
        if sym not in symbols or side not in ("CE", "PE") or type(token) is not int or token <= 0 or token in tokens or type(lot) is not int or lot <= 0 or not number(c.get("strike")) or date.fromisoformat(c["expiry"]) < day or type(offset) is not int or offset not in (-1, 0, 1):
            raise ValueError("invalid or duplicate instrument metadata: " + key)
        tokens.add(token)
        if offset == 0:
            ident = (sym, side)
            if ident in primary:
                raise ValueError("duplicate primary option: " + sym)
            primary[ident] = c
    absent = sorted(s + ":" + side for s in symbols for side in ("CE", "PE") if (s, side) not in primary)
    for sym in symbols:
        ce, pe = primary.get((sym, "CE")), primary.get((sym, "PE"))
        if ce and pe and (ce["expiry"], ce["strike"], ce["lot_size"], ce["key"].split(":")[0]) != (pe["expiry"], pe["strike"], pe["lot_size"], pe["key"].split(":")[0]):
            issues["mismatched_primary_pair"] += 1
    if absent:
        issues["missing_primary_contract"] += len(absent)
    eligible = Counter()
    underlying_seen = Counter()
    last_quote = {}
    first = last = None
    frames = 0
    last_record = None
    with capture_path.open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            row = load(line)
            if row.get("sequence") != i:
                issues["sequence_gap"] += 1
            completed = stamp(row["pair_completed"])
            if completed.date() != day or (last_record and completed < last_record):
                raise ValueError("nonmonotonic capture receipt")
            last_record = completed
            frame = row.get("kite")
            if not isinstance(frame, dict):
                issues["missing_quote_batch"] += 1
                continue
            started, receipt = stamp(frame["request_started"]), stamp(frame["response_received"])
            if started.date() != day or receipt.date() != day or started > receipt or receipt > completed:
                raise ValueError("invalid request chronology")
            if receipt <= selected or not time(9, 15) <= receipt.time() < time(15, 30):
                continue
            if last and receipt <= last:
                raise ValueError("duplicate/nonmonotonic quote frame")
            if last and (receipt-last).total_seconds() > max_gap_seconds:
                issues["frame_gap"] += 1
            first = first or receipt
            last = receipt
            frames += 1
            rows, options = frame.get("rows"), frame.get("options")
            if not isinstance(rows, dict) or not isinstance(options, dict):
                raise ValueError("invalid quote mapping")
            for sym in symbols:
                u = rows.get(sym)
                if isinstance(u, dict) and number(u.get("last_price")):
                    underlying_seen[sym] += 1
                else:
                    issues["missing_underlying_observation"] += 1
            for c in primary.values():
                key = c["key"]
                q = options.get(key)
                if not isinstance(q, dict):
                    issues["missing_option_observation"] += 1
                    continue
                if q.get("instrument_token") != c["instrument_token"]:
                    issues["token_mismatch"] += 1
                    continue
                try:
                    when = stamp(q.get("exchange_timestamp") or q.get("timestamp"))
                except (ValueError, TypeError):
                    issues["unverified_quote_timestamp"] += 1
                    continue
                age = (receipt - when).total_seconds()
                if not 0 <= age <= max_quote_age_seconds:
                    issues["stale_or_future_quote"] += 1
                    continue
                if key in last_quote and when <= last_quote[key]:
                    issues["repeated_or_regressed_quote"] += 1
                    continue
                last_quote[key] = when
                bid, ask = q.get("bid"), q.get("ask")
                if not isinstance(bid, dict) or not isinstance(ask, dict) or not number(bid.get("price")) or not number(ask.get("price")) or bid["price"] > ask["price"]:
                    issues["invalid_depth"] += 1
                    continue
                if any(type(x.get("quantity")) is not int or x["quantity"] < c["lot_size"] for x in (bid, ask)):
                    issues["insufficient_displayed_lot_depth"] += 1
                    continue
                eligible[key] += 1
    if not frames:
        issues["no_regular_frames"] += 1
    elif (first - datetime.combine(day, time(9, 15), IST)).total_seconds() > max_gap_seconds or (datetime.combine(day, time(15, 30), IST) - last).total_seconds() > max_gap_seconds:
        issues["partial_regular_session"] += 1
    missing_depth = sorted(c["key"] for c in primary.values() if not eligible[c["key"]])
    if missing_depth:
        issues["contracts_without_eligible_depth"] += len(missing_depth)
    if any(fingerprint(p) != hashes[k] for k, p in paths.items()):
        raise ValueError("inputs changed during audit")
    return {"day": day.isoformat(), "input_sha256": hashes, "expected_symbols": len(symbols),
            "primary_ce": sum(side == "CE" for _, side in primary), "primary_pe": sum(side == "PE" for _, side in primary),
            "missing_primary_contracts": absent, "frames": frames,
            "first_frame": first.isoformat() if first else None, "last_frame": last.isoformat() if last else None,
            "underlying_observations": dict(underlying_seen), "eligible_depth_observations": dict(eligible),
            "contracts_without_eligible_depth": missing_depth, "issues": dict(issues),
            "max_gap_seconds": max_gap_seconds, "max_quote_age_seconds": max_quote_age_seconds,
            "preflight_clean": not issues, "promotion_eligible": False, "live_execution": False,
            "qualification": "Structural and coverage audit only; provenance, ticker tape, signal replay and actual fills are not established by this report."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected", type=Path, required=True)
    p.add_argument("--master", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    p.add_argument("--max-gap-seconds", type=float, required=True)
    p.add_argument("--max-quote-age-seconds", type=float, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    report = audit(a.expected, a.master, a.capture, max_gap_seconds=a.max_gap_seconds, max_quote_age_seconds=a.max_quote_age_seconds)
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(json.dumps({k:v for k,v in report.items() if k not in ("underlying_observations", "eligible_depth_observations")}, indent=2))
    return 0 if report["preflight_clean"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
