"""Read-only Kite provider adapter for VECTOR research.

Uses existing authenticated client methods, never a second broker session,
never submits orders. Caller owns tenant/account identity, calendar,
rate limiting, subscription ownership, and freshness policy. NSE/NFO only
until another exchange's authenticated instrument-master path is verified.
"""
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .features import Bar,_nonnegative
from .structure import Closed,Series,valid_series
from .option_reference import ContractQuote

IST=ZoneInfo("Asia/Kolkata")
_INTERVALS={"minute":1,"3minute":3,"5minute":5,"10minute":10,
            "15minute":15,"30minute":30,"60minute":60}


def _stamp(v):
    if isinstance(v,str):
        try:
            v=datetime.fromisoformat(v.strip().replace("Z","+00:00"))
        except ValueError:
            return None
    if not isinstance(v,datetime):
        return None
    # Kite naive timestamps are IST; never replace missing times with now.
    return v if _aware(v) else v.replace(tzinfo=IST)


def _expiry(v):
    if isinstance(v,datetime):
        return v.date()
    if type(v) is date:
        return v
    if isinstance(v,str):
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class Underlying:
    symbol: str  # exact NSE tradingsymbol from master
    token: int
    option_family: str  # explicit exact NFO name mapping, never prefix match
    asset: str  # STOCK or INDEX


@dataclass(frozen=True)
class ListedOption:
    token: int
    underlying: str
    symbol: str
    side: str
    strike: float
    expiry: date
    lot_size: int


def listed_options(binding: Underlying,nse: list[dict],nfo: list[dict],
                   session_date: date) -> tuple[ListedOption,...]:
    """Require an exact reference row and exact option family.

    Index aliases must be confirmed by the authenticated master and reviewed
    binding config; no guessed tokens. A stock must map to its own symbol.
    """
    if not (binding.asset in ("STOCK","INDEX") and type(binding.token) is int
            and binding.token>0 and isinstance(binding.symbol,str) and binding.symbol
            and isinstance(binding.option_family,str) and binding.option_family
            and type(session_date) is date):
        return ()
    ref=[r for r in nse if r.get("exchange")=="NSE"
         and r.get("instrument_token")==binding.token and r.get("tradingsymbol")==binding.symbol]
    if len(ref)!=1:
        return ()
    if binding.asset=="STOCK":
        if (ref[0].get("segment"),ref[0].get("instrument_type"))!=("NSE","EQ"):
            return ()
        if binding.symbol!=binding.option_family:
            return ()
    elif ref[0].get("segment")!="INDICES":
        return ()
    results=[]
    for r in nfo:
        if (r.get("exchange")!="NFO" or r.get("segment")!="NFO-OPT"
                or r.get("name")!=binding.option_family
                or r.get("instrument_type") not in ("CE","PE")):
            continue
        token,symbol,strike,lot=r.get("instrument_token"),r.get("tradingsymbol"),r.get("strike"),r.get("lot_size")
        expiry=_expiry(r.get("expiry"))
        if not (type(token) is int and token>0 and isinstance(symbol,str) and symbol
                and _positive(strike) and type(lot) is int and lot>0
                and expiry is not None and expiry>=session_date):
            continue
        results.append(ListedOption(token,binding.symbol,symbol,r["instrument_type"],strike,expiry,lot))
    if len({r.token for r in results})!=len(results) or len({r.symbol for r in results})!=len(results):
        return ()
    return tuple(sorted(results,key=lambda x:(x.expiry,x.strike,x.side,x.token)))


async def discover(client,binding: Underlying,session_date: date):
    """Reuse the existing fresh, authenticated NSE/NFO master endpoint."""
    nse=await client.get_apex_instrument_master("NSE")
    nfo=await client.get_apex_instrument_master("NFO")
    return listed_options(binding,nse,nfo,session_date)


def option_book(contract: ListedOption,row: dict,received_at: datetime) -> ContractQuote | None:
    """Preserve real provider timestamps and best displayed depth.

    Crossing/locked/stale/full-lot checks also run in option_reference.choose.
    """
    if not isinstance(row,dict) or row.get("instrument_token")!=contract.token or not _aware(received_at):
        return None
    exchange_at=_stamp(row.get("timestamp"))
    depth=row.get("depth")
    if exchange_at is None or exchange_at>received_at or not isinstance(depth,dict):
        return None
    buy,sell=depth.get("buy"),depth.get("sell")
    if not isinstance(buy,list) or not buy or not isinstance(sell,list) or not sell:
        return None
    if not isinstance(buy[0],dict) or not isinstance(sell[0],dict):
        return None
    bid,ask=buy[0].get("price"),sell[0].get("price")
    bid_qty,ask_qty=buy[0].get("quantity"),sell[0].get("quantity")
    if (not all(_positive(x) for x in (bid,ask)) or bid>=ask
            or type(bid_qty) is not int or type(ask_qty) is not int
            or min(bid_qty,ask_qty)<=0):
        return None
    return ContractQuote(contract.token,contract.underlying,contract.symbol,
                         contract.side,contract.strike,contract.expiry,contract.lot_size,
                         bid,ask,bid_qty,ask_qty,received_at,exchange_at)


async def quotes(client,contracts: tuple[ListedOption,...],*,clock,max_batch: int):
    """Bounded REST snapshot for research/bootstrap; not live tick streaming."""
    if type(max_batch) is not int or max_batch<1 or max_batch>500:
        raise ValueError("invalid explicit quote batch")
    if len({c.token for c in contracts})!=len(contracts):
        raise ValueError("duplicate requested contract")
    out=[]
    for i in range(0,len(contracts),max_batch):
        batch=contracts[i:i+max_batch]
        rows=await client.get_quote(["NFO:"+c.symbol for c in batch])
        received_at=clock()
        if not isinstance(rows,dict) or not _aware(received_at):
            continue
        for c in batch:
            q=option_book(c,rows.get("NFO:"+c.symbol),received_at)
            if q is not None:
                out.append(q)
    return tuple(out)


async def historical_bootstrap(client,binding: Underlying,interval: str,
                               expected_starts: tuple[datetime,...],*,clock):
    """Load verified regular intraday candle starts with no synthetic gaps.

    Every backfilled candle is known at response receipt, not an invented
    historical arrival time. Thus this is for live bootstrap, not replay.
    25m is aggregated separately; 30s requires a tick-derived data adapter.
    Daily/weekly exchange close semantics require a separate verified path.
    """
    minutes=_INTERVALS.get(interval)
    if (minutes is None or not expected_starts or
            not all(_aware(x) for x in expected_starts)):
        return None
    delta=timedelta(minutes=minutes)
    if any(b<a+delta for a,b in zip(expected_starts,expected_starts[1:])):
        return None
    start=expected_starts[0].astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")
    end=expected_starts[-1].astimezone(IST).strftime("%Y-%m-%d %H:%M:%S")
    raw=await client.get_historical(binding.token,interval,start,end)
    received_at=clock()
    if not _aware(received_at) or not isinstance(raw,dict) or not isinstance(raw.get("candles"),list):
        return None
    rows=[]
    for a in raw["candles"]:
        if not isinstance(a,(tuple,list)) or len(a)<6:
            return None
        stamp=_stamp(a[0])
        if stamp is None:
            return None
        if stamp not in expected_starts:
            return None
        o,h,l,c,v=a[1:6]
        if not all(_positive(x) for x in (o,h,l,c)):
            return None
        # Cash index volume is not meaningful traded volume. Never use it
        # as contraction/RVOL evidence; a separately sourced proxy is needed.
        if binding.asset=="INDEX":
            v=None
        elif not _nonnegative(v):
            return None
        rows.append(Closed(Bar(stamp,o,h,l,c,v),received_at))
    s=Series(tuple(rows),delta,received_at,expected_starts)
    return s if valid_series(s) else None
