"""Offline exit experiment on previously captured, hash-matched Kite candles.

No broker client, credentials, database snapshot, or new history requests.
All arms share the existing risk sizing, initial stop, entry signal and costs.
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
from dataclasses import replace
from datetime import datetime, date, time, timedelta
from pathlib import Path

from scripts import backtest_snapback_timeframes as base
from app.engines.snapback import intraday
from app.engines.snapback.research_reporting import research_variant_row, write_research_report_once

BASE = "baseline"
LIMIT = "limit_open_only_v1"
EARLY = "limit_early_breakeven_v1"
TIGHT = "limit_trail_1pt_v1"


def load_tapes(directory):
    tapes = {}
    for p in sorted(directory.glob("*-minute.json")):
        obj = json.loads(p.read_text())
        token = int(obj["token"])
        if token in tapes or obj["interval"] != "minute":
            raise ValueError("Duplicate token or invalid interval")
        if p.name != f"{token}-minute.json":
            raise ValueError("Tape filename identity mismatch")
        data = {}
        duplicates = set()
        for row in obj["rows"]:
            t = row[0]
            if t in data:
                duplicates.add(t)
            data[t] = row
        tapes[token] = (data, duplicates)
    if len(tapes) != 18:
        raise ValueError(f"Expected 18 cached instrument tapes; found {len(tapes)}")
    return tapes


def match_pair(row, tapes, used_options, known_underlyings):
    """Recover token mapping only by matching original paired-tape SHA-256."""
    times = []
    for s in row["coverage"]["sessions"]:
        if s["complete"]:
            opening = datetime.combine(date.fromisoformat(s["day"]), time(9,15), base.IST)
            times.extend((opening+timedelta(minutes=i)).timestamp()
                         for i in range(s["expected_bars"]))
    if len(times) != row["bars"]:
        raise ValueError("Coverage grid differs from prior report")
    grid = set(times)
    # Serialize each candidate row exactly as the original runner did. The
    # pair representation is [[underlying_row,option_row], ...].
    eligible = {}
    for token,(data,duplicates) in tapes.items():
        if grid.issubset(data) and not grid.intersection(duplicates):
            eligible[token] = [json.dumps(data[t], separators=(",",":"),
                                         allow_nan=False).encode() for t in times]
    known = known_underlyings.get(row["underlying"])
    underlying_tokens = [known] if known is not None else [
        t for t in eligible if t not in known_underlyings.values() and t not in used_options]
    matches = []
    expected = row["paired_tape_sha256"]
    for u in underlying_tokens:
        if u not in eligible:
            continue
        for o in eligible:
            if o == u or o in used_options or o in known_underlyings.values():
                continue
            blob = b"["+b",".join(b"["+a+b","+b+b"]" for a,b in zip(eligible[u],eligible[o]))+b"]"
            if hashlib.sha256(blob).hexdigest() == expected:
                matches.append((u,o))
    if len(matches) != 1:
        raise ValueError(f"{row['option']}: expected unique hash-matched pair, found {len(matches)}")
    u,o = matches[0]
    known_underlyings[row["underlying"]] = u
    used_options.add(o)
    return (base._bars([tapes[u][0][t] for t in times]),
            base._bars([tapes[o][0][t] for t in times]),u,o)


def early_breakeven(state, *, timestamp, open, high, low, close, cfg):
    """Arm break-even only from the just-completed close, effective next bar."""
    updated = intraday.advance_trade(state, timestamp=timestamp, open=open,
                                     high=high, low=low, close=close, cfg=cfg)
    if updated.exited or close < updated.profit_lock:
        return updated
    # Existing plan includes the full modeled round-trip costs.
    level = intraday._ceil_tick(updated.entry + updated.variable_cost_points
                                + updated.fixed_cost_inr/updated.quantity)
    return replace(updated, stop=max(updated.stop, level))


def limit_engine(advance):
    source = inspect.getsource(intraday.replay_intraday)
    old = """            plan = make_plan(float(premium_bars.open[i]), lot_size,
                             replace(cfg, capital_inr=capital, scalp_risk_pct=bounded_risk_pct))"""
    new = """            limit_price = float(premium_bars.close[i-1])
            plan = make_plan(limit_price, lot_size,
                             replace(cfg, capital_inr=capital, scalp_risk_pct=bounded_risk_pct))
            if plan["accepted"] and float(premium_bars.open[i]) > limit_price:
                reason = ("LIMIT_INTRABAR_TOUCH_UNCERTAIN"
                          if float(premium_bars.low[i]) <= limit_price
                          else "LIMIT_NOT_REACHED")
                plan = {**plan, "accepted": False, "rejection_reasons": [reason]}"""
    if source.count(old) != 1:
        raise RuntimeError("Pinned replay source mismatch")
    source = source.replace(old,new,1)
    source = source.replace("Next-bar open entries;", "Prior-close limit, next-open eligibility;")
    ns = dict(vars(intraday))
    ns["advance_trade"] = advance
    exec(compile(source,"<offline_limit_exit_research>","exec"),ns)
    return ns["replay_intraday"]


def economics(rows):
    if len(rows) != 12 or any(r.get("replay_complete") is not True or
                             r.get("error") or r.get("skipped") for r in rows):
        raise RuntimeError("Incomplete arm")
    from collections import Counter
    trades = [t for r in rows for t in r["closed_trade_audit"]["records"]]
    net = sum(t["net_pnl_inr"] for t in trades)
    if abs(net-sum(r["net_inr_exact"] for r in rows)) > .01:
        raise RuntimeError("Trade audit mismatch")
    qty = sum(t["quantity"] for t in trades)
    gain = sum(max(t["net_pnl_inr"],0) for t in trades)
    loss = -sum(min(t["net_pnl_inr"],0) for t in trades)
    exits = Counter(t["exit_reason"] for t in trades)
    days = Counter()
    for t in trades:
        days[datetime.fromtimestamp(t["exit_time"],base.IST).date().isoformat()] += t["net_pnl_inr"]
    return {"trades":len(trades),"net_inr":round(net,6),
            "profit_factor":round(gain/loss,6) if loss else None,
            "win_rate_pct":round(100*sum(t["net_pnl_inr"]>0 for t in trades)/len(trades),4) if trades else None,
            "net_per_trade_inr":round(net/len(trades),6) if trades else None,
            "initial_and_gap_stops":exits["stop"]+exits["gap_stop"],
            "exit_counts":dict(exits),
            "worst_individual_close_mark_dd_inr":max(r["option_close_mark_dd_inr"] for r in rows),
            "worst_individual_low_stress_dd_inr":max(r["option_intrabar_low_stress_dd_inr"] for r in rows),
            "modeled_cost_inr":round(sum(t["estimated_cost_inr"] for t in trades),6),
            "total_quantity":qty,
            "observed_subset_extra_cost_0_5_points_net_inr":round(net-.5*qty,6),
            "observed_subset_extra_cost_1_point_net_inr":round(net-qty,6),
            "extra_cost_break_even_points":round(net/qty,6) if qty else None,
            "net_by_exit_day_inr":{k:round(v,6) for k,v in sorted(days.items())}}


def verify(row,reference):
    if (row["closed_trade_audit"]["sha256"] != reference["closed_trade_audit"]["sha256"]
        or abs(row["net_inr_exact"]-reference["net_inr_exact"])>.01):
        raise RuntimeError("Reference trade ledger not reproduced: "+reference["option"])


def main(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Live execution must be explicitly disabled")
    reference=json.loads((args.previous/"entry-confirmation-results.json").read_text())
    if reference["baseline_and_limit_reproduced"] is not True:
        raise RuntimeError("Reference experiment was not verified")
    refs=reference["arms"]
    rows=refs[BASE]
    prior_limits={r["option"]:r for r in refs[LIMIT]}
    tapes=load_tapes(args.previous/"observed-candles")
    known=dict(base.INDEX_TOKENS)
    used=set()
    limited=limit_engine(intraday.advance_trade)
    early=limit_engine(early_breakeven)
    arms={k:[] for k in (BASE,LIMIT,EARLY,TIGHT)}
    mapping=[]
    # Reproduce both reference arms before running new candidates.
    prepared=[]
    for r in rows:
        ub,ob,u,o=match_pair(r,tapes,used,known)
        meta={k:r[k] for k in ("option","underlying","option_type","coverage","paired_tape_sha256")}
        cfg=base.validate({"trading_mode":"scalp","hedge_mode":"none",
                           **({"allow_fade_down":True} if r["option_type"]=="CE" else {})})
        kwargs={"symbol":r["underlying"],"option_type":r["option_type"],
                "lot_size":r["admission_diagnostics"]["lot_size"],"option_symbol":r["option"]}
        for policy,fn,prior in ((BASE,intraday.replay_intraday,r),(LIMIT,limited,prior_limits[r["option"]])):
            res=research_variant_row(lambda:fn(ub,ob,cfg,**kwargs),metadata=meta,policy=policy)
            verify(res,prior)
            arms[policy].append(res)
        mapping.append({"option":r["option"],"underlying_token":u,"option_token":o})
        prepared.append((ub,ob,cfg,kwargs,meta))
        print("REFERENCE_REPRODUCED",r["option"],flush=True)
    print("ALL_TAPES_AND_REFERENCE_TRADES=PASS",flush=True)
    for ub,ob,cfg,kwargs,meta in prepared:
        for policy,fn,settings in ((EARLY,early,cfg),(TIGHT,limited,replace(cfg,scalp_trail_points=1.0))):
            res=research_variant_row(lambda:fn(ub,ob,settings,**kwargs),metadata=meta,policy=policy)
            if res.get("error") or res.get("replay_complete") is not True:
                raise RuntimeError(f"{policy} {meta['option']} failed: {res.get('error')}")
            arms[policy].append(res)
        print("EXIT_CANDIDATES_COMPLETE",meta["option"],flush=True)
    metrics={k:economics(v) for k,v in arms.items()}
    report={"research_only":True,"promotion_eligible":False,
            "all_tapes_and_reference_trades_reproduced":True,
            "mapping":mapping,"metrics":metrics,"arms":arms,
            "limitations":["Same previously examined incomplete sample; no independent holdout.",
                "Candle fill model, not broker receipts; initial risk and cost model unchanged.",
                "Per-contract capital allocations and drawdowns are not a shared portfolio.",
                "Earlier break-even is cost-inclusive only under modeled costs and stop execution.",
                "A one-point trail changes trailing activation as well as its distance."]}
    write_research_report_once(args.output,report)
    print(json.dumps({k:{a:b for a,b in v.items() if a!="net_by_exit_day_inr"}
                      for k,v in metrics.items()},indent=2))
    print("REPORT="+str(args.output))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--previous",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    main(p.parse_args())
