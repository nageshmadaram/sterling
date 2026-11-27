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
    continuation: bool | None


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


class Execution:
    """One causal paper position. Terminal results are absorbing.

    Each quote is examined once. The bounded rolling trail window is the only
    quote history needed by this machine. Separate labels may retain a tape.
    """
    def __init__(self, plan: PricePlan, *, token: int, epoch: int,
                 signal_ms: int, policy: Policy):
        if type(token) is not int or token <= 0 or any(
                type(v) is not int or v < 0 for v in (epoch, signal_ms)):
            raise ValueError("invalid trade identity or clock")
        self.plan, self.token, self.epoch = plan, token, epoch
        self.signal_ms, self.policy = signal_ms, policy
        self.prev = signal_ms
        self.entry = self.entry_ms = self.active = None
        self.high = self.stop = self.pending = self.net_floor = None
        self.last_bid = self.distance = self.last_reason = None
        self.terminal = self.terminal_ms = None
        self.bids = deque(maxlen=policy.volatility_trail.window+1 if policy.volatility_trail else 1)

    def _incomplete(self, reason):
        status = Status.NO_FILL if self.entry is None and reason in CONFIRMED_NONFILL_REASONS else Status.UNRESOLVED
        return Result(status, reason, self.entry)

    def _end(self, result, clock):
        self.terminal, self.terminal_ms = result, clock
        return result

    def finish(self, reason="stream_ended"):
        """Read the outcome at the current prefix; does not mutate the state."""
        return self.terminal if self.terminal is not None else self._incomplete(reason)

    def advance(self, q: Quote):
        """Return None while waiting, otherwise the first terminal result."""
        if self.terminal is not None:
            return self.terminal
        p, plan = self.policy, self.plan
        if (type(q.token) is not int or q.token != self.token or
                type(q.epoch) is not int or q.epoch != self.epoch or
                type(q.time_ms) is not int or
                not 0 < q.time_ms - self.prev <= p.max_gap_ms or
                (q.continuation is not None and type(q.continuation) is not bool)):
            return self._end(self._incomplete("stream_discontinuity"),
                             q.time_ms if type(q.time_ms) is int else None)
        self.prev = q.time_ms
        try:
            _positive(q.buy_vwap)
            _positive(q.sell_vwap)
        except ValueError:
            return self._end(self._incomplete("invalid_depth"), q.time_ms)
        if q.buy_vwap <= q.sell_vwap:
            return self._end(self._incomplete("invalid_spread"), q.time_ms)
        self.bids.append(q.sell_vwap)
        self.last_bid = q.sell_vwap
        if self.entry is None:
            if q.time_ms - self.signal_ms < p.entry_delay_ms:
                return None
            if q.time_ms - self.signal_ms >= p.horizon_ms:
                return self._end(self._incomplete("entry_expired"), q.time_ms)
            simulated = q.buy_vwap + p.adverse_points
            if simulated > p.max_entry_price or q.continuation is False:
                return self._end(self._incomplete("entry_rejected"), q.time_ms)
            if q.sell_vwap <= plan.initial_stop or simulated <= plan.initial_stop:
                return self._end(self._incomplete("entry_stop_invalidated"), q.time_ms)
            if simulated - plan.initial_stop > plan.entry - plan.initial_stop:
                return self._end(self._incomplete("entry_risk_increased"), q.time_ms)
            if q.continuation is None:
                return self._end(self._incomplete("continuation_unavailable"), q.time_ms)
            self.entry, self.entry_ms = simulated, q.time_ms
            self.active = PricePlan(simulated, plan.tick, plan.initial_stop)
            self.stop, self.high = self.active.initial_stop, q.sell_vwap
            if p.protect_net_point:
                self.net_floor = ceil_tick(simulated + POINT + p.adverse_points
                                           + p.round_trip_cost_inr/p.quantity, plan.tick)
            self.last_reason = "entry_simulated"
            return None
        if self.pending is not None:
            reason, requested_ms = self.pending
            if q.time_ms - requested_ms < p.exit_delay_ms:
                return None
            price = q.sell_vwap - p.adverse_points
            if price <= 0:
                return self._end(self._incomplete("invalid_exit_estimate"), q.time_ms)
            points = price - self.entry
            return self._end(Result(Status.CLOSED, reason, self.entry, price, points,
                                    points*p.quantity-p.round_trip_cost_inr), q.time_ms)
        self.high = max(self.high, q.sell_vwap)
        self.distance = p.trail_distance
        if p.volatility_trail is not None:
            self.distance = p.volatility_trail.distance(
                self.bids, spread=q.buy_vwap-q.sell_vwap, minimum=self.distance)
        d = decide(self.active, executable_bid=q.sell_vwap, high_water=self.high,
                   previous_stop=self.stop, continuation=q.continuation is True,
                   expired=q.time_ms-self.entry_ms >= p.horizon_ms,
                   trail_distance=self.distance, immediate_target=p.immediate_target,
                   additional_protection_floor=self.net_floor)
        # Stop, timeout and immediate target are observed independent of
        # momentum. Do not invent a continuation failure when data is absent.
        if q.continuation is None and d.reason == "continuation_failed":
            return self._end(self._incomplete("continuation_unavailable"), q.time_ms)
        self.last_reason = d.reason
        if d.action == Action.EXIT:
            self.pending = (d.reason,q.time_ms)
        elif d.action == Action.AMEND_DESIRED_STOP:
            self.stop = d.desired_stop
        return None

    def snapshot(self):
        """Observed paper state; not an exchange position or confirmed stop."""
        phase = (self.terminal.status.value if self.terminal is not None else
                 "EXIT_PENDING" if self.pending else
                 "OPEN" if self.entry is not None else "ENTRY_PENDING")
        values = {"entry":self.entry,"last_bid":self.last_bid,
                  "high_water":self.high,"desired_stop":self.stop,
                  "trail_distance":self.distance,"net_point_floor":self.net_floor,
                  "target":self.active.first_target if self.active is not None else self.plan.first_target,
                  "entry_cap":self.plan.entry}
        return {"phase":phase,"reason":self.last_reason,
                "last_quote_ms":self.prev if self.prev != self.signal_ms else None,
                **{k:str(v) if v is not None else None for k,v in values.items()}}


def replay(plan: PricePlan, *, token: int, epoch: int, signal_ms: int,
           quotes: Sequence[Quote], policy: Policy) -> Result:
    """Replay using the same state transition implementation as the worker."""
    execution = Execution(plan,token=token,epoch=epoch,signal_ms=signal_ms,policy=policy)
    for q in quotes:
        result = execution.advance(q)
        if result is not None:
            return result
    return execution.finish()
