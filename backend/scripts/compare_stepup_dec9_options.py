"""Dec 9 real option-minute proxy comparison, NOT exact StepUp Next tick replay.

Uses frozen underlying history and actual historical option candles for
contracts still listed in the current broker master. No invented premiums,
intrabar fills, or PHP input. Current master is NOT date-effective evidence.
All alternatives receive the same common complete-case sample, one-lot cash
budget and slippage. No orders.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import date, datetime, timedelta, time
import json
from math import isfinite
import os
from pathlib import Path

from app.engines.stepup import STEPUP_UNIVERSE_42, StepUpLadderEngine
from app.services.stepup_next import IST
from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection, POLICY
from app.services.snapback_costs_v2 import statutory_charges_v2, COST_SCHEDULE_VERSION_V2
from app.services.exchanges.kite import accounts
from scripts.stepup_option_quotes import choose_contracts

DAY = "2026-12-09"
MODES = ("v1_ohlc_proxy", "v1_olhc_sensitivity", "raw_close", "confirmed_close", "confirmed_adaptive_close")
MINUTES = 375


def clock(v):
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d.astimezone(IST) if d.tzinfo else d.replace(tzinfo=IST)


def bars(raw):
    """Exact regular-session minute grid. Reject duplicates and invalid OHLC."""
    start = clock(DAY + "T09:15:00+05:30")
    out = {}
    for r in raw:
        if not isinstance(r, (list, tuple)) or len(r) < 5:
            raise ValueError("invalid row")
        t = clock(r[0])
        if t.date().isoformat() != DAY or not time(9, 15) <= t.time() < time(15, 30):
            continue
        offset = (t - start).total_seconds()
        if offset % 60 or offset < 0 or offset >= MINUTES * 60:
            raise ValueError("off-grid timestamp")
        i = int(offset // 60)
        if i in out:
            raise ValueError("duplicate minute")
        p = tuple(float(x) for x in r[1:5])
        if not all(isfinite(x) and x > 0 for x in p) or not p[2] <= min(p[0], p[3]) <= max(p[0], p[3]) <= p[1]:
            raise ValueError("invalid price geometry")
        out[i] = p
    if len(out) != MINUTES:
        raise ValueError(f"incomplete regular session {len(out)}/{MINUTES}")
    return [out[i] for i in range(MINUTES)]


def fee(c, side, premium):
    return statutory_charges_v2(exchange=c["key"].split(":")[0], segment="OPTIONS",
                                side=side, quantity=c["lot_size"], price=premium)["total"]


def metrics(trades, unresolved, audit, coverage):
    net = sum(t["net"] for t in trades)
    wins = sum(max(0, t["net"]) for t in trades)
    losses = sum(max(0, -t["net"]) for t in trades)
    eq = peak = dd = 0
    for t in trades:
        eq += t["net"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"trades": len(trades), "net_closed_pnl": round(net, 2),
            "complete_net_pnl": round(net, 2) if not unresolved and coverage else None,
            "gross": round(sum(t["gross"] for t in trades), 2),
            "fees": round(sum(t["fees"] for t in trades), 2),
            "expectancy": round(net / len(trades), 2) if trades else None,
            "profit_factor": round(wins / losses, 4) if losses else None,
            "win_rate": sum(t["net"] > 0 for t in trades) / len(trades) if trades else None,
            "drawdown_closed_trades": round(dd, 2),
            "unresolved_positions": int(unresolved), "audit": dict(audit), "ledger": trades}


def replay(mode, u, options, contracts, capital, slippage_bps):
    """Decision at completed bar, next *strictly later* bar open proxy."""
    adaptive = mode == "confirmed_adaptive_close"
    confirmed = mode.startswith("confirmed")
    legacy = mode.startswith("v1_")
    slippage = slippage_bps / 10000
    engine = StepUpLadderEngine()
    start = clock(DAY + "T09:15:00+05:30")
    seq = Counter()
    last_transition = {}
    used = set()
    trades, audit = [], Counter()
    pos = pending = exit_due = None
    net = 0.0

    def fill_exit(i):
        nonlocal pos, exit_due, net
        c, premium = pos["contract"], pos["premium"]
        sell = options[c["key"]][i][0] * (1 - slippage)
        sell_fee = fee(c, "SELL", sell)
        gross = (sell - premium) * c["lot_size"]
        pnl = gross - pos["buy_fee"] - sell_fee
        net += pnl
        trades.append({"symbol": c["symbol"], "contract": c["key"], "side": c["side"],
                       "entry_action": "BUY " + c["side"], "exit_action": "SELL_TO_CLOSE " + c["side"],
                       "entry_bar": pos["i"], "exit_bar": i, "entry_open_proxy": premium,
                       "exit_open_proxy": sell, "quantity": c["lot_size"], "gross": gross,
                       "fees": pos["buy_fee"] + sell_fee, "net": pnl, "exit_reason": exit_due[1]})
        pos = exit_due = None

    for i in range(MINUTES):
        # Fill only previously decided actions at a later observed bar open.
        if pos and exit_due and i >= exit_due[0]:
            fill_exit(i)
        if pending and pending[0] == i:
            _, sym, ident, c, direction, stop, target = pending
            pending = None
            st = engine.get_state(sym)
            if not st or not st.active or st.direction != direction or seq[sym] != ident[1]:
                audit["entry_cancelled_state_change"] += 1
            else:
                premium = options[c["key"]][i][0] * (1 + slippage)
                buy_fee = fee(c, "BUY", premium)
                # Last completed underlying close only; do not use the future
                # underlying close to authorize this opening fill.
                entry_underlying = u[sym][i - 1][3]
                sign = 1 if direction == "BUY" else -1
                risk = sign * (entry_underlying - stop)
                reward = sign * (target - entry_underlying)
                if risk <= 0 or reward <= 0 or (confirmed and reward / risk < 1.5):
                    audit["entry_cancelled_geometry"] += 1
                elif premium * c["lot_size"] + buy_fee > min(capital, capital + net):
                    audit["capital_rejected"] += 1
                else:
                    pos = {"contract": c, "premium": premium, "buy_fee": buy_fee,
                           "direction": direction, "entry_underlying": entry_underlying,
                           "stop": stop, "target": target, "i": i}
                    if adaptive:
                        pos["underlying"] = UnderlyingProtection.start(direction, entry_underlying, stop, target)
                        pos["option"] = LongPremiumProtection.start(premium, c["lot_size"])
                    audit["paper_entries"] += 1

        # OHLC is known only at the end of this bar.
        hms = (start + timedelta(minutes=i + 1)).strftime("%H:%M:%S")
        candidates = []
        for sym, tape in u.items():
            o, h, l, px = tape[i]
            if i == 0:
                engine.seed_from_open_bar(symbol=sym, session_date=DAY, session_open=o,
                                          bar0_close=px, ts=hms)
                continue
            order = ((o, h, l, px) if mode == "v1_ohlc_proxy" else (o, l, h, px)
                     if mode == "v1_olhc_sensitivity" else (px,))
            events = []
            for sample in order:
                st, ev, _ = engine.on_tick(symbol=sym, ltp=sample, session_open=tape[0][0],
                                           session_date=DAY, ts=hms)
                events.extend(ev)
            if events:
                seq[sym] += len(events)
                last_transition[sym] = i
            if not st or not st.active or sym not in last_transition:
                continue
            sign = 1 if st.direction == "BUY" else -1
            stop, target = float(st.initial_stop), float(st.target_price)
            risk, reward = sign * (px - stop), sign * (target - px)
            if risk <= 0 or reward <= 0:
                continue
            rr = reward / risk
            ident = (sym, seq[sym])
            if ident in used:
                continue
            if confirmed:
                # Minute-scale approximation, NOT the real five-second
                # confirmation rule; no fake ticks are generated.
                if i - last_transition[sym] < 1 or i < 2 or rr < 1.5:
                    continue
                path = [tape[j][3] for j in range(i - 2, i + 1)]
                displacement = sign * (path[-1] - path[0])
                variation = sum(abs(b - a) for a, b in zip(path, path[1:]))
                base_r = abs(float(st.entry_price) - stop)
                if not variation or not base_r or displacement / base_r < .2 or displacement / variation < .35:
                    continue
            side = "CE" if st.direction == "BUY" else "PE"
            candidates.append((rr, sym, ident, contracts[(sym, side)], st.direction, stop, target))

        if pos is not None and exit_due is None:
            c = pos["contract"]
            px = u[c["symbol"]][i][3]
            sign = 1 if pos["direction"] == "BUY" else -1
            reason = None
            if i >= 364:  # Completed bar at 15:20; fill at 15:21.
                reason = "time_exit"
            elif adaptive:
                reason = pos["underlying"].observe(px)
                if not reason:
                    bid_proxy = options[c["key"]][i][3] * (1 - slippage)
                    liquidation = ((bid_proxy - pos["premium"]) * c["lot_size"]
                                   - pos["buy_fee"] - fee(c, "SELL", bid_proxy))
                    reason = pos["option"].observe(liquidation)
            elif sign * (px - pos["stop"]) <= 0:
                reason = "underlying_stop"
            elif sign * (pos["target"] - px) <= 0:
                reason = "underlying_target"
            if reason:
                exit_due = (i + 2, reason)
        if pos is None and pending is None and i + 2 < 345 and candidates:
            _, sym, ident, c, direction, stop, target = min(candidates, key=lambda x: (-x[0], x[1]))
            used.add(ident)
            pending = (i + 2, sym, ident, c, direction, stop, target)
            audit["entry_decisions"] += 1

    return metrics(trades, pos is not None, audit, bool(u))


async def main(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Research isolation required")
    root = Path(os.environ["STERLING_STATE_ROOT"]).resolve()
    db = Path(os.environ["STERLING_DB_PATH"]).resolve()
    if not db.is_relative_to(root):
        raise SystemExit("Database outside isolated research state")
    if not isfinite(args.capital) or args.capital <= 0:
        raise ValueError("Invalid budget")
    frozen = json.loads(args.inputs.read_text())
    u, excluded = {}, {}
    for sym in STEPUP_UNIVERSE_42:
        try:
            u[sym] = bars(frozen[sym]["candles"])
        except (ValueError, KeyError, TypeError) as exc:
            excluded[sym] = str(exc)
    accounts.bootstrap()
    eligible = [a for a in accounts.live_accounts() if a.connected and a.token_is_live is True
                and a.is_active and not a.is_paper and a.access_token_enc]
    if len(eligible) != 1:
        raise SystemExit("Exactly one connected authenticated account required")
    acct = eligible[0]
    client = await accounts.acquire_client(acct)
    masters, options, raw_options = {}, {}, {}
    try:
        for exchange in ("NFO", "BFO"):
            try:
                masters[exchange] = await client.get_pcr_instrument_master(exchange)
            except Exception as exc:
                print("MASTER_UNAVAILABLE", exchange, type(exc).__name__, flush=True)
        master_at = datetime.now(IST).isoformat()
        # Retrospective current master, historical underlying opening close.
        chosen = choose_contracts(masters, {s: {"last_price": tape[0][3]} for s,tape in u.items()}, DAY)
        for key, c in chosen.items():
            try:
                await asyncio.sleep(.45)
                resp = await client.get_historical(c["instrument_token"], "minute",
                    DAY + " 09:15:00", DAY + " 15:29:00", False, False)
                raw_options[key] = resp.get("candles", [])
                options[key] = bars(raw_options[key])
                print("OPTION_HISTORY", key, "PASS", flush=True)
            except Exception as exc:
                excluded.setdefault(c["symbol"], "Option minute coverage incomplete: " + type(exc).__name__)
                print("OPTION_HISTORY", key, "EXCLUDED", type(exc).__name__, flush=True)
    finally:
        await accounts.release_client(str(acct.id))
    contracts = {(c["symbol"],c["side"]):c for c in chosen.values()}
    for sym in list(u):
        if any((sym,side) not in contracts or contracts[(sym,side)]["key"] not in options for side in ("CE","PE")):
            excluded.setdefault(sym, "No common complete CE/PE minute history")
            del u[sym]
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "frozen-option-history.json").write_text(json.dumps(
        {"master_observed_at": master_at, "contracts": chosen, "candles": raw_options},
        default=str, allow_nan=False))
    report = {"session": DAY, "source": "actual Kite option minute candles / frozen underlying minutes",
              "master_observed_at": master_at, "historical_master_date_effective": False,
              "common_eligible_symbols": sorted(u), "excluded": excluded,
              "capital_per_policy": args.capital, "cost_model": COST_SCHEDULE_VERSION_V2,
              "adaptive_policy": POLICY, "results": {}, "promotion_eligible": False,
              "live_execution": False, "exact_new_tick_policy_tested": False,
              "qualification": "Retrospective current-listed contracts; complete-case coverage selection. "
              "V1 assumes two intrabar orderings at bar completion; confirmed is a minute-scale proxy, "
              "not five-second Next. Next strictly later option candle open is a modeled fill; "
              "slippage is assumed, actual bid/ask/depth unavailable. One session cannot establish superiority."}
    if u:
        for bps in (10, 25, 50):
            report["results"][str(bps)] = {m: replay(m,u,options,contracts,args.capital,bps) for m in MODES}
    (args.output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({**report, "results": {b: {m: {k:v for k,v in r.items() if k != "ledger"}
                     for m,r in results.items()} for b,results in report["results"].items()}}, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--capital", type=float, required=True)
    asyncio.run(main(p.parse_args()))
