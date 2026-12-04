"""Research-only composition of S10/S11/S13 stock context.

These derived facts are experimental measurements, not approved author
thresholds. The existing scanner still requires all other source gates.
No client fact endpoint, publication permission or broker action.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from . import Fact,Play,_aware,_positive
from .pipeline import Context
from .structure import Series,GeometryPolicy,valid_series,nearest_room
from .weekly_study import StudyPolicy,weekly_study
from .group_events import GroupMembership,Move,measure_group,EventSnapshot,earnings_event
from .context import market_phase
from .episodic import EPContext,classify


@dataclass(frozen=True)
class ContextPolicy:
    revision:str
    min_peer_fraction:float
    min_relative_return_pct:float
    min_peers:int
    peer_max_age_seconds:float
    min_trade_room_pct:float
    min_swing_room_pct:float
    pivot_radius:int


def enrich(context:Context,play:Play,*,stock_token:int,stock_weekly:Series,breadth_weekly:Series,
           stock_higher:Series,market_higher:Series,spot:float,breadth_price:float,
           geometry:GeometryPolicy,study_policy:StudyPolicy,
           members:tuple[GroupMembership,...],moves:tuple[Move,...],benchmark:Move,
           policy:ContextPolicy,coverage_verified:bool,
           stock_supply_clear:bool,market_supply_clear:bool)->Context|None:
    """Combine measured context with existing watchlist/environment evidence.

    Inputs are instrument-bound server observations. Complete historical
    coverage and supply clearance must be independently established. Group
    strength is one context route, not an absolute gate for every trade.
    """
    p=policy; now=context.as_of
    if (play not in (Play.MID_VCP,Play.BURST,Play.SWING)
            or not _aware(now) or not p.revision or coverage_verified is not True
            or not all(_positive(x) for x in (spot,breadth_price,p.min_peer_fraction,
                    p.min_trade_room_pct,p.min_swing_room_pct,p.peer_max_age_seconds))
            or p.min_peer_fraction>1 or not _positive(p.min_relative_return_pct)
            or p.min_swing_room_pct<p.min_trade_room_pct
            or type(p.pivot_radius) is not int or p.pivot_radius<1
            or not all(valid_series(s) and s.as_of<=now for s in
                       (stock_weekly,breadth_weekly,stock_higher,market_higher))):
        return None
    study=weekly_study(stock_weekly,breadth_weekly,geometry,study_policy,
                       coverage_verified=coverage_verified,underlying=context.underlying,token=stock_token)
    if study is None:
        return None
    group=measure_group(context.underlying,members,moves,benchmark,now,
        coverage_verified=coverage_verified,min_peers=p.min_peers,
        max_age_seconds=p.peer_max_age_seconds)
    distance=nearest_room(stock_higher,spot,p.pivot_radius)
    stock_room=(distance>=p.min_trade_room_pct if distance is not None
                else stock_supply_clear is True)
    stock_swing_room=(distance>=p.min_swing_room_pct if distance is not None
                     else stock_supply_clear is True)
    phase=market_phase(market_higher,breadth_price,p.pivot_radius,
        min_open_room_pct=p.min_swing_room_pct,
        historical_coverage_verified=coverage_verified,
        no_overhead_supply_verified=market_supply_clear)
    linear=study.nature.classification=="LINEAR"
    derived={
        "room_for_trade":Fact(stock_room,now,"room-research:"+p.revision),
        "stock_upside_room":Fact(stock_swing_room,now,"swing-room-research:"+p.revision),
        "market_upside_room":Fact(phase.phase=="SWING_ROOM",now,"market-phase-research:"+p.revision),
    }
    if play in (Play.BURST,Play.SWING):
        derived["linear_nature"]=Fact(linear,study.observed_at,"weekly-study:"+study.revision)
        derived["historical_continuation"]=derived["linear_nature"]
        derived["nature_valid"]=derived["linear_nature"]
    if group is not None:
        strong=(group.positive_fraction>=p.min_peer_fraction and
                group.relative_return_pct>=p.min_relative_return_pct)
        derived["group_strength"]=Fact(strong,group.observed_at,"peer-study:"+p.revision)
        # A positive measured group supplies one context route. A negative
        # group must not negate separately reviewed event/high-context routes.
        if strong and "context_valid" not in context.facts:
            derived["context_valid"]=derived["group_strength"]
    facts=dict(context.facts)
    for k,v in derived.items():
        if k in facts and (not isinstance(facts[k],Fact) or facts[k].value is not v.value):
            return None
        facts[k]=v
    numeric=dict(context.numeric)
    if play is Play.SWING:
        if "weekly_bases_reviewed" in numeric and numeric["weekly_bases_reviewed"]!=study.nature.reviewed:
            return None
        numeric["weekly_bases_reviewed"]=study.nature.reviewed
    return Context(context.underlying,now,context.regime,facts,numeric,
                   context.revision+":"+p.revision+":"+study.revision)


def observed_ep(*,snapshot:EventSnapshot,symbol:str,token:int,now:datetime,
                window_start:datetime,study,active_reaction:bool|None,
                fresh_daily_base:bool|None,extended:bool|None,
                opening_near_resistance:bool|None,immediate_room:bool|None,
                pre_event_reviewed_at:datetime,provenance:str):
    """Connect verified event intake to the existing EP/SIP router.

    Pre-event chart context still requires separate causal review. The
    historical stock study must itself be available by the decision time.
    """
    from .weekly_study import Study
    event=earnings_event(snapshot,symbol,token,now,window_start=window_start)
    if (event is None or not isinstance(study,Study)
            or study.underlying!=symbol or study.token!=token
            or not _aware(study.observed_at) or study.observed_at>now
            or not _aware(study.market_cutoff) or study.market_cutoff>event.released_at):
        return None
    c=EPContext(symbol,now,event,active_reaction,study.nature,fresh_daily_base,
                extended,opening_near_resistance,immediate_room,
                pre_event_reviewed_at,provenance)
    return c,classify(c)
