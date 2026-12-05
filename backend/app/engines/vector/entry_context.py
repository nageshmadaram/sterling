"""Bind causal structural measurements to source gates.

Geometry and distance thresholds are research policies, not author-supplied
numerical definitions. Only deterministic facts derived from validated bars
are produced here. No market-regime, stock-nature, event, sector or coverage
assertion is synthesized from the price pattern.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from . import Fact,Play,_aware,_positive
from .structure import Break,Series,Closed,valid_series,nearest_room
from .entry_features import candle_avwap,moving_average


@dataclass(frozen=True)
class LocationPolicy:
    revision:str
    max_avwap_distance_pct:float
    min_resistance_room_pct:float
    max_session_extension_pct:float
    max_weekly_ma_distance_pct:float
    pivot_radius:int
    weekly_ma_period:int=5


def merge_facts(existing,derived,as_of):
    """Conflicts, malformed or future evidence cannot be overwritten."""
    result=dict(existing)
    for k,v in derived.items():
        old=result.get(k)
        if old is not None and (not isinstance(old,Fact)
                or old.value is not v.value or not _aware(old.observed_at)
                or old.observed_at>as_of or not isinstance(old.provenance,str)
                or not old.provenance.strip()):
            return None
        result[k]=v
    return result


def structural_facts(pre:Series,trigger:Closed,pattern:Break,as_of:datetime,
                     max_chase_pct:float,*,direction="UP"):
    """Facts follow the actual frozen base and completed trigger, not a flag."""
    if (not valid_series(pre) or not _aware(as_of) or not _positive(max_chase_pct)
            or not isinstance(pattern,Break) or direction not in ("UP","DOWN")
            or pattern.direction!=direction or pattern.base.direction!=direction
            or not _aware(pattern.known_at) or not _aware(pattern.base.confirmed_at)
            or not _aware(trigger.known_at) or not _aware(trigger.bar.start)
            or not pattern.base.confirmed_at<pattern.known_at==trigger.known_at<=as_of
            or pre.as_of>=trigger.known_at
            or trigger.bar.start!=pre.bars[-1].bar.start+pre.interval
            or trigger.bar.start+pre.interval>trigger.known_at
            or pattern.observed_close!=trigger.bar.close
            or not all(_positive(x) for x in
                        (pattern.trigger,pattern.invalidation,pattern.observed_close))):
        return None
    sign=1 if direction=="UP" else -1
    if (sign*(pattern.observed_close-pattern.trigger)<=0
            or sign*(pattern.trigger-pattern.invalidation)<=0):
        return None
    revision=pattern.base.revision
    if not isinstance(revision,str) or not revision.strip():
        return None
    at=trigger.known_at
    provenance="frozen-structural-research:"+revision
    chasing=100*sign*(pattern.observed_close-pattern.trigger)/pattern.trigger>max_chase_pct
    return {
        "causal_data":Fact(True,at,provenance),
        "trigger_confirmed":Fact(True,at,provenance),
        "structural_stop":Fact(True,at,provenance),
        "fresh_base":Fact(True,at,provenance),
        "fresh_expansion":Fact(True,at,provenance),
        "not_chasing":Fact(not chasing,at,provenance),
    }


def location_facts(play:Play,*,day:Series,higher:Series,weekly:Series|None,
                   pattern:Break,previous_close:float,avwap_anchor:datetime,
                   now:datetime,policy:LocationPolicy,coverage_verified:bool,
                   no_overhead_supply_verified:bool):
    """Measure entry location against actual session and higher-timeframe bars.

    Candle typical-price AVWAP is a research proxy; this is explicitly
    recorded in provenance. No historical supply clearance is inferred
    merely because there is no confirmed pivot in the available series.
    """
    p=policy
    if (play not in (Play.MID_VCP,Play.BURST,Play.SWING)
            or coverage_verified is not True or not _aware(now)
            or not isinstance(p.revision,str) or not p.revision.strip()
            or type(p.pivot_radius) is not int or not 1<=p.pivot_radius<=32
            or p.weekly_ma_period!=5
            or not all(_positive(x) for x in (p.max_avwap_distance_pct,
                p.min_resistance_room_pct,p.max_session_extension_pct,
                p.max_weekly_ma_distance_pct,previous_close))
            or not valid_series(day) or not valid_series(higher)
            or day.as_of>now or higher.as_of>now or pattern.direction!="UP"
            or not _aware(pattern.known_at) or pattern.known_at>now
            or day.bars[-1].known_at!=pattern.known_at
            or day.bars[-1].bar.close!=pattern.observed_close):
        return None
    price=pattern.observed_close
    if not _positive(price):
        return None
    # The higher-timeframe evidence must be available when qualifying and
    # must not contain bars after the current trigger's market close.
    market_end=day.bars[-1].bar.start+day.interval
    higher_end=higher.expected_ends[-1] if higher.expected_ends is not None else higher.bars[-1].bar.start+higher.interval
    if higher_end>market_end:
        return None
    room=nearest_room(higher,price,p.pivot_radius)
    clear=(room>=p.min_resistance_room_pct if room is not None
           else no_overhead_supply_verified is True)
    extension=100*(price/previous_close-1)
    unextended=0<=extension<=p.max_session_extension_pct
    result={"no_near_resistance":Fact(clear,now,"higher-pivot-room-research:"+p.revision)}
    if play is Play.MID_VCP:
        avwap=candle_avwap(day,avwap_anchor)
        if avwap is None:
            return None
        near=100*abs(price-avwap)/avwap<=p.max_avwap_distance_pct
        result["near_avwap"]=Fact(near,now,"candle-typical-price-avwap-proxy:"+p.revision)
        result["location_valid"]=Fact(clear and unextended and near,now,
                                     "intraday-location-research:"+p.revision)
    else:
        if (weekly is None or not valid_series(weekly)
                or weekly.interval!=timedelta(days=7) or weekly.expected_ends is None
                or weekly.as_of>now or weekly.expected_ends[-1]>market_end):
            return None
        avg=moving_average(weekly,p.weekly_ma_period,exponential=False)
        if avg is None:
            return None
        # Source does not specify the 5 SMA timeframe; weekly is an
        # explicitly labeled research interpretation, never a source claim.
        near=100*abs(price-avg)/avg<=p.max_weekly_ma_distance_pct
        w=Fact(near,now,"weekly-5sma-location-research:"+p.revision)
        result["weekly_location_valid"]=w
        result["location_valid"]=Fact(clear and unextended and near,now,
                                     "overnight-location-research:"+p.revision)
    return result
