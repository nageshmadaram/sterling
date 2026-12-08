"""Read-only sampled Kite quote paper experiment for frozen Snapback index contracts.

Run during a regular session. No order methods are used. Captures observed
bid/ask/depth and then replays the canonical one-minute spot signal on the
captured timeline. Sampled quotes are not a complete exchange tick tape.
Independent contract allocations; no live eligibility.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime, date, time as clock
from pathlib import Path

from scripts import backtest_snapback_timeframes as base
from app.engines.snapback.intraday import evaluate_intraday, make_plan
from app.engines.snapback.intraday_economics import modeled_option_order_charges
from app.services.kite_engine.market_hours import is_trading_day

MAX_AGE = 5.0
POLL_SECONDS = 2.0
NAMES = {
    "NIFTY": ("NIFTY26DEC25750CE", "NIFTY26DEC25750PE"),
    "BANKNIFTY": ("BANKNIFTY26DEC63900CE", "BANKNIFTY26DEC63900PE"),
}

def stamp(value):
    if not value:
        raise ValueError("missing exchange timestamp")
    d = datetime.fromisoformat(str(value))
    return (d if d.tzinfo else d.replace(tzinfo=base.IST)).timestamp()

def quote(row, meta, received):
    try:
        if int(row["instrument_token"]) != meta["token"]:
            return None
        ts = stamp(row["timestamp"])
        bid, ask = row["depth"]["buy"][0], row["depth"]["sell"][0]
        b, a = float(bid["price"]), float(ask["price"])
        bq, aq = int(bid["quantity"]), int(ask["quantity"])
        if not (0 <= received-ts <= MAX_AGE and
                math.isfinite(b) and math.isfinite(a) and 0 < b <= a
                and bq > 0 and aq > 0):
            return None
        return {"exchange_ts": ts, "bid": b, "ask": a,
                "bid_qty": bq, "ask_qty": aq}
    except (KeyError, ValueError, TypeError, IndexError, OverflowError):
        return None

def replay(meta, samples, spot, day):
    cfg = base.validate({"trading_mode": "scalp",
                         "allow_fade_down": True, "hedge_mode": "none"})
    capital = float(cfg.capital_inr)
    initial = capital
    trades, reasons = [], Counter()
    pending = position = previous = None
    previous_ts = None
    last_minute = None
    last_exit_minute = -100000
    minute_bids = []
    unresolved = None
    attempts = 0
    admissions = 0

    def close(pos, price, ts, reason):
        nonlocal capital, last_exit_minute
        qty = pos["plan"]["quantity"]
        buy = modeled_option_order_charges("NFO", "BUY", qty, pos["entry"], day)
        sell = modeled_option_order_charges("NFO", "SELL", qty, price, day)
        fees = float(buy.total + sell.total)
        gross = (price-pos["entry"])*qty
        net = gross-fees
        # The original planner reserves at least its configured cost; realized
        # quote-reference accounting does not charge the bid/ask spread twice.
        comparable = gross-pos["plan"]["estimated_total_cost_inr"]
        trades.append({"entry_ts": pos["entry_ts"], "exit_ts": ts,
                       "buy_limit": pos["plan"]["entry"], "entry": pos["entry"],
                       "exit": price, "quantity": qty, "reason": reason,
                       "gross_inr": round(gross, 6), "modeled_fees_inr": round(fees, 6),
                       "net_inr": round(net, 6),
                       "original_cost_reserve_net_inr": round(comparable, 6),
                       "stop_limit_nonfill_observed": pos["stop_nonfill"]})
        capital += net
        last_exit_minute = int(ts//60)

    for event in samples:
        ts = event["received_ts"]
        minute = int(ts//60)
        boundary = minute*60
        book = event["books"].get(meta["name"])
        fresh = book is not None and 0 <= ts-book["exchange_ts"] <= MAX_AGE
        # Do not invent an exit across a capture/quote gap. Once unresolved,
        # freeze this independent contract for the rest of the sample.
        if position is not None and (not fresh or previous_ts is None
                                    or ts-previous_ts > MAX_AGE):
            unresolved = {"reason": "OPEN_POSITION_QUOTE_GAP", "position": position,
                          "at": ts}
            break
        if not fresh:
            if pending is not None:
                reasons["PENDING_LIMIT_QUOTE_GAP"] += 1
            pending = previous = None
            previous_ts = None
            minute_bids = []
            last_minute = minute
            reasons["INVALID_OR_STALE_BOOK"] += 1
            continue
        if previous_ts is not None and ts-previous_ts > MAX_AGE:
            if pending is not None:
                reasons["PENDING_LIMIT_QUOTE_GAP"] += 1
            pending = previous = None
            minute_bids = []
        local = datetime.fromtimestamp(ts, base.IST)
        tod = local.hour*60+local.minute
        bid, ask = book["bid"], book["ask"]
        # Expiring an unfilled limit is a decision, not a simulated fill.
        if pending is not None and minute > pending["minute"]:
            reasons["LIMIT_EXPIRED"] += 1
            pending = None

        if minute != last_minute:
            if position is not None and minute_bids and not position["stop_triggered"]:
                # Preserve the original close-confirmed runner structure,
                # but the extrema are of sampled bid quotes, not full OHLC.
                hi, lo, cl = max(minute_bids), min(minute_bids), minute_bids[-1]
                position["bars"] += 1
                p = position["plan"]
                if not position["runner"] and hi >= p["target"]:
                    if cl >= p["target"] and cl >= lo+0.65*(hi-lo):
                        position["runner"] = True
                    else:
                        position["exit_due"] = "target_retracement"
                hold = cfg.scalp_runner_max_bars if position["runner"] else cfg.scalp_max_hold_bars
                if position["bars"] >= hold and not position["exit_due"]:
                    position["exit_due"] = "runner_timeout" if position["runner"] else "timeout"
                position["high_water"] = max(position["high_water"], cl)
                if position["runner"] or cl >= p["profit_lock"]+cfg.scalp_trail_points:
                    trail = math.floor((position["high_water"]-cfg.scalp_trail_points)
                                       /meta["tick"]+1e-9)*meta["tick"]
                    position["stop"] = round(max(position["stop"], p["profit_lock"], trail), 8)
            minute_bids = []
            # Fixed limit is frozen from a book received BEFORE the boundary.
            # Historical spot candles are assumed available at their close;
            # no candle after the decision boundary is exposed.
            if (position is None and pending is None and previous is not None
                    and previous_ts is not None and 0 <= boundary-previous_ts <= MAX_AGE
                    and 0 <= ts-boundary <= MAX_AGE
                    and 0 <= boundary-previous["exchange_ts"] <= MAX_AGE
                    and cfg.scalp_entry_start_minute <= tod <= cfg.scalp_entry_end_minute
                    and minute-last_exit_minute > cfg.scalp_cooldown_bars
                    and admissions < cfg.scalp_max_trades_per_day):
                available = max(0.0, initial*cfg.scalp_daily_loss_pct/100 + capital-initial)
                if capital > 0 and available > 0:
                    signals = evaluate_intraday(spot, cfg, meta["underlying"], asof=boundary)
                    if signals and signals[-1].option_type == meta["side"]:
                        attempts += 1
                        risk_pct = min(cfg.scalp_risk_pct, available/capital*100)
                        plan = make_plan(previous["ask"], meta["lot"],
                            replace(cfg, capital_inr=capital, scalp_risk_pct=risk_pct),
                            spread_points=previous["ask"]-previous["bid"])
                        if plan["accepted"]:
                            pending = {"plan": plan, "minute": minute}
                        else:
                            reasons["PLAN_REJECTED"] += 1

        if position is not None:
            p = position["plan"]
            qty = p["quantity"]
            # Stops are modeled as strict sell limits at the stop price.
            # A bid below the trigger is NOT a fill at the stop.
            if bid <= position["stop"]:
                position["stop_triggered"] = True
            if position["stop_triggered"]:
                if bid >= position["stop"] and book["bid_qty"] >= qty:
                    close(position, bid, ts, "stop_limit")
                    position = None
                else:
                    position["stop_nonfill"] = True
                    reasons["STOP_LIMIT_PENDING_OBSERVATIONS"] += 1
            elif position["exit_due"] and book["bid_qty"] >= qty:
                close(position, bid, ts, position["exit_due"])
                position = None
            # Explicit emergency square-off model at the observed bid,
            # separately labeled; not a guaranteed stop-limit execution.
            if position is not None and tod >= cfg.scalp_square_off_minute:
                if book["bid_qty"] >= qty:
                    close(position, bid, ts, "session_squareoff_quote")
                    position = None
                else:
                    unresolved = {"reason": "SQUAREOFF_DEPTH_INSUFFICIENT",
                                  "position": position, "at": ts}
                    break

        if pending is not None and position is None:
            p = pending["plan"]
            if ask <= p["entry"] and book["ask_qty"] >= p["quantity"] and bid > p["stop"]:
                position = {"plan": p, "entry": ask, "entry_ts": ts,
                            "stop": p["stop"], "high_water": ask, "bars": 0,
                            "runner": False, "stop_triggered": False,
                            "stop_nonfill": False, "exit_due": None}
                pending = None
                admissions += 1
                minute_bids = []
        if position is not None:
            minute_bids.append(bid)
        previous, previous_ts, last_minute = book, ts, minute

    if position is not None and unresolved is None:
        unresolved = {"reason": "CAPTURE_ENDED_WITH_POSITION", "position": position}
    if pending is not None:
        reasons["LIMIT_UNFILLED_AT_CAPTURE_END"] += 1
    equity, peak, dd = initial, initial, 0.0
    for t in trades:
        equity += t["net_inr"]
        peak = max(peak, equity)
        dd = max(dd, peak-equity)
    return {"contract": meta, "opportunities": attempts, "paper_entries": admissions,
            "closed_trades": len(trades), "net_closed_only_inr": round(sum(t["net_inr"] for t in trades), 6),
            "original_cost_reserve_net_closed_only_inr": round(sum(t["original_cost_reserve_net_inr"] for t in trades), 6),
            "wins": sum(t["net_inr"] > 0 for t in trades),
            "realized_drawdown_inr": round(dd, 6), "reasons": dict(reasons),
            "unresolved": unresolved, "trades": trades}

async def main(args):
    from app.services.exchanges.kite import accounts
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Research process must explicitly disable live execution")
    now = datetime.now(base.IST)
    day = now.date()
    if not is_trading_day(day, "NSE") or not is_trading_day(day, "NFO"):
        raise SystemExit("No regular trading day")
    if not clock(9,15) <= now.time() < clock(14,45):
        raise SystemExit("Start during the regular entry session, 09:15–14:44 IST")
    accounts.bootstrap()
    eligible = [a for a in accounts.all_accounts()
                if not a.is_paper and a.is_active and a.access_token_enc]
    if len(eligible) != 1:
        raise SystemExit("Exactly one eligible Kite account required")
    client = await accounts.acquire_client(eligible[0])
    master = await client._load_nfo_instruments()
    metas = []
    for underlying, names in NAMES.items():
        for name in names:
            matches = [m for m in master if m.get("tradingsymbol") == name]
            if len(matches) != 1:
                raise SystemExit("Frozen contract unavailable: "+name)
            m = matches[0]
            expiry = date.fromisoformat(str(m["expiry"])[:10])
            if (str(m["name"]) != underlying or m["instrument_type"] != name[-2:]
                    or expiry < day or int(m["lot_size"]) <= 0 or float(m["tick_size"]) <= 0):
                raise SystemExit("Invalid frozen contract metadata: "+name)
            metas.append({"name": name, "underlying": underlying, "side": name[-2:],
                          "token": int(m["instrument_token"]), "lot": int(m["lot_size"]),
                          "tick": float(m["tick_size"]), "expiry": expiry.isoformat()})
    args.out.mkdir(parents=True, exist_ok=True)
    tape = args.out/"sampled-quotes.jsonl"
    end = min(datetime.combine(day, clock(15,16), base.IST).timestamp(),
              now.timestamp()+args.minutes*60) if args.minutes else datetime.combine(day, clock(15,16), base.IST).timestamp()
    keys = ["NFO:"+m["name"] for m in metas]
    samples = []
    print("PAPER_QUOTE_CAPTURE_STARTED", now.isoformat(), flush=True)
    with tape.open("x", encoding="utf-8") as f:
        f.write(json.dumps({"schema": "snapback.sampled-quote-paper.v1", "day": str(day),
                            "contracts": metas, "poll_seconds": POLL_SECONDS})+"\n")
        while time.time() < end:
            start = time.monotonic()
            failure = None
            try:
                payload = await asyncio.wait_for(client.get_quote(keys), timeout=4)
            except Exception as exc:
                payload = {}
                failure = type(exc).__name__
            received = time.time()
            row = {"received_ts": received, "error": failure, "books": {
                m["name"]: quote(payload.get("NFO:"+m["name"], {}), m, received) for m in metas}}
            f.write(json.dumps(row, allow_nan=False)+"\n")
            f.flush()
            samples.append(row)
            if len(samples) % 30 == 0:
                print("QUOTE_SAMPLES", len(samples), "last_valid_books",
                      sum(v is not None for v in row["books"].values()), flush=True)
            if failure in {"KiteTokenError", "KitePermissionError"}:
                break
            await asyncio.sleep(max(0, POLL_SECONDS-(time.monotonic()-start)))
    if not samples:
        raise SystemExit("No quote samples captured")
    results = []
    for symbol, token in base.INDEX_TOKENS.items():
        if symbol not in NAMES:
            continue
        stop = datetime.fromtimestamp(samples[-1]["received_ts"], base.IST)
        rows = await base.history(client, token, "minute",
                                  datetime.combine(day, clock(9,15), base.IST), stop, 55,
                                  preserve_duplicates=True)
        # Explicitly exclude unfinished candle and verify source timestamps.
        rows = [r for r in rows if r[0]+60 <= stop.timestamp()]
        if not rows:
            raise SystemExit("Underlying historical bars unavailable: "+symbol)
        spot = base._bars(rows)
        for meta in metas:
            if meta["underlying"] == symbol:
                results.append(replay(meta, samples, spot, day))
    report = {"day": str(day), "capture_start_ts": samples[0]["received_ts"],
              "capture_end_ts": samples[-1]["received_ts"], "sample_count": len(samples),
              "research_only": True, "broker_verified": False, "promotion_eligible": False,
              "limitations": ["sampled REST books, not every exchange tick or actual fill",
                 "historical spot candle close availability assumed; partial observation window",
                 "frozen retrospective strikes; independent capital per contract",
                 "close-confirmed runner uses sampled bid extrema; not identical OHLC baseline",
                 "strict stop limit equal to trigger; square-off at displayed bid is modeled",
                 "shared fee schedule modeled, not reconciled contract notes"],
              "rows": results}
    with (args.out/"quote-paper-results.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(json.dumps([{k:v for k,v in r.items() if k != "trades"} for r in results], indent=2))
    print("REPORT="+str(args.out/"quote-paper-results.json"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--minutes", type=int, default=0,
                        help="Capture duration; zero means until square-off window")
    args = parser.parse_args()
    if not 0 <= args.minutes <= 360:
        parser.error("minutes must be 0..360")
    asyncio.run(main(args))
