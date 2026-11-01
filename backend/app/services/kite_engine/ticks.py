"""Premium tick rounding for SuperTrend levels.

NSE/BSE options trade on a 0.05 tick. A stop or trail like 1326.52 is not a price
the exchange accepts as a trigger, and the board then shows a level that paper
honours and live rejects. Every premium level the scanner derives (a SuperTrend
line on a premium chart, or an underlying level carried into premium by delta) is
put on the tick here, in the direction that is safe for a bought option:

* stops and trails go DOWN (never tighter than the engine computed),
* targets and modelled entries go to the nearest tick.
"""
from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from math import isfinite
from typing import Optional

OPTION_TICK = 0.05


def _step(tick: Optional[float]) -> Decimal:
    t = float(tick) if tick and float(tick) > 0 else OPTION_TICK
    return Decimal(str(t))


def _apply(value, tick, rounding) -> Optional[float]:
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not isfinite(v) or v <= 0:
        return value
    step = _step(tick)
    out = (Decimal(str(v)) / step).to_integral_value(rounding=rounding) * step
    return float(out)


def floor_to_tick(value, tick: Optional[float] = OPTION_TICK) -> Optional[float]:
    """Down to the tick (stops/trails on a long premium). Non-positive values pass through."""
    return _apply(value, tick, ROUND_FLOOR)


def ceil_to_tick(value, tick: Optional[float] = OPTION_TICK) -> Optional[float]:
    return _apply(value, tick, ROUND_CEILING)


def round_to_tick(value, tick: Optional[float] = OPTION_TICK) -> Optional[float]:
    """Nearest tick (targets, modelled entry premiums)."""
    return _apply(value, tick, ROUND_HALF_UP)
