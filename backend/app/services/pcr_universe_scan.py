"""Discover listed PCR research scopes from authenticated Indian masters.

Eligibility is the intersection of listed paired options, exact spot identity,
the approved stock/index registry (or explicitly authorized listed stock scope)
and the verified calendar. The broader research scope does not change trading eligibility.
A page is a deterministic subset, not a real-time market-wide signal claim.
"""
from collections import defaultdict, Counter
from datetime import date, datetime, time as clock
import hashlib
import json
from math import isfinite
import os
import re
import time

from app.services import research_workspace as store
from app.services.pcr_scan_history import valid_policy as valid_history_policy
from app.services.kite_engine import market_hours as calendar
from app.services.kite_engine.universe import load_cfg
from app.services.kite_engine.stock_registry import HIGH_LIQUIDITY_STOCK_NAMES

ENV="STERLING_PCR_UNIVERSE_SCAN_GRANTS"
ASSUMPTIONS={"lots","cost_rupees","target_rupees","loss_budget","max_spread_points","annual_rate",
             "scenario_seconds","max_skew_ms","up_bps","down_bps","iv_shift_pp","min_spot_bps","min_imbalance","forward_method"}
MAX_FAMILIES=1024


def now_ms():
    return time.time_ns()//1000000


def permission(owner,account):
    try:
        raw=os.environ.get(ENV,"")
        if not raw or len(raw)>65536:raise ValueError()
        items=json.loads(raw)
        if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError()
        match=[g for g in items if isinstance(g,dict) and (g.get("owner"),g.get("account"))==(owner,account)]
        if len(match)!=1:raise ValueError()
        g=match[0]
        if (set(g)-{"board_history","auto_board","include_all_listed_stocks","allow_full_sweep","retain_job_metadata","rolling_sweeps","signal_history"}!={"owner","account","evidence_id","valid_until_ms","extended_allowed","transient_allowed",
                     "classes","page_size","assumptions"}
                or ("signal_history" in g and not valid_history_policy(g["signal_history"]))
                or ("board_history" in g and not valid_history_policy(g["board_history"]))
                or type(g.get("auto_board",False)) is not bool
                or type(g.get("include_all_listed_stocks",False)) is not bool
                or type(g.get("allow_full_sweep",False)) is not bool
                or type(g.get("retain_job_metadata",False)) is not bool
                or type(g.get("rolling_sweeps",1)) is not int or not 1<=g.get("rolling_sweeps",1)<=32
                or (g.get("rolling_sweeps",1)>1 and g.get("allow_full_sweep") is not True)
                or g["extended_allowed"] is not True or g["transient_allowed"] is not True
                or not all(isinstance(g[k],str) and 0<len(g[k])<=128 for k in ("owner","account","evidence_id"))
                or type(g["valid_until_ms"]) is not int or not now_ms()<g["valid_until_ms"]<4102444800000
                or not isinstance(g["classes"],list) or not 1<=len(g["classes"])<=2
                or not all(c in ("index","stock") for c in g["classes"]) or len(set(g["classes"]))!=len(g["classes"])
                or type(g["page_size"]) is not int or not 1<=g["page_size"]<=32
                or not isinstance(g["assumptions"],dict) or set(g["assumptions"])-{"planning_stop_rupees"}!=ASSUMPTIONS):
            raise ValueError()
        return g
    except (TypeError,ValueError,KeyError):
        raise store.ResearchError("Reviewed Extended universe scan grant and explicit assumptions required") from None


def _token(x):
    return type(x) is int and 0<x<2**53


def _positive(x):
    return type(x) in (int,float) and isfinite(x) and 0<x<=1e12


def _label(x):
    return isinstance(x,str) and bool(re.fullmatch(r"[A-Z0-9 .&_/-]{1,50}",x))


def catalog(masters,*,today,classes,cfg=None,approved_stocks=None,include_all_listed_stocks=False,board=None):
    if type(include_all_listed_stocks) is not bool:
        raise store.ResearchError("Explicit stock universe policy required")
    if type(today) is not date or not (calendar.calendar_covers(today) or board is not None and board.covers(today)):
        raise store.ResearchError("Verified current calendar unavailable")
    if set(masters)!={"NSE","NFO","BSE","BFO"} or any(not isinstance(v,list) or not v for v in masters.values()):
        raise store.ResearchError("Four authenticated Indian instrument masters required")
    cfg=load_cfg() if cfg is None else cfg
    stocks=set(HIGH_LIQUIDITY_STOCK_NAMES if approved_stocks is None else approved_stocks)
    indices={(r["option_exchange"],r["option_name"]):r for r in cfg.get("indices",[])}
    cash=defaultdict(list)
    tokens=Counter()
    for venue,rows in masters.items():
        for r in rows:
            if not isinstance(r,dict) or r.get("exchange")!=venue:continue
            if _token(r.get("instrument_token")):tokens[r["instrument_token"]]+=1
            if venue in ("NSE","BSE") and _label(r.get("tradingsymbol")):
                cash[(venue,r["tradingsymbol"])].append(r)
    grouped=defaultdict(list)
    malformed=0
    for venue in ("NFO","BFO"):
        for r in masters[venue]:
            if not isinstance(r,dict) or r.get("exchange")!=venue or r.get("segment")!=venue+"-OPT" or r.get("instrument_type") not in ("CE","PE"):
                continue
            if not _label(r.get("name")):
                malformed+=1
                continue
            grouped[(venue,r["name"])].append(r)
    families=set(grouped)|set(indices)|{("NFO",s) for s in stocks}
    if len(families)>MAX_FAMILIES:raise store.ResearchError("Broker universe exceeds discovery bounds; no silent truncation")
    output=[]
    for venue,name in sorted(families):
        listed=grouped.get((venue,name),[])
        ix=indices.get((venue,name))
        spot_venue="BSE" if venue=="BFO" else "NSE"
        spot_name=ix["spot_symbol"] if ix else name
        matches=[r for r in cash.get((spot_venue,spot_name),[]) if
                 r.get("segment")=="INDICES"] if ix else [
                 r for r in cash.get((spot_venue,spot_name),[]) if r.get("segment")==spot_venue and r.get("instrument_type")=="EQ"]
        if board is not None and not ix and not matches:
            # Accept a newly listed index only on an exact cash-master name match.
            index_rows=[r for r in cash.get((spot_venue,name),[]) if r.get("segment")=="INDICES"]
            if len(index_rows)==1:
                matches=index_rows
                ix={"spot_token":matches[0].get("instrument_token")}
        asset="index" if ix else "stock" if matches else "unknown"
        row={"underlying":name,"exchange":venue,"instrument_class":asset,
             "listed_contracts":len(listed),"expiry":None,"expiry_ms":None,"paired_strikes":0,
             "status":"excluded","reason":None,"contract_digest":None}
        if not listed:row["reason"]="No listed option family"
        elif asset not in classes or (not ix and (venue!="NFO" or (not include_all_listed_stocks and name not in stocks))):
            row["reason"]="Outside approved stock/index registry or selected classes"
        elif (len(matches)!=1 or not _token(matches[0].get("instrument_token")) or
              tokens[matches[0]["instrument_token"]]!=1 or
              (ix and ix.get("spot_token") and ix["spot_token"]!=matches[0]["instrument_token"])):
            row["reason"]="Exact cash/index identity unavailable"
        else:
            by=defaultdict(lambda:defaultdict(list))
            for r in listed:
                try:
                    e=date.fromisoformat(r["expiry"])
                    if e<=today:
                        continue
                    if board is not None:
                        if not board.regular(e,venue):
                            continue
                    elif not calendar.calendar_covers(e) or not calendar.is_trading_day(e,venue) or calendar.special_session(e) is not None:
                        continue
                    if not (_token(r.get("instrument_token")) and tokens[r["instrument_token"]]==1
                            and _positive(r.get("strike")) and _positive(r.get("tick_size"))
                            and type(r.get("lot_size")) is int and 0<r["lot_size"]<=100000
                            and isinstance(r.get("tradingsymbol"),str) and re.fullmatch(r"[A-Z0-9&._-]{1,100}",r["tradingsymbol"])):
                        continue
                    by[e][r["strike"]].append(r)
                except (TypeError,ValueError,KeyError):
                    continue
            for expiry,pairs in sorted(by.items()):
                complete=[]
                for k,legs in sorted(pairs.items()):
                    if len(legs)!=2 or {x["instrument_type"] for x in legs}!={"CE","PE"} or len({x["lot_size"] for x in legs})!=1:
                        continue
                    complete.append([k,[(x["instrument_type"],x["tradingsymbol"],x["instrument_token"],x["lot_size"],x["tick_size"]) for x in sorted(legs,key=lambda x:x["instrument_type"])]])
                if len(complete)>=2:
                    cutoff=int(datetime.combine(expiry,clock(15,30),tzinfo=store.IST).timestamp()*1000)
                    identity=hashlib.sha256(json.dumps([matches[0]["instrument_token"],complete],separators=(",",":"),allow_nan=False).encode()).hexdigest()
                    if board is not None:
                        board.add(row,spot_venue+":"+spot_name,matches[0]["instrument_token"],complete)
                    row.update(expiry=expiry.isoformat(),expiry_ms=cutoff,paired_strikes=len(complete),status="eligible",reason=None,contract_digest=identity)
                    break
            if row["status"]!="eligible":row["reason"]="No verified later regular expiry with at least two unique CE/PE pairs"
        output.append(row)
    eligible=[r for r in output if r["status"]=="eligible"]
    canonical=json.dumps({"day":today.isoformat(),"policy":calendar.POLICY_VERSION,"classes":sorted(classes),"rows":output,
                          "malformed":malformed,"include_all_listed_stocks":include_all_listed_stocks},sort_keys=True,separators=(",",":"),allow_nan=False)
    return {"universe_id":hashlib.sha256(canonical.encode()).hexdigest(),"market_date":today.isoformat(),
            "calendar_policy":calendar.POLICY_VERSION,"listed_families":len(grouped),"eligible_families":len(eligible),
            "excluded_families":len(output)-len(eligible),"unidentified_option_rows":malformed,
            "rows":output,"market_wide":False,"provider_capacity_verified":False}


async def acquire(client,g):
    start=datetime.now(store.IST).date()
    from app.services.pcr_provider import Scope, select
    scope=Scope("kite",g["owner"],g["account"])
    async def check(bound):
        if bound!=scope or permission(bound.owner,bound.account)!=g:
            raise store.ResearchError("Discovery provider authorization changed")
    reader=select("kite",scope,client,check)
    masters={}
    for venue in ("NSE","NFO","BSE","BFO"):
        masters[venue]=(await reader.master(venue)).require_scope(scope)
    if datetime.now(store.IST).date()!=start:
        raise store.ResearchError("Instrument discovery crossed a market date")
    return catalog(masters,today=start,classes=g["classes"],
                   include_all_listed_stocks=g.get("include_all_listed_stocks",False))


def page(discovered,g,index,expected_id):
    eligible=[r for r in discovered["rows"] if r["status"]=="eligible"]
    n=g["page_size"]
    pages=(len(eligible)+n-1)//n
    if (type(index) is not int or not 0<=index<pages or
            (expected_id is not None and expected_id!=discovered["universe_id"]) or
            (index>0 and expected_id is None)):
        raise store.ResearchError("Universe page unavailable or master identity changed; restart discovery at page one")
    selected=eligible[index*n:(index+1)*n]
    plans=[{**g["assumptions"],"account_id":g["account"],"underlying":r["underlying"],
            "exchange":r["exchange"],"expiry":r["expiry"],"expiry_ms":r["expiry_ms"],"mode":"continuation"} for r in selected]
    coverage={k:v for k,v in discovered.items() if k!="rows"}
    coverage.update(page_index=index,page_count=pages,page_size=n,selected_families=len(selected),
                    not_enrolled_this_job=len(eligible)-len(selected),
                    excluded=[{k:r[k] for k in ("underlying","exchange","instrument_class","reason")} for r in discovered["rows"] if r["status"]!="eligible"])
    return plans,coverage


def sweep(discovered,g):
    """Freeze all eligible scopes into one serial session plan, without truncation."""
    if g.get("allow_full_sweep") is not True:
        raise store.ResearchError("Explicit full-sweep research authorization required")
    n=discovered["eligible_families"]
    if type(n) is not int or not 1<=n<=MAX_FAMILIES:
        raise store.ResearchError("No bounded eligible universe available")
    plans=[]
    pages=(n+g["page_size"]-1)//g["page_size"]
    for index in range(pages):
        batch,_=page(discovered,g,index,discovered["universe_id"])
        plans.extend(batch)
    if len(plans)!=n or len({(p["underlying"],p["exchange"],p["expiry"]) for p in plans})!=n:
        raise store.ResearchError("Universe sweep identity or coverage mismatch")
    coverage={k:v for k,v in discovered.items() if k!="rows"}
    coverage.update(selected_families=n,
                    excluded=[{k:r[k] for k in ("underlying","exchange","instrument_class","reason")}
                              for r in discovered["rows"] if r["status"]!="eligible"])
    return plans,coverage
