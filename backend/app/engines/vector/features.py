"""Exact source numerical primitives. No chart-pattern inference or feed I/O."""
from dataclasses import dataclass
from datetime import datetime, timedelta, time
from math import isfinite, fsum
from zoneinfo import ZoneInfo

from . import _aware, _positive

IST = ZoneInfo("Asia/Kolkata")
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class Bar:
    # Start timestamp; bars are complete and known only at start + interval.
    start: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None


def _nonnegative(x):
    return type(x) in (int, float) and isfinite(x) and x >= 0


def _valid(bar):
    return (_aware(bar.start) and bar.start.second == 0
            and bar.start.microsecond == 0
            and all(_positive(v) for v in (bar.open, bar.high, bar.low, bar.close))
            and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
            and (bar.volume is None or _nonnegative(bar.volume)))


def regular_25m(bars: tuple[Bar, ...], as_of: datetime) -> tuple[Bar, ...]:
    """Aggregate complete 1m bars in regular NSE sessions only.

    Gaps/duplicates invalidate the affected bucket. Never fill missing index
    volume with zero; actual session/calendar validation remains upstream.
    Special sessions require a separate calendar-aware aggregation path.
    """
    if not _aware(as_of):
        return ()
    groups = {}
    bad = set()
    for bar in bars:
        if not _aware(bar.start):
            continue
        start = bar.start.astimezone(IST)
        session_start = datetime.combine(start.date(), time(9, 15), IST)
        elapsed = (start-session_start).total_seconds()
        if elapsed < 0 or elapsed >= 375*60:
            continue
        bucket = session_start + timedelta(minutes=25*int(elapsed//1500))
        if not _valid(bar):
            bad.add(bucket)
            continue
        group = groups.setdefault(bucket, {})
        if start in group:
            bad.add(bucket)
        group[start] = bar
    result = []
    for bucket, group in sorted(groups.items()):
        if bucket in bad or bucket+25*MINUTE > as_of:
            continue
        required = tuple(bucket+i*MINUTE for i in range(25))
        if set(group) != set(required):
            continue
        ordered = tuple(group[t] for t in required)
        volumes = tuple(b.volume for b in ordered)
        volume = fsum(volumes) if all(v is not None for v in volumes) else None
        result.append(Bar(bucket, ordered[0].open, max(b.high for b in ordered),
                          min(b.low for b in ordered), ordered[-1].close, volume))
    return tuple(result)


def sma5(closed_25m: tuple[Bar, ...], as_of: datetime) -> float | None:
    """Five consecutive completed 25m closes; no calendar-gap guessing.

    Same-day buckets must be consecutive; a cross-session boundary must
    be 15:05 to 09:15. Upstream must verify consecutive trading sessions.
    """
    if not _aware(as_of) or len(closed_25m) < 5:
        return None
    last = closed_25m[-5:]
    for b in last:
        if not _valid(b) or b.start+25*MINUTE > as_of:
            return None
        t = b.start.astimezone(IST)
        start = datetime.combine(t.date(), time(9,15), IST)
        offset = (t-start).total_seconds()
        if not 0 <= offset < 375*60 or offset % 1500:
            return None
    for a,b in zip(last,last[1:]):
        x,y = a.start.astimezone(IST), b.start.astimezone(IST)
        if y <= x:
            return None
        if x.date() == y.date():
            if y-x != 25*MINUTE:
                return None
        elif x.time() != time(15,5) or y.time() != time(9,15):
            return None
    return fsum(b.close for b in last)/5


def source_rvol(current_cumulative_volume: float,
                prior_daily_volumes: tuple[float, ...], period: int) -> float | None:
    """S08 denominator: previous completed daily volumes, not time-matched RVOL.

    Caller verifies exact previous trading dates and excludes current day.
    """
    if type(period) is not int or period not in (20,30):
        return None
    if not _nonnegative(current_cumulative_volume) or len(prior_daily_volumes) != period:
        return None
    if not all(_nonnegative(v) for v in prior_daily_volumes):
        return None
    average = fsum(prior_daily_volumes)/period
    return current_cumulative_volume/average if average > 0 else None
