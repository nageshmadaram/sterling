"""Causal observed-price bars for research (not authoritative trade OHLC).

Kite full ticks are snapshots, not a complete exchange trade tape. A bar built
from them can miss intrabucket extremes and its cumulative-volume delta can
straddle boundaries. Consequently this module deliberately leaves volume
unknown and never certifies source-rule candle coverage. Use historical
provider bars or independently validated trade data for qualification.
"""
from collections import deque
from dataclasses import dataclass
from datetime import datetime,timedelta
from . import _aware,_positive
from .features import Bar
from .structure import Closed
from .scanner import Spot


@dataclass(frozen=True)
class Session:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class SampledBar:
    closed: Closed
    samples: int
    source: str = "KITE_SNAPSHOT_SAMPLE"
    authoritative_ohlc: bool = False
    volume_verified: bool = False


class SampledBars:
    """Bounded per-token 30s/1m observed-price buckets with explicit gaps.

    The first bucket after start/reset is always discarded: capture may have
    begun halfway through it. Only a subsequent tick closes a prior bucket.
    Empty intervals and disconnects cannot be filled with carried prices.
    """
    def __init__(self,token:int,session:Session,seconds:int,*,capacity:int=256):
        if (type(token) is not int or token<=0 or not _aware(session.start)
                or not _aware(session.end) or session.start>=session.end
                or type(seconds) is not int or seconds not in (30,60)
                or type(capacity) is not int or not 1<=capacity<=4096):
            raise ValueError("invalid sampled bar configuration")
        self.token=token
        self.session=session
        self.interval=timedelta(seconds=seconds)
        self.closed=deque(maxlen=capacity)
        self.reset()

    def reset(self):
        self.closed.clear()
        self._bucket=None
        self._prices=None
        self._count=0
        self._first=True
        self._last_exchange=None
        self._last_receipt=None

    def accept(self,spot:Spot) -> SampledBar | None:
        if (spot.token!=self.token or not _positive(spot.price)
                or not _aware(spot.exchange_at) or not _aware(spot.observed_at)
                or spot.exchange_at>spot.observed_at
                or not self.session.start<=spot.exchange_at<self.session.end):
            self.reset()
            return None
        if ((self._last_exchange is not None and spot.exchange_at<self._last_exchange)
                or (self._last_receipt is not None and spot.observed_at<self._last_receipt)):
            self.reset()
            return None
        self._last_exchange=spot.exchange_at
        self._last_receipt=spot.observed_at
        delta=spot.exchange_at-self.session.start
        bucket=self.session.start+(delta//self.interval)*self.interval
        emitted=None
        if self._bucket is not None and bucket!=self._bucket:
            contiguous=bucket==self._bucket+self.interval
            if contiguous and not self._first and self._prices is not None:
                o,h,l,c=self._prices
                emitted=SampledBar(Closed(Bar(self._bucket,o,h,l,c,None),
                                          spot.observed_at),self._count)
                self.closed.append(emitted)
            if not contiguous:
                self.closed.clear()
            self._first=not contiguous
            self._prices=None
        self._bucket=bucket
        if self._prices is None:
            self._prices=(spot.price,spot.price,spot.price,spot.price)
            self._count=1
        else:
            o,h,l,_=self._prices
            self._prices=(o,max(h,spot.price),min(l,spot.price),spot.price)
            self._count+=1
        return emitted


def aggregate_authoritative(rows:tuple[Closed,...],source_seconds:int,
                            target_seconds:int,session:Session,as_of:datetime):
    """Aggregate verified completed provider bars only; no sampled-bar input.

    Every constituent must match the session grid. Missing or duplicated
    constituents invalidate the entire result. No padding at session end.
    """
    from math import fsum
    from .structure import _bar_valid
    if (not _aware(as_of) or not _aware(session.start) or not _aware(session.end)
            or session.end<=session.start or type(source_seconds) is not int
            or type(target_seconds) is not int or source_seconds<=0
            or target_seconds<source_seconds or target_seconds%source_seconds):
        return ()
    step=timedelta(seconds=source_seconds)
    window=timedelta(seconds=target_seconds)
    groups={}
    seen=set()
    for r in rows:
        if not isinstance(r,Closed):
            return ()
        b=r.bar
        if (not _bar_valid(b) or not _aware(r.known_at)
                or not session.start<=b.start<session.end
                or not b.start+step<=r.known_at<=as_of
                or b.start+step>session.end
                or (b.start-session.start)%step!=timedelta(0)
                or b.start in seen):
            return ()
        seen.add(b.start)
        key=session.start+((b.start-session.start)//window)*window
        groups.setdefault(key,[]).append(r)
    result=[]
    for start,items in sorted(groups.items()):
        if start+window>session.end or start+window>as_of:
            continue
        items.sort(key=lambda r:r.bar.start)
        required=tuple(start+i*step for i in range(target_seconds//source_seconds))
        if tuple(r.bar.start for r in items)!=required:
            continue
        b=[r.bar for r in items]
        volume=fsum(x.volume for x in b) if all(x.volume is not None for x in b) else None
        result.append(Closed(Bar(start,b[0].open,max(x.high for x in b),
                                  min(x.low for x in b),b[-1].close,volume),
                             max(r.known_at for r in items)))
    return tuple(result)
