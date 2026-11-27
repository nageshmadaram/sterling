"""Explicit research-only entry baseline and early invalidation.

Thresholds are supplied by a versioned experiment; there are no profitable
defaults, calibrated probabilities, order calls or implied execution fills.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR

from . import PricePlan, _positive
from .momentum import Momentum
from .scanner import Candidate


@dataclass(frozen=True)
class Rules:
    min_velocity: Decimal
    min_underlying_return: Decimal
    min_volume_delta: int
    max_spread: Decimal
    max_chase_points: Decimal
    max_loss_inr: Decimal
    stop_points: Decimal
    max_deceleration: Decimal | None = None

    def __post_init__(self):
        for value in (self.min_velocity, self.min_underlying_return,
                      self.max_spread, self.max_chase_points,
                      self.max_loss_inr, self.stop_points):
            _positive(value)
        if type(self.min_volume_delta) is not int or self.min_volume_delta <= 0:
            raise ValueError("invalid volume threshold")
        if self.max_deceleration is not None:
            _positive(self.max_deceleration)


def parse_rules(raw):
    """Decode the same experiment rules for the paper worker and replay."""
    values = dict(raw)
    for k in ("min_velocity", "min_underlying_return", "max_spread",
              "max_chase_points", "max_loss_inr", "stop_points", "max_deceleration"):
        if k == "max_deceleration" and values.get(k) is None:
            continue
        try:
            values[k] = Decimal(str(values[k]))
        except ArithmeticError as exc:
            raise ValueError("invalid entry threshold") from exc
    return Rules(**values)


@dataclass(frozen=True)
class EntryDecision:
    reasons: tuple[str, ...]
    hypothetical_plan: PricePlan | None

    @property
    def eligible(self) -> bool:
        return not self.reasons and self.hypothetical_plan is not None


def exhausted(m: Momentum, rules: Rules | None = None) -> bool:
    """Optional causal deceleration veto in premium points per second squared."""
    return (rules is not None and rules.max_deceleration is not None
            and m.acceleration < -rules.max_deceleration)


def continuation(m: Momentum, rules: Rules | None = None) -> bool:
    """Retain baseline unless an explicit exhaustion threshold is configured."""
    return m.option_velocity > 0 and m.underlying_return > 0 and not exhausted(m, rules)


def evaluate(candidate: Candidate, m: Momentum, rules: Rules) -> EntryDecision:
    """Research admission only. Caller must match features to the same snapshot."""
    reasons = []
    if m.option_velocity < rules.min_velocity:
        reasons.append("VELOCITY")
    if exhausted(m, rules):
        reasons.append("MOMENTUM_EXHAUSTION")
    if m.underlying_return < rules.min_underlying_return:
        reasons.append("UNDERLYING")
    if m.volume_delta < rules.min_volume_delta:
        reasons.append("VOLUME")
    if max(m.spread, candidate.friction_points) > rules.max_spread:
        reasons.append("SPREAD")
    if not 0 < m.option_bid_change <= rules.max_chase_points:
        reasons.append("CHASE_OR_NO_MOMENTUM")
    c = candidate.contract
    entry = candidate.depth.worst_buy
    # Round down: the modeled stop must not be closer than requested. Reject
    # if rounding exceeds the risk budget. Gap loss can exceed this budget.
    stop = ((entry - rules.stop_points) / c.tick).to_integral_value(
        rounding=ROUND_FLOOR) * c.tick
    if stop <= 0 or stop >= entry:
        reasons.append("INVALID_STOP")
    elif (entry - stop) * c.lot_size > rules.max_loss_inr:
        reasons.append("PLANNED_LOSS_LIMIT")
    if stop >= candidate.depth.worst_sell:
        reasons.append("STOP_INSIDE_EXECUTABLE_BOOK")
    if reasons:
        return EntryDecision(tuple(reasons), None)
    return EntryDecision((), PricePlan(entry, c.tick, stop))
