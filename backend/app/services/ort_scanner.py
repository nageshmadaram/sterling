"""Account-scoped, read-only acquisition for the ORT reference scanner.

Uses existing authenticated Kite masters and historical rate limiter. No
broker execution, safe-mode changes, or synthetic fallback. Session scans
are reconstructible observations, not a durable order or trade ledger.
"""
import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import isfinite
from time import monotonic

from app.engines.ort_reference import (
    ANCHOR, CLOSE, IST, LIMITATIONS, OPEN, VERSION, Contract, parse_bars,
    candidate_references, replay, select_pair,
)
from app.services.ort_evidence import capture_payload, save_capture
from app.engines.ort_htf import context as htf_context, daily_rows
from app.engines.ort_expiry import index_led, weekly_pair
from dataclasses import asdict
from app.services.exchanges.kite.client import BACKGROUND_CALLS, _research_option_matches_underlying
from app.services.exchanges.kite.errors import KiteError, KiteTokenError
from app.services.kite_engine import market_hours
from app.services.kite_engine.universe import load_cfg

MARKETS = ("NIFTY","SENSEX","BANKNIFTY")
MAX_TOKENS = 36
MAX_JOBS = 24
SCAN_TIMEOUT = 180
_JOBS = {}
_SCAN_LIMIT = asyncio.Semaphore(2)


def contracts_from_master(rows, name, exchange, day, *, nearest_only=True):
    if not isinstance(rows,list) or not rows:
        raise ValueError("Option master unavailable")
    result={}
    tokens=set()
    for row in rows:
        if not isinstance(row,dict):
            continue
        if (row.get("exchange")!=exchange or row.get("segment")!=exchange+"-OPT"
                or row.get("instrument_type") not in ("CE","PE")
                or not _research_option_matches_underlying(row,name)):
            continue
        try:
            expiry=date.fromisoformat(str(row["expiry"]))
            strike=float(row["strike"])
            token=int(row["instrument_token"])
            symbol=str(row["tradingsymbol"])
            side=row["instrument_type"]
        except (TypeError,ValueError,KeyError,OverflowError):
            continue
        if expiry<day or not isfinite(strike) or strike<=0 or token<=0 or not symbol.endswith(side):
            continue
        key=(expiry.isoformat(),strike,side)
        if key in result or token in tokens:
            raise ValueError("Ambiguous option master")
        tick=row.get("tick_size")
        try:
            tick=float(tick)
            tick=tick if isfinite(tick) and tick>0 else None
        except (TypeError,ValueError):
            tick=None
        result[key]=Contract(exchange+":"+symbol,token,strike,expiry.isoformat(),side,tick)
        tokens.add(token)
    if not result:
        raise ValueError("No matching option contracts")
    if not nearest_only:
        return list(result.values())
    expiry=min(key[0] for key in result)
    return [c for c in result.values() if c.expiry==expiry]


def _binding(market):
    choices=[r for r in load_cfg().get("indices",[]) if r.get("option_name")==market]
    if len(choices)!=1:
        raise ValueError("Index binding unavailable")
    row=choices[0]
    exchange=row.get("option_exchange")
    token=int(row.get("spot_token",0))
    if exchange not in ("NFO","BFO") or token<=0:
        raise ValueError("Index binding invalid")
    return exchange,token


def _base(account,market,day,cutoff):
    return {"account_id":account,"market":market,"session_date":day.isoformat(),
            "cutoff_minute":cutoff,"version":VERSION,"author_verified":False,
            "live_execution":False,"limitations":list(LIMITATIONS),
            "signals":[],"coverage":[],"diagnostics":{},"gift_nifty":"NOT_AVAILABLE"}


def previous_regular_session(day,exchange):
    for offset in range(1,15):
        candidate=day-timedelta(days=offset)
        if market_hours.is_trading_day(candidate,exchange) and market_hours.special_session(candidate) is None:
            return candidate
    return None


async def acquire_htf(client,market,day,cutoff,spot,spot_token,exchange,history):
    """Separate calendar-range context, never a gate on existing ORT signals."""
    # Bank Nifty is explicitly mentioned as a HTF comparison for NIFTY/SENSEX.
    # Reverse comparison for BANKNIFTY is a descriptive research choice.
    peer_market="NIFTY" if market=="BANKNIFTY" else "BANKNIFTY"
    peer_exchange,peer_token=_binding(peer_market)
    peer,_=await history(peer_token)
    frm=f"{day-timedelta(days=75)} 00:00:00"
    to=f"{day-timedelta(days=1)} 23:59:59"
    a=daily_rows(await client.get_historical(spot_token,"day",frm,to),day)
    b=daily_rows(await client.get_historical(peer_token,"day",frm,to),day)
    calendar_decisions={}
    def regular(d):
        key=d.isoformat()
        if key not in calendar_decisions:
            try:
                if market_hours.special_session(d) is not None:
                    raise ValueError("HTF special session not modeled")
                calendar_decisions[key]=bool(market_hours.is_trading_day(d,exchange)
                                             and market_hours.is_trading_day(d,peer_exchange))
            except (LookupError,ValueError):
                calendar_decisions[key]="UNKNOWN_OR_SPECIAL"
        decision=calendar_decisions[key]
        if decision=="UNKNOWN_OR_SPECIAL":
            raise ValueError("HTF calendar unknown or special")
        return decision
    result=htf_context(day,cutoff,spot,peer,a,b,regular)
    result["peer_market"]=peer_market
    evidence={"peer_market":peer_market,"peer_token":peer_token,
              "spot_daily":{d.isoformat():list(v) for d,v in a.items()},
              "peer_daily":{d.isoformat():list(v) for d,v in b.items()},
              "peer_intraday":[[m,x.open,x.high,x.low,x.close] for m,x in sorted(peer.items())],
              "calendar_decisions":calendar_decisions,
              "observation":result}
    return result,evidence


async def acquire(client,market,day,cutoff,account):
    """Reconstruct a regular session from synchronized real broker candles."""
    started=monotonic()
    exchange,spot_token=_binding(market)
    reply=_base(account,market,day,cutoff)
    coverage=set()
    try:
        prior=previous_regular_session(day,exchange)
    except (LookupError,ValueError):
        prior=None
    if prior is None:
        coverage.add("PREVIOUS_SESSION_UNAVAILABLE")
    start=f"{prior or day} 09:15:00"
    end=f"{day} {cutoff//60:02d}:{cutoff%60:02d}:00"

    async def history(token):
        raw=await client.get_historical(token,"5minute",start,end)
        today=parse_bars(raw,day,cutoff)
        before=parse_bars(raw,prior,CLOSE) if prior else {}
        return today,before

    background=BACKGROUND_CALLS.set(True)
    try:
        spot,previous_spot=await history(spot_token)
        if not spot:
            return {**reply,"status":"INCOMPLETE","coverage":["INDEX_HISTORY_UNAVAILABLE"]}
        gift={}
        previous_gift={}
        gift_status="UNAVAILABLE"
        gift_token=None
        # Resolve the exact NSEIX symbol via Kite master. Do not hardcode a
        # historical token or substitute domestic NIFTY futures.
        try:
            gift_token=await client.resolve_token("GIFT NIFTY","NSEIX")
            if type(gift_token) is not int or gift_token<=0:
                gift_token=None
                raise ValueError("GIFT Nifty token unavailable")
            gift,previous_gift=await history(gift_token)
            if gift:
                gift_status="OBSERVED" if all(m in gift for m in spot) else "PARTIAL"
        except KiteTokenError:
            raise
        except Exception:
            gift_status="UNAVAILABLE"
        if not previous_spot:
            coverage.add("PREVIOUS_INDEX_HISTORY_UNAVAILABLE")
        raw=await client.get_pcr_instrument_master(exchange)
        all_contracts=contracts_from_master(raw,market,exchange,day,nearest_only=False)
        expiry=min(c.expiry for c in all_contracts)
        contracts=[c for c in all_contracts if c.expiry==expiry]
        next_week=day+timedelta(days=7-day.weekday())
        weekly_contracts=[c for c in all_contracts if next_week.isoformat()<=c.expiry<(next_week+timedelta(days=7)).isoformat()]
        weekly=weekly_pair(spot[max(spot)].close,weekly_contracts,day)
        wanted={}
        # Most recent purge-time ATM pairs get priority if the bounded history
        # budget is exhausted. Older omitted pairs are explicit coverage gaps.
        for m in sorted(spot,reverse=True):
            if not candidate_references(m,bool(previous_spot)):
                continue
            pair=select_pair(spot[m].close,contracts,day)
            if pair:
                for contract in pair:
                    wanted.setdefault(contract.token,contract)
        histories={}
        previous_histories={}
        if len(wanted)>MAX_TOKENS:
            coverage.add("HISTORY_BUDGET_PARTIAL")
        for token in list(wanted)[:MAX_TOKENS]:
            try:
                rows,prior_rows=await history(token)
                if rows:
                    histories[token]=rows
                    if prior_rows:
                        previous_histories[token]=prior_rows
                else:
                    coverage.add("OPTION_HISTORY_UNAVAILABLE")
            except KiteTokenError:
                raise
            except (KiteError,ValueError,TypeError,OverflowError):
                coverage.add("OPTION_HISTORY_UNAVAILABLE")
        rows,missing,stats=replay(spot,contracts,histories,day,cutoff,
                                  previous_spot=previous_spot,previous_histories=previous_histories,
                                  gift=gift,previous_gift=previous_gift)
        coverage.update(missing)
        if gift_status!="OBSERVED":
            coverage.add("GIFT_HISTORY_INCOMPLETE")
        htf={"status":"UNAVAILABLE","author_verified":False,"as_of_minute":cutoff}
        htf_evidence=None
        expiry_context=index_led(spot,gift,contracts,histories,day,cutoff)
        try:
            if monotonic()-started>SCAN_TIMEOUT-20:
                raise asyncio.TimeoutError
            htf,htf_evidence=await asyncio.wait_for(
                acquire_htf(client,market,day,cutoff,spot,spot_token,exchange,history),
                timeout=12,
            )
        except KiteTokenError:
            raise
        except (asyncio.TimeoutError,KiteError,ValueError,LookupError,TypeError,OverflowError):
            pass
        archive_digest=None
        try:
            payload=capture_payload(market=market,day=day,cutoff=cutoff,
                                    spot_token=spot_token,contracts=contracts,
                                    spot=spot,histories=histories,gift_token=gift_token,
                                    gift=gift,prior=prior,previous_spot=previous_spot,
                                    previous_histories=previous_histories,
                                    previous_gift=previous_gift,coverage=coverage)
            if htf_evidence is not None:
                payload["htf_context_evidence"]=htf_evidence
            payload["weekly_contract_master"]=[asdict(c) for c in sorted(weekly_contracts,key=lambda c:c.token)]
            archive_digest=await asyncio.to_thread(save_capture,payload)
        except (OSError,ValueError,TypeError,EOFError):
            coverage.add("ARCHIVE_WRITE_FAILED")
        for row in rows:
            row["underlying"]=market
            row["exchange"]=exchange
            if row.get("prior_reference"):
                row["reference_session_date"]=prior.isoformat() if prior else None
        return {**reply,"signals":rows,"coverage":sorted(coverage),
                "gift_nifty":gift_status,"previous_session_date":prior.isoformat() if prior else None,
                "archive_status":"SAVED" if archive_digest else "UNAVAILABLE",
                "archive_digest":archive_digest,"htf_context":htf,
                "expiry_context":expiry_context,"weekly_contract_reference":weekly,
                "status":"INCOMPLETE" if coverage else "OBSERVED",
                "diagnostics":{**stats,"spot_candles":len(spot),
                               "required_contracts":len(wanted),
                               "observed_contracts":len(histories),
                               "gift_candles":len(gift),"previous_index_candles":len(previous_spot),
                               "previous_contracts":len(previous_histories)},
                "spot_last_closed":spot[max(spot)].close}
    finally:
        BACKGROUND_CALLS.reset(background)


@dataclass
class Job:
    cutoff: int
    task: asyncio.Task
    created: float
    previous: dict | None = None


def _observed_snapshot(job):
    if job is None:
        return None
    if job.task.done():
        result=job.task.result()
        if result.get('status') in ('OBSERVED','INCOMPLETE'):
            return result
    return job.previous


def _with_previous(reply,previous,requested):
    if not previous or previous.get('session_date')!=reply.get('session_date'):
        return reply
    return {**previous,'status':reply['status'],'requested_cutoff_minute':requested,
            'coverage':list(dict.fromkeys([*previous.get('coverage',[]),*reply.get('coverage',[])]))}


async def _safe_run(run,base):
    try:
        async with _SCAN_LIMIT:
            return await asyncio.wait_for(run(),timeout=SCAN_TIMEOUT)
    except asyncio.TimeoutError:
        return {**base,"status":"UNAVAILABLE","coverage":["SCAN_TIMEOUT"]}
    except Exception as exc:
        # Never serialize broker credentials, stack traces or raw responses.
        status=getattr(exc,"status_code",None)
        reason={401:"BROKER_LOGIN_REQUIRED",403:"MARKET_DATA_PERMISSION_REQUIRED",
                409:"ACCOUNT_OR_SESSION_CHANGED",429:"BROKER_RATE_LIMIT"}.get(status,"MARKET_DATA_UNAVAILABLE")
        return {**base,"status":"UNAVAILABLE","coverage":[reason]}


async def status(owner,account,market,now,run):
    """Poll a bounded per-account/market/session job; never mix accounts."""
    day=now.astimezone(IST).date()
    clock=now.astimezone(IST)
    cutoff=min(CLOSE,(clock.hour*60+clock.minute)//5*5)
    reply=_base(account,market,day,cutoff)
    if market not in MARKETS:
        raise ValueError("Unsupported ORT market")
    try:
        trading=market_hours.is_trading_day(day,"BFO" if market=="SENSEX" else "NFO")
        special=market_hours.special_session(day)
    except (LookupError,ValueError):
        return {**reply,"status":"UNAVAILABLE","coverage":["EXCHANGE_CALENDAR_UNKNOWN"]}
    if special is not None:
        return {**reply,"status":"UNAVAILABLE","coverage":["SPECIAL_SESSION_NOT_MODELED"]}
    if not trading or cutoff<ANCHOR+5:
        return {**reply,"status":"WAITING","coverage":["MARKET_CLOSED" if not trading else "WAITING_FOR_OPENING_RANGE"]}
    key=(owner,account,market,day.isoformat())
    # Reap expired/old completed jobs. Running jobs remain bounded.
    age=monotonic()
    for old,job in list(_JOBS.items()):
        if job.task.done() and (old[-1]!=day.isoformat() or age-job.created>3600):
            _JOBS.pop(old,None)
    job=_JOBS.get(key)
    if job and job.cutoff==cutoff and job.task.done():
        result=job.task.result()
        if result.get("status")!="UNAVAILABLE":
            return result
        if age-job.created<30:
            return _with_previous(result,job.previous,cutoff)
        # Retry transient failures at the same cutoff (including after close).
    if job and not job.task.done():
        return _with_previous({**reply,"status":"SCANNING","coverage":["SCAN_IN_PROGRESS"]},job.previous,cutoff)
    if len(_JOBS)>=MAX_JOBS and key not in _JOBS:
        return {**reply,"status":"UNAVAILABLE","coverage":["SCAN_CAPACITY_REACHED"]}
    # Captured cutoff is passed into acquisition and remains fixed for the job.
    task=asyncio.create_task(_safe_run(lambda:run(day,cutoff),reply),name="ort-read-only-scan")
    previous=_observed_snapshot(job)
    _JOBS[key]=Job(cutoff,task,age,previous)
    return _with_previous({**reply,"status":"SCANNING","coverage":["SCAN_IN_PROGRESS"]},previous,cutoff)
