"""Authorized synchronized source/Kite observation capture, research-only.

The source page is a comparator, never a trading input. One batch quote
request and one reference request per interval. No order methods, no
production writes; bootstrap must point at an isolated research database.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError

from capture_stepup_reference import IST, capture, clock
from stepup_option_quotes import choose_contracts, summarize_option_quote
from app.engines.stepup import STEPUP_UNIVERSE_42
from app.services import stepup_signals
from app.services.exchanges.kite import accounts
from scripts.stepup_capture_scope import account_scope, select_account

QUOTE_FIELDS = ("last_price", "ohlc", "last_trade_time",
                "exchange_timestamp", "timestamp", "instrument_token")


async def capture_quotes(client, keys, contracts=None):
    started = clock()
    contracts = contracts or {}
    quotes = await asyncio.wait_for(client.get_quote([*keys, *contracts]), timeout=20)
    received = clock()
    if not isinstance(quotes, dict):
        raise ValueError("Kite quote response is not a mapping")
    result = {
        sym: {field: quotes[key][field] for field in QUOTE_FIELDS
              if field in quotes[key]}
        for sym, key in zip(STEPUP_UNIVERSE_42, keys)
        if isinstance(quotes.get(key), dict)
    }
    options = {key: summarize_option_quote(quotes.get(key)) for key in contracts}
    return {"request_started": started, "response_received": received,
            "rows": result, "count": len(result), "options": options}


async def run(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Research process requires STERLING_LIVE_EXECUTION=0")
    if not args.authorized:
        raise SystemExit("Confirm permitted automated access before capture")
    if args.interval < 5 or (args.interval < 15 and not args.allow_five_second):
        raise SystemExit("Interval must be >=15s unless 5s access is explicitly permitted")
    if args.interval > 60:
        raise SystemExit("Interval must be <=60 seconds for this research")
    end = datetime.fromisoformat(args.end)
    if end.tzinfo is None or end.astimezone(IST).date() != datetime.now(IST).date():
        raise SystemExit("End must be a timezone-aware timestamp for today's session")
    if not 0 < (end - datetime.now(IST)).total_seconds() <= 8 * 3600:
        raise SystemExit("Capture must end within the next 8 hours")
    root = Path(os.environ["STERLING_STATE_ROOT"]).resolve()
    db_path = Path(os.environ["STERLING_DB_PATH"]).resolve()
    if not db_path.is_relative_to(root):
        raise SystemExit("Database must be inside the isolated research state root")

    accounts.bootstrap()
    try:
        account = select_account(accounts.live_accounts(), getattr(args,"account_scope",None))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    scope = account_scope(account)
    print("ACCOUNT_SCOPE_VERIFIED", scope, flush=True)
    client = await accounts.acquire_client(account)
    keys = [stepup_signals._quote_key(sym) for sym in STEPUP_UNIVERSE_42]
    args.output.mkdir(parents=True, mode=0o700, exist_ok=True)
    count = complete = consecutive_missing = 0
    max_consecutive_missing = 0
    started = clock()
    contracts = {}
    master_task = None
    master_resolved = False
    option_capture_disabled = False
    selected_count = 0
    observed_options = 0

    async def get_masters():
        results = {}
        for exchange in ("NFO", "BFO"):
            try:
                results[exchange] = await asyncio.wait_for(
                    client.get_pcr_instrument_master(exchange), timeout=30)
            except Exception as exc:
                print("OPTION_MASTER_UNAVAILABLE", exchange, type(exc).__name__, flush=True)
        return results

    try:
        if args.options:
            master_task = asyncio.create_task(get_masters())
        with (args.output / "paired.jsonl").open("x", encoding="utf-8") as log:
            while datetime.now(IST) < end:
                tic = time.monotonic()
                before = clock()
                source, kite = await asyncio.gather(
                    asyncio.to_thread(capture, args.output),
                    capture_quotes(client, keys, contracts),
                    return_exceptions=True,
                )
                record = {"sequence": count + 1, "pair_started": before,
                          "pair_completed": clock(),
                          "source": source if isinstance(source, dict) else None,
                          "kite": kite if isinstance(kite, dict) else None,
                          "source_error": type(source).__name__ if isinstance(source, BaseException) else None,
                          "source_http_status": source.code if isinstance(source, HTTPError) else None,
                          "kite_error": type(kite).__name__ if isinstance(kite, BaseException) else None}
                if isinstance(source, dict) and isinstance(kite, dict):
                    source_clock = datetime.fromisoformat(source["response_received"])
                    kite_clock = datetime.fromisoformat(kite["response_received"])
                    record["receipt_skew_ms"] = round(abs(
                        (source_clock - kite_clock).total_seconds()) * 1000)
                log.write(json.dumps(record, default=str, allow_nan=False) + "\n")
                log.flush()
                count += 1
                valid = (isinstance(source, dict) and source.get("complete") is True
                         and isinstance(kite, dict) and kite.get("count") == 42)
                complete += int(valid)
                if (master_task is not None and not master_resolved
                        and master_task.done() and isinstance(kite, dict)
                        and kite.get("count") == 42):
                    masters = master_task.result()
                    contracts = choose_contracts(masters, kite["rows"],
                                                 datetime.now(IST).date().isoformat(), neighbors=getattr(args,"strike_neighbors",0))
                    master_resolved = True
                    selected_count = len(contracts)
                    (args.output / "option-universe.json").write_text(json.dumps(
                        {"selected_at": clock(), "underlying_receipt": kite["response_received"],
                         "account_scope": scope,
                         "policy": "nearest non-same-day expiry, common nearest strike plus optional adjacent pairs",
                         "strike_neighbors": getattr(args,"strike_neighbors",0),
                         "contracts": contracts, "eligible_symbols": len({c["symbol"] for c in contracts.values()}),
                         "qualification": "Frozen from observed current-session master and available underlying prices; no retrospective reselection."},
                        indent=2, allow_nan=False) + "\n")
                    print("OPTION_UNIVERSE", len(contracts), "CONTRACTS", flush=True)
                consecutive_missing = 0 if valid else consecutive_missing + 1
                max_consecutive_missing = max(max_consecutive_missing, consecutive_missing)
                if count == 1 or count % 12 == 0 or not valid:
                    print("PAIR", count, "COMPLETE=", complete,
                          "SOURCE=", source.get("page_update_times") if isinstance(source, dict) else record["source_error"],
                          "KITE=", kite.get("count") if isinstance(kite, dict) else record["kite_error"],
                          "AT=", record["pair_completed"], flush=True)
                # Access restrictions are terminal. Transient partial rows and
                # network errors are retained and never retried faster than the
                # configured interval. A sustained outage is not a valid session.
                if isinstance(source, HTTPError) and source.code in (401, 403, 429):
                    raise SystemExit(f"STOP: Reference access restriction HTTP {source.code}")
                if isinstance(kite, BaseException) and type(kite).__name__ in (
                    "KiteTokenError", "KitePermissionError", "TokenException", "PermissionException"
                ):
                    raise SystemExit("STOP: Broker authentication or permission failure")
                if args.probe:
                    if not valid:
                        raise SystemExit("PROBE_FAILED: incomplete synchronized pair")
                    observed_options = sum(isinstance(q, dict) for q in kite.get("options", {}).values())
                    if not args.options or (selected_count > 0 and observed_options == selected_count):
                        print("PAIRED_COLLECTOR_PROBE=PASS", "RECEIPT_SKEW_MS=", record["receipt_skew_ms"],
                              "OPTION_QUOTES=", observed_options, flush=True)
                        break
                    if count >= 6 or (master_resolved and not selected_count):
                        raise SystemExit("PROBE_FAILED: option metadata/quote coverage incomplete")
                elif contracts and (isinstance(kite, BaseException) or (isinstance(kite, dict) and kite.get("count") != 42)):
                    # Do not sacrifice the primary paired dataset because the
                    # optional expanded request failed. Next normal interval
                    # resumes the original underlying-only request.
                    contracts = {}
                    option_capture_disabled = True
                    print("OPTION_CAPTURE_DISABLED: expanded quote request incomplete", flush=True)
                if consecutive_missing >= 10:
                    raise SystemExit("STOP: ten consecutive incomplete pairs; inspect capture log")
                # Never issue requests faster than the chosen start-to-start
                # interval; never catch up missed observations with bursts.
                remaining = min(args.interval - (time.monotonic() - tic),
                                (end - datetime.now(IST)).total_seconds())
                if remaining > 0:
                    await asyncio.sleep(remaining)
            if args.probe and args.options and not (selected_count > 0 and observed_options == selected_count):
                raise SystemExit("PROBE_FAILED: option quote coverage incomplete before deadline")
    finally:
        if master_task is not None and not master_task.done():
            master_task.cancel()
            await asyncio.gather(master_task, return_exceptions=True)
        await accounts.release_client(str(account.id))
        (args.output / "capture-summary.json").write_text(json.dumps(
            {"started": started, "ended": clock(), "account_scope": scope, "pairs": count,
             "complete_pairs": complete, "incomplete_pairs": count - complete,
             "max_consecutive_incomplete_pairs": max_consecutive_missing,
             "probe": args.probe, "option_capture_requested": args.options,
             "option_contracts_selected": selected_count, "option_capture_disabled": option_capture_disabled,
             "interval_seconds": args.interval,
             "scheduled_end": end.isoformat(), "live_execution": False,
             "qualification": "Snapshot observations only; exact source sampling and tick completeness not established."},
            indent=2) + "\n")
        print("CAPTURE_ENDED", count, "COMPLETE_PAIRS=", complete, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--end", required=True)
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--allow-five-second", action="store_true")
    parser.add_argument("--probe", action="store_true", help="Validate one real pair and exit")
    parser.add_argument("--account-scope", help="Expected 24-hex tenant/account tape scope")
    parser.add_argument("--strike-neighbors",type=int,choices=(0,1),default=0,help="Include adjacent same-expiry CE/PE pairs")
    parser.add_argument("--options", action="store_true", help="Capture frozen option top-of-book quotes in the same batch")
    asyncio.run(run(parser.parse_args()))
