"""Causal chart-structure research primitives (S01, S03, S11, S12, S13).

All thresholds are explicit experimental parameters. The six unlabelled
drawings in S12 motivate geometry, not six uniquely specified algorithms.
No function promotes inferred evidence to an approved trading rule.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import fsum, isfinite
from typing import Literal

from . import _aware, _positive
from .features import Bar, _nonnegative


def _bar_valid(b):
    return (_aware(b.start) and b.start.microsecond == 0
            and all(_positive(x) for x in (b.open,b.high,b.low,b.close))
            and b.low <= min(b.open,b.close) <= max(b.open,b.close) <= b.high
            and (b.volume is None or _nonnegative(b.volume)))


@dataclass(frozen=True)
class Closed:
    bar: Bar
    known_at: datetime  # provider arrival/availability, not just bar end


@dataclass(frozen=True)
class Series:
    bars: tuple[Closed, ...]
    interval: timedelta
    as_of: datetime
    # Expected starts supplied by verified exchange-calendar adapter.
    expected_starts: tuple[datetime, ...]
    # Daily/weekly exchange sessions may end before the nominal calendar
    # interval. Explicit verified ends preserve true availability boundaries.
    expected_ends: tuple[datetime, ...] | None = None


@dataclass(frozen=True)
class Pivot:
    index: int
    kind: Literal["HIGH", "LOW"]
    price: float
    confirmed_at: datetime


@dataclass(frozen=True)
class GeometryPolicy:
    revision: str
    pivot_radius: int
    min_touches: int
    horizontal_tolerance_pct: float
    max_line_residual_pct: float
    max_final_depth_ratio: float
    max_final_depth_pct: float
    min_break_pct: float
    min_expansion_range_ratio: float


@dataclass(frozen=True)
class Base:
    revision: str
    shape: str
    first_index: int
    last_index: int
    resistance_at_last: float
    slope_per_bar: float
    floor: float
    swing_depths: tuple[float, ...]
    volume_contraction: bool | None
    confirmed_at: datetime
    direction: Literal["UP", "DOWN"]


@dataclass(frozen=True)
class Break:
    base: Base
    trigger: float
    invalidation: float
    observed_close: float
    known_at: datetime
    direction: Literal["UP", "DOWN"]


def valid_series(s: Series) -> bool:
    if not (_aware(s.as_of) and isinstance(s.interval, timedelta)
            and s.interval.total_seconds() > 0 and len(s.bars) > 0
            and len(s.bars) == len(s.expected_starts)):
        return False
    ends = s.expected_ends
    if ends is not None and len(ends) != len(s.bars):
        return False
    previous_end = None
    for i, (record, expected) in enumerate(zip(s.bars, s.expected_starts)):
        b = record.bar
        if not (_bar_valid(b) and _aware(expected) and b.start == expected
                and _aware(record.known_at)):
            return False
        end = b.start+s.interval if ends is None else ends[i]
        if not (_aware(end) and b.start < end <= b.start+s.interval
                and end <= record.known_at <= s.as_of):
            return False
        if previous_end is not None and b.start < previous_end:
            return False
        previous_end = end
    return True


def _policy_ok(p):
    return (isinstance(p.revision,str) and bool(p.revision.strip())
            and type(p.pivot_radius) is int and 1 <= p.pivot_radius <= 32
            and type(p.min_touches) is int and p.min_touches >= 3
            and all(_positive(v) for v in (
                p.horizontal_tolerance_pct, p.max_line_residual_pct,
                p.max_final_depth_ratio, p.max_final_depth_pct,
                p.min_break_pct, p.min_expansion_range_ratio))
            and p.max_final_depth_ratio <= 1)


def pivots(s: Series, radius: int) -> tuple[Pivot, ...]:
    """A pivot is visible only after its right-hand confirmation bars arrive."""
    if not valid_series(s) or type(radius) is not int or radius < 1:
        return ()
    out = []
    for i in range(radius, len(s.bars)-radius):
        b = s.bars[i].bar
        around = tuple(s.bars[j].bar for j in range(i-radius,i+radius+1) if j != i)
        confirmed = max(r.known_at for r in s.bars[i-radius:i+radius+1])
        high = all(b.high > a.high for a in around)
        low = all(b.low < a.low for a in around)
        # An outside bar can be both extrema; ordering is not identifiable
        # from OHLC, so omit rather than invent intra-bar sequence.
        if high and not low:
            out.append(Pivot(i,"HIGH",b.high,confirmed))
        elif low and not high:
            out.append(Pivot(i,"LOW",b.low,confirmed))
    return tuple(out)


def _signed_ohlc(b, direction):
    if direction == "UP":
        return b.high,b.low,b.close
    return -b.low,-b.high,-b.close


def _fit(points):
    n = len(points)
    mx = fsum(x for x,y in points)/n
    my = fsum(y for x,y in points)/n
    den = fsum((x-mx)**2 for x,y in points)
    if den <= 0:
        return None
    slope = fsum((x-mx)*(y-my) for x,y in points)/den
    return my-slope*mx,slope


def detect_base(s: Series, p: GeometryPolicy, direction="UP") -> Base | None:
    """Evaluate a caller-selected *pre-trigger* window, not the breakout bar.

    Detect horizontal/sloped ceilings and final contraction; report monotonic
    versus nonmonotonic depth. DOWN is a symmetric research extension.
    Volume is optional here, but missing volume is explicitly unknown.
    """
    if direction not in ("UP","DOWN") or not _policy_ok(p) or not valid_series(s):
        return None
    ps = pivots(s,p.pivot_radius)
    cap_kind = "HIGH" if direction == "UP" else "LOW"
    trough_kind = "LOW" if direction == "UP" else "HIGH"
    sign = 1 if direction == "UP" else -1
    caps = tuple(x for x in ps if x.kind == cap_kind)
    if len(caps) < p.min_touches:
        return None
    line = _fit(tuple((x.index,sign*x.price) for x in caps))
    if line is None:
        return None
    intercept,slope = line
    scale = abs(fsum(x.price for x in caps)/len(caps))
    if not _positive(scale) or not all(isfinite(x) for x in line):
        return None
    if any(100*abs(sign*x.price-(intercept+slope*x.index))/scale >
           p.max_line_residual_pct for x in caps):
        return None
    depths=[]
    ranges=[]
    for a,b in zip(caps,caps[1:]):
        troughs = [x for x in ps if a.index < x.index < b.index and x.kind == trough_kind]
        if not troughs:
            return None
        t = min(troughs,key=lambda x:sign*x.price)
        depth = intercept+slope*t.index-sign*t.price
        if depth <= 0:
            return None
        depths.append(depth)
        ranges.append(s.bars[a.index+1:b.index+1])
    if len(depths) < 2 or depths[-1] > max(depths[:-1])*p.max_final_depth_ratio:
        return None
    if 100*depths[-1]/scale > p.max_final_depth_pct:
        return None
    # A prior decisive break above the fitted ceiling is not a fresh unbroken
    # base; breakout/retest uses its own detector below.
    last=len(s.bars)-1
    for i in range(caps[0].index,last+1):
        high,low,close = _signed_ohlc(s.bars[i].bar,direction)
        if 100*(close-(intercept+slope*i))/scale > p.min_break_pct:
            return None
    horizontal = 100*abs(slope)*(caps[-1].index-caps[0].index)/scale <= p.horizontal_tolerance_pct
    monotonic = all(b<a for a,b in zip(depths,depths[1:]))
    shape = ("HORIZONTAL" if horizontal else "TRENDLINE") + (
        "_CONTRACTION" if monotonic else "_FINAL_CONTRACTION")
    first,last_group=ranges[0],ranges[-1]
    volume=None
    if all(x.bar.volume is not None for x in (*first,*last_group)):
        volume=fsum(x.bar.volume for x in last_group)/len(last_group) < fsum(x.bar.volume for x in first)/len(first)
    floor=min(_signed_ohlc(x.bar,direction)[1] for x in s.bars[caps[-2].index+1:])
    return Base(p.revision,shape,caps[0].index,last,
                sign*(intercept+slope*last),sign*slope,sign*floor,
                tuple(depths),volume,max(x.known_at for x in s.bars),direction)


def breakout(pre: Series, trigger: Closed, p: GeometryPolicy, direction="UP") -> Break | None:
    """Require fresh expansion beyond frozen pre-trigger geometry."""
    base=detect_base(pre,p,direction)
    if base is None or not _aware(trigger.known_at) or not _bar_valid(trigger.bar):
        return None
    b=trigger.bar
    # This is a close-confirmed research trigger, not an intrabar order.
    # Provider delivery of the prior closed bar may lag the next bar's
    # opening; requiring receipt before that open would reject valid
    # causal closed-bar observations. Require pre-trigger geometry to be
    # known before the trigger is observed, with no future base bars.
    if (b.start < pre.bars[-1].bar.start+pre.interval
            or trigger.known_at < b.start+pre.interval
            or trigger.known_at <= base.confirmed_at
            or pre.as_of >= trigger.known_at):
        return None
    # For this primitive the trigger must immediately follow the last base
    # bar; cross-session gaps need a separate verified session adapter.
    if b.start != pre.bars[-1].bar.start+pre.interval:
        return None
    sign=1 if direction=="UP" else -1
    pivot=base.resistance_at_last+base.slope_per_bar
    if not _positive(pivot) or not _positive(base.floor):
        return None
    if sign*(b.close-pivot)*100/pivot < p.min_break_pct:
        return None
    ranges=tuple(x.bar.high-x.bar.low for x in pre.bars[-max(2,p.pivot_radius*2):])
    avg=fsum(ranges)/len(ranges)
    if avg <= 0 or b.high-b.low < avg*p.min_expansion_range_ratio:
        return None
    if sign*(pivot-base.floor) <= 0:
        return None
    return Break(base,pivot,base.floor,b.close,trigger.known_at,direction)


def nearest_room(s: Series, price: float, radius: int, direction="UP") -> float | None:
    """Distance to nearest confirmed prior pivot in percent.

    None means no observed level or insufficient history, never proven open
    room. Upstream coverage and older overhead supply must be considered.
    """
    if not _positive(price) or direction not in ("UP","DOWN"):
        return None
    levels=pivots(s,radius)
    if direction=="UP":
        distances=[x.price-price for x in levels if x.kind=="HIGH" and x.price>price]
    else:
        distances=[price-x.price for x in levels if x.kind=="LOW" and x.price<price]
    return 100*min(distances)/price if distances else None
