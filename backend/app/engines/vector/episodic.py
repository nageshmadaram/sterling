"""S07/S08 EP vs SIP routing and causal entry-stop construction.

Discretionary stock nature, fresh base, extension and resistance must be
reviewed measurements with source provenance. No fixed percentage is
invented for those concepts. Unknown context cannot select a playbook.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from . import _aware,_positive
from .context import Nature
from .playbook_patterns import EarningsEvent
from .entry_features import ORBTrigger,known_day_low
from .structure import Series,Break,valid_series


@dataclass(frozen=True)
class EPContext:
    underlying:str
    as_of:datetime
    earnings:EarningsEvent
    active_reaction:bool|None
    nature:Nature
    fresh_daily_base:bool|None
    extended:bool|None
    opening_near_resistance:bool|None
    immediate_room:bool|None
    pre_event_reviewed_at:datetime
    provenance:str


@dataclass(frozen=True)
class EPDecision:
    classification:str
    reason:str
    research_only:bool=True


def classify(c:EPContext) -> EPDecision:
    """S07: clean linear nature + fresh base + room -> swing EP.

    Extended or burst/fade nature is intraday only IF room exists; near
    resistance is avoidable. Unresolved evidence does not become SIP by default.
    """
    if (not c.underlying or c.earnings.underlying!=c.underlying
            or not c.earnings.source_id or not c.provenance
            or not all(_aware(x) for x in (c.as_of,c.earnings.released_at,
                c.earnings.known_at,c.pre_event_reviewed_at))
            or not c.earnings.released_at<=c.earnings.known_at<=c.as_of
            or c.pre_event_reviewed_at>c.as_of):
        return EPDecision("UNKNOWN","EVENT_OR_CONTEXT_UNCONFIRMED")
    if c.opening_near_resistance is True:
        return EPDecision("AVOID","OPENING_NEAR_RESISTANCE")
    if c.immediate_room is False:
        return EPDecision("AVOID","INSUFFICIENT_ROOM")
    if c.active_reaction is False:
        return EPDecision("AVOID","NOT_ACTIVE_REACTION")
    if (c.active_reaction is not True or c.opening_near_resistance is not False
            or c.immediate_room is not True or type(c.fresh_daily_base) is not bool
            or type(c.extended) is not bool):
        return EPDecision("UNKNOWN","LOCATION_OR_REACTION_UNCONFIRMED")
    if c.nature.classification=="LINEAR" and c.nature.reviewed>=2 and c.fresh_daily_base and not c.extended:
        return EPDecision("SWING_EP","LINEAR_NATURE_FRESH_BASE_ROOM")
    if c.extended or c.nature.classification in ("CHOPPY","MIXED"):
        return EPDecision("SIP","INTRADAY_ONLY_NATURE_OR_EXTENSION")
    # S07 does not say every remaining case is a valid intraday entry.
    return EPDecision("UNKNOWN","NO_EXPLICIT_EP_OR_SIP_CONTEXT")


@dataclass(frozen=True)
class EPEntry:
    setup:str
    trigger:float
    invalidation:float
    known_at:datetime
    stop_source:str
    research_only:bool=True


def ep_entry(context:EPContext,opening:ORBTrigger,day:Series,
             session_start:datetime,*,opening_minutes:int,
             tighter_structure:Break|None=None):
    """S08: 3m ORB with known LOD; SIP alone may tighten with 1m structure.

    Day series is completed one-minute bars as observed by the decision.
    Tighter structure must already be confirmed, above LOD, below entry.
    The input type cannot certify actual intraminute LOD without a verified
    trade/tick feed; this is a completed-bar research reference.
    """
    d=classify(context)
    if (d.classification not in ("SWING_EP","SIP") or opening_minutes!=3
            or not isinstance(opening,ORBTrigger)
            or not valid_series(day) or day.interval!=timedelta(minutes=1)
            or not _aware(opening.known_at) or opening.known_at>context.as_of
            or day.as_of>context.as_of or day.as_of!=opening.known_at
            or not _positive(opening.level) or not _positive(opening.observed_close)
            or opening.observed_close<=opening.level):
        return None
    low=known_day_low(day,session_start)
    if not _positive(low) or low>=opening.level:
        return None
    if d.classification=="SIP" and tighter_structure is not None:
        b=tighter_structure
        if (b.direction=="UP" and _aware(b.known_at)
                and session_start<=b.known_at<=opening.known_at
                and _positive(b.invalidation) and low<b.invalidation<opening.level
                and _positive(b.trigger) and b.trigger<=opening.observed_close):
            return EPEntry("SIP",opening.level,b.invalidation,opening.known_at,
                           "CONFIRMED_1M_STRUCTURE")
    return EPEntry(d.classification,opening.level,low,opening.known_at,"KNOWN_DAY_LOW")


def midmarket_sip(context:EPContext,structure:Break):
    """Midmarket SIP may use a normal VCP breakout, not forced early ORB.

    Standard midmarket source gates still apply separately.
    """
    if (classify(context).classification!="SIP" or structure.direction!="UP"
            or not _aware(structure.known_at) or structure.known_at>context.as_of
            or not all(_positive(x) for x in (structure.trigger,structure.invalidation,
                structure.observed_close))
            or not structure.invalidation<structure.trigger<structure.observed_close):
        return None
    return EPEntry("SIP",structure.trigger,structure.invalidation,
                   structure.known_at,"MIDMARKET_VCP_STRUCTURE")
