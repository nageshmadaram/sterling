"""Pure PointGuard price-policy primitives; no broker or strategy registration.

Inputs must come from a separately validated, quantity-executable quote adapter.
A milestone or desired stop is not a fill or broker-acknowledged protection.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

POINT = Decimal("1")


def _positive(value: Decimal) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError("price/distance must be a positive finite Decimal")
    return value


def ceil_tick(value: Decimal, tick: Decimal) -> Decimal:
    return (_positive(value) / _positive(tick)).to_integral_value(
        rounding=ROUND_CEILING
    ) * tick


@dataclass(frozen=True)
class PricePlan:
    entry: Decimal
    tick: Decimal
    initial_stop: Decimal

    def __post_init__(self):
        _positive(self.entry)
        _positive(self.tick)
        _positive(self.initial_stop)
        if self.initial_stop >= self.entry:
            raise ValueError("initial stop must be below entry")
        if self.initial_stop % self.tick:
            raise ValueError("stop must be tick aligned")

    @property
    def first_target(self) -> Decimal:
        return ceil_tick(self.entry + POINT, self.tick)

    def target_observed(self, executable_bid: Decimal) -> bool:
        return _positive(executable_bid) >= self.first_target

    def runner_stop(self, high_water: Decimal, previous_stop: Decimal) -> Decimal:
        """One-point ladder: after +1, desired stop at entry; after +2, +1.

        The caller must preserve the observed high-water and reconcile actual
        protection. Never infer a successful stop amendment or execution.
        """
        _positive(high_water)
        _positive(previous_stop)
        if previous_stop % self.tick:
            raise ValueError("previous stop must be tick aligned")
        steps = ((high_water - self.entry) / POINT).to_integral_value(
            rounding=ROUND_FLOOR
        )
        floor = max(self.initial_stop, previous_stop)
        if steps < 1:
            return floor
        return max(floor, ceil_tick(self.entry + (steps - 1) * POINT, self.tick))
