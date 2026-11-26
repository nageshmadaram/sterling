"""Exact conversion for quantity values read from broker evidence."""
from decimal import Decimal, InvalidOperation
from typing import Any


def exact_quantity(value: Any) -> int | None:
    """Return an integral nonnegative quantity supported by the durable journal."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite() or not 0 <= number <= 2**63 - 1:
        return None
    return int(number) if number == number.to_integral_value() else None
