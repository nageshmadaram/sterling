"""S06/S08/S10 watchlist inputs and measurable stock context.

No inferred leader formula: the author refers to an external leaders-list
methodology not contained in the supplied PDFs. Explicitly supplied lists
remain separate from computed prior-day gain and live relative volume.
"""
from dataclasses import dataclass
from datetime import date,datetime,timedelta,time
from math import fsum
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .structure import Series,valid_series
from .history import daily_rvol

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Watchlist:
    known_at:datetime
    valid_until:datetime
    leaders:frozenset[str]
    ready:frozenset[str]
    liquidity:frozenset[str]
    event_names:frozenset[str]
    provenance:str


@dataclass(frozen=True)
class StockMetrics:
    underlying:str
    known_at:datetime
    market_bar_end:datetime
    prior_day_gain_pct:float
    current_gain_pct:float
    rvol20:float|None
    rvol30:float|None
    cumulative_volume:float
    research_only:bool=True


def metrics(symbol:str,daily:Series,day:Series,now:datetime,*,
            previous_session:date,calendar_verified:bool)->StockMetrics|None:
    """Derive only from complete provider observations on verified session grids.

    Current gain and volume are as of latest closed observed candle, not
    the future full-day values. Previous sessions must exclude today.
    """
    if (not isinstance(symbol,str) or not symbol.strip() or not _aware(now)
            or not valid_series(daily) or not valid_series(day)
            or daily.interval!=timedelta(days=1) or day.interval!=timedelta(minutes=1)
            or daily.expected_ends is None or day.expected_ends is not None
            or calendar_verified is not True or type(previous_session) is not date
            or len(daily.bars)<2 or daily.as_of>now or day.as_of>now):
        return None
    session=now.astimezone(IST).date()
    if (daily.bars[-1].bar.start.astimezone(IST).date()!=previous_session
            or any(x.bar.start.astimezone(IST).date()>=session for x in daily.bars)):
        return None
    if any(x.bar.start.astimezone(IST).date()!=session or x.bar.volume is None
           for x in day.bars):
        return None
    if day.bars[0].bar.start.astimezone(IST).time()!=time(9,15):
        return None
    if any(b.bar.start-a.bar.start!=day.interval for a,b in zip(day.bars,day.bars[1:])):
        return None
    before,prior=daily.bars[-2:]
    vol=fsum(x.bar.volume for x in day.bars)
    return StockMetrics(symbol,max(daily.as_of,day.as_of),
        day.bars[-1].bar.start+day.interval,
        100*(prior.bar.close/before.bar.close-1),
        100*(day.bars[-1].bar.close/prior.bar.close-1),
        daily_rvol(vol,daily,session,20),daily_rvol(vol,daily,session,30),vol)


def watchlist_valid(w:Watchlist,now:datetime)->bool:
    return (_aware(now) and _aware(w.known_at) and _aware(w.valid_until)
            and w.known_at<=now<w.valid_until
            and isinstance(w.provenance,str) and bool(w.provenance.strip())
            and w.ready<=w.leaders)


def scan_membership(m:StockMetrics,w:Watchlist,now:datetime,*,
                    max_age_seconds:float)->tuple[str,...]:
    """Independent opportunity lanes, not an entry recommendation."""
    if (not watchlist_valid(w,now) or not _aware(m.known_at)
            or m.known_at>now or not _positive(max_age_seconds)
            or not _aware(m.market_bar_end) or m.market_bar_end>m.known_at
            or (now-m.market_bar_end).total_seconds()>max_age_seconds):
        return ()
    lanes=[]
    if m.underlying in w.ready:
        lanes.append("LEADER_READY_OR_NEAR_READY")
    if m.underlying in w.event_names:
        lanes.append("EVENT_WATCH")
    if m.underlying in w.liquidity:
        lanes.append("DEDICATED_LIQUIDITY_WATCH")
    if m.rvol30 is not None and m.rvol30>=2:
        lanes.append("MIDMARKET_RVOL30")
    if m.current_gain_pct>=4 and m.rvol20 is not None and m.rvol20>=2:
        lanes.append("FOLLOW_THROUGH_RVOL20")
    return tuple(lanes)


def previous_gainers(rows:tuple[StockMetrics,...],*,top_n:int,
                    universe_complete:bool)->tuple[str,...]:
    """Top-N is an explicit research/watchlist input, not a PDF threshold."""
    if (universe_complete is not True or type(top_n) is not int or top_n<1
            or len({m.underlying for m in rows})!=len(rows)):
        return ()
    ordered=sorted((m for m in rows if m.prior_day_gain_pct>0),
                   key=lambda m:(-m.prior_day_gain_pct,m.underlying))
    return tuple(m.underlying for m in ordered[:top_n])


def midmarket_due(now:datetime,session_start:datetime,last_scan:datetime|None,
                  *,cadence_minutes:int)->bool:
    """S08: conservative 09:45 start, explicit 20–30 minute cadence."""
    if (not _aware(now) or not _aware(session_start)
            or type(cadence_minutes) is not int or not 20<=cadence_minutes<=30
            or now.astimezone(IST).date()!=session_start.astimezone(IST).date()
            or now<session_start+timedelta(minutes=30)):
        return False
    return last_scan is None or (_aware(last_scan) and
        session_start<=last_scan<=now and now-last_scan>=timedelta(minutes=cadence_minutes))


def structural_context(*,symbol,daily,day,now,previous_session,calendar_verified,
                       watchlist,play,breadth,breaks,index_identity,expected_index,
                       confirmation_bars,breadth_max_age_seconds,volume_source_verified,
                       stock_max_age_seconds,reviewed_facts,reviewed_numeric,revision):
    """Construct the measurable subset of stock context for structural playbooks.

    Does not certify discretionary facts such as stock nature, sector strength,
    setup location or extension. Those still require reviewed evidence. Refuse
    conflicts instead of overriding supplied evidence. All inputs are internal
    server observations, not client assertions.
    """
    from . import Fact,Play,Regime
    from .environment import evaluate_environment
    from .pipeline import Context
    if play not in (Play.MID_VCP,Play.BURST,Play.SWING):
        return None
    if not isinstance(revision,str) or not revision.strip():
        return None
    m=metrics(symbol,daily,day,now,previous_session=previous_session,
              calendar_verified=calendar_verified)
    if m is None or not watchlist_valid(watchlist,now):
        return None
    lanes=scan_membership(m,watchlist,now,max_age_seconds=stock_max_age_seconds)
    env=evaluate_environment(breadth,breaks,index_identity=index_identity,
        expected_index=expected_index,confirmation_bars=confirmation_bars,
        max_age_seconds=breadth_max_age_seconds,now=now,
        calendar_verified=calendar_verified,volume_source_verified=volume_source_verified)
    active=(any(x in lanes for x in ("MIDMARKET_RVOL30","DEDICATED_LIQUIDITY_WATCH"))
            if play is Play.MID_VCP else "LEADER_READY_OR_NEAR_READY" in lanes)
    derived={
        "regime_confirmed":Fact(env.regime is not Regime.UNKNOWN,breadth.as_of,
                                "25m environment:"+index_identity+":"+env.reason),
        "active_universe":Fact(active,m.known_at,"watchlist lanes:"+watchlist.provenance),
        "leader":Fact(symbol in watchlist.leaders,watchlist.known_at,watchlist.provenance),
        "validated_liquid_watchlist":Fact(symbol in watchlist.liquidity,
                                          watchlist.known_at,watchlist.provenance),
    }
    facts=dict(reviewed_facts)
    for k,v in derived.items():
        if k in facts and (not isinstance(facts[k],Fact) or facts[k].value is not v.value):
            return None
        facts[k]=v
    numeric=dict(reviewed_numeric)
    for k,v in {"gain_pct":m.current_gain_pct,"rvol20":m.rvol20,"rvol30":m.rvol30}.items():
        if k in numeric and numeric[k]!=v:
            return None
        numeric[k]=v
    return Context(symbol,now,env.regime,facts,numeric,revision)
