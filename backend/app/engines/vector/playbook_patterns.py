"""Experimental S08 follow-through flag and S04 earnings-fade measurements.

The source documents define context and sequence but not exact numeric
pattern thresholds. All thresholds below are required research inputs;
outputs are measurements, not approved facts or trading instructions.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from math import fsum
from . import _aware,_positive,_at_least
from .structure import Series,Closed,Break,valid_series,_bar_valid
from .entry_features import moving_average


@dataclass(frozen=True)
class FlagPolicy:
    revision:str
    ema_period:int
    max_flag_bars:int
    max_retracement_ratio:float
    max_ema_distance_pct:float
    max_pivot_distance_pct:float
    min_expansion_range_ratio:float


@dataclass(frozen=True)
class Flag:
    pivot:float
    invalidation:float
    known_at:datetime
    timeframe_minutes:int
    flag_bars:int
    revision:str
    research_only:bool=True


def follow_flag(pre:Series,expansion:Closed,flag:Series,trigger:Closed,
                original_pivot:float,gain_pct:float,rvol20:float,p:FlagPolicy):
    """S08: immediately following expansion, 15m/30m EMA flag breakout.

    This conservative hypothesis demands contiguous bars and an explicit
    expansion candle; no intervening consolidation or delayed flag.
    EMA period, retracement and distance thresholds are experimental.
    """
    if (not valid_series(pre) or not valid_series(flag)
            or pre.interval!=flag.interval or pre.interval not in
            (timedelta(minutes=15),timedelta(minutes=30))
            or not isinstance(p.revision,str) or not p.revision.strip()
            or type(p.ema_period) is not int or p.ema_period<1
            or type(p.max_flag_bars) is not int or not 1<=len(flag.bars)<=p.max_flag_bars
            or not all(_positive(x) for x in (p.max_retracement_ratio,
                    p.max_ema_distance_pct,p.max_pivot_distance_pct,
                    p.min_expansion_range_ratio,original_pivot))
            or p.max_retracement_ratio>1 or not _at_least(gain_pct,4)
            or not _at_least(rvol20,2)):
        return None
    dt=pre.interval
    e=expansion.bar
    t=trigger.bar
    if (not _bar_valid(e) or not _bar_valid(t)
            or not _aware(expansion.known_at) or not _aware(trigger.known_at)
            or e.start!=pre.bars[-1].bar.start+dt
            or flag.bars[0].bar.start!=e.start+dt
            or t.start!=flag.bars[-1].bar.start+dt
            or not pre.as_of<=expansion.known_at<=flag.bars[0].known_at
            or not e.start+dt<=expansion.known_at
            or not t.start+dt<=trigger.known_at
            or not flag.as_of<=trigger.known_at
            or any(b.bar.start-a.bar.start!=dt for a,b in zip(flag.bars,flag.bars[1:]))):
        return None
    recent=pre.bars[-min(len(pre.bars),p.ema_period):]
    average=fsum(x.bar.high-x.bar.low for x in recent)/len(recent)
    if (average<=0 or e.high-e.low<average*p.min_expansion_range_ratio
            or not e.open<=original_pivot<e.close or e.close<=e.open):
        return None
    floor=min(x.bar.low for x in flag.bars)
    ceiling=max(x.bar.high for x in flag.bars)
    if (floor<=e.low or (e.high-floor)/(e.high-e.low)>p.max_retracement_ratio
            or 100*abs(floor-original_pivot)/original_pivot>p.max_pivot_distance_pct
            or ceiling-floor>=e.high-e.low
            or any(x.bar.close>e.high for x in flag.bars)
            or not floor<ceiling<t.close):
        return None
    rows=pre.bars+(expansion,)+flag.bars
    ema=moving_average(Series(rows,dt,flag.as_of,tuple(x.bar.start for x in rows)),
                       p.ema_period,exponential=True)
    if ema is None or 100*abs(floor-ema)/ema>p.max_ema_distance_pct:
        return None
    return Flag(ceiling,floor,trigger.known_at,int(dt.total_seconds()/60),
                len(flag.bars),p.revision)


@dataclass(frozen=True)
class EarningsEvent:
    underlying:str
    released_at:datetime
    known_at:datetime
    source_id:str


@dataclass(frozen=True)
class FadePolicy:
    revision:str
    min_upward_reaction_pct:float
    max_resistance_distance_pct:float
    max_above_vwap_pct:float


@dataclass(frozen=True)
class Fade:
    trigger:float
    invalidation:float
    known_at:datetime
    revision:str
    research_only:bool=True


def earnings_fade(underlying:str,event:EarningsEvent,prior_close:float,
                  reaction:Closed,resistance:float,resistance_known_at:datetime,
                  structure:Break,vwap:float,vwap_known_at:datetime,
                  as_of:datetime,p:FadePolicy):
    """S04 sequence: earnings -> rise/gap -> major resistance -> bearish setup.

    Major resistance and VWAP must be supplied from trusted measurements.
    This DOWN base-break interpretation is not a complete author-defined
    short pattern. The event and all context must be point-in-time.
    """
    if (event.underlying!=underlying or not event.source_id
            or not all(_aware(x) for x in (event.released_at,event.known_at,
                resistance_known_at,reaction.known_at,structure.known_at,
                vwap_known_at,as_of,reaction.bar.start))
            or not event.released_at<=event.known_at<=reaction.bar.start
            or not resistance_known_at<=reaction.bar.start
            or not reaction.bar.start<reaction.known_at<structure.known_at<=as_of
            or not vwap_known_at<=structure.known_at
            or not _bar_valid(reaction.bar)
            or not all(_positive(x) for x in (prior_close,resistance,vwap,
                    p.min_upward_reaction_pct,p.max_resistance_distance_pct,
                    p.max_above_vwap_pct,structure.trigger,structure.invalidation,
                    structure.observed_close))
            or not isinstance(p.revision,str) or not p.revision.strip()):
        return None
    if (100*(reaction.bar.high-prior_close)/prior_close<p.min_upward_reaction_pct
            or 100*abs(reaction.bar.high-resistance)/resistance>p.max_resistance_distance_pct
            or structure.direction!="DOWN" or structure.base.direction!="DOWN"
            or not reaction.known_at<=structure.base.confirmed_at<structure.known_at
            or not structure.observed_close<structure.trigger<structure.invalidation
            or 100*(structure.observed_close-vwap)/vwap>p.max_above_vwap_pct):
        return None
    return Fade(structure.trigger,structure.invalidation,structure.known_at,p.revision)
