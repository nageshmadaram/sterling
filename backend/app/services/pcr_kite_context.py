"""Read-only stock context from one authenticated Kite client, no fallback.

Breadth is the fraction advancing in the returned NFO futures/cash-equity
intersection, NOT all NSE stocks. RVOL compares identical closed 5-minute
slots of the last five admitted sessions. No historical backfill or retention.
"""
from datetime import datetime, timedelta, time as clock
from hashlib import sha256
from statistics import mean
import json
from math import isfinite
from app.engines.pcr.intraday_research import MarketContext
from app.engines.pcr.sampled_replay import ReplayError
from app.services.kite_engine import market_hours
from app.services.research_workspace import IST
from app.services.exchanges.kite.client import _research_quote_source_ms

BAR_MS=300000
MAX_BREADTH=250
MAX_CANDLES=1500


def pos(v):
    return type(v) in (int,float) and isfinite(v) and v>0


def token(v):
    return type(v) is int and 0<v<2**53


def universe(futures,cash,underlying):
    if (futures.get("source")!="authenticated_broker_instrument_master"
            or futures.get("exchange")!="NFO"):
        raise ReplayError("Authenticated NFO master required")
    if futures.get("listing_scope")!="all_rows_in_returned_broker_master" or not isinstance(futures.get("instruments"),list) or futures.get("count")!=len(futures["instruments"]):
        raise ReplayError("Incomplete returned futures universe")
    names={r.get("name") for r in futures.get("instruments",[]) if isinstance(r,dict)
           and r.get("exchange")=="NFO" and r.get("segment")=="NFO-FUT" and r.get("instrument_type")=="FUT"}
    selected={}
    for row in cash:
        name=row.get("tradingsymbol")
        if name not in names or row.get("exchange")!="NSE" or row.get("segment")!="NSE" or row.get("instrument_type")!="EQ":
            continue
        if name in selected or not token(row.get("instrument_token")):
            raise ReplayError("Ambiguous cash instrument master")
        selected[name]=row["instrument_token"]
    if underlying not in selected or not 2<=len(selected)<=MAX_BREADTH or len(set(selected.values()))!=len(selected):
        raise ReplayError("Bounded verified stock/F&O breadth universe unavailable")
    return selected


def previous_sessions(today):
    days=[]
    for i in range(1,22):
        d=today-timedelta(days=i)
        if market_hours.is_trading_day(d,"NSE") and market_hours.special_session(d) is None:
            days.append(d)
            if len(days)==5:return days
    raise ReplayError("Five previous regular sessions unavailable")


def ms(d,t):
    return int(datetime.combine(d,t,tzinfo=IST).timestamp()*1000)


def build(underlying,master,quotes,candles,*,now_ms,days,opening_bars=3):
    if not 2<=len(master)<=MAX_BREADTH or underlying not in master or len(days)!=5 or len(set(days))!=5:
        raise ReplayError("Complete bounded context universe required")
    today=datetime.fromtimestamp(now_ms/1000,IST).date()
    if any(d>=today for d in days):
        raise ReplayError("Historical comparison must precede decision session")
    values={}
    for name,t in master.items():
        q=quotes.get("NSE:"+name)
        if not isinstance(q,dict) or q.get("instrument_token")!=t:
            raise ReplayError("Missing or mismatched breadth quote")
        stamp=_research_quote_source_ms(q.get("timestamp"),now_ms)
        o=q.get("ohlc")
        if stamp is None or not 0<=now_ms-stamp<=30000 or datetime.fromtimestamp(stamp/1000,IST).date()!=today:
            raise ReplayError("Stale or future breadth quote")
        if not isinstance(o,dict) or not pos(o.get("close")) or not pos(q.get("last_price")):
            raise ReplayError("Missing breadth price or previous close")
        values[name]=(stamp,q["last_price"],o["close"])
    times=[v[0] for v in values.values()]
    if max(times)-min(times)>30000:
        raise ReplayError("Breadth source times not aligned")
    asof=max(times)
    start=ms(today,clock(9,15))
    # Exclude the newest completed bucket to accommodate historical publication lag.
    slots=(min(times)-start)//BAR_MS-1
    if not opening_bars<=slots<=73:
        raise ReplayError("Opening range or completed intraday bars unavailable")
    q=quotes["NSE:"+underlying]
    if not pos(q.get("average_price")) or not pos(q.get("volume")):
        raise ReplayError("Observed cash VWAP or volume unavailable")
    if not isinstance(candles,list) or not 1<=len(candles)<=MAX_CANDLES:
        raise ReplayError("Historical candles unavailable")
    expected={ms(d,clock(9,15))+i*BAR_MS for d in [today,*days] for i in range(slots)}
    bars={}
    for row in candles:
        if not isinstance(row,list) or len(row)!=6 or not isinstance(row[0],str):
            raise ReplayError("Malformed historical candle")
        try:
            dt=datetime.fromisoformat(row[0])
            if dt.tzinfo is None:dt=dt.replace(tzinfo=IST)
            t=int(dt.timestamp()*1000)
        except (ValueError,OverflowError):
            raise ReplayError("Invalid candle timestamp") from None
        if t not in expected:continue
        o,h,l,c,v=row[1:]
        if t in bars or not all(pos(x) for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h or type(v) is not int or v<0:
            raise ReplayError("Invalid or duplicate completed candle")
        bars[t]=(o,h,l,c,v)
    if set(bars)!=expected:
        raise ReplayError("Missing completed historical slots; no volume imputation")
    current=[bars[start+i*BAR_MS] for i in range(slots)]
    volumes=[sum(bars[ms(d,clock(9,15))+i*BAR_MS][4] for i in range(slots)) for d in days]
    baseline=mean(volumes)
    if baseline<=0 or sum(x[4] for x in current)<=0:
        raise ReplayError("Nonzero same-slot volume baseline required")
    low=min(x[2] for x in current[:opening_bars])
    high=max(x[1] for x in current[:opening_bars])
    if low>=high:
        raise ReplayError("Nondegenerate opening range required")
    price=values[underlying][1]
    vwap=q["average_price"]
    # Explicit deterministic regime hypothesis, not an independently validated classifier.
    regime=("trend_up" if price>high and price>vwap else "trend_down" if price<low and price<vwap
            else "range" if low<=price<=high else "transition")
    breadth=sum(p>prev for _,p,prev in values.values())/len(values)
    source=sha256(json.dumps({"master":master,"quotes":values,"bars":sorted(bars.items()),"vwap":vwap},
                             sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return MarketContext("kite",underlying,"NFO",asof,start+opening_bars*BAR_MS,low,high,vwap,
                         sum(x[4] for x in current)/baseline,breadth,regime,source)


async def acquire(client,underlying,*,now_ms):
    today=datetime.fromtimestamp(now_ms/1000,IST).date()
    if not market_hours.is_trading_day(today,"NSE") or market_hours.special_session(today) is not None:
        raise ReplayError("Regular stock market context unavailable")
    days=previous_sessions(today)
    futures=await client.get_research_futures_universe("NFO")
    cash=await client.get_apex_instrument_master("NSE")
    master=universe(futures,cash,underlying)
    raw=await client.get_historical(master[underlying],"5minute",str(min(days))+" 09:15:00",
                                    datetime.fromtimestamp(now_ms/1000,IST).strftime("%Y-%m-%d %H:%M:%S"))
    quotes=await client.get_quote(["NSE:"+n for n in sorted(master)])
    import time
    return build(underlying,master,quotes,raw.get("candles"),now_ms=int(time.time()*1000),days=days)
