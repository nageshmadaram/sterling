"""Authenticated GTI-Approx index research, not a trading or order API."""
import asyncio
from datetime import date, datetime, timedelta, time
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from app.core.auth import UserContext, get_current_user
from app.core.exchange_calendar import EXCHANGE_VERIFIED_YEARS, holidays_for, special_session
from app.engines.gti_approx import Bar, IST, replay
from app.services.exchanges.kite import accounts
from app.services import gti_approx_research as research, gti_approx_archive as archive, gti_approx_roll as roll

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
        if session_date<now.date():
            saved=await asyncio.to_thread(archive.load,research.scope(user.user_id,account_id),session_date,interval)
            if saved is not None:
                _active(user,account_id)
                return dict(**saved["base"],session_source="immutable_same_session_archive")
        start=session_date-timedelta(days=40)
        cutoff=min(now-timedelta(seconds=30),datetime.combine(session_date,time(15,30),IST))
        slots=expected_slots(start,session_date,cutoff,interval)
        if not any(t.date()==session_date for t in slots):
            raise ValueError("No confirmed selected-session candles yet")
        client=await accounts.acquire_client(acct)
        key=research.scope(user.user_id,account_id)
        today_binding=await asyncio.to_thread(roll.get,key,session_date,"binding")
        if today_binding is not None:
            raw=await client.get_pcr_instrument_master("NFO") if session_date==now.date() else []
            observed=await roll.assemble(key,client,slots,interval,raw,now)
            if observed is not None:
                data,lineage=observed
                bars=[Bar(datetime.fromisoformat(r[0]),*r[1:]) for r in data]
                result=replay(bars,interval=interval,as_of=cutoff)
                _active(user,account_id)
                return dict(strategy="gti_approx",research_only=True,live_execution=False,
                            option_economics_verified=False,volume_source=lineage[-1]["symbol"],
                            volume_basis=roll.BASIS,volume_lineage=lineage,
                            session=result["sessions"][-1],as_of=cutoff.isoformat())
        spot=await client.resolve_token("NIFTY 50","NSE")
        master=await client.get_research_futures_universe("NFO")
        if master.get("source")!="authenticated_broker_instrument_master":
            raise ValueError("Futures master unavailable")
        # A single currently listed NIFTY future is a transparent proxy, NOT
        # TradingView's historical front-month continuous series.
        futures=sorted((r for r in master["instruments"] if r.get("name")=="NIFTY"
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
        current=accounts.get_active(user.user_id)
        if not current or str(current.id)!=account_id:
            raise HTTPException(403,"Kite account changed")
        return dict(strategy="gti_approx",research_only=True,live_execution=False,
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
        existing=await asyncio.to_thread(research.load,key,now.date())
        if existing is None:
            await asyncio.to_thread(archive.require_space)
            client=await accounts.acquire_client(acct)
            rows=await client.get_pcr_instrument_master("NFO")
            captured=datetime.now(IST)
            if captured.date()!=now.date() or captured.time()>=time(11,20):
                raise ValueError("Capture window elapsed")
            contracts=research.catalog(rows,captured.date())
            _active(user,account_id)
            existing=await asyncio.to_thread(research.save,key,captured,contracts)
        _active(user,account_id)
        stamp,contracts,digest=existing
        return dict(captured_at=stamp.isoformat(),count=len(contracts),
                    catalog_sha256=digest,research_only=True,live_execution=False)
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
        snapshot=await asyncio.to_thread(research.load,research.scope(user.user_id,account_id),session_date)
        saved=await asyncio.to_thread(archive.load,research.scope(user.user_id,account_id),session_date,interval)
        if saved is not None:
            result=archive.evaluate(saved,snapshot,fees,slippage)
            _active(user,account_id)
            return dict(**saved["base"],session_source="immutable_same_session_archive",option_research=result,cost_assumptions=dict(fees_per_round_trip=fees,slippage_points_each_side=slippage))
        base=await signals(response,session_date,interval,account_id,user)
        client=await accounts.acquire_client(acct)
        current=[]
        if snapshot and base["session"]["signals"]:
            rows=await client.get_pcr_instrument_master("NFO")
            current=research.catalog(rows,datetime.now(IST).date())
        result=await research.evaluate(client,base["session"],snapshot,current,
                                       interval=interval,cutoff=datetime.fromisoformat(base["as_of"]),
                                       fees=fees,slippage=slippage)
        _active(user,account_id)
        return dict(**base,option_research=result,cost_assumptions=dict(fees_per_round_trip=fees,slippage_points_each_side=slippage))
    except HTTPException:
        raise
    except (ValueError,KeyError,TypeError) as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception:
        raise HTTPException(503,"GTI option research unavailable") from None


@router.get("/performance")
async def performance(response: Response, start: date, end: date,
                      stress: bool=Query(False),
                      fees: float=Query(...,ge=0,le=10000),
                      slippage: float=Query(...,ge=0,le=100),
                      interval: int=Query(5,ge=3,le=5),
                      account_id: str=Query(...,min_length=1,max_length=128),
                      user: UserContext=Depends(get_current_user)):
    from app.services import gti_approx_performance
    response.headers["Cache-Control"]="no-store, private"
    _active(user,account_id)
    today=datetime.now(IST).date()
    if end>=today or (today-start).days>90 or start>end:
        raise HTTPException(400,"Completed sessions within 90 days required")
    try:
        result=await asyncio.to_thread(gti_approx_performance.report,research.scope(user.user_id,account_id),
                                       start,end,interval,fees,slippage,regular)
        if stress:
            result["cost_sensitivity"]=await asyncio.to_thread(gti_approx_performance.sensitivity,
                research.scope(user.user_id,account_id),start,end,interval,fees,slippage,regular)
        _active(user,account_id)
        return result
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"GTI performance evidence unavailable") from None
