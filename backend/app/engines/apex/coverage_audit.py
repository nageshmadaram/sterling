"""Streaming audit of finalized scanner tapes; no orders or database writes.

Distinguishes receipt cadence from usable full-lot option-book cadence.
Counts describe scanner-delivered evidence, never the entire exchange feed.
"""
import argparse
from collections import Counter
from datetime import date
from decimal import Decimal as D
import gzip
import json
from pathlib import Path

from .live_signals import MAX_AGE_MS, MAX_EXCHANGE_AGE_MS
from .research_tape import VERSION
from .scanner import Contract, Snapshot, assess


def audit(path):
    path = Path(path)
    if not path.name.endswith(".jsonl.gz"):
        raise ValueError("only finalized research tapes are accepted")
    before = path.stat()
    counts, reset_reasons = Counter(), Counter()
    stats, last_raw, last_valid = {}, {}, {}
    epoch = sequence = None
    first_ms = last_ms = None
    footer = None
    events = 0

    def reset():
        nonlocal sequence
        last_raw.clear()
        last_valid.clear()
        sequence = None

    def sync(connected, new_epoch):
        nonlocal epoch
        if not connected or new_epoch != epoch:
            if epoch is not None:
                counts["stream_boundaries"] += 1
            reset()
        epoch = new_epoch if connected else None

    def gap(previous, token, stamp, prefix, row):
        old = previous.get(token)
        previous[token] = stamp
        if old is None:
            return
        dt = stamp-old
        if dt < 0:
            counts[prefix+"_clock_regressions"] += 1
            return
        counts[prefix+"_intervals"] += 1
        row[prefix+"_intervals"] += 1
        row[prefix+"_max_ms"] = max(row[prefix+"_max_ms"],dt)
        if dt > MAX_AGE_MS:
            counts[prefix+"_over_5s"] += 1
            row[prefix+"_over_5s"] += 1

    with gzip.open(path,"rt",encoding="utf-8") as source:
        header = json.loads(next(source))
        if header.get("kind") != "header" or header.get("version") != VERSION:
            raise ValueError("unsupported research tape")
        day = date.fromisoformat(header["date"])
        data = header["universe"]
        stocks = data["stock_tokens"]
        contracts = {r["token"]:Contract(**{
            **r,"expiry":date.fromisoformat(r["expiry"]),
            "strike":D(r["strike"]),"tick":D(r["tick"])})
            for r in data["contracts"]}
        stats = {token:Counter() for token in contracts}
        for line in source:
            event = json.loads(line)
            if footer is not None:
                raise ValueError("events after tape footer")
            kind = event["kind"]
            if kind == "footer":
                footer = event
                continue
            events += 1
            counts["event_"+kind] += 1
            if kind == "sync":
                sync(event["connected"],event["epoch"])
                continue
            if kind == "reset":
                reset_reasons[event["reason"]] += 1
                reset()
                continue
            if kind == "clock":
                continue
            if kind != "frame":
                raise ValueError("unknown tape event")
            raw = event["frame"]
            tick = raw["tick"]
            stamp = raw["received_unix_ms"]
            now = event["now_ms"]
            first_ms = stamp if first_ms is None else min(first_ms,stamp)
            last_ms = stamp if last_ms is None else max(last_ms,stamp)
            sync(event["connected"],event["epoch"])
            if epoch is None or raw["epoch"] != epoch:
                counts["disconnected_or_obsolete_frame"] += 1
                continue
            seq = raw["sequence"]
            if sequence is not None and seq != sequence+1:
                counts["sequence_discontinuities"] += 1
                if seq <= sequence:
                    # Match the baseline: reject regression without lowering high water.
                    last_raw.clear()
                    last_valid.clear()
                    continue
                reset()
            sequence = seq
            token = tick.get("instrument_token")
            if token not in contracts:
                continue
            row = stats[token]
            row["raw_frames"] += 1
            counts["raw_option_frames"] += 1
            gap(last_raw,token,raw["received_ms"],"raw_gap",row)
            age = now-stamp
            if age > 1000:
                counts["option_receipt_age_over_1s"] += 1
            if not 0 <= age <= MAX_AGE_MS:
                counts["option_invalid_receipt_age"] += 1
                row["invalid_receipt_age"] += 1
                continue
            if tick.get("mode") != "full" or tick.get("tradable") is not True:
                counts["option_not_full_tradable"] += 1
                row["not_full_tradable"] += 1
                continue
            ts = tick.get("exchange_timestamp")
            if type(ts) is not int or ts <= 0 or not 0 <= now-ts*1000 <= MAX_EXCHANGE_AGE_MS:
                counts["option_invalid_exchange_age"] += 1
                row["invalid_exchange_age"] += 1
                continue
            try:
                assess(contracts[token],Snapshot(tick,raw["received_ms"],raw["epoch"]),
                       stock_tokens=stocks,session_date=day,active_epoch=epoch,
                       now_ms=raw["received_ms"],now_unix_ms=now,
                       max_receipt_age_ms=MAX_AGE_MS,max_exchange_age_ms=MAX_EXCHANGE_AGE_MS,
                       capital_limit=D("1e30"),max_friction_points=D("1e30"),
                       min_lot=header["min_lot"])
            except (ValueError,KeyError,TypeError,ArithmeticError):
                counts["option_invalid_book_or_metadata"] += 1
                row["invalid_book_or_metadata"] += 1
                continue
            counts["valid_full_lot_books"] += 1
            row["valid_books"] += 1
            gap(last_valid,token,raw["received_ms"],"valid_gap",row)
        if footer is None or footer.get("complete") is not True or footer.get("events") != events:
            raise ValueError("incomplete research tape")
    after = path.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino) != (
            after.st_size,after.st_mtime_ns,after.st_ino):
        raise ValueError("tape changed during audit")

    rows = [{"symbol":contracts[token].symbol,**row} for token,row in stats.items()]
    rows.sort(key=lambda r:(-r.get("valid_gap_over_5s",0),-r.get("raw_gap_over_5s",0),r["symbol"]))
    return {"session_date":header["date"],"events":events,"compressed_bytes":before.st_size,
            "recorded_span_ms":last_ms-first_ms if first_ms is not None else None,
            "contracts":len(contracts),"contracts_with_raw_frames":sum(r["raw_frames"]>0 for r in stats.values()),
            "contracts_with_valid_books":sum(r["valid_books"]>0 for r in stats.values()),
            "recorded_min_lot":header["min_lot"],"counts":dict(counts),
            "reset_reasons":dict(reset_reasons),"top_cadence_issues":rows[:20],
            "all_contracts":rows,
            "scope":"SCANNER_DELIVERED_EVENTS_ONLY",
            "gap_semantics":"Between observed receipts within one stream/sequence segment; no silence before first or after last quote is counted.",
            "valid_book_semantics":"Full-lot book validation before entry friction or underlying-pair qualification; invalid frames are not interpolated."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape")
    parser.add_argument("--include-all-contracts",action="store_true")
    args = parser.parse_args()
    result = audit(args.tape)
    if not args.include_all_contracts:
        result.pop("all_contracts")
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
