"""Causal source exit directives for research; not a fill or broker order.

A caller must supply confirmed structure, session boundaries and evidence for
discretionary labels. An instruction to move a stop to entry never guarantees
a breakeven execution or overnight protection.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from . import _aware, _positive


class Expansion(str, Enum):
    STRONG = "STRONG"
    WEAK = "WEAK"
    NONE = "NONE"
    UNKNOWN = "UNKNOWN"


class Action(str, Enum):
    HOLD = "HOLD"
    SELL_TO_CLOSE = "SELL_TO_CLOSE"
    MOVE_STOP_TO_ENTRY_REFERENCE = "MOVE_STOP_TO_ENTRY_REFERENCE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


@dataclass(frozen=True)
class Position:
    signal_id: str
    underlying: str
    option_token: int
    option_side: str
    horizon: str
    entry_time: datetime
    underlying_stop: float
    is_open: bool


@dataclass(frozen=True)
class Observation:
    underlying: str
    as_of: datetime
    spot: float
    structural_pivot_lost: bool | None
    expansion: Expansion
    entry_session_ending: bool
    intraday_exit_deadline: bool
    can_move_to_entry: bool | None
    trail_invalidated: bool | None


@dataclass(frozen=True)
class Directive:
    action: Action
    reason: str
    signal_id: str
    option_token: int


def manage(p: Position, o: Observation) -> Directive:
    """No mutation, no option price estimate, no inference of missing evidence.

    Caller must deduplicate directives, track actual signal status, and supply
    fresh quotes and confirmed facts. Mandatory stop and session exits take
    precedence over profit-protection or expansion classification.
    """
    def result(action, reason):
        return Directive(action, reason, p.signal_id, p.option_token)

    if not (p.is_open is True and isinstance(p.signal_id, str) and p.signal_id.strip()
            and type(p.option_token) is int and p.option_token > 0
            and p.option_side in ("CE", "PE") and p.horizon in ("INTRADAY", "BURST", "SWING", "BTST")
            and p.underlying == o.underlying and _aware(p.entry_time)
            and _aware(o.as_of) and o.as_of >= p.entry_time
            and _positive(p.underlying_stop)):
        return result(Action.REVIEW_REQUIRED, "INVALID_POSITION_OR_OBSERVATION")
    if p.horizon == "INTRADAY" and o.intraday_exit_deadline is True:
        return result(Action.SELL_TO_CLOSE, "INTRADAY_SESSION_EXIT")
    if o.structural_pivot_lost is True:
        return result(Action.SELL_TO_CLOSE, "PIVOT_LOST")
    if o.trail_invalidated is True:
        return result(Action.SELL_TO_CLOSE, "TRAIL_INVALIDATED")
    if not _positive(o.spot):
        return result(Action.REVIEW_REQUIRED, "UNDERLYING_PRICE_UNKNOWN")
    if ((p.option_side == "CE" and o.spot <= p.underlying_stop)
            or (p.option_side == "PE" and o.spot >= p.underlying_stop)):
        return result(Action.SELL_TO_CLOSE, "UNDERLYING_STOP")
    if p.horizon in ("BURST", "SWING") and o.entry_session_ending is True:
        if o.expansion in (Expansion.NONE, Expansion.WEAK):
            # S02/S10: default full exit, reconsider fresh setup. The
            # two-thirds reduction alternative is not enabled in this baseline.
            return result(Action.SELL_TO_CLOSE, "ENTRY_DAY_EXPANSION_FAILED")
        if o.expansion is Expansion.STRONG and o.can_move_to_entry is True:
            return result(Action.MOVE_STOP_TO_ENTRY_REFERENCE, "STRONG_EXPANSION")
        # Strong expansion without feasible protection, or unknown expansion,
        # requires explicit risk policy rather than a fabricated guarantee.
        return result(Action.REVIEW_REQUIRED, "OVERNIGHT_PROTECTION_UNCONFIRMED")
    if o.structural_pivot_lost is not False or o.trail_invalidated is not False:
        return result(Action.REVIEW_REQUIRED, "STRUCTURE_UNKNOWN")
    return result(Action.HOLD, "NO_CONFIRMED_EXIT")
