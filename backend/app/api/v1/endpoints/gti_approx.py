"""Authenticated GTI-Approx index research, not a trading or order API."""
from datetime import date, datetime, timedelta, time
from fastapi import APIRouter, Depends, Query, Response, HTTPException
from app.core.auth import UserContext, get_current_user
from app.core.exchange_calendar import EXCHANGE_VERIFIED_YEARS, holidays_for, special_session
from app.engines.gti_approx import Bar, IST, replay
from app.services.exchanges.kite import accounts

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
        start=session_date-timedelta(days=40)
        cutoff=min(now-timedelta(seconds=30),datetime.combine(session_date,time(15,30),IST))
        slots=expected_slots(start,session_date,cutoff,interval)
        if not any(t.date()==session_date for t in slots):
            raise ValueError("No confirmed selected-session candles yet")
        client=await accounts.acquire_client(acct)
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
