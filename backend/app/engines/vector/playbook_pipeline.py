"""Connect measured playbook entries to the shared research scanner.

All pattern inputs originate in trusted, instrument-bound detector adapters.
No user-supplied facts, live signal publication, or broker orders.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
import json

from . import Candidate,Play,_aware,_positive
from .entry_features import ORBTrigger,opening_range,orb_trigger
from .episodic import EPContext,EPEntry,ep_entry,midmarket_sip
from .playbook_patterns import Flag,Fade
from .structure import Base,Break,Series,valid_series,detect_base,GeometryPolicy,breakout
from .entry_context import merge_facts
from .entry_features import above_early_flag_averages
from .provider_history import HistoryBuffer
from .pipeline import Context
from .scanner import Scanner,Spot,Result
from .option_reference import ContractQuote,Policy


@dataclass(frozen=True)
class MeasuredEntry:
    token:int
    underlying:str
    play:Play
    market_bar_start:datetime
    observed_at:datetime
    trigger:float
    stop:float
    revision:str
    numeric:dict
    entry_route:str="STANDARD"
    derived_facts:tuple[tuple[str,bool],...]=()


def opening_measurement(buffer:HistoryBuffer,prior_base:Base,minutes:int,revision:str):
    """Opening range is measured from the actual session's first minute bars."""
    day=buffer.series()
    if (buffer.binding.asset!="STOCK" or day is None
            or day.interval!=timedelta(minutes=1) or len(day.bars)<2
            or type(minutes) is not int or minutes not in (1,3)):
        return None
    previous,current=day.bars[-2:]
    if previous.known_at>=current.known_at:
        return None
    r=opening_range(day,buffer.grid[0],minutes)
    if r is None:
        return None
    # The prior base must actually lie below the opening range, not just
    # supply an arbitrary invalidation below the entry.
    if prior_base.resistance_at_last>r.high:
        return None
    o=orb_trigger(r,prior_base,previous,current)
    if o is None:
        return None
    return MeasuredEntry(buffer.binding.token,buffer.binding.symbol,Play.ORB,
                         current.bar.start,o.known_at,o.level,o.stop,revision,
                         {"opening_range_minutes":minutes},"STANDARD",(("prior_base",True),))


def measured_entry(token:int,underlying:str,market_bar_start:datetime,
                   pattern:Flag|Fade|EPEntry,revision:str):
    """Use detector output without inferring unspecified source context."""
    route="STANDARD"
    if isinstance(pattern,Flag):
        play,trigger,stop=Play.FOLLOW_FLAG,pattern.pivot,pattern.invalidation
        numeric={"flag_minutes":pattern.timeframe_minutes}
        derived=(("prompt_flag",True),("near_original_pivot",True),("ema_flag",True),("flag_break",True))
    elif isinstance(pattern,Fade):
        play,trigger,stop=Play.FADE,pattern.trigger,pattern.invalidation
        numeric={}
        derived=(("earnings_reaction",True),("upward_reaction",True),("major_resistance",True),("bearish_structure_near_or_below_vwap",True))
    elif isinstance(pattern,EPEntry):
        if pattern.setup not in ("SIP","SWING_EP"):
            return None
        play,trigger,stop=Play(pattern.setup),pattern.trigger,pattern.invalidation
        derived=(("earnings_reaction",True),("valid_ep_entry",True),("valid_ep_stop",True),
                 ("sip_classified" if play is Play.SIP else "swing_ep_classified",True))
        if pattern.stop_source=="MIDMARKET_VCP_STRUCTURE":
            if play is not Play.SIP:
                return None
            numeric={}
            route="MIDMARKET_VCP"
            derived+=(("midmarket_vcp_entry",True),)
        else:
            route="EP_ORB"
            if pattern.stop_source not in ("KNOWN_DAY_LOW","CONFIRMED_1M_STRUCTURE"):
                return None
            if play is Play.SWING_EP and pattern.stop_source!="KNOWN_DAY_LOW":
                return None
            numeric={"opening_range_minutes":3}
            if pattern.stop_source=="KNOWN_DAY_LOW":
                derived+=(("stop_is_known_lod",True),)
    else:
        return None
    if not _aware(market_bar_start) or not _aware(pattern.known_at) or market_bar_start>=pattern.known_at:
        return None
    return MeasuredEntry(token,underlying,play,market_bar_start,pattern.known_at,
                         trigger,stop,revision,numeric,route,derived)


def consider(measurement:MeasuredEntry,context:Context,scanner:Scanner,
             spot:Spot,quotes:tuple[ContractQuote,...],option_policy:Policy,
             now:datetime)->Result:
    def reject(reason):
        return Result(None,False,(reason,))
    m=measurement
    if (type(m.token) is not int or m.token<=0 or spot.token!=m.token
            or not m.underlying or m.underlying!=spot.underlying
            or m.underlying!=context.underlying
            or not isinstance(m.revision,str) or not m.revision.strip()
            or not isinstance(context.revision,str) or not context.revision.strip()
            or not all(_aware(x) for x in (m.market_bar_start,m.observed_at,context.as_of,now))
            or not m.market_bar_start<m.observed_at<=context.as_of<=now
            or m.play not in (Play.ORB,Play.EARLY_FLAG,Play.FOLLOW_FLAG,Play.FADE,Play.SIP,Play.SWING_EP,Play.IPO)
            or not all(_positive(x) for x in (m.trigger,m.stop))):
        return reject("PLAYBOOK_MEASUREMENT_INVALID")
    sign=-1 if m.play is Play.FADE else 1
    if sign*(m.trigger-m.stop)<=0:
        return reject("STRUCTURAL_STOP_DIRECTION")
    if m.play is Play.SIP:
        fact=context.facts.get("midmarket_vcp_entry")
        measured_mid=dict(m.derived_facts).get("midmarket_vcp_entry",False)
        mid=measured_mid if fact is None else fact.value is True
        if (m.entry_route not in ("MIDMARKET_VCP","EP_ORB")
                or mid!=(m.entry_route=="MIDMARKET_VCP") or mid!=measured_mid):
            return reject("SIP_ENTRY_ROUTE_MISMATCH")
        if m.entry_route=="MIDMARKET_VCP" and context.numeric.get("opening_range_minutes") is not None:
            return reject("SIP_ENTRY_ROUTE_MISMATCH")
    numeric=dict(context.numeric)
    for k,v in m.numeric.items():
        if k in numeric and numeric[k]!=v:
            return reject("NUMERIC_EVIDENCE_CONFLICT")
        numeric[k]=v
    allowed={"gain_pct","rvol20","rvol30","base_minutes","opening_range_minutes",
             "flag_minutes","weekly_bases_reviewed"}
    if set(numeric)-allowed:
        return reject("UNSUPPORTED_NUMERIC_EVIDENCE")
    # Exactly the same namespace as the structural pipeline, so aliases on
    # the same instrument, direction and market-bar start share an episode.
    episode=sha256(json.dumps(["vector-structure-market-v1",m.token,
        int(m.market_bar_start.timestamp()),"DOWN" if sign<0 else "UP"],
        separators=(",",":")).encode()).hexdigest()
    from . import Fact
    measured_facts={k:Fact(v,m.observed_at,"measured-playbook-research:"+m.revision)
                    for k,v in m.derived_facts}
    # Source data and discretionary gates remain separately mandatory.
    # A measured trigger/stop only proves those two narrow facts.
    measured_facts.update({"trigger_confirmed":Fact(True,m.observed_at,"measured-trigger:"+m.revision),
                           "structural_stop":Fact(True,m.observed_at,"measured-stop:"+m.revision)})
    facts=merge_facts(context.facts,measured_facts,context.as_of)
    if facts is None:
        return reject("MEASURED_FACT_CONFLICT")
    candidate=Candidate(m.underlying,"STOCK",m.play,context.as_of,context.regime,
                        facts,m.trigger,m.stop,**numeric)
    return scanner.consider(candidate,spot,quotes,option_policy,
                            episode=episode,trigger_at=m.observed_at,now=now,
                            source_revision=context.revision+":"+m.revision)


def early_flag_measurement(buffer:HistoryBuffer,pre30:Series,prior_day_mover:bool,
                           geometry:GeometryPolicy,base_bars:int,*,exponential:bool):
    """S08 research: verified previous-day mover, 30m 10/20 MA support,
    and an actual 1m structure breakout. This is not an inferred leader list.
    The 30m series must already be known before the 1m trigger."""
    if (buffer.binding.asset!="STOCK" or buffer.interval!=timedelta(minutes=1)
            or prior_day_mover is not True or type(exponential) is not bool
            or not valid_series(pre30) or above_early_flag_averages(pre30,exponential=exponential) is not True):
        return None
    window=buffer.latest_trigger_window(base_bars)
    if window is None:
        return None
    pre,trigger=window
    if pre30.as_of>=trigger.known_at or pre30.bars[-1].bar.start+pre30.interval>trigger.bar.start:
        return None
    # Require a 30m base as well as the 1m trigger; MA support alone is not a flag.
    flag=detect_base(pre30,geometry,"UP")
    b=breakout(pre,trigger,geometry,"UP")
    if flag is None or b is None or not flag.floor<b.trigger<=flag.resistance_at_last+flag.slope_per_bar:
        return None
    return MeasuredEntry(buffer.binding.token,buffer.binding.symbol,Play.EARLY_FLAG,
        trigger.bar.start,b.known_at,b.trigger,b.invalidation,geometry.revision,{},
        derived_facts=(("prior_day_mover",True),("above_ma10_20_30m",True),("flag_break",True)))


def ipo_measurement(buffer:HistoryBuffer,event,geometry:GeometryPolicy,base_bars:int,
                    minutes:int):
    """S05: actual listing event, authoritative one-minute microbase and ORB.
    No tick-sampled 30s OHLC, no invented listing time, no assumed option chain."""
    from .group_events import EventRow
    if (not isinstance(event,EventRow) or event.kind!="IPO_LISTING"
            or event.token!=buffer.binding.token or event.symbol!=buffer.binding.symbol
            or not event.source_id or not event.record_id
            or not _aware(event.occurrence_at) or not _aware(event.known_at)
            or event.occurrence_at!=buffer.grid[0]
            or not event.occurrence_at<=event.known_at
            or buffer.interval!=timedelta(minutes=1)):
        return None
    window=buffer.latest_trigger_window(base_bars)
    if window is None:
        return None
    pre,trigger=window
    if event.known_at>pre.as_of:
        return None
    b=breakout(pre,trigger,geometry,"UP")
    if b is None:
        return None
    m=opening_measurement(buffer,b.base,minutes,geometry.revision)
    if m is None:
        return None
    from dataclasses import replace
    return replace(m,play=Play.IPO,derived_facts=(("listing_session",True),
                    ("microbase_30s_or_1m",True),("fresh_expansion",True)))
