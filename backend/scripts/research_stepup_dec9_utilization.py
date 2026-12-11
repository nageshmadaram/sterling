"""Independent frozen Dec9 capital-utilization experiment.

The baseline and every challenger keep the same exhaustion filter and
initial-only exit. No modification of the successful historical reference.
A rotation exit does not promise an immediate replacement position.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import timedelta
import json
import os
from pathlib import Path

from app.engines.stepup import StepUpLadderEngine
from scripts.compare_stepup_dec9_options import DAY, MINUTES, bars, clock, fee, metrics
from scripts.research_stepup_dec9_entries import remaining, premium_strength, replay as reference
from scripts.stepup_next_exit_ablation import DelayedPremium
from scripts.stepup_next_utilization import stagnation_reason, cash_rank

MODES = ("baseline", "affordable", "cash_rank", "stagnation", "rotation")


def replay(mode, u, options, contracts, capital, slippage_bps):
    """Decision at completed bar, next *strictly later* bar open proxy."""
    if mode not in MODES:
        raise ValueError("unregistered mode")
    confirmed = initial = exhaustion = True
    premium_gate = False
    affordability = mode in ("affordable", "cash_rank")
    stagnation = mode in ("stagnation", "rotation")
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
                           "stop": stop, "target": target, "i": i, "peak_r": 0.0}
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
            # Only the current completed option close is known. An actual
            # later opening proxy can still fail the capital gate.
            buy = options[c["key"]][i][3]*(1+slippage)
            cash = buy*c["lot_size"] + fee(c,"BUY",buy)
            budget = min(capital,capital+net)
            if affordability and cash > budget:
                audit["decision_cash_rejected"] += 1
                continue
            score = cash_rank(rr,cash,budget) if mode == "cash_rank" else rr
            candidates.append((score, sym, ident, c, st.direction, stop, target))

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
            if not reason and stagnation:
                pos["peak_r"] = max(pos["peak_r"], sign*(px-pos["entry_underlying"])/abs(pos["entry_underlying"]-pos["stop"]))
                # Rotation eligibility uses only other currently affordable
                # candidates and realized cash plus current estimated liquidation.
                available = min(capital,capital+net+liquidation)
                alt = []
                if mode == "rotation":
                    for score, sym, _, other, *_ in candidates:
                        if sym == c["symbol"]:
                            continue
                        buy = options[other["key"]][i][3]*(1+slippage)
                        cash = buy*other["lot_size"]+fee(other,"BUY",buy)
                        if cash <= available:
                            alt.append(score)
                reason = stagnation_reason((i-pos["i"]+1)*60, pos["peak_r"],
                    pos["option"].peak_net_inr/pos["option"].risk_inr, liquidation,
                    rotation=mode=="rotation", alternative_rr=max(alt,default=None))
                if reason:
                    audit[reason] += 1
            if reason:
                exit_due = (i + 2, reason)
        if pos is None and pending is None and i + 2 < 345 and candidates:
            _, sym, ident, c, direction, stop, target = min(candidates, key=lambda x: (-x[0], x[1]))
            used.add(ident)
            pending = (i + 2, sym, ident, c, direction, stop, target)
            audit["entry_decisions"] += 1

    return metrics(trades, pos is not None, audit, bool(u))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inputs",type=Path,required=True)
    ap.add_argument("--research",type=Path,required=True)
    ap.add_argument("--entry-results",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        ap.error("STERLING_LIVE_EXECUTION=0 required")
    report=json.loads((a.research/"report.json").read_text())
    frozen=json.loads((a.research/"frozen-option-history.json").read_text())
    raw=json.loads(a.inputs.read_text())
    prior=json.loads(a.entry_results.read_text())
    if report["session"]!=DAY or prior["session"]!=DAY or report["capital_per_policy"]!=prior["capital_per_policy"]:
        raise ValueError("inconsistent frozen evidence")
    u={s:bars(raw[s]["candles"]) for s in report["common_eligible_symbols"]}
    if sorted(u)!=sorted(prior["common_symbols"]):
        raise ValueError("inconsistent universe")
    contracts={(c["symbol"],c["side"]):c for c in frozen["contracts"].values() if c["symbol"] in u}
    options={c["key"]:bars(frozen["candles"][c["key"]]) for c in contracts.values()}
    result={"session":DAY,"capital_per_policy":report["capital_per_policy"],
            "promotion_eligible":False,"live_execution":False,
            "qualification":"Exploratory minute proxies, same researched day. No executable quote proof.",
            "slippage":{}}
    for key in ("10","25","50"):
        bps=int(key)
        capital=report["capital_per_policy"]
        old=reference("confirmed_exhaustion_initial",u,options,contracts,capital,bps)
        if old["ledger"]!=prior["slippage"][key]["policies"]["confirmed_exhaustion_initial"]["ledger"]:
            raise ValueError("previous exhaustion ledger not reproduced")
        policies={mode:replay(mode,u,options,contracts,capital,bps) for mode in MODES}
        if policies["baseline"]["ledger"]!=old["ledger"]:
            raise ValueError("utilization baseline not reproduced")
        for row in policies.values():
            if not row["trades"]:
                row["complete_net_pnl"]=None
            row["holding_minutes"]=sum(t["exit_bar"]-t["entry_bar"] for t in row["ledger"])
            row["capital_utilization_time_pct"]=round(100*row["holding_minutes"]/MINUTES,2)
        result["slippage"][key]={"baseline_reproduced":True,"policies":policies}
    with a.output.open("x") as fh:
        json.dump(result,fh,indent=2,allow_nan=False)
    print(json.dumps({k:{m:{x:y for x,y in r.items() if x!="ledger"} for m,r in v["policies"].items()}
                      for k,v in result["slippage"].items()},indent=2))
    print("UTILIZATION_RESEARCH_COMPLETE",a.output)


if __name__=="__main__":
    main()
