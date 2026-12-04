"""Measured entry features shared by source-oriented research playbooks.

ORB and MA periods come from S05/S08. VWAP calculated from candle typical
price is a proxy, not exchange trade-weighted VWAP. No automatic promotion
from measurements to source gate facts.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import fsum
from . import _aware, _positive
from .structure import Series, Closed, Base, valid_series, _bar_valid


@dataclass(frozen=True)
class OpeningRange:
    minutes: int
    high: float
    low: float
    known_at: datetime
    session_start: datetime


def opening_range(s: Series, session_start: datetime, minutes: int) -> OpeningRange | None:
    """Opening range from exactly the first 1 or 3 completed minute bars."""
    if (not valid_series(s) or not _aware(session_start)
            or type(minutes) is not int or minutes not in (1,3)
            or s.interval != timedelta(minutes=1)):
        return None
    want=tuple(session_start+timedelta(minutes=i) for i in range(minutes))
    rows=tuple(x for x in s.bars if session_start<=x.bar.start<session_start+timedelta(minutes=minutes))
    if tuple(x.bar.start for x in rows)!=want:
        return None
    return OpeningRange(minutes,max(x.bar.high for x in rows),
                        min(x.bar.low for x in rows),max(x.known_at for x in rows),session_start)


def known_day_low(s: Series, session_start: datetime) -> float | None:
    """Known low at decision time, never the final future day low."""
    if not valid_series(s) or not _aware(session_start):
        return None
    rows=tuple(x for x in s.bars if x.bar.start>=session_start)
    if not rows or rows[0].bar.start!=session_start:
        return None
    if any(b.bar.start-a.bar.start!=s.interval for a,b in zip(rows,rows[1:])):
        return None
    return min(x.bar.low for x in rows)


@dataclass(frozen=True)
class ORBTrigger:
    level: float
    stop: float
    observed_close: float
    known_at: datetime


def orb_trigger(r: OpeningRange, prior_base: Base, previous: Closed,
                current: Closed, *, direction="UP") -> ORBTrigger | None:
    """Source requires prior base and expansion; this is only the range cross.

    Caller must separately confirm expansion/context, freshness, session,
    and stop choice (EP uses known day low). Downward version is research.
    """
    if (direction not in ("UP","DOWN") or prior_base.direction!=direction
            or not _aware(r.known_at) or not _aware(prior_base.confirmed_at)
            or not _aware(current.known_at) or not _aware(previous.known_at)
            or not _aware(current.bar.start) or not _aware(previous.bar.start)
            or not prior_base.confirmed_at<=previous.known_at<current.known_at
            or not _bar_valid(previous.bar) or not _bar_valid(current.bar)
            or r.known_at>=current.known_at
            or previous.bar.start+timedelta(minutes=1)!=current.bar.start
            or previous.bar.start+timedelta(minutes=1)>previous.known_at
            or current.bar.start+timedelta(minutes=1)>current.known_at
            or not _aware(r.session_start) or type(r.minutes) is not int or r.minutes not in (1,3)
            or current.bar.start<r.session_start+timedelta(minutes=r.minutes)
            or not all(_positive(x) for x in (r.high,r.low,prior_base.floor,
                        previous.bar.close,current.bar.close))
            or r.low>r.high):
        return None
    level=r.high if direction=="UP" else r.low
    stop=prior_base.floor
    if direction=="UP":
        passed=(prior_base.resistance_at_last<=level and
                previous.bar.close<=level<current.bar.close and stop<level)
    else:
        passed=(prior_base.resistance_at_last>=level and
                previous.bar.close>=level>current.bar.close and stop>level)
    return ORBTrigger(level,stop,current.bar.close,current.known_at) if passed else None


def candle_avwap(s: Series, anchor: datetime) -> float | None:
    """Explicit anchor, complete coverage, actual nonzero volume; OHLC proxy."""
    if not valid_series(s) or not _aware(anchor):
        return None
    rows=tuple(x.bar for x in s.bars if x.bar.start>=anchor)
    if not rows or rows[0].start!=anchor or any(b.volume is None for b in rows):
        return None
    denominator=fsum(b.volume for b in rows)
    if denominator<=0:
        return None
    return fsum((b.high+b.low+b.close)/3*b.volume for b in rows)/denominator


def moving_average(s: Series, period: int, *, exponential: bool) -> float | None:
    """SMA or explicitly SMA-seeded EMA; do not silently choose MA type."""
    if not valid_series(s) or type(period) is not int or period<1 or len(s.bars)<period:
        return None
    closes=tuple(x.bar.close for x in s.bars)
    if not exponential:
        return fsum(closes[-period:])/period
    result=fsum(closes[:period])/period
    alpha=2/(period+1)
    for x in closes[period:]:
        result+=alpha*(x-result)
    return result


def above_early_flag_averages(s: Series, *, exponential: bool) -> bool | None:
    """S08: 30m 10/20 MA support; does not itself recognize a flag."""
    if s.interval!=timedelta(minutes=30):
        return None
    ma10=moving_average(s,10,exponential=exponential)
    ma20=moving_average(s,20,exponential=exponential)
    if ma10 is None or ma20 is None:
        return None
    return s.bars[-1].bar.close>max(ma10,ma20)


def adr_pct(completed_daily: Series, period: int) -> float | None:
    """Research definition: mean completed daily (high-low)/open percentage."""
    if not valid_series(completed_daily) or type(period) is not int or period<1 or len(completed_daily.bars)<period:
        return None
    return fsum(100*(x.bar.high-x.bar.low)/x.bar.open for x in completed_daily.bars[-period:])/period
