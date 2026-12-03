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
from .structure import Base,Break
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
    o=orb_trigger(r,prior_base,previous,current)
    if o is None:
        return None
    return MeasuredEntry(buffer.binding.token,buffer.binding.symbol,Play.ORB,
                         current.bar.start,o.known_at,o.level,o.stop,revision,
                         {"opening_range_minutes":minutes})


def measured_entry(token:int,underlying:str,market_bar_start:datetime,
                   pattern:Flag|Fade|EPEntry,revision:str):
    """Use detector output without inferring unspecified source context."""
    route="STANDARD"
    if isinstance(pattern,Flag):
        play,trigger,stop=Play.FOLLOW_FLAG,pattern.pivot,pattern.invalidation
        numeric={"flag_minutes":pattern.timeframe_minutes}
    elif isinstance(pattern,Fade):
        play,trigger,stop=Play.FADE,pattern.trigger,pattern.invalidation
        numeric={}
    elif isinstance(pattern,EPEntry):
        if pattern.setup not in ("SIP","SWING_EP"):
            return None
        play,trigger,stop=Play(pattern.setup),pattern.trigger,pattern.invalidation
        if pattern.stop_source=="MIDMARKET_VCP_STRUCTURE":
            if play is not Play.SIP:
                return None
            numeric={}
            route="MIDMARKET_VCP"
        else:
            route="EP_ORB"
            if pattern.stop_source not in ("KNOWN_DAY_LOW","CONFIRMED_1M_STRUCTURE"):
                return None
            if play is Play.SWING_EP and pattern.stop_source!="KNOWN_DAY_LOW":
                return None
            numeric={"opening_range_minutes":3}
    else:
        return None
    if not _aware(market_bar_start) or not _aware(pattern.known_at) or market_bar_start>=pattern.known_at:
        return None
    return MeasuredEntry(token,underlying,play,market_bar_start,pattern.known_at,
                         trigger,stop,revision,numeric,route)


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
            or m.play not in (Play.ORB,Play.FOLLOW_FLAG,Play.FADE,Play.SIP,Play.SWING_EP)
            or not all(_positive(x) for x in (m.trigger,m.stop))):
        return reject("PLAYBOOK_MEASUREMENT_INVALID")
    sign=-1 if m.play is Play.FADE else 1
    if sign*(m.trigger-m.stop)<=0:
        return reject("STRUCTURAL_STOP_DIRECTION")
    if m.play is Play.SIP:
        fact=context.facts.get("midmarket_vcp_entry")
        mid=bool(fact is not None and fact.value is True)
        if (m.entry_route not in ("MIDMARKET_VCP","EP_ORB")
                or mid!=(m.entry_route=="MIDMARKET_VCP")):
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
    candidate=Candidate(m.underlying,"STOCK",m.play,context.as_of,context.regime,
                        dict(context.facts),m.trigger,m.stop,**numeric)
    return scanner.consider(candidate,spot,quotes,option_policy,
                            episode=episode,trigger_at=m.observed_at,now=now)
