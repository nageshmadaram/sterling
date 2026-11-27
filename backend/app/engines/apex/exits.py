"""Experimental exit policies; desired levels are not confirmed fills."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
from enum import Enum

from . import POINT, PricePlan, _positive, ceil_tick


class Action(str, Enum):
    HOLD = "HOLD"
    EXIT = "EXIT"
    AMEND_DESIRED_STOP = "AMEND_DESIRED_STOP"


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str
    desired_stop: Decimal


def decide(plan: PricePlan, *, executable_bid: Decimal, high_water: Decimal,
           previous_stop: Decimal, continuation: bool, expired: bool,
           trail_distance: Decimal, immediate_target: bool = False,
           additional_protection_floor: Decimal | None = None) -> Decision:
    """One-point milestone with configurable continuation and trailing.

    continuation is an externally supplied, causal research signal, not a
    trained classifier. Only an observed bid for the full remaining quantity
    is acceptable. A requested amendment needs separate broker reconciliation.
    """
    for value in (executable_bid, high_water, previous_stop, trail_distance):
        _positive(value)
    if previous_stop % plan.tick or previous_stop < plan.initial_stop:
        raise ValueError("invalid previous stop")
    if any(type(v) is not bool for v in (continuation, expired, immediate_target)):
        raise ValueError("invalid policy flags")
    if additional_protection_floor is not None:
        _positive(additional_protection_floor)
        if additional_protection_floor % plan.tick or additional_protection_floor < plan.first_target:
            raise ValueError("invalid additional protection floor")
    high = max(high_water, executable_bid)
    if executable_bid <= previous_stop:
        return Decision(Action.EXIT, "stop_observed", previous_stop)
    if expired:
        return Decision(Action.EXIT, "time_limit", previous_stop)
    reached = high >= plan.first_target
    if immediate_target and reached:
        return Decision(Action.EXIT, "target_observed", previous_stop)
    if not continuation:
        return Decision(Action.EXIT, "continuation_failed", previous_stop)
    if not reached:
        return Decision(Action.HOLD, "before_milestone", previous_stop)
    # Never loosen protection. Floor the volatility-dependent raw trail,
    # but lock the first full gross point once feasible below the market.
    raw = ((high - trail_distance) / plan.tick).to_integral_value(
        rounding=ROUND_FLOOR) * plan.tick
    proposed = max(previous_stop, raw, ceil_tick(plan.entry, plan.tick))
    if executable_bid >= plan.first_target + plan.tick:
        proposed = max(proposed, plan.first_target)
    if (additional_protection_floor is not None
            and executable_bid >= additional_protection_floor + plan.tick):
        proposed = max(proposed, additional_protection_floor)
    if proposed >= executable_bid:
        return Decision(Action.EXIT, "desired_protection_breached", previous_stop)
    if proposed > previous_stop:
        return Decision(Action.AMEND_DESIRED_STOP, "adaptive_trail", proposed)
    return Decision(Action.HOLD, "unchanged_protection", previous_stop)
