"""S01 breadth evidence from exact index prices and independently verified volume.

The index historical endpoint deliberately has no traded volume. The trusted
server must supply an identified, approved volume series with matching clocks.
No client assertions, synthetic volume, historical arrival reconstruction or
publication approval. Fixed verified multi-session grid; reject revisions.
"""
import asyncio
from dataclasses import dataclass,replace
from datetime import datetime,timedelta,time
from math import fsum
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .features import _nonnegative
from .structure import Series,Closed,GeometryPolicy,valid_series,breakout
from .environment import evaluate_environment
from .kite_data import Underlying,historical_bootstrap

IST=ZoneInfo("Asia/Kolkata")
STEP=timedelta(minutes=5)
BUCKET=timedelta(minutes=25)

@dataclass(frozen=True)
class VolumeObservation:
    start:datetime
    known_at:datetime
    volume:float
    source_id:str

@dataclass(frozen=True)
class Snapshot:
    series:Series
    breaks:dict
    index_identity:str
    volume_source_id:str

async def resolve_index(client,symbol:str):
    """Resolve the reviewed breadth identity using the authenticated master."""
    if not isinstance(symbol,str) or not symbol.strip():
        raise ValueError("exact breadth symbol required")
    rows=await client.get_apex_instrument_master("NSE")
    if not isinstance(rows,list):
        raise ValueError("breadth master unavailable")
    matches=[r for r in rows if isinstance(r,dict)
             and r.get("exchange")=="NSE" and r.get("segment")=="INDICES"
             and r.get("tradingsymbol")==symbol]
    if len(matches)!=1:
        raise ValueError("breadth identity unavailable or ambiguous")
    token=matches[0].get("instrument_token")
    if type(token) is not int or token<=0:
        raise ValueError("breadth token unavailable")
    if any(isinstance(r,dict) and r is not matches[0]
           and r.get("instrument_token")==token for r in rows):
        raise ValueError("ambiguous breadth instrument token")
    return Underlying(symbol,token,"","INDEX")

class BreadthBuffer:
    def __init__(self,binding:Underlying,grid,*,volume_source_id:str,
                 geometry:GeometryPolicy,base_bars:int,
                 trading_day,special_session,close_time):
        grid=tuple(grid)
        if (binding.asset!="INDEX" or type(binding.token) is not int or binding.token<=0
                or not binding.symbol or not isinstance(volume_source_id,str)
                or not volume_source_id.strip() or type(base_bars) is not int
                or not 6<=base_bars<=150 or not 5<=len(grid)<=4500
                or not all(_aware(x) for x in grid)):
            raise ValueError("invalid breadth configuration")
        local=tuple(x.astimezone(IST) for x in grid)
        first,last=local[0].date(),local[-1].date()
        if first>last or (last-first).days>90:
            raise ValueError("invalid breadth calendar range")
        expected=[]
        for n in range((last-first).days+1):
            day=first+timedelta(days=n)
            if special_session(day) is not None:
                raise ValueError("special breadth session not verified")
            traded=trading_day(day,"NSE")
            if type(traded) is not bool:
                raise ValueError("unknown breadth trading day")
            if traded:
                if close_time(day,"NSE")!=time(15,30):
                    raise ValueError("nonstandard breadth close")
                start=datetime.combine(day,time(9,15),IST)
                expected.extend(start+i*STEP for i in range(75))
        if tuple(expected)!=local:
            raise ValueError("incomplete breadth session calendar")
        self.binding=binding
        self.grid=local
        self.volume_source_id=volume_source_id
        self.geometry=geometry
        self.base_bars=base_bars
        self._rows=()
        self._as_of=None
        self.reason="BREADTH_NOT_OBSERVED"
        self.blocked=False

    def invalidate(self,reason):
        self._rows=()
        self._as_of=None
        self.blocked=True
        self.reason=reason
        return None

    def ingest(self,prices:Series,volumes:tuple[VolumeObservation,...],now):
        if self.blocked:
            return None
        if (not _aware(now) or not isinstance(prices,Series) or not valid_series(prices)
                or prices.interval!=STEP or prices.expected_ends is not None
                or prices.as_of>now or prices.expected_starts!=self.grid[:len(prices.bars)]
                or len(prices.bars)>len(self.grid) or len(volumes)!=len(prices.bars)):
            return self.invalidate("BREADTH_COVERAGE_INVALID")
        if self._as_of is not None and now<self._as_of:
            return self.invalidate("BREADTH_CLOCK_REGRESSED")
        rows=[]
        for r,v in zip(prices.bars,volumes):
            if (not isinstance(v,VolumeObservation) or v.source_id!=self.volume_source_id
                    or v.start!=r.bar.start or not _aware(v.known_at)
                    or not v.start+STEP<=v.known_at<=now or not _nonnegative(v.volume)):
                return self.invalidate("BREADTH_VOLUME_UNVERIFIED")
            rows.append(Closed(replace(r.bar,volume=v.volume),max(r.known_at,v.known_at)))
        if len(rows)<len(self._rows):
            return self.invalidate("BREADTH_HISTORY_TRUNCATED")
        if any(a.bar!=b.bar for a,b in zip(self._rows,rows)):
            return self.invalidate("BREADTH_HISTORY_REVISED")
        tail=rows[len(self._rows):]
        if self._as_of is not None and any(x.known_at<=self._as_of for x in tail):
            return self.invalidate("BREADTH_ARRIVAL_NOT_CAUSAL")
        self._rows+=tuple(tail)
        self._as_of=now
        self.reason="BREADTH_OBSERVED"
        return self.snapshot()

    def snapshot(self):
        if self.blocked or self._as_of is None:
            return None
        complete=len(self._rows)//5
        bars=[]
        for i in range(complete):
            items=self._rows[i*5:i*5+5]
            b=[x.bar for x in items]
            bars.append(Closed(replace(b[0],high=max(x.high for x in b),
                low=min(x.low for x in b),close=b[-1].close,
                volume=fsum(x.volume for x in b)),max(x.known_at for x in items)))
        if not bars:
            return None
        rows=tuple(bars)
        series=Series(rows,BUCKET,self._as_of,tuple(x.bar.start for x in rows))
        if not valid_series(series):
            return self.invalidate("BREADTH_AGGREGATION_INVALID")
        breaks={}
        for i in range(self.base_bars,len(rows)):
            pre=rows[i-self.base_bars:i]
            known=max(x.known_at for x in pre)
            trigger=rows[i]
            if known>=trigger.known_at:
                continue
            window=Series(pre,BUCKET,known,tuple(x.bar.start for x in pre))
            # The existing primitive refuses overnight gaps at the trigger.
            # Never splice a synthetic bar across a closed exchange.
            candidates=[x for d in ("UP","DOWN")
                if (x:=breakout(window,trigger,self.geometry,d)) is not None
                and x.base.volume_contraction is True
                and all(b<a for a,b in zip(x.base.swing_depths,x.base.swing_depths[1:]))]
            if len(candidates)==1:
                breaks[trigger.bar.start]=candidates[0]
        return Snapshot(series,breaks,self.binding.symbol,self.volume_source_id)

    def environment(self,now,*,confirmation_bars,max_age_seconds):
        snap=self.snapshot()
        if snap is None:
            return None
        return evaluate_environment(snap.series,snap.breaks,
            index_identity=snap.index_identity,expected_index=self.binding.symbol,
            confirmation_bars=confirmation_bars,max_age_seconds=max_age_seconds,
            now=now,calendar_verified=True,volume_source_verified=True)

async def refresh(client,buffer:BreadthBuffer,volume_provider,*,clock,settle_seconds):
    """Read exact historical 5m index prices plus an approved volume adapter.

    A missing volume observation blocks qualification. The callback receives
    exact starts and must return point-in-time VolumeObservation records.
    First receipt clocks are preserved; repeated backfill never creates a
    historical cross. A failed observation requires a new buffer/bootstrap.
    """
    now=clock()
    if buffer.blocked:
        return None
    if not _aware(now) or not _positive(settle_seconds):
        return buffer.invalidate("BREADTH_POLL_POLICY_INVALID")
    starts=tuple(x for x in buffer.grid if x+STEP+timedelta(seconds=settle_seconds)<=now)
    if not starts:
        return None
    try:
        prices=await historical_bootstrap(client,buffer.binding,"5minute",starts,clock=clock)
        if prices is None:
            return buffer.invalidate("BREADTH_PRICE_COVERAGE_UNVERIFIED")
        volumes=await volume_provider(buffer.binding,starts)
        if not isinstance(volumes,tuple):
            return buffer.invalidate("BREADTH_VOLUME_UNAVAILABLE")
        return buffer.ingest(prices,volumes,clock())
    except Exception:
        return buffer.invalidate("BREADTH_PROVIDER_UNAVAILABLE")

class Source:
    """Rate-bounded, single-flight server-side breadth data supplier.

    A reviewed volume adapter is mandatory. Failures stay unavailable until
    a newly provisioned buffer is supplied; no stale fallback.
    """
    def __init__(self,client,buffer,volume_provider,*,clock,settle_seconds,poll_seconds,
                 max_age_seconds):
        if (not isinstance(buffer,BreadthBuffer) or not callable(volume_provider)
                or not callable(clock) or not all(_positive(x) for x in
                    (settle_seconds,poll_seconds,max_age_seconds))):
            raise ValueError("invalid breadth source policy")
        self.client=client
        self.buffer=buffer
        self.volume_provider=volume_provider
        self.clock=clock
        self.settle_seconds=settle_seconds
        self.poll_seconds=poll_seconds
        self.max_age_seconds=max_age_seconds
        self._last_poll=None
        self._lock=asyncio.Lock()

    async def __call__(self):
        async with self._lock:
            now=self.clock()
            if not _aware(now) or self.buffer.blocked:
                return None
            if self._last_poll is not None and now<self._last_poll:
                return self.buffer.invalidate("BREADTH_CLOCK_REGRESSED")
            if (self._last_poll is None or
                    (now-self._last_poll).total_seconds()>=self.poll_seconds):
                self._last_poll=now
                await refresh(self.client,self.buffer,self.volume_provider,
                    clock=self.clock,settle_seconds=self.settle_seconds)
            now=self.clock()
            snap=self.buffer.snapshot()
            if (snap is None or not _aware(now) or snap.series.as_of>now or
                    (now-(snap.series.bars[-1].bar.start+BUCKET)).total_seconds()>self.max_age_seconds):
                return None
            return snap
