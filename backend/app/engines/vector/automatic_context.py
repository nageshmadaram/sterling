"""Automatic composition of reviewed raw source observations for structural scans.

A server-side data supplier must deliver the exact instrument-bound price
series, verified breadth-volume source, membership, and coverage. This
adapter replaces the old manually asserted qualification booleans with
computed measurements. It never manufactures an unavailable data source.
"""
from dataclasses import dataclass,replace
from datetime import datetime,date
from . import Fact,Play,Regime,_aware,_positive
from .structure import Series,GeometryPolicy,valid_series
from .watchlists import Watchlist,structural_context,metrics
from .weekly_study import StudyPolicy,weekly_study
from .stock_context import ContextPolicy,enrich
from .group_events import GroupMembership,Move
from .entry_features import adr_pct
from .entry_context import merge_facts
from .research_cycle import StockEvidence


@dataclass(frozen=True)
class Inputs:
    underlying:str
    token:int
    observed_at:datetime
    valid_until:datetime
    previous_session:date
    daily:Series
    higher:Series
    weekly:Series
    breadth_weekly:Series
    breadth:Series
    breadth_breaks:dict
    breadth_identity:str
    market_higher:Series
    benchmark:Move
    members:tuple[GroupMembership,...]
    moves:tuple[Move,...]
    watchlist:Watchlist
    avwap_anchor:datetime
    calendar_verified:bool
    volume_source_verified:bool
    historical_coverage_verified:bool
    stock_supply_clear:bool
    market_supply_clear:bool
    provenance:str


@dataclass(frozen=True)
class Policy:
    revision:str
    expected_breadth_identity:str
    confirmation_bars:int
    breadth_max_age_seconds:float
    stock_max_age_seconds:float
    adr_period:int
    max_adr_fraction:float
    geometry:GeometryPolicy
    study:StudyPolicy
    context:ContextPolicy


def compose(buffer,play:Play,raw:Inputs,p:Policy,now:datetime):
    """Return measured context or None. The structural cycle derives its
    own trigger and location; the final scanner checks fresh market quotes."""
    if (play not in (Play.MID_VCP,Play.BURST,Play.SWING)
            or not isinstance(raw,Inputs) or not isinstance(p,Policy)
            or buffer.binding.asset!="STOCK" or raw.underlying!=buffer.binding.symbol
            or raw.token!=buffer.binding.token
            or not all(_aware(x) for x in (raw.observed_at,raw.valid_until,now,raw.avwap_anchor))
            or not raw.observed_at<=now<raw.valid_until
            or not raw.provenance or not p.revision
            or raw.calendar_verified is not True or raw.historical_coverage_verified is not True
            or raw.volume_source_verified is not True
            or raw.breadth_identity!=p.expected_breadth_identity
            or not _positive(p.max_adr_fraction)
            or type(p.adr_period) is not int or p.adr_period<1):
        return None
    day=buffer.series()
    if day is None or day.as_of>now:
        return None
    if not all(valid_series(s) and s.as_of<=raw.observed_at for s in
        (raw.daily,raw.higher,raw.weekly,raw.breadth_weekly,raw.breadth,raw.market_higher)):
        return None
    context=structural_context(symbol=raw.underlying,daily=raw.daily,day=day,
        now=now,previous_session=raw.previous_session,calendar_verified=raw.calendar_verified,
        watchlist=raw.watchlist,play=play,breadth=raw.breadth,
        breaks=raw.breadth_breaks,index_identity=raw.breadth_identity,
        expected_index=p.expected_breadth_identity,confirmation_bars=p.confirmation_bars,
        breadth_max_age_seconds=p.breadth_max_age_seconds,volume_source_verified=raw.volume_source_verified,
        stock_max_age_seconds=p.stock_max_age_seconds,reviewed_facts={},reviewed_numeric={},
        revision=p.revision+":"+raw.provenance)
    if context is None or context.regime is Regime.UNKNOWN:
        return None
    previous=raw.daily.bars[-1].bar.close
    spot=day.bars[-1].bar.close
    breadth_price=raw.breadth.bars[-1].bar.close
    context=enrich(context,play,stock_token=raw.token,stock_weekly=raw.weekly,
        breadth_weekly=raw.breadth_weekly,stock_higher=raw.higher,
        market_higher=raw.market_higher,spot=spot,breadth_price=breadth_price,
        geometry=p.geometry,study_policy=p.study,members=raw.members,moves=raw.moves,
        benchmark=raw.benchmark,policy=p.context,coverage_verified=True,
        stock_supply_clear=raw.stock_supply_clear,market_supply_clear=raw.market_supply_clear)
    if context is None:
        return None
    if play is Play.MID_VCP:
        adr=adr_pct(raw.daily,p.adr_period)
        if not _positive(adr):
            return None
        study=weekly_study(raw.weekly,raw.breadth_weekly,p.geometry,p.study,
            coverage_verified=True,underlying=raw.underlying,token=raw.token)
        if study is None:
            return None
        # Conservative, explicit research subset: known orderly stock nature
        # plus observed move inside its measured daily movement capacity.
        used=100*abs(spot-previous)/previous
        derived={"nature_valid":Fact(study.nature.classification=="LINEAR"
                    and used<=adr*p.max_adr_fraction,now,"intraday-nature-research:"+p.revision)}
        facts=merge_facts(context.facts,derived,now)
        if facts is None:
            return None
        context=replace(context,facts=facts)
    return StockEvidence(context,raw.higher,raw.weekly,previous,raw.avwap_anchor,
                         raw.historical_coverage_verified,raw.stock_supply_clear)


@dataclass(frozen=True)
class Supplement:
    """Independently observed group, watchlist and higher-timeframe context."""
    underlying:str
    token:int
    observed_at:datetime
    valid_until:datetime
    higher:Series
    market_higher:Series
    benchmark:Move
    members:tuple[GroupMembership,...]
    moves:tuple[Move,...]
    watchlist:Watchlist
    avwap_anchor:datetime
    higher_coverage_verified:bool
    stock_supply_clear:bool
    market_supply_clear:bool
    provenance:str


class KiteSupplement:
    """Actual aligned peer history plus reviewed watchlist and daily levels.

    Daily higher-timeframe levels and the explicitly supplied AVWAP anchor
    are research choices. Missing sector/watchlist data stays unavailable;
    no absence of supply is inferred from missing pivots.
    """
    def __init__(self,sector_source,watchlist,*,avwap_anchor,revision,clock):
        from .sector_source import Source
        from .watchlists import watchlist_valid
        if (not isinstance(sector_source,Source) or not isinstance(watchlist,Watchlist)
                or not callable(clock) or not watchlist_valid(watchlist,clock())
                or not _aware(avwap_anchor) or avwap_anchor>clock()
                or not isinstance(revision,str) or not revision.strip()):
            raise ValueError("reviewed Kite supplement required")
        self.sector_source=sector_source
        self.watchlist=watchlist
        self.avwap_anchor=avwap_anchor
        self.revision=revision
        self.clock=clock

    async def compose(self,binding,now,stock,market):
        from .history_source import History
        from .watchlists import watchlist_valid
        if (not _aware(now) or not isinstance(stock,History)
                or not isinstance(market,History) or stock.binding!=binding
                or market.binding!=self.sector_source.benchmark
                or not watchlist_valid(self.watchlist,now)):
            return None
        sector=await self.sector_source(binding)
        at=self.clock()
        if (sector is None or not _aware(at) or at<now
                or not watchlist_valid(self.watchlist,at)
                or not sector.observed_at<=at<sector.valid_until
                or any(x.as_of>at for x in (stock.daily,market.daily))):
            return None
        return Supplement(binding.symbol,binding.token,at,
            min(sector.valid_until,self.watchlist.valid_until),
            stock.daily,market.daily,sector.benchmark,sector.members,sector.moves,
            self.watchlist,self.avwap_anchor,True,False,False,
            ":".join(("daily-levels-research",self.revision,sector.provenance,
                      self.watchlist.provenance)))


class InputsSource:
    """Compose actual Kite history and breadth with reviewed upstream context.

    No sector membership, event, watchlist or supply clearance is invented.
    The supplement must be supplied by trusted server-side data integration.
    """
    def __init__(self,history_source,breadth_source,market_binding,supplement,*,clock):
        from .history_source import Source as HistorySource
        from .breadth_provider import Source as BreadthSource
        if (not isinstance(history_source,HistorySource)
                or not isinstance(breadth_source,BreadthSource)
                or market_binding!=breadth_source.buffer.binding
                or market_binding.asset!="INDEX"
                or not (callable(supplement) or isinstance(supplement,KiteSupplement))
                or not callable(clock)):
            raise ValueError("verified context sources required")
        self.history_source=history_source
        self.breadth_source=breadth_source
        self.market_binding=market_binding
        self.supplement=supplement
        self.clock=clock

    async def __call__(self,binding,now):
        if not _aware(now) or binding.asset!="STOCK":
            return None
        stock=await self.history_source(binding)
        if stock is None:
            return None
        market=await self.history_source(self.market_binding)
        if (market is None or stock.binding!=binding or market.binding!=self.market_binding
                or stock.previous_session!=market.previous_session
                or stock.weekly.expected_starts!=market.weekly.expected_starts
                or stock.weekly.expected_ends!=market.weekly.expected_ends):
            return None
        breadth=await self.breadth_source()
        if breadth is None or breadth.index_identity!=self.market_binding.symbol:
            return None
        at=self.clock()
        if not _aware(at) or at<now:
            return None
        if isinstance(self.supplement,KiteSupplement):
            extra=await self.supplement.compose(binding,at,stock,market)
        else:
            extra=await self.supplement(binding,at)
        at=self.clock()
        if (not isinstance(extra,Supplement) or extra.underlying!=binding.symbol
                or extra.token!=binding.token
                or not all(_aware(t) for t in (at,extra.observed_at,extra.valid_until,
                                                extra.avwap_anchor))
                or not extra.observed_at<=at<extra.valid_until or at<now
                or extra.avwap_anchor>at or extra.higher_coverage_verified is not True
                or not isinstance(extra.provenance,str) or not extra.provenance.strip()
                or not all(valid_series(x) and x.as_of<=extra.observed_at
                           for x in (extra.higher,extra.market_higher))):
            return None
        observed=max(extra.observed_at,stock.daily.as_of,market.daily.as_of,
                     breadth.series.as_of)
        if observed>at:
            return None
        return Inputs(binding.symbol,binding.token,observed,extra.valid_until,
            stock.previous_session,stock.daily,extra.higher,stock.weekly,market.weekly,
            breadth.series,breadth.breaks,breadth.index_identity,extra.market_higher,
            extra.benchmark,extra.members,extra.moves,extra.watchlist,extra.avwap_anchor,
            True,True,True,extra.stock_supply_clear is True,
            extra.market_supply_clear is True,
            ":".join((stock.provenance,market.provenance,breadth.volume_source_id,
                      extra.provenance)))


class Provider:
    """Concrete automatic context callable for vector_runtime.start.

    supplier(binding, now) returns Inputs from the trusted data integration;
    it is not an HTTP/client fact endpoint. Missing inputs stay unavailable.
    All supported measured playbooks can be delegated to their existing
    causal detectors through the optional internal measured supplier.
    """
    def __init__(self,supplier,policy:Policy,measured_supplier=None,index_supplier=None,
                 *,breadth_source=None,clock=None):
        if not callable(supplier) or not isinstance(policy,Policy):
            raise ValueError("reviewed source provider required")
        self.supplier=supplier
        self.policy=policy
        self.measured_supplier=measured_supplier
        self.index_supplier=index_supplier
        if breadth_source is not None:
            from .breadth_provider import Source
            if not isinstance(breadth_source,Source) or not callable(clock):
                raise ValueError("verified breadth source and receipt clock required")
        self.breadth_source=breadth_source
        if clock is not None and not callable(clock):
            raise ValueError("invalid receipt clock")
        if isinstance(supplier,InputsSource) and not callable(clock):
            raise ValueError("asynchronous context source requires receipt clock")
        self.clock=clock

    async def __call__(self,buffer,play,now):
        if buffer.binding.asset=="INDEX":
            return await self.index_supplier(buffer,play,now) if self.index_supplier else None
        if play not in (Play.MID_VCP,Play.BURST,Play.SWING):
            return await self.measured_supplier(buffer,play,now) if self.measured_supplier else None
        raw=await self.supplier(buffer.binding,now)
        if raw is None:
            return None
        if self.clock is not None:
            at=self.clock()
            if not _aware(at) or not _aware(now) or at<now:
                return None
            now=at
        if self.breadth_source is not None:
            from .breadth_provider import Snapshot
            snap=await self.breadth_source()
            at=self.clock()
            if (not isinstance(raw,Inputs) or not isinstance(snap,Snapshot)
                    or not _aware(at) or at<now or not _aware(raw.observed_at)
                    or not _aware(raw.valid_until)
                    or not raw.observed_at<=at<raw.valid_until
                    or snap.series.as_of>at
                    or snap.index_identity!=self.policy.expected_breadth_identity
                    or raw.breadth_identity!=snap.index_identity
                    or not isinstance(raw.provenance,str) or not raw.provenance.strip()):
                return None
            raw=replace(raw,breadth=snap.series,breadth_breaks=snap.breaks,
                        observed_at=max(raw.observed_at,snap.series.as_of),
                        volume_source_verified=True,
                        provenance=raw.provenance+":"+snap.volume_source_id)
            now=at
        return compose(buffer,play,raw,self.policy,now)
