"""Causal, bounded exit-distance research policy (not a volatility forecast)."""
from dataclasses import dataclass
from decimal import Decimal

from . import _positive


@dataclass(frozen=True)
class VolatilityTrail:
    window: int
    move_multiplier: Decimal
    spread_multiplier: Decimal
    max_distance: Decimal

    def __post_init__(self):
        if type(self.window) is not int or not 2 <= self.window <= 64:
            raise ValueError("invalid trail window")
        for v in (self.move_multiplier, self.spread_multiplier, self.max_distance):
            _positive(v)

    def distance(self, bids, *, spread, minimum):
        """Use only the most recent validated bids, including the current one.

        Mean absolute consecutive bid movement is a tick-sampled price proxy,
        not annualized or elapsed-time-normalized volatility. Until warm-up
        completes, use the configured minimum and observed spread alone.
        """
        _positive(spread)
        _positive(minimum)
        if minimum > self.max_distance:
            raise ValueError("trail minimum exceeds maximum")
        recent = tuple(bids)[-(self.window+1):]
        for bid in recent:
            _positive(bid)
        movement = Decimal(0)
        if len(recent) == self.window + 1:
            movement = sum((abs(b-a) for a,b in zip(recent,recent[1:])),Decimal(0))/self.window
        return min(self.max_distance, max(minimum, self.move_multiplier*movement,
                                        self.spread_multiplier*spread))


def parse_trail(raw):
    """Parse the same explicit JSON configuration for runtime and replay."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {
            "window", "move_multiplier", "spread_multiplier", "max_distance"}:
        raise ValueError("invalid volatility trail configuration")
    values = dict(raw)
    for k in ("move_multiplier", "spread_multiplier", "max_distance"):
        try:
            values[k] = Decimal(str(values[k]))
        except ArithmeticError as exc:
            raise ValueError("invalid trail parameter") from exc
    return VolatilityTrail(**values)
