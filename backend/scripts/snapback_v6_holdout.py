"""Frozen Snapback V6 holdout replay: no tuning, no orders.

December 8 is a retrospective unseen-session diagnostic, not a prospective
holdout: its market session ended before the V6 selection was finalized.
Subsequent sessions use the same frozen contracts and parameter rules.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from dataclasses import asdict, replace
from datetime import date, datetime, time
from pathlib import Path

from scripts import backtest_snapback_timeframes as base
from app.core.research_coverage import paired_session_coverage
from app.engines.snapback import intraday
from app.engines.snapback.research_reporting import research_variant_row, write_research_report_once
import exit_research as prior

POLICIES = (prior.BASE, prior.LIMIT, prior.TIGHT)
TRAIN_END = date(2026,12,7)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False,default=str).encode()).hexdigest()


def aggregate(rows):
    trades = [t for r in rows for t in r["closed_trade_audit"]["records"]]
    net = sum(t["net_pnl_inr"] for t in trades)
    gains = sum(max(t["net_pnl_inr"],0) for t in trades)
    losses = -sum(min(t["net_pnl_inr"],0) for t in trades)
    qty = sum(t["quantity"] for t in trades)
    if abs(net-sum(r["net_inr_exact"] for r in rows)) > .01:
        raise ValueError("Trade P&L audit mismatch")
    return {"contracts":len(rows),"trades":len(trades),
        "net_inr":round(net,6) if rows else None,
        "win_rate_pct":round(100*sum(t["net_pnl_inr"]>0 for t in trades)/len(trades),4) if trades else None,
        "profit_factor":round(gains/losses,6) if losses else None,
        "net_per_trade_inr":round(net/len(trades),6) if trades else None,
        "worst_individual_close_mark_dd_inr":max((r["option_close_mark_dd_inr"] for r in rows),default=None),
        "worst_individual_low_stress_dd_inr":max((r["option_intrabar_low_stress_dd_inr"] for r in rows),default=None),
        "quantity":qty,
        "extra_cost_0_5_points_net_inr":round(net-.5*qty,6) if rows else None,
        "extra_cost_1_point_net_inr":round(net-qty,6) if rows else None,
        "extra_cost_2_points_net_inr":round(net-2*qty,6) if rows else None}


async def main(args):
    if os.environ.get("STERLING_LIVE_EXECUTION") != "0":
        raise SystemExit("Live execution must be disabled")
    now=datetime.now(base.IST)
    if not TRAIN_END < args.start <= args.end <= now.date():
        raise SystemExit("Holdout must start after December 7")
    if args.end == now.date() and now.time() < time(16):
        raise SystemExit("Current session not completed")
    if (args.end-args.start).days >= 55:
        raise SystemExit("Historical range too large")
    if args.output.exists():
        raise SystemExit("Never overwrite an evidence report")
    raw=args.reference.read_bytes()
    reference=json.loads(raw)
    if reference.get("all_tapes_and_reference_trades_reproduced") is not True:
        raise SystemExit("Reference report not verified")
    if reference["metrics"][prior.TIGHT]["net_inr"] != 15486.25:
        raise SystemExit("Frozen V6 result mismatch")
    old={r["option"]:r for r in reference["arms"][prior.BASE]}
    mapping=reference["mapping"]
    if len(mapping)!=12 or len(old)!=12 or {m["option"] for m in mapping}!=set(old):
        raise SystemExit("Frozen contract mapping incomplete")
    configs={}
    for name,r in old.items():
        cfg=base.validate({"trading_mode":"scalp","hedge_mode":"none",
                    **({"allow_fade_down":True} if r["option_type"]=="CE" else {})})
        configs[name]={prior.BASE:cfg,prior.LIMIT:cfg,prior.TIGHT:replace(cfg,scalp_trail_points=1.0)}
    # Freeze identities and configurations before requesting holdout prices.
    manifest={"reference_sha256":hashlib.sha256(raw).hexdigest(),
              "training_end":TRAIN_END.isoformat(),"holdout_start":args.start.isoformat(),
              "holdout_end":args.end.isoformat(),"mapping":mapping,
              "research_source_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "limit_source_sha256":hashlib.sha256(Path(prior.__file__).read_bytes()).hexdigest(),
              "engine_source_sha256":hashlib.sha256(Path(intraday.__file__).read_bytes()).hexdigest(),
              "configs":{name:{p:asdict(c) for p,c in arms.items()} for name,arms in configs.items()}}
    freeze=args.output.with_name(args.output.stem+"-manifest.json")
    write_research_report_once(freeze,{**manifest,"manifest_sha256":digest(manifest)})
    print("HOLDOUT_RULES_FROZEN",digest(manifest),flush=True)

    from app.services.exchanges.kite import accounts
    accounts.bootstrap()
    eligible=[a for a in accounts.all_accounts() if not a.is_paper and a.is_active
              and a.access_token_enc and (args.account_id is None or str(a.id)==args.account_id)]
    if len(eligible)!=1:
        raise SystemExit("Exactly one eligible Kite account required")
    client=await accounts.acquire_client(eligible[0])
    master=await client._load_nfo_instruments()
    start=datetime.combine(args.start,time(9),base.IST)
    end=datetime.combine(args.end,time(16),base.IST)
    tapes={}
    cache=args.output.parent/"holdout-candles"
    cache.mkdir(mode=0o700,exist_ok=False)

    async def fetch(token):
        if token not in tapes:
            rows=await base.history(client,token,"minute",start,end,55,preserve_duplicates=True)
            write_research_report_once(cache/f"{token}-minute.json",
                {"token":token,"interval":"minute","rows":rows,
                 "start":start.isoformat(),"end":end.isoformat()})
            tapes[token]=rows
        return tapes[token]

    limited=prior.limit_engine(intraday.advance_trade)
    results=[]
    for m in mapping:
        name=m["option"]
        r=old[name]
        row={"option":name,"underlying":r["underlying"],"option_type":r["option_type"],
             "arms":{}}
        try:
            matches=[x for x in master if x.get("tradingsymbol")==name]
            if len(matches)!=1:
                raise ValueError("Frozen contract missing from current master")
            meta=matches[0]
            token=int(m["option_token"])
            lot=r["admission_diagnostics"]["lot_size"]
            expiry=date.fromisoformat(str(meta["expiry"])[:10])
            if (int(meta["instrument_token"])!=token or int(meta["lot_size"])!=lot
                or float(meta["lot_size"])!=lot or str(meta["name"])!=r["underlying"]
                or meta["instrument_type"]!=r["option_type"]
                or expiry.isoformat()!=r["coverage"]["normalization_audit"]["option_expiry"]):
                raise ValueError("Frozen instrument metadata mismatch")
            u,o=await fetch(int(m["underlying_token"])),await fetch(token)
            kind="index" if r["underlying"] in base.INDEX_TOKENS else "stock"
            cov=paired_session_coverage(u,o,start=args.start,end=args.end,
                interval_minutes=1,as_of=end,contract_kind=kind,option_expiry=expiry)
            keep=cov.pop("accepted_timestamps")
            row["coverage"]=cov
            if not keep:
                row["skipped"]="No complete paired sessions"
            else:
                by_u={x[0]:x for x in u}
                by_o={x[0]:x for x in o}
                ub=base._bars([by_u[t] for t in keep])
                ob=base._bars([by_o[t] for t in keep])
                row["paired_tape_sha256"]=hashlib.sha256(json.dumps(
                    [[by_u[t],by_o[t]] for t in keep],separators=(",",":"),
                    allow_nan=False).encode()).hexdigest()
                for policy in POLICIES:
                    fn=intraday.replay_intraday if policy==prior.BASE else limited
                    cfg=configs[name][policy]
                    row["arms"][policy]=research_variant_row(
                        lambda:fn(ub,ob,cfg,r["underlying"],option_type=r["option_type"],
                                  lot_size=lot,option_symbol=name),
                        metadata={"option":name,"coverage":cov},policy=policy)
        except Exception as exc:
            row["error"]=type(exc).__name__
        results.append(row)
        print(name,"complete_sessions",row.get("coverage",{}).get("complete_sessions",0),
              row.get("error",row.get("skipped","")),flush=True)
    paired=[r for r in results if all(r["arms"].get(p,{}).get("replay_complete") is True
                                     for p in POLICIES) and not r.get("error")]
    metrics={p:aggregate([r["arms"][p] for r in paired]) for p in POLICIES}
    complete=sum(r.get("coverage",{}).get("complete_sessions",0) for r in paired)
    all_coverage=(len(paired)==12 and all(r["coverage"]["all_sessions_complete"] for r in paired))
    report={"research_only":True,"promotion_eligible":False,"broker_verified":False,
        "manifest_sha256":digest(manifest),"paired_contracts":len(paired),"attempted_contracts":12,
        "paired_complete_contract_sessions":complete,"all_contract_session_coverage_complete":all_coverage,
        "metrics_on_common_observed_subset":metrics,"rows":results,
        "limitations":["December 8 retrospective unseen-session test, not prospective evidence",
            "Current instrument metadata; previously selected contracts; independent per-contract capital",
            "All arms reset cash at holdout start; candle fills and costs are modeled",
            "Coverage exclusions remain visible; no claim about missing sessions",
            "No strategy promotion based on a single session or partial sample"]}
    write_research_report_once(args.output,report)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
    if not paired:
        raise SystemExit("NO_VALID_PAIRED_CONTRACTS")
    print("REPORT="+str(args.output))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--start",type=date.fromisoformat,default=date(2026,12,8))
    p.add_argument("--end",type=date.fromisoformat,default=date(2026,12,8))
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--account-id")
    asyncio.run(main(p.parse_args()))
