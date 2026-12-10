"""December 9 independent one-lot portfolio entry ablation.

Preserve fixed baseline, delayed minute-open proxy fills, and starting
budget. Initial-only protection is common to every entry challenger.
Historical close strength is NOT executable bid/ask confirmation.
No retrospective symbol filtering, synthetic depth, or broker requests.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import timedelta
import json
import os
from pathlib import Path

from app.engines.stepup import StepUpLadderEngine
from scripts.compare_stepup_dec9_options import (
    DAY, MINUTES, bars, clock, fee, metrics, replay as frozen_replay,
)
from scripts.stepup_next_exit_ablation import DelayedPremium

MODES = ("confirmed_fixed", "confirmed_initial", "raw_initial",
         "confirmed_exhaustion_initial", "confirmed_premium_initial",
         "confirmed_quality_initial")


def remaining(state, px):
    sign = 1 if state.direction == "BUY" else -1
    entry, stop, target = map(float, (state.entry_price, state.initial_stop, state.target_price))
    span = sign * (target-entry)
    risk, reward = sign*(px-stop), sign*(target-px)
    return span > 0 and risk > 0 and reward > 0 and 0 <= sign*(px-entry)/span <= .6 and reward/risk >= 1.5


def premium_strength(tape, i, contract, slip):
    # All three closes already completed at this decision. No high/low
    # ordering or next-bar information. Require positive two-step move
    # exceeding modeled round-trip costs at these observed price proxies.
    if i < 2:
        return False
    a, b, c = (tape[j][3] for j in (i-2, i-1, i))
    if not a < b < c:
        return False
    buy, sell = a*(1+slip), c*(1-slip)
    return (sell-buy)*contract["lot_size"] > fee(contract, "BUY", buy)+fee(contract, "SELL", sell)


def replay(mode, u, options, contracts, capital, slippage_bps):
    """Decision at completed bar, next *strictly later* bar open proxy."""
    if mode not in MODES:
        raise ValueError("unregistered mode")
    confirmed = mode.startswith("confirmed")
    initial = mode != "confirmed_fixed"
    exhaustion = mode in ("confirmed_exhaustion_initial", "confirmed_quality_initial")
    premium_gate = mode in ("confirmed_premium_initial", "confirmed_quality_initial")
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
                elif exhaustion and not remaining(st, entry_underlying):
                    audit["fill_exhaustion_rejected"] += 1
                elif premium_gate and not premium_strength(options[c["key"]], i-1, c, slippage):
                    audit["fill_premium_strength_rejected"] += 1
                elif premium * c["lot_size"] + buy_fee > min(capital, capital + net):
                    audit["capital_rejected"] += 1
                else:
                    pos = {"contract": c, "premium": premium, "buy_fee": buy_fee,
                           "direction": direction, "entry_underlying": entry_underlying,
                           "stop": stop, "target": target, "i": i}
                    if initial:
                        pos["option"] = DelayedPremium.start(premium, c["lot_size"], risk_fraction=.05)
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
            order = (px,)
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
            c = contracts[(sym, side)]
            if exhaustion and not remaining(st, px):
                audit["decision_exhaustion_rejected"] += 1
                continue
            if premium_gate and not premium_strength(options[c["key"]], i, c, slippage):
                audit["decision_premium_strength_rejected"] += 1
                continue
            candidates.append((rr, sym, ident, c, st.direction, stop, target))

        if pos is not None and exit_due is None:
            c = pos["contract"]
            px = u[c["symbol"]][i][3]
            sign = 1 if pos["direction"] == "BUY" else -1
            reason = None
            if i >= 364:  # Completed bar at 15:20; fill at 15:21.
                reason = "time_exit"
            elif sign * (px - pos["stop"]) <= 0:
                reason = "underlying_stop"
            elif sign * (pos["target"] - px) <= 0:
                reason = "underlying_target"
            if not reason and initial:
                sell_proxy = options[c["key"]][i][3] * (1-slippage)
                liquidation = (sell_proxy-pos["premium"])*c["lot_size"] - pos["buy_fee"] - fee(c, "SELL", sell_proxy)
                reason = pos["option"].observe(liquidation)
            if reason:
                exit_due = (i + 2, reason)
        if pos is None and pending is None and i + 2 < 345 and candidates:
            _, sym, ident, c, direction, stop, target = min(candidates, key=lambda x: (-x[0], x[1]))
            used.add(ident)
            pending = (i + 2, sym, ident, c, direction, stop, target)
            audit["entry_decisions"] += 1

    return metrics(trades, pos is not None, audit, bool(u))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--research", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        ap.error("STERLING_LIVE_EXECUTION=0 required")
    report = json.loads((a.research/"report.json").read_text())
    frozen = json.loads((a.research/"frozen-option-history.json").read_text())
    raw = json.loads(a.inputs.read_text())
    if report["session"] != DAY:
        raise ValueError("wrong research session")
    u = {s: bars(raw[s]["candles"]) for s in report["common_eligible_symbols"]}
    contracts = {(c["symbol"],c["side"]):c for c in frozen["contracts"].values() if c["symbol"] in u}
    options = {c["key"]:bars(frozen["candles"][c["key"]]) for c in contracts.values()}
    if not u or any((s,k) not in contracts for s in u for k in ("CE","PE")):
        raise ValueError("incomplete common universe")
    result = {"session": DAY, "capital_per_policy": report["capital_per_policy"],
              "common_symbols": sorted(u), "promotion_eligible": False, "live_execution": False,
              "qualification": "Exploratory minute-close proxy; no bid/ask, historical master "
              "date-effectiveness, or held-out validation. One concurrent position per policy; "
              "no positive P&L inferred for zero trades. Not a PHP signal comparison.",
              "slippage": {}}
    for key, policies in report["results"].items():
        bps = int(key)
        capital = report["capital_per_policy"]
        old = frozen_replay("confirmed_close",u,options,contracts,capital,bps)
        if old["ledger"] != policies["confirmed_close"]["ledger"]:
            raise ValueError("original frozen baseline did not reproduce")
        rows = {mode: replay(mode,u,options,contracts,capital,bps) for mode in MODES}
        if rows["confirmed_fixed"]["ledger"] != old["ledger"]:
            raise ValueError("ablation control did not reproduce")
        for row in rows.values():
            if not row["trades"]:
                row["complete_net_pnl"] = None
            row["research_only"] = True
        result["slippage"][key] = {"baseline_reproduced": True, "policies": rows}
    with a.output.open("x",encoding="utf-8") as fh:
        json.dump(result,fh,indent=2,allow_nan=False)
    print(json.dumps({k:{m:{x:y for x,y in r.items() if x!="ledger"}
                        for m,r in v["policies"].items()} for k,v in result["slippage"].items()},indent=2))
    print("ENTRY_ABLATION_COMPLETE",a.output)


if __name__ == "__main__":
    main()
