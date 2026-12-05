"""Bounded Kite daily/weekly history source for a trusted VECTOR session.

Calendar and provider price-basis/close semantics must be independently
reviewed. This source never guesses split adjustment, fills missing sessions,
or assigns historical receipt times. It does not configure a trading profile.
"""
import asyncio
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .history import DAY,TradingDay,daily_bootstrap,completed_weeks,regular_days
from .kite_data import Underlying
from .structure import Series,valid_series

IST=ZoneInfo("Asia/Kolkata")

@dataclass(frozen=True)
class Calendar:
    first_monday:date
    session_day:date
    days:tuple[TradingDay,...]
    provenance:str

    @classmethod
    def regular(cls,first_monday,session_day,*,cas_eligible,provenance):
        if (type(first_monday) is not date or type(session_day) is not date
                or first_monday.weekday()!=0 or first_monday>=session_day
                or not isinstance(provenance,str) or not provenance.strip()):
            return None
        days=regular_days(first_monday,session_day-DAY,cas_eligible=cas_eligible)
        return cls(first_monday,session_day,days,provenance) if days else None

    def valid(self,now):
        return (_aware(now) and type(self.first_monday) is date
                and type(self.session_day) is date and self.first_monday.weekday()==0
                and self.first_monday<self.session_day==now.astimezone(IST).date()
                and (self.session_day-self.first_monday).days<=730
                and isinstance(self.provenance,str) and bool(self.provenance.strip())
                and isinstance(self.days,tuple) and bool(self.days)
                and all(isinstance(d,TradingDay) and type(d.day) is date
                        and self.first_monday<=d.day<self.session_day
                        and _aware(d.close) and d.close.astimezone(IST).date()==d.day
                        and d.close<=now for d in self.days)
                and all(a.day<b.day for a,b in zip(self.days,self.days[1:])))

@dataclass(frozen=True)
class Review:
    binding:Underlying
    price_basis_revision:str
    close_semantics_revision:str
    valid_until:datetime

    def valid(self,now):
        b=self.binding
        return (isinstance(b,Underlying) and b.asset in ("STOCK","INDEX")
                and type(b.token) is int and b.token>0 and bool(b.symbol)
                and all(isinstance(x,str) and x.strip() for x in
                        (self.price_basis_revision,self.close_semantics_revision))
                and _aware(now) and _aware(self.valid_until) and now<self.valid_until)

@dataclass(frozen=True)
class History:
    binding:Underlying
    daily:Series
    weekly:Series
    previous_session:date
    provenance:str

def derive(daily,calendar:Calendar,review:Review,now):
    """One daily response yields both prior-session and full-week context."""
    if (not isinstance(calendar,Calendar) or not calendar.valid(now)
            or not isinstance(review,Review) or not review.valid(now)
            or not isinstance(daily,Series) or not valid_series(daily)
            or daily.interval!=DAY or daily.as_of>now
            or tuple(x.bar.start.astimezone(IST).date() for x in daily.bars)
                !=tuple(d.day for d in calendar.days)
            or daily.expected_ends!=tuple(d.close for d in calendar.days)
            or len(daily.bars)<30):
        return None
    current_monday=calendar.session_day-timedelta(days=calendar.session_day.weekday())
    last_sunday=current_monday-DAY
    count=sum(d.day<=last_sunday for d in calendar.days)
    if count<1 or last_sunday<calendar.first_monday:
        return None
    subset=Series(daily.bars[:count],DAY,daily.as_of,
                  daily.expected_starts[:count],daily.expected_ends[:count])
    weekly=completed_weeks(subset,calendar.days,calendar.first_monday,last_sunday)
    if (weekly is None or tuple(x.bar.start.astimezone(IST).date() for x in weekly.bars)
            !=tuple(calendar.first_monday+timedelta(weeks=i) for i in
                      range((last_sunday-calendar.first_monday).days//7+1))):
        return None
    provenance=":".join(("kite-daily",calendar.provenance,
                          review.price_basis_revision,review.close_semantics_revision))
    return History(review.binding,daily,weekly,calendar.days[-1].day,provenance)

class Source:
    """Single-flight, rate-bounded session cache. No stale fallback on failure.

    The calendar is a trusted server input. For ordinary sessions use
    Calendar.regular; separately reviewed special-session calendars can be
    supplied by the server, never a client-supplied assertion. The client is
    the existing VECTOR MarketReads account-bound adapter.
    """
    def __init__(self,client,calendar:Calendar,reviews:tuple[Review,...],*,clock,
                 min_request_seconds,max_cache_seconds):
        if (not isinstance(calendar,Calendar) or not callable(clock)
                or not callable(getattr(client,"current",None))
                or not all(_positive(x) for x in (min_request_seconds,max_cache_seconds))
                or not 1<=len(reviews)<=512
                or not all(isinstance(r,Review) and r.valid(clock()) for r in reviews)
                or len({r.binding.token for r in reviews})!=len(reviews)
                or len({r.binding.symbol for r in reviews})!=len(reviews)):
            raise ValueError("verified history source configuration required")
        self.client=client
        self.calendar=calendar
        self.reviews={r.binding.token:r for r in reviews}
        self.clock=clock
        self.min_request_seconds=min_request_seconds
        self.max_cache_seconds=max_cache_seconds
        self._cache={}
        self._fingerprints={}
        self._last_request=None
        self._lock=asyncio.Lock()

    async def __call__(self,binding:Underlying):
        async with self._lock:
            now=self.clock()
            if not isinstance(binding,Underlying) or not self.calendar.valid(now):
                return None
            review=self.reviews.get(binding.token)
            if review is None or review.binding!=binding or not review.valid(now):
                return None
            self.client.current()
            cached=self._cache.get(binding.token)
            if cached is not None:
                age=(now-cached.daily.as_of).total_seconds()
                if 0<=age<=self.max_cache_seconds:
                    return cached
                if age<0:
                    self._cache.clear()
                    return None
            if self._last_request is not None:
                age=(now-self._last_request).total_seconds()
                if age<self.min_request_seconds:
                    return None
            self._last_request=now
            # No previous observation survives a failed or revised refresh.
            self._cache.pop(binding.token,None)
            try:
                daily=await daily_bootstrap(self.client,binding,self.calendar.days,
                    clock=self.clock,price_basis_verified=True,provider_close_verified=True)
                self.client.current()
                at=self.clock()
                result=derive(daily,self.calendar,review,at)
            except asyncio.CancelledError:
                raise
            except Exception:
                return None
            if result is None:
                return None
            fingerprint=tuple(x.bar for x in result.daily.bars)
            prior=self._fingerprints.get(binding.token)
            if prior is not None and prior!=fingerprint:
                # Reject revised history for this session. Do not accept it
                # on a later retry without a fresh explicit source instance.
                self.reviews.pop(binding.token,None)
                return None
            self._fingerprints[binding.token]=fingerprint
            self._cache[binding.token]=result
            return result
