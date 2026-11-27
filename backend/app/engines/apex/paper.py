"""Deterministic single-trade paper execution; no broker calls.

Run on one exact-contract, owner-scoped, validated observation stream.
A signal is not a fill. Delay and adverse execution assumptions are explicit;
missing depth or discontinuous data produces an unresolved trade, never a win.
"""
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Sequence

from . import POINT, PricePlan, _positive, ceil_tick
from .exits import Action, decide
from .adaptive_trail import VolatilityTrail


class Status(str, Enum):
    NO_FILL = "NO_FILL"
    CLOSED = "CLOSED"
    UNRESOLVED = "UNRESOLVED"


# Only an explicit, observed rejection establishes a zero-execution outcome.
CONFIRMED_NONFILL_REASONS = frozenset({
    "entry_expired", "entry_rejected", "entry_stop_invalidated",
    "entry_risk_increased",
})


def evidence_status(status: str, reason: str | None) -> str:
    """Normalize legacy and current outcomes without inventing a nonfill."""
    if status == Status.NO_FILL.value and reason not in CONFIRMED_NONFILL_REASONS:
        return Status.UNRESOLVED.value
    return status


@dataclass(frozen=True)
class Quote:
    token: int
    epoch: int
    time_ms: int
    buy_vwap: Decimal
    sell_vwap: Decimal
    continuation: bool


@dataclass(frozen=True)
class Policy:
    quantity: int
    entry_delay_ms: int
    exit_delay_ms: int
    horizon_ms: int
    max_gap_ms: int
    max_entry_price: Decimal
    trail_distance: Decimal
    adverse_points: Decimal
    round_trip_cost_inr: Decimal
    immediate_target: bool = False
    volatility_trail: VolatilityTrail | None = None
    protect_net_point: bool = False

    def __post_init__(self):
        for v in (self.quantity, self.entry_delay_ms, self.exit_delay_ms,
                  self.horizon_ms, self.max_gap_ms):
            if type(v) is not int or v <= 0:
                raise ValueError("positive integer execution parameters required")
        for v in (self.max_entry_price, self.trail_distance):
            _positive(v)
        for v in (self.adverse_points, self.round_trip_cost_inr):
            if not isinstance(v, Decimal) or not v.is_finite() or v < 0:
                raise ValueError("invalid cost or slippage")
        if type(self.immediate_target) is not bool or type(self.protect_net_point) is not bool:
            raise ValueError("invalid target policy")
        if self.volatility_trail is not None and (
                not isinstance(self.volatility_trail, VolatilityTrail)
                or self.trail_distance > self.volatility_trail.max_distance):
            raise ValueError("invalid adaptive trail")
        if self.immediate_target and (self.volatility_trail is not None or self.protect_net_point):
            raise ValueError("adaptive protection requires runner policy")


@dataclass(frozen=True)
class Result:
    status: Status
    reason: str
    entry: Decimal | None = None
    exit: Decimal | None = None
    gross_points: Decimal | None = None
    net_inr: Decimal | None = None


def replay(plan: PricePlan, *, token: int, epoch: int, signal_ms: int,
           quotes: Sequence[Quote], policy: Policy) -> Result:
    """Replay a single decision against subsequent executable depth estimates.

    Entry/exit delays are positive. The first eligible quote is used, not the
    best future quote. Entry is capped; exit is not guaranteed at a stop.
    The horizon starts at the simulated fill. Any open position without an
    executable exit stays unresolved and must not enter realized P&L.
    """
    if type(token) is not int or token <= 0 or any(
        type(v) is not int or v < 0 for v in (epoch, signal_ms)
    ):
        raise ValueError("invalid trade identity or clock")
    p = policy
    prev = signal_ms
    entry = None
    entry_ms = None
    active = None
    high = None
    stop = None
    pending = None
    bids = deque(maxlen=p.volatility_trail.window+1 if p.volatility_trail else 1)
    net_floor = None

    def incomplete(reason):
        status = Status.NO_FILL if entry is None and reason in CONFIRMED_NONFILL_REASONS else Status.UNRESOLVED
        return Result(status, reason, entry)

    for q in quotes:
        if (type(q.token) is not int or q.token != token or
                type(q.epoch) is not int or q.epoch != epoch or
                type(q.time_ms) is not int or
                not 0 < q.time_ms - prev <= p.max_gap_ms or
                type(q.continuation) is not bool):
            return incomplete("stream_discontinuity")
        prev = q.time_ms
        try:
            _positive(q.buy_vwap)
            _positive(q.sell_vwap)
        except ValueError:
            return incomplete("invalid_depth")
        if q.buy_vwap <= q.sell_vwap:
            return incomplete("invalid_spread")
        bids.append(q.sell_vwap)
        if entry is None:
            if q.time_ms - signal_ms < p.entry_delay_ms:
                continue
            if q.time_ms - signal_ms >= p.horizon_ms:
                return incomplete("entry_expired")
            simulated = q.buy_vwap + p.adverse_points
            if simulated > p.max_entry_price or not q.continuation:
                return incomplete("entry_rejected")
            if q.sell_vwap <= plan.initial_stop or simulated <= plan.initial_stop:
                return incomplete("entry_stop_invalidated")
            # A worse delayed fill must not silently increase planned risk.
            if simulated - plan.initial_stop > plan.entry - plan.initial_stop:
                return incomplete("entry_risk_increased")
            entry, entry_ms = simulated, q.time_ms
            active = PricePlan(entry, plan.tick, plan.initial_stop)
            stop, high = active.initial_stop, q.sell_vwap
            if p.protect_net_point:
                net_floor = ceil_tick(entry + POINT + p.adverse_points
                                      + p.round_trip_cost_inr/p.quantity, plan.tick)
            continue
        if pending is not None:
            reason, requested_ms = pending
            if q.time_ms - requested_ms < p.exit_delay_ms:
                continue
            price = q.sell_vwap - p.adverse_points
            if price <= 0:
                return incomplete("invalid_exit_estimate")
            points = price - entry
            return Result(Status.CLOSED, reason, entry, price, points,
                          points * p.quantity - p.round_trip_cost_inr)
        high = max(high, q.sell_vwap)
        distance = p.trail_distance
        if p.volatility_trail is not None:
            distance = p.volatility_trail.distance(
                bids, spread=q.buy_vwap-q.sell_vwap, minimum=distance)
        d = decide(active, executable_bid=q.sell_vwap, high_water=high,
                   previous_stop=stop, continuation=q.continuation,
                   expired=q.time_ms - entry_ms >= p.horizon_ms,
                   trail_distance=distance,
                   immediate_target=p.immediate_target,
                   additional_protection_floor=net_floor)
        if d.action == Action.EXIT:
            pending = (d.reason, q.time_ms)
        elif d.action == Action.AMEND_DESIRED_STOP:
            stop = d.desired_stop
    return incomplete("stream_ended")
