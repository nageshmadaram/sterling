"""Run isolated StepUp Next paper challenger on completed Kite captures.

A paired file may be supplied, but its source/PHP field is never read.
Append-only lifecycle JSONL and a final summary are written into a new
research directory. No broker connection, execution, or production writes.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
import os
from pathlib import Path

from app.engines.stepup import STEPUP_UNIVERSE_42
from scripts.evaluate_stepup_standalone import clock, ms, positive, ticks
from scripts.stepup_next_paper_session import NextPaperSession, VERSION


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_universe(path, day):
    doc = json.loads(path.read_text(encoding="utf-8"))
    selected = clock(doc["selected_at"])
    if selected.date() != day:
        raise ValueError("wrong contract selection day")
    result = {}
    keys = set()
    tokens = set()
    for key, c in doc["contracts"].items():
        if (not isinstance(c, dict) or key != c.get("key") or key.split(":")[0] not in ("NFO", "BFO")
                or c.get("symbol") not in STEPUP_UNIVERSE_42 or c.get("side") not in ("CE", "PE")
                or type(c.get("lot_size")) is not int or c["lot_size"] <= 0
                or type(c.get("instrument_token")) is not int or c["instrument_token"] <= 0
                or not positive(c.get("strike")) or date.fromisoformat(c["expiry"]) <= day):
            raise ValueError("invalid option master record")
        ident = (c["symbol"], c["side"])
        if ident in result or key in keys or c["instrument_token"] in tokens:
            raise ValueError("duplicate option contract")
        result[ident] = c
        keys.add(key)
        tokens.add(c["instrument_token"])
    if not result:
        raise ValueError("no contracts")
    for symbol, side in result:
        other = result.get((symbol, "PE" if side == "CE" else "CE"))
        c = result[symbol, side]
        if other is None or (other["strike"], other["expiry"]) != (c["strike"], c["expiry"]):
            raise ValueError("unpaired strike/expiry")
    return selected, result


def run(day, kite, universe, tape, output, capital, slippage_bps, *, economic=False, quality_research=False, exhaustion_research=False, utilization_research=False):
    day_value = date.fromisoformat(day)
    selected, contracts = read_universe(universe, day_value)
    inputs = {"kite": kite, "universe": universe, "tape": tape}
    fingerprints = {name: digest(path) for name, path in inputs.items()}
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {"day": day, "version": VERSION, "input_mode": "KITE_ONLY",
                "input_sha256": fingerprints, "capital_per_policy": capital,
                "slippage_bps_per_side": slippage_bps, "live_execution": False,
                "economic_challengers": economic, "quality_research": quality_research, "exhaustion_research": exhaustion_research, "utilization_research": utilization_research,
                "account_scope": "caller_supplied_capture_not_independently_verified"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    stats = Counter()
    with (output / "events.jsonl").open("x", encoding="utf-8") as ledger:
        def sink(event):
            ledger.write(json.dumps(event, allow_nan=False, sort_keys=True) + "\n")
            ledger.flush()

        session = NextPaperSession(day, contracts, capital, slippage_bps, sink, economic=economic, quality_research=quality_research, exhaustion_research=exhaustion_research, utilization_research=utilization_research)
        stream = iter(ticks(tape, day, stats))
        next_tick = next(stream, None)

        def consume(stamp):
            nonlocal next_tick
            while next_tick is not None and next_tick[1].received_ms <= stamp:
                symbol, sample = next_tick
                session.tick(symbol, sample)
                next_tick = next(stream, None)

        with kite.open(encoding="utf-8") as fh:
            for line in fh:
                record = json.loads(line)
                frame = record.get("kite")
                if frame is None:
                    stats["missing_quote_batches"] += 1
                    continue
                started, receipt = clock(frame["request_started"]), clock(frame["response_received"])
                if started.date() != day_value or receipt.date() != day_value or receipt < started:
                    raise ValueError("noncausal frame")
                if receipt <= selected:
                    continue
                consume(ms(started))
                session.begin_request(started)
                consume(ms(receipt))
                options = frame.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("invalid option quote mapping")
                session.end_request(receipt, options)
                stats["option_frames"] += 1
        # Remaining ticks cannot create fills, but may invalidate a still
        # pending entry or request an exit that remains unresolved.
        while next_tick is not None:
            symbol, sample = next_tick
            session.tick(symbol, sample)
            next_tick = next(stream, None)
        if not stats["option_frames"]:
            raise ValueError("no post-selection option frames")
        result = session.finish()
        os.fsync(ledger.fileno())
    if any(digest(path) != fingerprints[name] for name, path in inputs.items()):
        raise ValueError("capture changed during replay; no final report published")
    result.update(manifest=manifest, input_audit=dict(stats),
                  integrity_status=("INPUT_ISSUES" if stats["invalid_tape_rows"] or
                      stats["nonmonotonic_or_duplicate_tape_rows"] or stats["missing_quote_batches"]
                      else "NO_COUNTED_PARSE_OR_MISSING_BATCH_ISSUES"),
                  qualification="Research quote proxies only. Complete session coverage and capture account identity must be verified independently.")
    # A missing report.json means aborted/incomplete run; never infer success
    # from the presence of a manifest or a partially populated event ledger.
    with (output / "report.json").open("x", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, allow_nan=False)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day", required=True)
    ap.add_argument("--kite", type=Path, required=True)
    ap.add_argument("--universe", type=Path, required=True)
    ap.add_argument("--tape", type=Path, required=True)
    ap.add_argument("--capital", type=float, required=True)
    ap.add_argument("--slippage-bps", type=float, default=25)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--economic", action="store_true", help="Include predeclared net-economic entry challengers")
    ap.add_argument("--quality-research", action="store_true", help="Include quality entry and isolated exit challengers")
    ap.add_argument("--exhaustion-research", action="store_true", help="Include frozen exhaustion initial-only quote challengers")
    ap.add_argument("--utilization-research", action="store_true", help="Include separate capital utilization challengers")
    args = ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        ap.error("STERLING_LIVE_EXECUTION=0 required")
    result = run(args.day, args.kite, args.universe, args.tape,
                 args.output, args.capital, args.slippage_bps, economic=args.economic, quality_research=args.quality_research, exhaustion_research=args.exhaustion_research, utilization_research=args.utilization_research)
    print(json.dumps({**result, "policies": {key: {k: v for k, v in value.items() if k != "trades"}
        for key, value in result["policies"].items()}}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
