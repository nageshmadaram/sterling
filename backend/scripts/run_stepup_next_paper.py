"""Run isolated StepUp Next paper challenger on completed Kite captures.

A paired file may be supplied. The source/PHP field is read only by an explicitly enabled isolated benchmark; standalone policies never consume it.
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
import shutil

from app.engines.stepup import STEPUP_UNIVERSE_42
from scripts.evaluate_stepup_standalone import clock, ms, positive, ticks, depth
from scripts.stepup_next_paper_session import NextPaperSession, VERSION


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_expanded_universe(path, day, *, symbols=STEPUP_UNIVERSE_42):
    allowed = frozenset(symbols)
    doc = json.loads(path.read_text(encoding="utf-8"))
    selected = clock(doc["selected_at"])
    if selected.date() != day:
        raise ValueError("wrong contract selection day")
    result = {}
    groups = {}
    keys = set()
    tokens = set()
    for key, c in doc["contracts"].items():
        if (not isinstance(c, dict) or key != c.get("key") or key.split(":")[0] not in ("NFO", "BFO")
                or c.get("symbol") not in allowed or c.get("side") not in ("CE", "PE")
                or type(c.get("lot_size")) is not int or c["lot_size"] <= 0
                or type(c.get("instrument_token")) is not int or c["instrument_token"] <= 0
                or not positive(c.get("strike")) or date.fromisoformat(c["expiry"]) <= day):
            raise ValueError("invalid option master record")
        ident = (c["symbol"], c["side"])
        offset = c.get("strike_offset",0)
        if type(offset) is not int or offset not in (-1,0,1):
            raise ValueError("invalid strike offset")
        group = groups.setdefault(ident,{})
        if offset in group or key in keys or c["instrument_token"] in tokens:
            raise ValueError("duplicate option contract")
        group[offset] = c
        if offset==0:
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
    for ident, group in groups.items():
        if ident not in result:
            raise ValueError("missing primary contract")
        sym,side=ident
        other=groups.get((sym,"PE" if side=="CE" else "CE"),{})
        if set(group)!=set(other):
            raise ValueError("unpaired alternate contracts")
        primary=group[0]
        strikes=set()
        for offset,c in group.items():
            pair=other[offset]
            if (c["strike"],c["expiry"])!=(pair["strike"],pair["expiry"]) or c["expiry"]!=primary["expiry"]:
                raise ValueError("invalid alternate expiry or pair")
            if c["strike"] in strikes or (offset and offset*(c["strike"]-primary["strike"])<=0):
                raise ValueError("invalid alternate strike ordering")
            strikes.add(c["strike"])
    return selected, result, {ident:tuple(g[k] for k in sorted(g)) for ident,g in groups.items()}


def read_universe(path,day):
    selected, primary, _ = read_expanded_universe(path,day)
    return selected,primary


def run(day, kite, universe, tape, output, capital, slippage_bps, *, economic=False, quality_research=False, exhaustion_research=False, utilization_research=False, paired_benchmark=False, pullback_research=False, strike_research=False, account_risk_research=False, portfolio_research=False, expected_commit=None, minimum_free_bytes=0, universe_spec=None, context_config=None):
    if expected_commit is not None:
        import re
        import subprocess
        if not re.fullmatch(r"[0-9a-f]{40}",expected_commit):
            raise ValueError("expected full source commit SHA")
        source_root=Path(__file__).resolve().parents[2]
        def git(*args):
            return subprocess.check_output(["git","-C",str(source_root),*args],text=True).strip()
        if git("rev-parse","HEAD")!=expected_commit or git("status","--porcelain","--untracked-files=normal"):
            raise ValueError("frozen source checkout mismatch or dirty worktree")
    day_value = date.fromisoformat(day)
    spec = None
    if universe_spec is not None:
        from scripts.stepup_unified_universe import read_spec
        spec = read_spec(universe_spec, day_value)
        if paired_benchmark:
            raise ValueError("expanded universe requires independent comparison lanes")
    if context_config is not None and spec is None:
        raise ValueError('context research requires dated universe spec')
    settings = json.loads(context_config.read_text()) if context_config is not None else None
    allowed = spec['tradable_types'] if spec is not None else STEPUP_UNIVERSE_42
    selected, contracts, alternatives = read_expanded_universe(universe, day_value, symbols=allowed)
    if spec is not None:
        missing = sorted(set(allowed) - {s for s, side in contracts})
        if missing:
            raise ValueError('missing paired contracts for dated universe: ' + ', '.join(missing))
    all_contracts = [c for group in alternatives.values() for c in group]
    universe_doc=json.loads(universe.read_text())
    scope=universe_doc.get("account_scope")
    expected_name=f"{day}_{scope}.jsonl" if scope is not None else None
    if scope is not None:
        import re
        if not isinstance(scope,str) or not re.fullmatch(r"[0-9a-f]{24}",scope) or tape.name!=expected_name:
            raise ValueError("capture and ticker filename scope mismatch")
    inputs = {"kite": kite, "universe": universe, "tape": tape}
    if universe_spec is not None:
        inputs["universe_spec"] = universe_spec
    if context_config is not None:
        inputs["context_config"] = context_config
    fingerprints = {name: digest(path) for name, path in inputs.items()}
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    def require_output_space():
        if minimum_free_bytes and shutil.disk_usage(output).free < minimum_free_bytes:
            raise ValueError("research output storage reserve exhausted; no final report")
    require_output_space()
    manifest = {"day": day, "version": VERSION, "input_mode": "PAIRED_BENCHMARK_ISOLATED" if paired_benchmark else "KITE_ONLY",
                "input_sha256": fingerprints, "capital_per_policy": capital, "source_commit": expected_commit,
                "slippage_bps_per_side": slippage_bps, "live_execution": False,
                "economic_challengers": economic, "quality_research": quality_research, "exhaustion_research": exhaustion_research, "utilization_research": utilization_research, "pullback_research": pullback_research, "strike_research": strike_research, "account_risk_research": account_risk_research, "portfolio_research": portfolio_research,
                "account_scope": scope, "account_scope_status": "MATCHED_CAPTURE_METADATA_AND_TAPE_FILENAME" if scope else "UNVERIFIED_LEGACY_CAPTURE"}
    if spec is not None:
        manifest.update(expected_tradable_symbols=len(allowed), universe_source=spec["source"],
                        unsupported_index_policies=spec["unsupported_index_policies"])
    if settings is not None:
        manifest["context_settings"] = settings
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    stats = Counter()
    full_lot = Counter()
    first_frame = last_frame = None
    max_gap_ms = 0
    with (output / "events.jsonl").open("x", encoding="utf-8") as ledger:
        event_count = 0
        def sink(event):
            nonlocal event_count
            if event_count % 128 == 0:
                require_output_space()
            event_count += 1
            ledger.write(json.dumps(event, allow_nan=False, sort_keys=True) + "\n")
            ledger.flush()

        session = NextPaperSession(day, contracts, capital, slippage_bps, sink, economic=economic, quality_research=quality_research, exhaustion_research=exhaustion_research, utilization_research=utilization_research, pullback_research=pullback_research, strike_research=strike_research, account_risk_research=account_risk_research, portfolio_research=portfolio_research, alternatives=alternatives,
                                   instrument_types=spec['tradable_types'] if spec is not None else None,
                                   context_spec=spec if settings is not None else None, context_settings=settings)
        benchmark = None
        sources = []
        if paired_benchmark:
            from scripts.stepup_next_reference_comparator import PairedReferenceSession
            benchmark = PairedReferenceSession(day_value, contracts, capital, slippage_bps, session.emit)
        stream = iter(ticks(tape, day, stats, symbols=spec['symbols'] if spec is not None else allowed))
        next_tick = next(stream, None)

        def consume(stamp):
            nonlocal next_tick
            while True:
                tick_at = next_tick[1].received_ms if next_tick is not None else float("inf")
                source_at = sources[0][0] if sources else float("inf")
                if min(tick_at,source_at)>stamp:
                    break
                if source_at<tick_at:
                    _, source = sources.pop(0)
                    benchmark.source(source)
                else:
                    symbol, sample = next_tick
                    session.tick(symbol, sample)
                    if benchmark is not None:
                        benchmark.tick(symbol,sample)
                    next_tick = next(stream,None)

        with kite.open(encoding="utf-8") as fh:
            for line in fh:
                record = json.loads(line)
                if benchmark is not None:
                    source = record.get("source")
                    if isinstance(source,dict) and source.get("response_received"):
                        sources.append((ms(clock(source["response_received"])),source))
                        sources.sort(key=lambda x:x[0])
                    else:
                        stats["missing_source_batches"]+=1
                        if record.get("pair_completed"):
                            missing={"response_received":record["pair_completed"],"complete":False}
                            sources.append((ms(clock(missing["response_received"])),missing))
                            sources.sort(key=lambda x:x[0])
                frame = record.get("kite")
                if frame is None:
                    stats["missing_quote_batches"] += 1
                    if record.get("pair_completed"):
                        consume(ms(clock(record["pair_completed"])))
                    continue
                started, receipt = clock(frame["request_started"]), clock(frame["response_received"])
                if started.date() != day_value or receipt.date() != day_value or receipt < started:
                    raise ValueError("noncausal frame")
                if receipt <= selected:
                    consume(ms(receipt))
                    continue
                consume(ms(started))
                session.begin_request(started)
                if benchmark is not None:
                    benchmark.begin(started)
                consume(ms(receipt))
                options = frame.get("options") or {}
                if not isinstance(options, dict):
                    raise ValueError("invalid option quote mapping")
                if receipt.time().isoformat() >= "09:15:00" and receipt.time().isoformat() < "15:30:00":
                    if first_frame is None:
                        first_frame=receipt
                    if last_frame is not None:
                        max_gap_ms=max(max_gap_ms,ms(receipt)-ms(last_frame))
                    last_frame=receipt
                    for c in all_contracts:
                        q=depth(options.get(c["key"]),c,receipt)
                        if q is not None and min(q[2],q[3])>=c["lot_size"]:
                            full_lot[c["key"]]+=1
                session.end_request(receipt, options)
                if benchmark is not None:
                    benchmark.end(started,receipt,options)
                stats["option_frames"] += 1
        # Remaining ticks cannot create fills, but may invalidate a still
        # pending entry or request an exit that remains unresolved.
        consume(10**16)
        if not stats["option_frames"]:
            raise ValueError("no post-selection option frames")
        # Finish the reference before session finalization so the event
        # count in the common report includes benchmark events.
        benchmark_result = benchmark.finish(max(session.last_receipt,
            ms(benchmark.last_source) if benchmark.last_source else -1)) if benchmark is not None else None
        result = session.finish()
        if benchmark_result is not None:
            result["php_benchmark"] = benchmark_result
        os.fsync(ledger.fileno())
    if any(digest(path) != fingerprints[name] for name, path in inputs.items()):
        raise ValueError("capture changed during replay; no final report published")
    result.update(manifest=manifest, input_audit=dict(stats),
                  capture_coverage={"first_regular_option_frame":first_frame.isoformat() if first_frame else None,
                     "last_regular_option_frame":last_frame.isoformat() if last_frame else None,
                     "max_regular_frame_gap_ms":max_gap_ms,
                     "full_lot_frames_per_contract":{c["key"]:full_lot[c["key"]] for c in all_contracts},
                     "contracts_with_full_lot_depth":len(full_lot),
                     "selected_contracts":len(all_contracts), "primary_contracts":len(contracts)},
                  integrity_status=("INPUT_ISSUES" if stats["invalid_tape_rows"] or
                      stats["nonmonotonic_or_duplicate_tape_rows"] or stats["missing_quote_batches"] or stats["missing_source_batches"]
                      else "NO_COUNTED_PARSE_OR_MISSING_BATCH_ISSUES"),
                  qualification="Research quote proxies only. Complete session coverage and capture account identity must be verified independently.")
    # A missing report.json means aborted/incomplete run; never infer success
    # from the presence of a manifest or a partially populated event ledger.
    require_output_space()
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
    ap.add_argument("--paired-benchmark", action="store_true", help="Isolated observed PHP initial-only comparator")
    ap.add_argument("--pullback-research", action="store_true", help="Include causal pullback entry challenger")
    ap.add_argument("--strike-research",action="store_true",help="Require recorded adjacent strikes and compare isolated risk lanes")
    ap.add_argument("--account-risk-research",action="store_true",help="Evaluate account risk qualification with primary contracts only")
    ap.add_argument("--portfolio-research", action="store_true", help="Compare independent shared-budget two-slot portfolios")
    ap.add_argument("--expected-commit",help="Require clean checkout of full frozen research commit")
    ap.add_argument("--universe-spec",type=Path,help="Independently dated instrument and sector listing for expanded replay")
    ap.add_argument("--context-config",type=Path,help="Predeclared context settings JSON for matched selection lanes")
    args = ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        ap.error("STERLING_LIVE_EXECUTION=0 required")
    result = run(args.day, args.kite, args.universe, args.tape,
                 args.output, args.capital, args.slippage_bps, economic=args.economic, quality_research=args.quality_research, exhaustion_research=args.exhaustion_research, utilization_research=args.utilization_research, paired_benchmark=args.paired_benchmark, pullback_research=args.pullback_research, strike_research=args.strike_research, account_risk_research=args.account_risk_research, portfolio_research=args.portfolio_research, expected_commit=args.expected_commit, universe_spec=args.universe_spec, context_config=args.context_config)
    print(json.dumps({**result, "policies": {key: {k: v for k, v in value.items() if k != "trades"}
        for key, value in result["policies"].items()}}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
