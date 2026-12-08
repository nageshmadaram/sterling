"""V1/V2/V6 common-book prospective capture, retrospective quote-paper replay.

No broker orders. No production state changes. Historical completed candles
are retrieved after capture; their live availability is an assumption.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import time
from collections import Counter
from dataclasses import asdict, replace
from datetime import date, datetime, time as clock
from pathlib import Path

from scripts import backtest_snapback_timeframes as base
from app.engines.snapback.intraday import evaluate_intraday, make_plan, _ceil_tick
from app.engines.snapback.intraday_economics import modeled_option_order_charges
from app.engines.snapback.research_reporting import write_research_report_once
from app.services.kite_engine.market_hours import is_trading_day

POLICIES = {"V1": (False, 2.0), "V2": (True, 2.0), "V6": (True, 1.0)}
MAX_GAP = 5.0
POLL = 2.0

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def config(meta, policy):
    cfg = base.validate({"trading_mode":"scalp","hedge_mode":"none",
                        **({"allow_fade_down":True} if meta["side"]=="CE" else {})})
    return replace(cfg,scalp_trail_points=POLICIES[policy][1])

def parse_book(raw, meta, received):
    try:
        if int(raw["instrument_token"]) != meta["token"]:
            return None
        ts=datetime.fromisoformat(str(raw["timestamp"]))
        ts=(ts if ts.tzinfo else ts.replace(tzinfo=base.IST)).timestamp()
        bids,asks=raw["depth"]["buy"],raw["depth"]["sell"]
        b,a=float(bids[0]["price"]),float(asks[0]["price"])
        bq,aq=int(bids[0]["quantity"]),int(asks[0]["quantity"])
        if not (0<=received-ts<=MAX_GAP and math.isfinite(b) and math.isfinite(a)
                and 0<b<=a and bq>0 and aq>0):
            return None
        return {"exchange_ts":ts,"bid":b,"ask":a,"bid_qty":bq,"ask_qty":aq,
                "depth":{"buy":bids,"sell":asks}}
    except (KeyError,TypeError,ValueError,IndexError,OverflowError):
        return None

def replay(meta,samples,spot,option_closes,day,policy):
    cfg=config(meta,policy)
    limit_entry=POLICIES[policy][0]
    initial=capital=float(cfg.capital_inr)
    trades,reasons=[],Counter()
    position=None
    unresolved=None
    previous_ts=None
    previous_exchange_ts=None
    last_minute=None
    last_exit_minute=-1000000
    bids=[]
    admissions=0
    opportunities=0
    peak=initial
    dd=0.0
    valid=0
    def fees(side,qty,price):
        return float(modeled_option_order_charges("NFO",side,qty,price,day).total)
    def close(pos,bid,ts,why):
        nonlocal capital,last_exit_minute
        qty=pos["plan"]["quantity"]
        fee=fees("BUY",qty,pos["entry"])+fees("SELL",qty,bid)
        gross=(bid-pos["entry"])*qty
        net=gross-fee
        trades.append({"entry_ts":pos["entry_ts"],"exit_ts":ts,"entry":pos["entry"],
            "exit":bid,"quantity":qty,"exit_reason":why,"gross_inr":round(gross,6),
            "modeled_fees_inr":round(fee,6),"net_inr":round(net,6),
            "entry_limit":pos["limit"],"stop_at_exit":pos["stop"],
            "strict_stop_limit_nonfill_indication":pos["stop_nonfill"],
            "original_cost_reserve_net_inr":round(gross-pos["plan"]["estimated_total_cost_inr"],6)})
        capital+=net
        last_exit_minute=int(ts//60)

    for event in samples:
        ts=event["received_ts"]
        minute=int(ts//60)
        boundary=minute*60
        tod=datetime.fromtimestamp(ts,base.IST).hour*60+datetime.fromtimestamp(ts,base.IST).minute
        book=event["books"].get(meta["name"])
        fresh=book is not None and 0<=ts-book["exchange_ts"]<=MAX_GAP
        if fresh and previous_exchange_ts is not None and book["exchange_ts"]<previous_exchange_ts:
            fresh=False
        contiguous=previous_ts is not None and 0<ts-previous_ts<=MAX_GAP
        if position is not None and (not fresh or not contiguous):
            unresolved={"reason":"OPEN_EXPOSURE_QUOTE_GAP","position":position,"at":ts}
            break
        if not fresh:
            reasons["INVALID_OR_STALE_BOOK"]+=1
            previous_ts=None
            previous_exchange_ts=None
            last_minute=minute
            bids=[]
            continue
        valid+=1
        bid,ask=book["bid"],book["ask"]
        new_minute=minute!=last_minute
        if new_minute and position is not None:
            p=position["plan"]
            if not bids or not contiguous or minute!=last_minute+1:
                unresolved={"reason":"ACTIVE_MINUTE_INCOMPLETE","position":position,"at":ts}
                break
            hi,lo,cl=max(bids),min(bids),bids[-1]
            position["bars"]+=1
            if not position["runner"] and hi>=p["target"]:
                if cl>=p["target"] and cl>=lo+.65*(hi-lo):
                    position["runner"]=True
                else:
                    position["exit_due"]="target_retracement"
            hold=cfg.scalp_runner_max_bars if position["runner"] else cfg.scalp_max_hold_bars
            if position["bars"]>=hold and not position["exit_due"]:
                position["exit_due"]="runner_timeout" if position["runner"] else "timeout"
            position["high_water"]=max(position["high_water"],cl)
            if position["runner"] or cl>=p["profit_lock"]+max(cfg.scalp_trail_points,meta["tick"]):
                trail=math.floor((position["high_water"]-cfg.scalp_trail_points)/meta["tick"])*meta["tick"]
                position["stop"]=round(max(position["stop"],p["profit_lock"],trail),8)
        if new_minute:
            bids=[]
        if position is not None:
            qty=position["plan"]["quantity"]
            mark=capital+(bid-position["entry"])*qty-fees("BUY",qty,position["entry"])-fees("SELL",qty,bid)
            peak=max(peak,mark)
            dd=max(dd,peak-mark)
            why=None
            if bid<=position["stop"]:
                position["stop_nonfill"]=(bid<position["stop"] or book["bid_qty"]<qty)
                why="trailing_stop" if position["stop"]>position["entry"] else "stop"
                if position["stop_nonfill"]:
                    reasons["STRICT_STOP_LIMIT_NONFILL_INDICATION"]+=1
            elif tod>=cfg.scalp_square_off_minute:
                why="session_exit"
            elif position["exit_due"]:
                why=position["exit_due"]
            if why:
                if book["bid_qty"]<qty:
                    unresolved={"reason":"EXIT_TOP_LEVEL_DEPTH_INSUFFICIENT","position":position,"at":ts}
                    break
                # Marketable liquidation at observed bid, not a stop-limit fill.
                close(position,bid,ts,why)
                position=None
        if (position is None and new_minute and contiguous and
            0<=ts-boundary<=MAX_GAP and book["exchange_ts"]>=boundary and
            cfg.scalp_entry_start_minute<=tod<=cfg.scalp_entry_end_minute and
            admissions<cfg.scalp_max_trades_per_day and
            minute-last_exit_minute>cfg.scalp_cooldown_bars and capital>0):
            available=max(0.0,initial*cfg.scalp_daily_loss_pct/100+capital-initial)
            signals=evaluate_intraday(spot,cfg,meta["underlying"],asof=boundary)
            if signals and signals[-1].option_type==meta["side"] and available>0:
                opportunities+=1
                limit=option_closes.get(boundary-60) if limit_entry else None
                if limit_entry and limit is None:
                    reasons["MISSING_COMPLETED_OPTION_CLOSE"]+=1
                elif limit_entry and ask>limit:
                    reasons["LIMIT_NOT_MARKETABLE_AT_FIRST_OBSERVATION"]+=1
                else:
                    reference=limit if limit_entry else ask
                    bounded=min(cfg.scalp_risk_pct,available/capital*100)
                    plan=make_plan(reference,meta["lot"],replace(cfg,capital_inr=capital,
                                   scalp_risk_pct=bounded),spread_points=ask-bid)
                    if not plan["accepted"]:
                        reasons["PLAN_REJECTED"]+=1
                    elif book["ask_qty"]<plan["quantity"]:
                        reasons["ENTRY_TOP_LEVEL_DEPTH_INSUFFICIENT"]+=1
                    elif bid<=plan["stop"]:
                        reasons["ENTRY_ALREADY_BELOW_STOP"]+=1
                    else:
                        position={"plan":plan,"entry":ask,"entry_ts":ts,"limit":limit,
                            "stop":plan["stop"],"runner":False,"high_water":ask,
                            "bars":0,"exit_due":None,"stop_nonfill":False}
                        admissions+=1
                        bids=[]
                        qty=plan["quantity"]
                        mark=capital+(bid-ask)*qty-fees("BUY",qty,ask)-fees("SELL",qty,bid)
                        peak=max(peak,mark)
                        dd=max(dd,peak-mark)
        if position is not None:
            bids.append(bid)
        peak=max(peak,capital)
        dd=max(dd,peak-capital)
        previous_ts,previous_exchange_ts,last_minute=ts,book["exchange_ts"],minute
    if position is not None and unresolved is None:
        unresolved={"reason":"CAPTURE_ENDED_WITH_OPEN_EXPOSURE","position":position}
    return {"policy":policy,"contract":meta["name"],"opportunities":opportunities,
            "entries":admissions,"closed_trades":len(trades),"unresolved":unresolved,
            "net_closed_only_inr":round(sum(t["net_inr"] for t in trades),6),
            "sampled_mark_drawdown_inr":round(dd,6),"valid_observations_consumed":valid,
            "reasons":dict(reasons),"trades":trades}

async def capture(args):
    from app.services.exchanges.kite import accounts
    now=datetime.now(base.IST)
    day=now.date()
    if day<=date(2026,12,8) or not is_trading_day(day,"NSE") or not is_trading_day(day,"NFO"):
        raise SystemExit("Prospective regular session required, starting December 9")
    if not clock(9,15)<=now.time()<clock(14,45):
        raise SystemExit("Start between 09:15 and 14:44 IST")
    ref=json.loads(args.reference.read_text())
    if ref["all_tapes_and_reference_trades_reproduced"] is not True or ref["metrics"]["limit_trail_1pt_v1"]["net_inr"]!=15486.25:
        raise SystemExit("Frozen V6 training reference mismatch")
    old={r["option"]:r for r in ref["arms"]["baseline"]}
    mapping=ref["mapping"]
    if len(mapping)!=12 or len(old)!=12 or {m["option"] for m in mapping}!=set(old):
        raise SystemExit("Frozen contract mapping incomplete")
    accounts.bootstrap()
    eligible=[a for a in accounts.all_accounts() if not a.is_paper and a.is_active and a.access_token_enc]
    if len(eligible)!=1:
        raise SystemExit("Exactly one eligible Kite account required")
    client=await accounts.acquire_client(eligible[0])
    master=await client._load_nfo_instruments()
    metas=[]
    for m in mapping:
        name=m["option"]
        r=old[name]
        matches=[x for x in master if x.get("tradingsymbol")==name]
        if len(matches)!=1:
            raise SystemExit("Frozen contract unavailable: "+name)
        x=matches[0]
        expiry=date.fromisoformat(str(x["expiry"])[:10])
        if (int(x["instrument_token"])!=int(m["option_token"]) or
            int(x["lot_size"])!=r["admission_diagnostics"]["lot_size"] or
            str(x["name"])!=r["underlying"] or x["instrument_type"]!=r["option_type"] or
            expiry.isoformat()!=r["coverage"]["normalization_audit"]["option_expiry"] or expiry<day
            or float(x["tick_size"])<=0):
            raise SystemExit("Frozen metadata mismatch: "+name)
        metas.append({"name":name,"underlying":r["underlying"],"side":r["option_type"],
                     "token":int(m["option_token"]),"spot_token":int(m["underlying_token"]),
                     "lot":int(x["lot_size"]),"tick":float(x["tick_size"]),"expiry":str(expiry)})
    keys=["NFO:"+m["name"] for m in metas]
    out=args.out
    end=datetime.combine(day,clock(15,16),base.IST).timestamp()
    manifest={"day":str(day),"contracts":metas,"poll_seconds":POLL,"max_gap_seconds":MAX_GAP,
             "reference_sha256":sha(args.reference),"source_sha256":sha(Path(__file__)),
             "configs":{m["name"]:{p:asdict(config(m,p)) for p in POLICIES} for m in metas},
             "scheduled_capture_end_ts":end,"research_only":True,"promotion_eligible":False}
    write_research_report_once(out/"quote-manifest.json",manifest)
    print("QUOTE_POLICIES_FROZEN",sha(out/"quote-manifest.json"),flush=True)
    last=None
    count=0
    tape=out/"sampled-quotes.jsonl"
    with tape.open("x",encoding="utf-8") as f:
        while time.time()<end:
            start=time.monotonic()
            failure=None
            try:
                payload=await asyncio.wait_for(client.get_quote(keys),timeout=4)
                if not isinstance(payload,dict):
                    raise ValueError("Invalid quote payload")
            except Exception as exc:
                payload={}
                failure=type(exc).__name__
            received=time.time()
            row={"received_ts":received,"error":failure,"books":{
                m["name"]:parse_book(payload.get("NFO:"+m["name"],{}),m,received) for m in metas}}
            f.write(json.dumps(row,allow_nan=False,default=str)+"\n")
            f.flush()
            count+=1
            last=received
            if count%30==0:
                print("QUOTE_SAMPLES",count,"valid_books",sum(v is not None for v in row["books"].values()),flush=True)
            if failure in {"KiteTokenError","KitePermissionError"}:
                break
            await asyncio.sleep(max(0,POLL-(time.monotonic()-start)))
    if last is None:
        raise SystemExit("No samples collected")
    print("QUOTE_TAPE_SAVED",count,flush=True)
    start=datetime.combine(day,clock(9,15),base.IST)
    stop=datetime.fromtimestamp(last,base.IST)
    tokens=sorted({m[k] for m in metas for k in ("token","spot_token")})
    folder=out/"candles"
    folder.mkdir(mode=0o700,exist_ok=False)
    for token in tokens:
        rows=await base.history(client,token,"minute",start,stop,55,preserve_duplicates=True)
        rows=[r for r in rows if r[0]+60<=last]
        write_research_report_once(folder/f"{token}.json",{"token":token,"rows":rows})
    analyze(out)

def analyze(out):
    manifest=json.loads((out/"quote-manifest.json").read_text())
    if manifest["source_sha256"]!=sha(Path(__file__)):
        raise SystemExit("Quote replay source does not match frozen capture")
    samples=[json.loads(line) for line in (out/"sampled-quotes.jsonl").read_text().splitlines()]
    if not samples or any(a["received_ts"]>=b["received_ts"] for a,b in zip(samples,samples[1:])):
        raise SystemExit("Missing or nonchronological quote tape")
    day=date.fromisoformat(manifest["day"])
    metas=manifest["contracts"]
    tapes={}
    for token in {m[k] for m in metas for k in ("token","spot_token")}:
        obj=json.loads((out/"candles"/f"{token}.json").read_text())
        rows=obj["rows"]
        if obj["token"]!=token or not rows or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
            raise SystemExit("Missing or invalid candle tape: "+str(token))
        if any(datetime.fromtimestamp(r[0],base.IST).date()!=day or r[0]+60>samples[-1]["received_ts"] for r in rows):
            raise SystemExit("Candle chronology invalid")
        tapes[token]=rows
    results=[]
    for m in metas:
        if json.dumps(manifest["configs"][m["name"]],sort_keys=True,default=str)!=json.dumps(
            {p:asdict(config(m,p)) for p in POLICIES},sort_keys=True,default=str):
            raise SystemExit("Frozen config mismatch")
        spot=base._bars(tapes[m["spot_token"]])
        option={r[0]:float(r[4]) for r in tapes[m["token"]]}
        results.append({"contract":m["name"],"arms":{
            p:replay(m,samples,spot,option,day,p) for p in POLICIES}})
        print("QUOTE_REPLAY_COMPLETE",m["name"],flush=True)
    paired=[r for r in results if all(v["unresolved"] is None for v in r["arms"].values())]
    metrics={}
    for p in POLICIES:
        rows=[r["arms"][p] for r in paired]
        trades=[t for r in rows for t in r["trades"]]
        net=sum(t["net_inr"] for t in trades)
        gain=sum(max(t["net_inr"],0) for t in trades)
        loss=-sum(min(t["net_inr"],0) for t in trades)
        qty=sum(t["quantity"] for t in trades)
        reasons=Counter()
        for r in rows:
            reasons.update(r["reasons"])
        metrics[p]={"resolved_common_contracts":len(rows),"trades":len(trades),
            "net_closed_only_inr":round(net,6) if rows else None,
            "profit_factor":round(gain/loss,6) if loss else None,
            "win_rate_pct":round(100*sum(t["net_inr"]>0 for t in trades)/len(trades),4) if trades else None,
            "additional_0_5_point_cost_stress_inr":round(net-.5*qty,6) if rows else None,
            "additional_1_point_cost_stress_inr":round(net-qty,6) if rows else None,
            "worst_individual_sampled_mark_dd_inr":max((r["sampled_mark_drawdown_inr"] for r in rows),default=None),
            "reasons":dict(reasons)}
    start=datetime.combine(day,clock(9,15),base.IST).timestamp()
    end=manifest["scheduled_capture_end_ts"]
    report={"day":str(day),"research_only":True,"broker_verified":False,"promotion_eligible":False,
            "manifest_sha256":sha(out/"quote-manifest.json"),"quote_tape_sha256":sha(out/"sampled-quotes.jsonl"),
            "sample_count":len(samples),"capture_start_ts":samples[0]["received_ts"],
            "capture_end_ts":samples[-1]["received_ts"],
            "requested_window_observed":samples[0]["received_ts"]<=start+MAX_GAP and samples[-1]["received_ts"]>=end-MAX_GAP,
            "quote_valid_observation_counts":{m["name"]:sum(e["books"].get(m["name"]) is not None for e in samples) for m in metas},
            "paired_resolved_contracts":len(paired),"attempted_contracts":len(metas),
            "metrics_on_resolved_subset":metrics,"rows":results,
            "limitations":["REST sampled books, not every exchange tick, queue position or actual fills",
            "Underlying and option minute candles retrieved after capture; close availability assumed",
            "First observed marketable ask only; no guaranteed limit execution or later intrabar entry",
            "Limit levels planned at prior option close; observed ask used for simulated economics",
            "Marketable stop liquidation at sampled bid, strict stop-limit nonfill indications recorded separately",
            "Sampled bid extrema for close-confirmed trailing, not original full option OHLC",
            "Independent contract accounts, modeled fees, unresolved exposure excluded from common-subset totals",
            "Coverage gaps and partial capture may bias results; no profitability certification"]}
    write_research_report_once(out/"three-arm-quote-results.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
    print("REPORT="+str(out/"three-arm-quote-results.json"))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--reference",type=Path)
    p.add_argument("--replay-only",action="store_true")
    a=p.parse_args()
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("Live execution must be explicitly disabled")
    if a.replay_only:
        analyze(a.out)
    else:
        if a.reference is None:
            p.error("--reference required for capture")
        asyncio.run(capture(a))
