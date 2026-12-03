"""Exact-tick research economics for long option positions.

No broker connection, price forecasts, orders or default fees. Scenario exit
prices are caller-supplied hypotheses, not validated expected outcomes.
"""
from fractions import Fraction
from math import isfinite


class EconomicsError(ValueError):
    pass


def scalar(value, *, zero=False):
    if (type(value) not in (int, float) or not isfinite(value)
            or not (0 <= value <= 1e12 if zero else 0 < value <= 1e12)):
        raise EconomicsError("Invalid bounded economic input")
    return Fraction(str(value))


def quantity(value):
    if type(value) is not int or not 1 <= value <= 1_000_000:
        raise EconomicsError("Invalid research quantity")
    return value


def book_fill(levels, size, *, tick_size, side):
    """Full displayed-depth sweep, never a real fill or a partial-fill model."""
    size = quantity(size)
    tick = scalar(tick_size)
    if side not in ("buy","sell") or not isinstance(levels,list) or not 1 <= len(levels) <= 5:
        raise EconomicsError("Valid displayed depth required")
    clean = []
    for level in levels:
        if not isinstance(level,dict):
            raise EconomicsError("Malformed depth")
        price = scalar(level.get("price"))
        qty = level.get("quantity")
        if type(qty) is not int or not 1 <= qty <= 2**53-1 or price % tick:
            raise EconomicsError("Depth quantity or price off verified tick grid")
        if clean and not (price > clean[-1][0] if side == "buy" else price < clean[-1][0]):
            raise EconomicsError("Invalid depth ordering")
        clean.append((price,qty))
    remaining, debit = size, Fraction(0)
    for price,qty in clean:
        taken = min(qty,remaining)
        debit += price*taken
        remaining -= taken
        if remaining == 0:
            return {"amount":debit,"vwap":debit/size,"worst_price":price}
    return None


def entry_cap(*, exit_scenario, target_points, round_trip_cost, size, tick_size, loss_budget):
    """Per-unit limit; round down so both net target and full-loss constraints hold."""
    size = quantity(size)
    exit_price = scalar(exit_scenario,zero=True)
    target = scalar(target_points)
    cost = scalar(round_trip_cost,zero=True)
    tick = scalar(tick_size)
    budget = scalar(loss_budget)
    # Entire debit plus assumed costs is reserved, not just a stop distance.
    raw = min(exit_price-target-cost/size,(budget-cost)/size)
    return max(Fraction(0),(raw//tick)*tick)


def net_points(*, debit, credit, round_trip_cost, size):
    size = quantity(size)
    cost = scalar(round_trip_cost,zero=True)
    if not isinstance(debit,Fraction) or not isinstance(credit,Fraction) or debit <= 0 or credit < 0:
        raise EconomicsError("Exact nonnegative book credits and positive debit required")
    return (credit-debit-cost)/size
