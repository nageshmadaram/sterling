"""Quantity-aware quote validation for PointGuard research; no order side effects."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Level:
    price: Decimal
    quantity: int


@dataclass(frozen=True)
class Book:
    instrument_id: str
    received_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]


@dataclass(frozen=True)
class DepthEstimate:
    buy_vwap: Decimal
    sell_vwap: Decimal
    worst_buy: Decimal
    worst_sell: Decimal


def _validate(levels: tuple[Level, ...], tick: Decimal, *, bid: bool) -> None:
    if not levels:
        raise ValueError("missing depth")
    previous = None
    for level in levels:
        p = level.price
        if not isinstance(p, Decimal) or not p.is_finite() or p <= 0 or p % tick:
            raise ValueError("invalid or off-tick price")
        if type(level.quantity) is not int or level.quantity <= 0:
            raise ValueError("invalid depth quantity")
        if previous is not None and (p >= previous if bid else p <= previous):
            raise ValueError("unordered or duplicate depth price")
        previous = p


def _walk(levels: tuple[Level, ...], quantity: int) -> tuple[Decimal, Decimal]:
    remaining = quantity
    total = Decimal(0)
    for level in levels:
        take = min(remaining, level.quantity)
        total += level.price * take
        remaining -= take
        if remaining == 0:
            return total / quantity, level.price
    raise ValueError("insufficient displayed depth")


def estimate_depth(book: Book, *, instrument_id: str, quantity: int,
                   tick: Decimal, now_ms: int, max_age_ms: int) -> DepthEstimate:
    """Conservative snapshot estimate, not a promised fill.

    Time values must use the same trusted monotonic clock. Adapter must remove
    documented empty depth slots, reject stale exchange data and reset on
    disconnect; receipt freshness alone cannot prove exchange freshness.
    """
    if not instrument_id or book.instrument_id != instrument_id:
        raise ValueError("instrument mismatch")
    if type(quantity) is not int or quantity <= 0:
        raise ValueError("invalid order quantity")
    if not isinstance(tick, Decimal) or not tick.is_finite() or tick <= 0:
        raise ValueError("invalid tick")
    if any(type(v) is not int or v < 0 for v in (now_ms, max_age_ms, book.received_ms)):
        raise ValueError("invalid clock")
    age = now_ms - book.received_ms
    if age < 0 or age > max_age_ms:
        raise ValueError("future or stale snapshot")
    _validate(book.bids, tick, bid=True)
    _validate(book.asks, tick, bid=False)
    if book.bids[0].price >= book.asks[0].price:
        raise ValueError("locked or crossed book")
    buy, worst_buy = _walk(book.asks, quantity)
    sell, worst_sell = _walk(book.bids, quantity)
    return DepthEstimate(buy, sell, worst_buy, worst_sell)
