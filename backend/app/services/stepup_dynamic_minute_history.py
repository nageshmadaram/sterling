"""Explicit, resumable, card-only dynamic-universe minute research.

Current broker membership/classification is frozen on first recovery; it is
NOT proof of membership on the historical session. No ticker is synthesized,
no option is priced, and nothing is published into the live/observed archives.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import fcntl
from hashlib import sha256
from pathlib import Path
import json
import math
import os
import re
import stat
from statistics import median
from uuid import uuid4

from app.core.exchange_calendar import special_session
from app.engines.stepup.engine import normalize_symbol, resolve_instrument_type
from app.services import stepup_signals as signals, stepup_minute_history_cache as card
from app.services import strategy_universe_config as universe, stepup_classification
from app.services.strategy_universe import selected_keys, fingerprint, revision
from app.services.stepup_market_breadth import scanner_plan, sector_plan, summarize_breadth
from app.services.stepup_next import replay_completed_minutes
from app.services.stepup_tape import scope_digest
from app.services.stepup_unified import admit

IST=card.IST
SCHEMA="stepup-dynamic-minute-research-v1"
POLICY=sha256((card.POLICY+"\n").encode()+b"".join(p.read_bytes() for p in (Path(__file__),Path(__file__).with_name("stepup_market_breadth.py"),Path(__file__).with_name("stepup_unified.py"),Path(__file__).with_name("strategy_universe.py"),Path(__file__).with_name("stepup_classification.py")))).hexdigest()
MAX_BYTES=16*1024*1024
MAX_KEYS=1000
MAX_ROWS=4096
BATCH=12
MIN_FREE=2*1024**3
RETENTION=90


def _day(day):
    d=date.fromisoformat(day)
    today=datetime.now(IST).date()
    if d.isoformat()!=day or not today-timedelta(days=RETENTION-1)<=d<today:
        raise ValueError("completed prior session required")
    return d


def _open(scope,create=False, *, data_root=None):
    return card._open(scope,create=create,namespace="stepup-dynamic-minute",data_root=data_root)


def _read(fd,scope,day):
    try:
        f=os.open(day+".json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
    except FileNotFoundError:
        return None
    with os.fdopen(f,"rb") as h:
        st=os.fstat(h.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_BYTES:
            raise ValueError("unsafe dynamic archive")
        raw=h.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("dynamic archive too large")
    doc=json.loads(raw)
    if (doc["schema"]!=SCHEMA or doc["scope"]!=scope or doc["day"]!=day
            or doc["policy"]!=POLICY or doc["live_execution"] is not False):
        raise ValueError("archive identity or policy mismatch; preserve existing evidence")
    keys=set(doc["listings"])
    if (len(keys)>MAX_KEYS or not keys or not set(doc["bars"])<=keys
            or not set(doc["errors"])<=keys or set(doc["bars"])&set(doc["errors"])):
        raise ValueError("invalid archive coverage")
    if doc.get("membership")!="CURRENT_UNIVERSE_PROXY":
        raise ValueError("invalid retrospective universe provenance")
    report=doc.get("report")
    if report is not None:
        if (not isinstance(report,dict) or report.get("research_only") is not True
                or report.get("actionable") is not False or report.get("live_execution") is not False
                or not isinstance(report.get("rows"),list) or len(report["rows"])>MAX_ROWS
                or any(not isinstance(r,dict) or r.get("actionable") is not False
                       or r.get("live_execution") is not False or r.get("data_eligible") is not False
                       or r.get("status")!="HISTORICAL" for r in report["rows"])):
            raise ValueError("invalid research report boundary")
    return doc


async def _disk(func,*args):
    """Do not close the pinned descriptor while a cancelled thread uses it."""
    task=asyncio.create_task(asyncio.to_thread(func,*args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            await task
        except Exception:
            pass
        raise


def _save(fd,doc):
    raw=json.dumps(doc,allow_nan=False,separators=(",",":")).encode()
    fs=os.fstatvfs(fd)
    if len(raw)>MAX_BYTES or fs.f_bavail*fs.f_frsize<MIN_FREE+len(raw):
        raise OSError("dynamic minute storage reserve")
    temp=".tmp-"+uuid4().hex
    try:
        out=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(out,"wb") as h:
            h.write(raw)
            h.flush()
            os.fsync(h.fileno())
        os.replace(temp,doc["day"]+".json",src_dir_fd=fd,dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temp,dir_fd=fd)
        except FileNotFoundError:
            pass


def _prune(fd):
    cutoff=(datetime.now(IST).date()-timedelta(days=RETENTION-1)).isoformat()
    for name in os.listdir(fd):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json",name) and name[:10]<cutoff:
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid():
                os.unlink(name,dir_fd=fd)


def freeze(scope,day,catalog,config,classification,now):
    """Freeze an explicitly retrospective current-membership study."""
    plan=scanner_plan(catalog,selected_keys(catalog,config),segments=config["segments"])
    sectors=sector_plan(catalog,plan)
    candidates=plan["candidates"]
    supported={}
    unsupported={}
    for identity,key in candidates.items():
        item=catalog[key]
        symbol=normalize_symbol(item["symbol"])
        try:
            resolve_instrument_type(symbol,item["kind"])
        except ValueError:
            unsupported[key]="NO_ORIGINAL_LADDER_POLICY"
        else:
            supported[key]={"symbol":symbol,"kind":item["kind"],"identity":identity}
    keys=set(supported)|set(plan["references"].values())
    if not keys or len(keys)>MAX_KEYS:
        raise ValueError("dynamic history universe outside storage bound")
    listings={}
    seen=set()
    for key in sorted(keys):
        item=catalog[key]
        token=item["instrument_token"]
        if item["key"]!=key or item["quote_key"]!=key or type(token) is not int or token<=0 or token in seen:
            raise ValueError("ambiguous current listing token")
        seen.add(token)
        listings[key]={"token":token,"symbol":item["symbol"],"kind":item["kind"]}
    return {"schema":SCHEMA,"policy":POLICY,"scope":scope,"day":day,
            "live_execution":False,"membership":"CURRENT_UNIVERSE_PROXY",
            "membership_as_of":now.isoformat(),"universe_fingerprint":fingerprint(catalog,keys),
            "config_revision":revision(config),"classification_digest":stepup_classification.digest(classification) if classification else None,
            "candidate_count":len(candidates),"supported":supported,"unsupported":unsupported,
            "quarantined_count":len(plan["quarantine"]),"references":plan["references"],
            "sectors":sectors["references"],"sector_coverage":sectors["coverage"],
            "listings":listings,"bars":{},"errors":{},"report":None}


def compact_bars(day,candles):
    parsed=signals._parse_1m_candles(day,candles)
    start=signals._hms_to_epoch(day,"09:15:00")
    if [x[0] for x in parsed]!=list(range(start,start+375*60,60)):
        return None
    # One session open and 375 observed closes; no synthetic ticks, no unused
    # high/low/volume duplicates. The full grid was validated before compaction.
    return {"open":parsed[0][2],"closes":[x[5] for x in parsed]}


def trend(closes,i):
    """Six consecutive completed closes approximate the five-minute trend."""
    if i<5 or i>=len(closes):
        return {}
    v=closes[i-5:i+1]
    if not all(type(x) in (float,int) and math.isfinite(x) and x>0 for x in v):
        return {}
    a=median(v[:3]); b=median(v[-3:]); mid=median(v[2:5])
    move=b/a-1
    threshold=max(.0005,2*median(abs(y/x-1) for x,y in zip(v,v[1:])))
    return {"data_eligible":True,"trend_ready":True,
            "trend_return":move,"trend_direction":"BUY" if move>threshold else "SELL" if move<-threshold else None,
            "trend_acceleration":b/mid-1-(mid/a-1)}


def peer_state(current,previous,refs,identity,enabled=True):
    """Minute-only persistence approximation; never the live 30s gap rule."""
    peers={k:v for k,v in refs.items() if k!=identity}
    a=summarize_breadth(current,peers); b=summarize_breadth(previous,peers)
    if not enabled or (a["coverage"] or 0)<.8 or len(peers)<2:
        return "UNKNOWN",a["median_return"]
    if (b["coverage"] or 0)<.8:
        return "TRANSITION",a["median_return"]
    if a["candidate"]:
        return (a["candidate"] if a["candidate"]==b["candidate"] else "TRANSITION"),a["median_return"]
    if b["candidate"]:
        return "TRANSITION",a["median_return"]
    return ("SIDEWAYS" if a["reason"]=="BREADTH_PARTICIPATION_LOW" else "MIXED"),a["median_return"]


def replay(doc):
    """Evaluate the saved full/partial set once, using only closes up to each decision."""
    day=doc["day"]
    start=signals._hms_to_epoch(day,"09:15:00")
    bars=doc["bars"]
    by_symbol={}
    replay_errors={}
    signals_at={}
    for key,item in doc["supported"].items():
        if key not in bars:
            continue
        bar=bars[key]
        # The existing close-only replay consumes only opening and closing
        # prices. None placeholders for unused O/H/L are never broker evidence.
        parsed=[(start+i*60,"",bar["open"] if i==0 else None,None,None,p)
                for i,p in enumerate(bar["closes"])]
        audit=[]
        try:
            records=replay_completed_minutes(item["symbol"],day,parsed,gate_audit=audit,explicit_type=item["kind"])
            if records is None:
                raise ValueError("saved minute grid invalid")
        except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError):
            replay_errors[key]="LADDER_REPLAY_UNAVAILABLE"
            continue
        by_symbol[key]={"transitions":len(audit),
            "confirmation_pending":sum(x["confirmation"]=="WAIT" for x in audit),
            "momentum_failed":sum(x["momentum"]=="FAIL" for x in audit),
            "reward_risk_failed":sum(x["reward_risk"]=="FAIL" for x in audit),
            "minute_candidates":len(records)}
        for row in records:
            i=(int(datetime.fromisoformat(row["qualified_at"]).timestamp())-start)//60-1
            signals_at.setdefault(i,[]).append((key,row))
    rows=[]
    counts={"QUALIFIED_PROXY":0,"REJECTED_PROXY":0,"CONTEXT_UNAVAILABLE":0}
    reasons={}
    by_sector={identity:name for name,refs in doc["sectors"].items() for identity in refs}
    for i,items in sorted(signals_at.items()):
        current={k:trend(v["closes"],i) for k,v in bars.items()}
        previous={k:trend(v["closes"],i-1) for k,v in bars.items()}
        overall=summarize_breadth(current,doc["references"])
        broad_ok=(overall["coverage"] or 0)>=.8
        if doc["quarantined_count"]:
            n=len(doc["references"])
            broad_ok=broad_ok and n/(n+doc["quarantined_count"])>=.8
        qualified=[]
        for key,row in items:
            item=doc["supported"][key]; identity=item["identity"]
            sector=by_sector.get(identity)
            broad,_=peer_state(current,previous,doc["references"],identity,broad_ok)
            sector_state,peer=peer_state(current,previous,doc["sectors"].get(sector,{}),identity,
                bool(sector and (doc["sector_coverage"] or 0)>=.8))
            own=current.get(key,{})
            side=row["direction"]; sign=1 if side=="BUY" else -1
            relative=peer is not None and own.get("trend_ready") and sign*(own["trend_return"]-peer)>0
            accelerating=own.get("trend_ready") and sign*own["trend_acceleration"]>0
            if not own.get("trend_ready"):
                state,reason="CONTEXT_UNAVAILABLE","STOCK_TREND_UNAVAILABLE"
            elif own.get("trend_direction")!=side:
                state,reason="REJECTED_PROXY","STOCK_TREND_NOT_ALIGNED"
            elif broad in ("UNKNOWN","TRANSITION") or (item["kind"]!="index" and sector_state in ("UNKNOWN","TRANSITION")):
                state,reason="CONTEXT_UNAVAILABLE","MARKET_OR_SECTOR_CONTEXT_UNAVAILABLE_OR_TRANSITIONING"
            else:
                ok,reason=admit("unified",side,broad,sector_state,item["kind"]=="index",bool(relative),bool(accelerating))
                state="QUALIFIED_PROXY" if ok else "REJECTED_PROXY"
            counts[state]+=1; reasons[reason]=reasons.get(reason,0)+1
            projected={**row,"signal_id":day+":"+key+":minute:"+str(row["transitions"]),
                       "key":key,"symbol":doc["listings"][key]["symbol"],"sector":sector,
                       "market_state":broad,"sector_state":sector_state,"context_state":state,"context_reason":reason,
                       "relative_strength":bool(relative),"acceleration":bool(accelerating),
                       "rank":None,"actionable":False,"live_execution":False}
            if state=="QUALIFIED_PROXY":
                qualified.append(projected)
            rows.append(projected)
        for rank,row in enumerate(sorted(qualified,key=lambda r:(-r["reward_risk"],-r["momentum_r"],r["key"])),1):
            row["rank"]=rank
    rows.sort(key=lambda r:(r["qualified_at"],r["key"]),reverse=True)
    return {"rows":rows[:MAX_ROWS],"row_count":len(rows),"row_cap_reached":len(rows)>MAX_ROWS,
            "context_counts":counts,"context_reasons":reasons,"gate_audit_by_symbol":by_symbol,"replay_errors":replay_errors,
            "candidate_covered":len(by_symbol),"reference_covered":sum(k in bars for k in doc["references"].values()),
            "research_only":True,"actionable":False,"live_execution":False}


def public(doc,day,reason=None):
    base={"session_date":day,"source":"dynamic_minute_close_proxy","reason":reason,
          "research_only":True,"actionable":False,"live_execution":False,
          "unified_live_qualified":False,"option_economics_verified":False,"profitability_verified":False}
    if doc is None:
        return {**base,"status":"NOT_RETAINED","report":None}
    pending=set(doc["listings"])-set(doc["bars"])-set(doc["errors"])
    return {**base,"status":"RECOVERING" if pending else "FINALIZATION_PENDING" if doc["report"] is None else "PARTIAL" if doc["errors"] or doc["unsupported"] or doc["quarantined_count"] or doc["report"].get("replay_errors") else "COMPLETE",
            "membership":doc["membership"],"membership_as_of":doc["membership_as_of"],
            "universe_fingerprint":doc["universe_fingerprint"],"classification_digest":doc["classification_digest"],
            "candidate_count":doc["candidate_count"],"supported_count":len(doc["supported"]),
            "unsupported":doc["unsupported"],"quarantined_count":doc["quarantined_count"],
            "requested_count":len(doc["listings"]),"covered_count":len(doc["bars"]),
            "reference_count":len(doc["references"]),"pending_count":len(pending),
            "errors":doc["errors"],"report":doc["report"]}


async def get(user,day,account):
    acct,reason=signals._connection_reason(user)
    if acct is None or str(acct.id)!=account:
        return public(None,day,reason or "ACCOUNT_CHANGED")
    scope=scope_digest(user.user_id,account)
    try:
        _day(day)
        def load():
            try:
                fd=_open(scope)
            except FileNotFoundError:
                return None
            try:
                return _read(fd,scope,day)
            finally:
                os.close(fd)
        doc=await asyncio.to_thread(load)
    except (OSError,ValueError,TypeError,KeyError):
        return public(None,day,"DYNAMIC_ARCHIVE_UNAVAILABLE")
    current,_=signals._connection_reason(user)
    if current is None or str(current.id)!=account:
        return public(None,day,"ACCOUNT_CHANGED")
    return public(doc,day)


async def recover(user,day,account,*,retry_failed=False,data_root=None):
    """One bounded batch per explicit request; no background worker or live calls."""
    acct,reason=signals._connection_reason(user)
    if acct is None or str(acct.id)!=account or reason:
        return public(None,day,reason or "ACCOUNT_CHANGED")
    scope=scope_digest(user.user_id,account)
    stamp=acct.last_login_at_ms
    now=datetime.now(IST)
    try:
        d=_day(day)
        if not signals.is_trading_day(d,"NSE") or special_session(d) is not None:
            return public(None,day,"REGULAR_SESSION_REQUIRED")
        if not signals._historical_recovery_window(now):
            return public(None,day,"HISTORICAL_RECOVERY_DEFERRED_DURING_MARKET")
        fd=_open(scope,create=True,data_root=data_root) if data_root is not None else _open(scope,create=True)
    except (OSError,ValueError,TypeError,KeyError,LookupError):
        return public(None,day,"DYNAMIC_RECOVERY_PREFLIGHT_FAILED")
    try:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return public(None,day,"DYNAMIC_RECOVERY_BUSY")
        doc=await _disk(_read,fd,scope,day)
        fs=os.fstatvfs(fd)
        if fs.f_bavail*fs.f_frsize<MIN_FREE+MAX_BYTES:
            return public(doc,day,"DYNAMIC_STORAGE_RESERVE")
        if doc is None:
            config_key,catalog,_,client,observed_stamp=await universe.context(user,account)
            if observed_stamp!=stamp:
                return public(None,day,"ACCOUNT_CHANGED")
            config=universe.load_config(config_key)
            classification,_=universe.load_classification(config_key,now)
            if classification:
                try:
                    catalog=stepup_classification.enrich(catalog,classification)
                except ValueError:
                    classification=None
            doc=freeze(scope,day,catalog,config,classification,now)
            if not signals._account_matches(user.user_id,account,stamp,client):
                return public(None,day,"ACCOUNT_CHANGED")
            await _disk(_prune,fd)
            await _disk(_save,fd,doc)
        else:
            # No market catalog or broker access for an already finalized archive.
            if (not retry_failed or not doc["errors"]) and not (set(doc["listings"])-set(doc["bars"])-set(doc["errors"])) and doc["report"] is not None:
                return public(doc,day)
            client=await signals.accounts.acquire_client(acct)
            # A frozen token map cannot silently follow a later trading day's
            # instrument master. Recheck identities if a batch resumes later.
            if doc["membership_as_of"][:10]!=now.date().isoformat():
                _,catalog,_,client,new_stamp=await universe.context(user,account)
                if new_stamp!=stamp or any(k not in catalog or catalog[k]["instrument_token"]!=v["token"]
                        or catalog[k]["kind"]!=v["kind"] or catalog[k]["symbol"]!=v["symbol"] for k,v in doc["listings"].items()):
                    return public(doc,day,"FROZEN_MEMBERSHIP_CHANGED")
        if not signals._account_matches(user.user_id,account,stamp,client):
            return public(None,day,"ACCOUNT_CHANGED")
        if retry_failed:
            doc["errors"]={}
            doc["report"]=None
        pending=sorted(set(doc["listings"])-set(doc["bars"])-set(doc["errors"]))
        sem=asyncio.Semaphore(2)
        async def fetch(key):
            async with sem:
                if not signals._account_matches(user.user_id,account,stamp,client):
                    return key,None,None
                await signals._pace_historical_request()
                if not signals._account_matches(user.user_id,account,stamp,client) or not signals._historical_recovery_window(datetime.now(IST)):
                    return key,None,None
                try:
                    response=await asyncio.wait_for(client.get_historical(doc["listings"][key]["token"],"minute",
                        day+" 09:15:00",day+" 15:29:00",continuous=False,oi=False),timeout=12)
                    bars=compact_bars(day,response.get("candles",[]) if isinstance(response,dict) else [])
                    return key,bars,None if bars is not None else "INCOMPLETE_MINUTE_GRID"
                except Exception:
                    return key,None,"BROKER_HISTORY_UNAVAILABLE"
        results=await asyncio.gather(*(fetch(k) for k in pending[:BATCH]))
        if not signals._account_matches(user.user_id,account,stamp,client):
            return public(None,day,"ACCOUNT_CHANGED")
        for key,bars,error in results:
            if bars is not None:
                doc["bars"][key]=bars
            elif error:
                doc["errors"][key]=error
        # Checkpoint each batch before potentially expensive final evaluation.
        await _disk(_save,fd,doc)
        if not (set(doc["listings"])-set(doc["bars"])-set(doc["errors"])):
            if not signals._historical_recovery_window(datetime.now(IST)):
                return public(doc,day,"HISTORICAL_RECOVERY_DEFERRED_DURING_MARKET")
            doc["report"]=await _disk(replay,doc)
            if not signals._account_matches(user.user_id,account,stamp,client):
                return public(None,day,"ACCOUNT_CHANGED")
            await _disk(_save,fd,doc)
        return public(doc,day)
    except (OSError,ValueError,TypeError,KeyError,LookupError):
        return public(None,day,"DYNAMIC_RECOVERY_UNAVAILABLE")
    finally:
        os.close(fd)
