"""Source-oriented context measurements. Unvalidated thresholds are explicit.

No inferred market phase, historical continuation, or retest can authorize
live signals without a separately reviewed feature adapter and policy.
"""
from dataclasses import dataclass
from datetime import datetime
from math import fsum
from . import Regime, _aware, _positive
from .features import sma5
from .structure import Series, Break, valid_series, pivots, nearest_room


@dataclass(frozen=True)
class RegimeObservation:
    direction: Regime
    cross_at: datetime | None
    reason: str


def regime_cross(s: Series, structural_break: Break | None,
                 volume_proxy_validated: bool = False) -> RegimeObservation:
    """Strict S01 base + 25m SMA cross. No persistent regime state yet.

    Both cross and structural break must be confirmed on the last completed
    bar in this baseline. Wider confirmation windows need separate research.
    Missing index volume cannot silently be converted into measured contraction.
    """
    from datetime import timedelta
    unknown = RegimeObservation(Regime.UNKNOWN,None,"UNCONFIRMED")
    if (not valid_series(s) or s.interval != timedelta(minutes=25)
            or len(s.bars)<6 or structural_break is None):
        return unknown
    if structural_break.base.volume_contraction is not True:
        # A validated proxy must already be attached to the geometry as
        # actual contraction evidence. The flag alone is not proof.
        return RegimeObservation(Regime.UNKNOWN,None,"VOLUME_CONTRACTION_UNKNOWN_OR_FALSE")
    last=s.bars[-1]
    if last.known_at != structural_break.known_at or structural_break.base.confirmed_at >= last.known_at:
        return unknown
    bars=tuple(x.bar for x in s.bars)
    if structural_break.observed_close != bars[-1].close:
        return unknown
    previous=sma5(bars[:-1],s.bars[-2].known_at)
    current=sma5(bars,s.as_of)
    if previous is None or current is None:
        return unknown
    if bars[-2].close <= previous and bars[-1].close > current and structural_break.direction=="UP":
        return RegimeObservation(Regime.BULL,last.known_at,"BASE_AND_SMA_RECLAIM")
    if bars[-2].close >= previous and bars[-1].close < current and structural_break.direction=="DOWN":
        return RegimeObservation(Regime.BEAR,last.known_at,"BASE_AND_SMA_BREAKDOWN")
    return unknown


@dataclass(frozen=True)
class Retest:
    trigger: float
    invalidation: float
    known_at: datetime
    direction: str


def retest(original: Break, follow: Series, *, tolerance_pct: float,
           max_bars: int, min_rebound_pct: float) -> Retest | None:
    """S02/S12 proposed pivot retest: hold broken line and regain local high.

    The last bar is the rebound confirmation, not part of the pullback.
    Trendline is projected from frozen geometry by bar count.
    """
    if (not valid_series(follow) or not _positive(tolerance_pct)
            or not _positive(min_rebound_pct) or type(max_bars) is not int
            or max_bars<2 or not 2<=len(follow.bars)<=max_bars
            or not _aware(original.known_at)
            or follow.bars[0].bar.start < original.known_at
            or original.direction not in ("UP","DOWN")
            or not _positive(original.trigger)):
        return None
    sign=1 if original.direction=="UP" else -1
    pull=follow.bars[:-1]
    last=follow.bars[-1]
    levels=[original.trigger+original.base.slope_per_bar*(i+1) for i in range(len(follow.bars))]
    if any(not _positive(x) for x in levels):
        return None
    # No calendar gaps permitted in this projection experiment.
    if any(b.bar.start-a.bar.start != follow.interval for a,b in zip(follow.bars,follow.bars[1:])):
        return None
    if follow.bars[0].bar.start != original.known_at:
        return None
    lows=[sign*(x.bar.low if sign==1 else x.bar.high) for x in pull]
    highs=[sign*(x.bar.high if sign==1 else x.bar.low) for x in pull]
    if any(100*(lo-sign*level)/level < -tolerance_pct for lo,level in zip(lows,levels)):
        return None
    if not any(abs(100*(lo-sign*level)/level)<=tolerance_pct for lo,level in zip(lows,levels)):
        return None
    trigger=max(highs)
    close=sign*last.bar.close
    if close<=trigger or 100*(close-trigger)/abs(trigger)<min_rebound_pct:
        return None
    if close<=sign*levels[-1]:
        return None
    return Retest(sign*trigger,sign*min(lows),last.known_at,original.direction)


@dataclass(frozen=True)
class HistoricalEpisode:
    breakout_at: datetime
    resolved_at: datetime
    pivot: float
    max_favorable_close: float
    min_close: float
    immediate_new_base: bool | None
    stalled: bool | None
    broad_market_weak_during_pause: bool | None


@dataclass(frozen=True)
class Nature:
    classification: str
    reviewed: int
    clean: int
    market_pause: int
    failed: int


def historical_nature(episodes: tuple[HistoricalEpisode,...], as_of: datetime,
                      *, min_episodes: int, min_continuation_pct: float) -> Nature:
    """S11 weekly history classification; caller supplies reviewed episodes.

    Only outcomes resolved by as_of count, and overlapping episodes cannot
    inflate the sample. The continuation percentage is a research parameter.
    """
    unknown=Nature("UNKNOWN",0,0,0,0)
    if (not _aware(as_of) or type(min_episodes) is not int or min_episodes<2
            or not _positive(min_continuation_pct)):
        return unknown
    clean=market_pause=failed=0
    prev=None
    for e in episodes:
        if not (_aware(e.breakout_at) and _aware(e.resolved_at)
                and e.breakout_at<e.resolved_at<=as_of
                and all(_positive(x) for x in (e.pivot,e.max_favorable_close,e.min_close))
                and e.min_close<=e.max_favorable_close
                and type(e.immediate_new_base) is bool and type(e.stalled) is bool):
            return unknown
        if prev is not None and e.breakout_at<=prev:
            return unknown
        prev=e.resolved_at
        if e.min_close<e.pivot:
            failed+=1
        elif e.immediate_new_base or e.stalled:
            if e.broad_market_weak_during_pause is True:
                market_pause+=1
            elif e.broad_market_weak_during_pause is False:
                failed+=1
            else:
                return unknown
        elif 100*(e.max_favorable_close-e.pivot)/e.pivot>=min_continuation_pct:
            clean+=1
        else:
            failed+=1
    count=len(episodes)
    if count<min_episodes or clean+failed<min_episodes:
        return Nature("UNKNOWN",count,clean,market_pause,failed)
    label="LINEAR" if failed==0 else "CHOPPY" if clean==0 else "MIXED"
    return Nature(label,count,clean,market_pause,failed)


@dataclass(frozen=True)
class Room:
    phase: str
    nearest_pivot_pct: float | None


def market_phase(s: Series, price: float, radius: int, *,
                 min_open_room_pct: float, historical_coverage_verified: bool,
                 no_overhead_supply_verified: bool) -> Room:
    """S13: separate market direction from overhead room.

    No observed pivot is not proof that overhead supply is absent.
    """
    if (not valid_series(s) or not _positive(price) or not _positive(min_open_room_pct)
            or type(radius) is not int or radius<1
            or historical_coverage_verified is not True):
        return Room("UNKNOWN",None)
    distance=nearest_room(s,price,radius)
    if distance is None:
        return Room("SWING_ROOM" if no_overhead_supply_verified is True else "UNKNOWN",None)
    return Room("BURST_ROOM" if distance<min_open_room_pct else "SWING_ROOM",distance)
