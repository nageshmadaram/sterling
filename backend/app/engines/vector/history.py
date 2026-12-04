"""Point-in-time daily/weekly provider history and source RVOL inputs.

Explicit exchange session calendars and adjustment provenance are mandatory.
Backfilled candles are known at actual response receipt, never retroactively
treated as observations at their historical close. No synthetic missing days.
"""
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta
from math import fsum
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .features import Bar,_nonnegative,source_rvol
from .structure import Series,Closed,valid_series
from .kite_data import Underlying,_stamp

IST=ZoneInfo("Asia/Kolkata")
DAY=timedelta(days=1)
WEEK=timedelta(days=7)


@dataclass(frozen=True)
class TradingDay:
    day:date
    close:datetime


def regular_days(first:date,last:date,*,cas_eligible:bool):
    """Use Sterling's existing calendar; refuse special/unknown years.

    Special sessions require separately verified close/auction handling.
    Daily provider OHLC may include an auction close; compare actual feed
    semantics before approving use of these regular-session boundaries.
    """
    from app.services.kite_engine.market_hours import is_trading_day,continuous_close
    from app.core.exchange_calendar import special_session
    if (type(first) is not date or type(last) is not date or first>last
            or (last-first).days>730 or type(cas_eligible) is not bool):
        return None
    days=[]
    for i in range((last-first).days+1):
        d=first+i*DAY
        if special_session(d) is not None:
            return None
        try:
            traded=is_trading_day(d,"NSE")
        except LookupError:
            return None
        if traded:
            days.append(TradingDay(d,datetime.combine(
                d,continuous_close(d,"NSE",cas_eligible=cas_eligible),IST)))
    return tuple(days)


def parse_daily(raw,binding:Underlying,days:tuple[TradingDay,...],
                received_at:datetime,*,price_basis_verified:bool,
                provider_close_verified:bool) -> Series | None:
    """No partial current-day bar, no guessed adjustment or close semantics."""
    if (not _aware(received_at) or price_basis_verified is not True
            or provider_close_verified is not True or not days
            or not isinstance(raw,dict) or not isinstance(raw.get("candles"),list)):
        return None
    if any(type(d.day) is not date or not _aware(d.close)
           or d.close.astimezone(IST).date()!=d.day or d.close>received_at for d in days):
        return None
    if any(a.day>=b.day for a,b in zip(days,days[1:])):
        return None
    starts=tuple(datetime.combine(d.day,time(0),IST) for d in days)
    ends=tuple(d.close for d in days)
    records=[]
    for a in raw["candles"]:
        if not isinstance(a,(list,tuple)) or len(a)<6:
            return None
        stamp=_stamp(a[0])
        if stamp is None or stamp.astimezone(IST).time()!=time(0):
            return None
        o,h,l,c,v=a[1:6]
        if not all(_positive(x) for x in (o,h,l,c)):
            return None
        if binding.asset=="INDEX":
            v=None
        elif not _nonnegative(v):
            return None
        records.append(Closed(Bar(stamp,o,h,l,c,v),received_at))
    s=Series(tuple(records),DAY,received_at,starts,ends)
    return s if valid_series(s) else None


async def daily_bootstrap(client,binding:Underlying,days:tuple[TradingDay,...],*,
                          clock,price_basis_verified:bool,provider_close_verified:bool):
    if not days or price_basis_verified is not True or provider_close_verified is not True:
        return None
    now=clock()
    if not _aware(now) or any(not _aware(d.close) or d.close>now for d in days):
        return None
    raw=await client.get_historical(binding.token,"day",
        days[0].day.isoformat()+" 00:00:00",days[-1].day.isoformat()+" 23:59:59")
    return parse_daily(raw,binding,days,clock(),price_basis_verified=price_basis_verified,
                       provider_close_verified=provider_close_verified)


def completed_weeks(daily:Series,calendar:tuple[TradingDay,...],
                    first_monday:date,last_sunday:date) -> Series | None:
    """Aggregate full calendar weeks, including holiday-shortened weeks.

    Caller must supply the complete verified schedule, not infer it from
    returned bars. A current unfinished week is never emitted.
    """
    if (not valid_series(daily) or daily.interval!=DAY or daily.expected_ends is None
            or type(first_monday) is not date or type(last_sunday) is not date
            or first_monday.weekday()!=0 or last_sunday.weekday()!=6
            or first_monday>last_sunday or not calendar
            or (last_sunday-first_monday).days>730):
        return None
    if any(type(d.day) is not date or not _aware(d.close) for d in calendar):
        return None
    expected=tuple(d for d in calendar if first_monday<=d.day<=last_sunday)
    starts=tuple(datetime.combine(d.day,time(0),IST) for d in expected)
    if starts!=daily.expected_starts or tuple(d.close for d in expected)!=daily.expected_ends:
        return None
    if not expected or expected[-1].close>daily.as_of:
        return None
    grouped={}
    for day,row in zip(expected,daily.bars):
        monday=day.day-timedelta(days=day.day.weekday())
        grouped.setdefault(monday,[]).append((day,row))
    out=[]; ends=[]
    for monday,items in sorted(grouped.items()):
        start=datetime.combine(monday,time(0),IST)
        rows=[r for _,r in items]
        bars=[r.bar for r in rows]
        volume=fsum(b.volume for b in bars) if all(b.volume is not None for b in bars) else None
        out.append(Closed(Bar(start,bars[0].open,max(b.high for b in bars),
                                  min(b.low for b in bars),bars[-1].close,volume),
                          max(r.known_at for r in rows)))
        ends.append(items[-1][0].close)
    result=Series(tuple(out),WEEK,daily.as_of,tuple(r.bar.start for r in out),tuple(ends))
    return result if valid_series(result) else None


def daily_rvol(current_volume:float,daily:Series,session_day:date,period:int):
    """20/30-day mean of previous completed sessions, not time-matched RVOL."""
    if (not valid_series(daily) or daily.interval!=DAY
            or type(session_day) is not date or period not in (20,30)
            or len(daily.bars)<period):
        return None
    rows=daily.bars[-period:]
    if any(r.bar.start.astimezone(IST).date()>=session_day or r.bar.volume is None for r in rows):
        return None
    return source_rvol(current_volume,tuple(r.bar.volume for r in rows),period)
