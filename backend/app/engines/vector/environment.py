"""S01 market environment: state reconstructed from causal 25-minute observations.

A same-side close preserves a confirmed regime. A raw opposite cross removes
permission immediately, but never establishes the opposite regime by itself.
The maximum separation between a base breakout and SMA cross is an explicit
research parameter because S01 gives no numerical confirmation window.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from . import Regime,_aware,_positive
from .features import sma5
from .structure import Series,Break,valid_series


@dataclass(frozen=True)
class Environment:
    regime:Regime
    reason:str
    confirmed_at:datetime|None=None
    cross_at:datetime|None=None


def evaluate_environment(series:Series,breaks:dict[datetime,Break],*,
                         index_identity:str,expected_index:str,
                         confirmation_bars:int,max_age_seconds:float,
                         now:datetime,calendar_verified:bool,
                         volume_source_verified:bool)->Environment:
    unknown=Environment(Regime.UNKNOWN,"ENVIRONMENT_UNCONFIRMED")
    if (not index_identity or index_identity!=expected_index
            or calendar_verified is not True or volume_source_verified is not True
            or not valid_series(series) or series.interval!=timedelta(minutes=25)
            or series.expected_ends is not None or len(series.bars)<6
            or type(confirmation_bars) is not int or not 0<=confirmation_bars<=12
            or not _positive(max_age_seconds) or not _aware(now)
            or series.as_of>now):
        return unknown
    rows=series.bars
    # Known-at must be strictly ordered for reconstructing an actual sequence.
    # Bulk backfill can seed an average but cannot establish a historical cross.
    if (now-(rows[-1].bar.start+series.interval)).total_seconds()>max_age_seconds:
        return Environment(Regime.UNKNOWN,"BREADTH_BAR_STALE")
    current=Environment(Regime.UNKNOWN,"NO_CONFIRMED_CROSS")
    pending=None
    previous_side=None
    confirmed_breaks=[]
    for i,row in enumerate(rows):
        if i<4:
            continue
        window=tuple(x.bar for x in rows[i-4:i+1])
        if any(x.known_at>row.known_at for x in rows[i-4:i+1]):
            return unknown
        avg=sma5(window,row.known_at)
        if avg is None:
            return unknown
        side=Regime.BULL if row.bar.close>avg else Regime.BEAR if row.bar.close<avg else Regime.UNKNOWN
        if i==4:
            previous_side=side
            continue
        if row.known_at<=rows[i-1].known_at:
            current=Environment(Regime.UNKNOWN,"BULK_OR_REORDERED_HISTORY")
            pending=None
            confirmed_breaks.clear()
            previous_side=side
            continue
        b=breaks.get(row.bar.start)
        direction=b.direction if isinstance(b,Break) else None
        break_side=Regime.BULL if direction=="UP" else Regime.BEAR
        if (isinstance(b,Break) and direction in ("UP","DOWN")
                and b.base.direction==direction
                and b.base.volume_contraction is True
                and _aware(b.base.confirmed_at) and _aware(b.known_at)
                and b.base.confirmed_at<b.known_at==row.known_at
                and b.observed_close==row.bar.close
                and all(_positive(x) for x in (b.trigger,b.invalidation,b.observed_close))
                and (b.invalidation<b.trigger<b.observed_close if direction=="UP"
                     else b.observed_close<b.trigger<b.invalidation)):
            confirmed_breaks.append((i,break_side,b))
        confirmed_breaks=[x for x in confirmed_breaks if i-x[0]<=confirmation_bars]
        if side is Regime.UNKNOWN:
            current=Environment(Regime.UNKNOWN,"ON_SMA")
            pending=None
        elif side!=previous_side:
            current=Environment(Regime.UNKNOWN,"RAW_CROSS_AWAITING_STRUCTURE")
            pending=(i,side,row.known_at)
        if pending is not None:
            cross_i,cross_side,cross_time=pending
            if side!=cross_side or i-cross_i>confirmation_bars:
                pending=None
            else:
                eligible=[x for x in confirmed_breaks
                          if x[1]==side and abs(x[0]-cross_i)<=confirmation_bars
                          and x[2].base.confirmed_at<cross_time
                          and all((r.bar.close>x[2].invalidation if side is Regime.BULL
                                   else r.bar.close<x[2].invalidation)
                                  for r in rows[x[0]:i+1])]
                if eligible:
                    current=Environment(side,"BASE_AND_SMA_CONFIRMED",
                                        row.known_at,cross_time)
                    pending=None
        previous_side=side
    return current
