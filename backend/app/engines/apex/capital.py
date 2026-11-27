"""Shared noncompounding capital convention for paper and research."""
from decimal import Decimal


def opening_capital(initial, cumulative_net):
    if (not isinstance(initial, Decimal) or not initial.is_finite() or initial <= 0
            or not isinstance(cumulative_net, Decimal) or not cumulative_net.is_finite()):
        raise ValueError("invalid paper capital evidence")
    return max(Decimal(0), initial + min(cumulative_net, Decimal(0)))


def session_budget(initial, daily_limit, cumulative_net):
    available = opening_capital(initial, cumulative_net)
    if (not isinstance(daily_limit, Decimal) or not daily_limit.is_finite()
            or not 0 < daily_limit <= initial):
        raise ValueError("invalid daily paper loss limit")
    if available <= 0:
        raise ValueError("Paper experiment capital exhausted")
    return available, min(available, daily_limit)
