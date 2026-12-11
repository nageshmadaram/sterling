"""Read-only full-universe Kite quote capture with original receipt clocks.

Each request is an independent observation. Shards are NEVER combined into
a synthetic simultaneous frame. The resulting raw shard format needs an
asynchronous replay adapter; do not feed it to the single-frame paper runner.
Requires a real dated universe mapping and an isolated authenticated account.
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, time as wall_time
import hashlib
import json
import os
from pathlib import Path
import time
from zoneinfo import ZoneInfo

from app.services.exchanges.kite import accounts
from scripts.stepup_capture_scope import account_scope, select_account
from scripts.stepup_unified_universe import read_spec
from scripts.stepup_option_quotes import choose_contracts, summarize_option_quote

IST = ZoneInfo("Asia/Kolkata")
MAX_KEYS = 500
MIN_START_INTERVAL = 1.1
FIELDS = ("last_price", "ohlc", "last_trade_time", "exchange_timestamp",
          "timestamp", "instrument_token", "volume", "oi")


def now():
    return datetime.now(IST)


class QuoteReader:
    def __init__(self, client, log):
        self.client = client
        self.log = log
        self.last_start = None
        self.sequence = 0
        self.missing = 0

    async def read(self, keys, phase):
        keys = list(keys)
        if not keys or len(keys) > MAX_KEYS or len(set(keys)) != len(keys):
            raise ValueError("invalid quote request size or duplicate key")
        if self.last_start is not None:
            await asyncio.sleep(max(0, MIN_START_INTERVAL - (time.monotonic() - self.last_start)))
        started = now()
        self.last_start = time.monotonic()
        self.sequence += 1
        error = None
        try:
            raw = await asyncio.wait_for(self.client.get_quote(keys), timeout=20)
            if not isinstance(raw, dict):
                raise ValueError("quote response not a mapping")
        except Exception as exc:
            raw = {}
            error = type(exc).__name__
        received = now()
        rows = {}
        for key in keys:
            quote = raw.get(key)
            if isinstance(quote, dict):
                rows[key] = {**{f: quote[f] for f in FIELDS if f in quote},
                             "option_depth": summarize_option_quote(quote)}
        missing = [k for k in keys if k not in rows]
        self.missing += len(missing)
        record = {"schema": 1, "sequence": self.sequence, "phase": phase,
                  "request_started": started.isoformat(), "response_received": received.isoformat(),
                  "requested_keys": keys, "missing_keys": missing, "error": error,
                  "quotes": rows}
        self.log.write(json.dumps(record, default=str, allow_nan=False) + "\n")
        self.log.flush()
        if error:
            raise RuntimeError("quote request failed: " + error)
        return record


def partition(keys):
    keys = tuple(keys)
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate capture keys")
    return [keys[i:i+MAX_KEYS] for i in range(0,len(keys),MAX_KEYS)]


async def run(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0" or not args.authorized:
        raise SystemExit("isolated read-only authorized market-data access required")
    if args.interval < 15:
        raise SystemExit("minimum cycle interval is 15 seconds")
    started = now()
    end = datetime.fromisoformat(args.end)
    if (end.tzinfo is None or end.astimezone(IST).date() != started.date()
            or not started < end <= datetime.combine(started.date(),wall_time(15,30),IST)):
        raise SystemExit("capture requires a future same-session market close deadline")
    if not wall_time(9,15) <= started.time() < wall_time(15,30):
        raise SystemExit("start during regular market session; no post-close proxy")
    root = Path(os.environ["STERLING_STATE_ROOT"]).resolve()
    db = Path(os.environ["STERLING_DB_PATH"]).resolve()
    if not db.is_relative_to(root):
        raise SystemExit("database must be inside isolated research state root")
    spec_bytes = args.universe_spec.read_bytes()
    spec = read_spec(args.universe_spec, started.date())
    if args.universe_spec.read_bytes() != spec_bytes:
        raise SystemExit("universe spec changed during read")
    if not spec["quote_keys"] or not spec["option_exchanges"]:
        raise SystemExit("explicit broker quote and exchange mappings required")
    output = args.output.resolve()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output/"universe-spec.json").write_bytes(spec_bytes)
    accounts.bootstrap()
    account = select_account(accounts.live_accounts(), args.account_scope)
    scope = account_scope(account)
    client = await accounts.acquire_client(account)
    reader = None
    selected = {}
    cycles = 0
    status = "INCOMPLETE"
    try:
        masters = {}
        for exchange in sorted(set(spec["option_exchanges"].values())):
            rows = await asyncio.wait_for(client.get_pcr_instrument_master(exchange),timeout=30)
            if not isinstance(rows,list) or not rows:
                raise ValueError("missing actual instrument master: "+exchange)
            masters[exchange] = rows
        # The master is captured, not reconstructed from today's assumed symbols.
        master_path = output/"broker-option-master.json"
        master_path.write_text(json.dumps(masters,default=str,allow_nan=False))
        with (output/"quote-shards.jsonl").open("x",encoding="utf-8") as log:
            reader = QuoteReader(client,log)
            by_key = {k:s for s,k in spec["quote_keys"].items()}
            spots, receipts = {}, {}
            for keys in partition(by_key):
                if now() >= end:
                    raise ValueError("session ended before contract selection")
                frame = await reader.read(keys,"selection_underlying")
                for key, q in frame["quotes"].items():
                    sym = by_key[key]
                    spots[sym] = q
                    receipts[sym] = frame["response_received"]
            selected = choose_contracts(masters,spots,started.date().isoformat(),
                         neighbors=args.strike_neighbors,symbols=spec["tradable_types"],
                         option_exchanges=spec["option_exchanges"])
            missing = sorted(set(spec["tradable_types"]) -
                             {c["symbol"] for c in selected.values()})
            (output/"option-universe.json").write_text(json.dumps({
                "selected_at":now().isoformat(),"account_scope":scope,
                "underlying_receipt":max(receipts.values()) if receipts else None,
                "underlying_receipts_by_symbol":receipts,"contracts":selected,
                "missing_tradable_symbols":missing,"unsupported_index_policies":spec["unsupported_index_policies"],
                "raw_shards_only":True,"master_sha256":hashlib.sha256(master_path.read_bytes()).hexdigest()
                },indent=2,allow_nan=False)+"\n")
            if missing or set(receipts)!=set(spec["symbols"]):
                raise ValueError("incomplete universe selection; see option-universe.json")
            keys = [*by_key,*selected]
            groups = partition(keys)
            while now() < end:
                cycle_start = time.monotonic()
                completed = True
                for group in groups:
                    if now() >= end:
                        completed = False
                        break
                    await reader.read(group,"market_observation")
                if completed:
                    cycles += 1
                if args.probe or not completed:
                    break
                remaining = min(args.interval-(time.monotonic()-cycle_start),
                                (end-now()).total_seconds())
                if remaining > 0:
                    await asyncio.sleep(remaining)
            status = "RAW_CAPTURE_COMPLETE" if cycles else "INCOMPLETE"
    finally:
        try:
            await accounts.release_client(str(account.id))
        finally:
            (output/"capture-summary.json").write_text(json.dumps({
                "status":status,"started":started.isoformat(),"ended":now().isoformat(),
                "scheduled_end":end.isoformat(),"account_scope":scope,"probe":args.probe,
                "option_capture_requested":True,"option_contracts_selected":len(selected),
                "completed_cycles":cycles,"quote_requests":reader.sequence if reader else 0,
                "missing_quote_observations":reader.missing if reader else None,
                "universe_sha256":hashlib.sha256(spec_bytes).hexdigest(),
                "live_execution":False,"promotion_eligible":False,
                "format":"independent_raw_quote_shards_v1",
                "qualification":"Requires asynchronous replay adapter and independently captured full-universe ticker evidence."
            },indent=2,allow_nan=False)+"\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--universe-spec",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--end",required=True)
    p.add_argument("--interval",type=int,default=15)
    p.add_argument("--strike-neighbors",type=int,choices=(0,1),default=0)
    p.add_argument("--account-scope")
    p.add_argument("--authorized",action="store_true")
    p.add_argument("--probe",action="store_true")
    asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    main()
