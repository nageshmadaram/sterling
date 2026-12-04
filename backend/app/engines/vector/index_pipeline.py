"""Causal index research adapter for the shared VECTOR scanner.

Index adaptations (including bearish mirrors) are experiments, not author
rules. The index profile and reviewed index facts remain mandatory.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
import json

from . import Fact,Regime,_aware
from .entry_features import opening_range,orb_trigger
from .index_research import IndexCandidate,IndexProfile
from .provider_history import HistoryBuffer
from .structure import GeometryPolicy,breakout
from .entry_context import structural_facts,merge_facts
from .scanner import Scanner,Spot,Result
from .option_reference import ContractQuote,Policy


@dataclass(frozen=True)
class IndexContext:
    underlying:str
    as_of:datetime
    regime:Regime
    facts:dict[str,Fact]
    revision:str


def consider_index_structure(buffer:HistoryBuffer,scanner:Scanner,
                             context:IndexContext,playbook:str,
                             geometry:GeometryPolicy,base_bars:int,
                             spot:Spot,quotes:tuple[ContractQuote,...],
                             option_policy:Policy,profile:IndexProfile,
                             now:datetime,*,opening_minutes:int|None=None)->Result:
    def reject(reason):
        return Result(None,False,(reason,))
    if (buffer.binding.asset!="INDEX" or context.underlying!=buffer.binding.symbol
            or spot.token!=buffer.binding.token or spot.underlying!=context.underlying
            or not _aware(now) or not _aware(context.as_of) or context.as_of>now
            or not isinstance(context.revision,str) or not context.revision.strip()):
        return reject("INDEX_CONTEXT_MISMATCH")
    if playbook not in profile.allowed_playbooks:
        return reject("INDEX_PLAYBOOK_NOT_ENABLED_FOR_RESEARCH")
    if context.regime is Regime.BULL:
        direction="UP"
    elif context.regime is Regime.BEAR and profile.allow_bearish_mirror is True:
        direction="DOWN"
    else:
        return reject("INDEX_DIRECTION_UNQUALIFIED")
    window=buffer.latest_trigger_window(base_bars)
    if window is None:
        return reject("PREVIOUSLY_KNOWN_BASE_UNAVAILABLE")
    pre,trigger=window
    if trigger.known_at>context.as_of:
        return reject("CONTEXT_PRECEDES_TRIGGER")
    pattern=breakout(pre,trigger,geometry,direction)
    if pattern is None:
        return reject("NO_CONFIRMED_RESEARCH_BREAKOUT")
    opening=None
    if playbook=="INDEX_ORB":
        day=buffer.series()
        if (day is None or day.interval!=timedelta(minutes=1)
                or type(opening_minutes) is not int or opening_minutes not in (1,3)):
            return reject("INDEX_ORB_TIMEFRAME")
        r=opening_range(day,buffer.grid[0],opening_minutes)
        if r is None:
            return reject("INDEX_OPENING_RANGE_UNAVAILABLE")
        opening=orb_trigger(r,pattern.base,pre.bars[-1],trigger,direction=direction)
        if opening is None:
            return reject("INDEX_ORB_TRIGGER_UNCONFIRMED")
    elif opening_minutes is not None:
        return reject("UNEXPECTED_ORB_CONFIGURATION")
    derived=structural_facts(pre,trigger,pattern,context.as_of,scanner.policy.max_chase_pct,
                             direction=direction)
    if derived is None:
        return reject("CAUSAL_STRUCTURE_UNAVAILABLE")
    facts=merge_facts(context.facts,derived,context.as_of)
    if facts is None:
        return reject("STRUCTURAL_FACT_CONFLICT")
    c=IndexCandidate(context.underlying,context.as_of,context.regime,
                     playbook,pattern,facts,opening_minutes,opening)
    episode=sha256(json.dumps(["vector-structure-market-v1",buffer.binding.token,
        int(trigger.bar.start.timestamp()),direction],
        separators=(",",":")).encode()).hexdigest()
    return scanner.consider(c,spot,quotes,option_policy,episode=episode,
                            trigger_at=pattern.known_at,now=now,index_profile=profile,
                            source_revision=context.revision+":"+geometry.revision)
