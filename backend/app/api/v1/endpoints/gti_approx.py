"""Authenticated GTI-Approx index research, not a trading or order API."""
import asyncio
from datetime import date, datetime, timedelta, time
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from app.core.auth import UserContext, get_current_user
from app.core.exchange_calendar import EXCHANGE_VERIFIED_YEARS, holidays_for, special_session
from app.engines.gti_approx import Bar, IST, replay
from app.services.exchanges.kite import accounts
from app.services import gti_approx_research as research, gti_approx_archive as archive, gti_approx_universe as universe
from app.services.strategy_universe import family_name

router = APIRouter(prefix="/gti-approx", tags=["gti-approx"])


def regular(d):
    if d.year not in EXCHANGE_VERIFIED_YEARS:
        raise ValueError("Exchange calendar not verified")
    return d.weekday()<5 and d not in holidays_for(d.year) and special_session(d) is None


def expected_slots(start, end, cutoff, interval):
    expected=set()
    d=start
    while d<=end:
        if regular(d):
            t=datetime.combine(d,time(9,15),IST)
            close=datetime.combine(d,time(15,30),IST)
            delta=timedelta(minutes=interval)
            while t+delta<=min(close,cutoff):
                expected.add(t)
                t+=delta
        d+=timedelta(days=1)
    return expected


def parse(payload, expected):
    result={}
    if not isinstance(payload,dict) or not isinstance(payload.get("candles"),list):
        raise ValueError("Missing broker candles")
    for row in payload["candles"]:
        if not isinstance(row,list) or len(row)<6:
            raise ValueError("Malformed broker candle")
        t=datetime.fromisoformat(row[0])
        if t.tzinfo is None:
            raise ValueError("Missing broker timezone")
        t=t.astimezone(IST)
        if t not in expected:
            continue
        if t in result:
            raise ValueError("Duplicate broker candle")
        result[t]=row[1:6]
    if set(result)!=expected:
        raise ValueError("Incomplete aligned market history")
    return result


@router.get("/universe")
async def universe_suitability(response: Response,
                               account_id: str=Query(...,min_length=1,max_length=128),
                               user: UserContext=Depends(get_current_user)):
    response.headers["Cache-Control"]="no-store, private"
    ctx=await universe.context(user,account_id)
    universe.recheck(user,account_id,ctx)
    return ctx[-1]


@router.get("/signals")
async def signals(response: Response, session_date: date,
                  interval: int=Query(5, ge=3, le=5),
                  account_id: str=Query(...,min_length=1,max_length=128),
                  user: UserContext=Depends(get_current_user)):
    response.headers["Cache-Control"]="no-store, private"
    now=datetime.now(IST)
    if interval not in (3,5) or session_date>now.date():
        raise HTTPException(400,"Invalid session or interval")
    if (now.date()-session_date).days>90:
        raise HTTPException(400,"Requested session outside bounded research window")
    acct=accounts.get_active(user.user_id)
    if not acct or not acct.connected or acct.is_paper or str(acct.id)!=account_id:
        raise HTTPException(403,"Active real Kite account required")
    try:
        if not regular(session_date):
            raise ValueError("Selected date is not a regular NSE session")
        ctx=await universe.context(user,account_id)
        item=universe.require_supported(ctx)
        client=ctx[2]
        if session_date<now.date():
            saved=await asyncio.to_thread(archive.load,research.scope(user.user_id,account_id),session_date,interval)
            if saved is not None:
                universe.recheck(user,account_id,ctx)
                if saved["base"].get("index_exit_model")!="opening_gap_first_v2":
                    raise ValueError("Legacy archive predates gap correction; preserved but not eligible for current results")
                return dict(**saved["base"],session_source="immutable_same_session_archive")
        start=session_date-timedelta(days=40)
        cutoff=min(now-timedelta(seconds=30),datetime.combine(session_date,time(15,30),IST))
        slots=expected_slots(start,session_date,cutoff,interval)
        if not any(t.date()==session_date for t in slots):
            raise ValueError("No confirmed selected-session candles yet")
        spot=item["instrument_token"]
        family=family_name(item["symbol"])
        master=await client.get_research_futures_universe("NFO")
        if master.get("source")!="authenticated_broker_instrument_master":
            raise ValueError("Futures master unavailable")
        # A single currently listed NIFTY future is a transparent proxy, NOT
        # TradingView's historical front-month continuous series.
        futures=sorted((r for r in master["instruments"] if family_name(r.get("name"))==family
                        and r.get("expiry","")>=str(session_date)),
                       key=lambda r:(r["expiry"],r["tradingsymbol"]))
        if not futures or not spot:
            raise ValueError("NIFTY instruments unavailable")
        contract="NFO:"+futures[0]["tradingsymbol"]
        meta=(await client.get_research_contract_metadata([contract])).get(contract,{})
        future=int(meta.get("instrument_token",0))
        if future<=0 or meta.get("instrument_type")!="FUT" or future==spot:
            raise ValueError("Futures metadata unavailable")
        args=(f"{interval}minute",start.isoformat()+" 09:15:00",max(slots).strftime("%Y-%m-%d %H:%M:%S"))
        spot_rows=parse(await client.get_historical(spot,*args),slots)
        vol_rows=parse(await client.get_historical(future,*args),slots)
        bars=[Bar(t,*spot_rows[t][:4],vol_rows[t][4]) for t in sorted(slots)]
        if any(sum(b.volume for b in bars if b.time.date()==d)<=0 for d in {b.time.date() for b in bars}):
            raise ValueError("Missing nonzero futures volume")
        result=replay(bars,interval=interval,as_of=cutoff)
        universe.recheck(user,account_id,ctx)
        return dict(strategy="gti_approx",research_only=True,live_execution=False,
                    index_exit_model="opening_gap_first_v2",universe=ctx[-1],
                    reference_key=item["key"],
                    option_economics_verified=False,volume_source=contract,
                    volume_basis="single_listed_future_proxy_not_continuous",
                    session=result["sessions"][-1],as_of=cutoff.isoformat())
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"GTI-Approx broker data unavailable") from None


def _active(user, account_id):
    acct=accounts.get_active(user.user_id)
    if not acct or not acct.connected or acct.is_paper or str(acct.id)!=account_id:
        raise HTTPException(403,"Active real Kite account required")
    return acct


@router.post("/catalog")
async def capture_catalog(response: Response,
                          account_id: str=Query(...,min_length=1,max_length=128),
                          user: UserContext=Depends(get_current_user)):
    """Explicit research capture; never submits a broker order."""
    response.headers["Cache-Control"]="no-store, private"
    acct=_active(user,account_id)
    now=datetime.now(IST)
    key=research.scope(user.user_id,account_id)
    try:
        if not regular(now.date()) or now.time()>=time(11,20):
            raise ValueError("Capture on a regular session before 11:20 IST")
        ctx=await universe.context(user,account_id)
        universe.require_supported(ctx)
        existing=await asyncio.to_thread(research.load,key,now.date())
        if existing is None:
            await asyncio.to_thread(archive.require_space)
            client=ctx[2]
            rows=await client.get_pcr_instrument_master("NFO")
            captured=datetime.now(IST)
            if captured.date()!=now.date() or captured.time()>=time(11,20):
                raise ValueError("Capture window elapsed")
            contracts=research.catalog(rows,captured.date())
            selection=universe.capture_selection(user,account_id,ctx)
            existing=await asyncio.to_thread(research.save,key,captured,contracts,selection=selection)
        universe.recheck(user,account_id,ctx)
        stamp,contracts,digest=existing
        receipt=await asyncio.to_thread(research.selection_receipt,key,stamp.date(),digest)
        universe.recheck(user,account_id,ctx)
        if receipt is None:
            raise ValueError("Legacy catalog has no point-in-time selection evidence; preserved, not backfilled")
        return dict(captured_at=stamp.isoformat(),count=len(contracts),
                    catalog_sha256=digest,catalog_selection=receipt,current_universe=ctx[-1],research_only=True,live_execution=False)
    except HTTPException:
        raise
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception:
        raise HTTPException(503,"GTI catalog capture unavailable") from None


@router.get("/option-research")
async def option_research(response: Response, session_date: date,
                          fees: float=Query(...,ge=0,le=10000),
                          slippage: float=Query(...,ge=0,le=100),
                          interval: int=Query(5,ge=3,le=5),
                          account_id: str=Query(...,min_length=1,max_length=128),
                          user: UserContext=Depends(get_current_user)):
    """Research P&L using a catalog observed before each signal and minute OHLC."""
    response.headers["Cache-Control"]="no-store, private"
    acct=_active(user,account_id)
    if interval not in (3,5) or session_date>datetime.now(IST).date() or (datetime.now(IST).date()-session_date).days>90:
        raise HTTPException(400,"Invalid session or interval")
    try:
        ctx=await universe.context(user,account_id)
        item=universe.require_supported(ctx)
        key=research.scope(user.user_id,account_id)
        snapshot=await asyncio.to_thread(research.load,key,session_date)
        receipt=await asyncio.to_thread(research.selection_receipt,key,session_date,snapshot[2]) if snapshot else None
        if snapshot and (receipt is None or receipt["reference_key"]!=item["key"]):
            raise ValueError("Catalog has no matching point-in-time reference selection; no modeled P&L")
        saved=await asyncio.to_thread(archive.load,key,session_date,interval)
        if saved is not None:
            if saved["base"].get("index_exit_model")!="opening_gap_first_v2":
                raise ValueError("Legacy archive predates gap correction; preserved but not eligible for current results")
            if receipt is None or saved["base"].get("catalog_selection")!=receipt:
                raise ValueError("Archive selection evidence mismatch")
            result=archive.evaluate(saved,snapshot,fees,slippage)
            universe.recheck(user,account_id,ctx)
            return dict(**saved["base"],session_source="immutable_same_session_archive",option_research=result,cost_assumptions=dict(fees_per_round_trip=fees,slippage_points_each_side=slippage))
        base=await signals(response,session_date,interval,account_id,user)
        universe.recheck(user,account_id,ctx)
        client=ctx[2]
        current=[]
        if snapshot and base["session"]["signals"]:
            rows=await client.get_pcr_instrument_master("NFO")
            current=research.catalog(rows,datetime.now(IST).date())
        result=await research.evaluate(client,base["session"],snapshot,current,
                                       interval=interval,cutoff=datetime.fromisoformat(base["as_of"]),
                                       fees=fees,slippage=slippage)
        universe.recheck(user,account_id,ctx)
        return dict(**base,catalog_selection=receipt,option_research=result,cost_assumptions=dict(fees_per_round_trip=fees,slippage_points_each_side=slippage))
    except HTTPException:
        raise
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception:
        raise HTTPException(503,"GTI option research unavailable") from None
