"""Paper-research scanner over Sterling's decoded Kite full-mode snapshots.

The caller supplies a verified, date-effective stock-only F&O universe and
connection epoch. No orders, subscriptions or global state are created here.
A ranked candidate is a liquidity observation, not a trading signal.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Mapping

from .depth import Book, Level, DepthEstimate, estimate_depth


@dataclass(frozen=True)
class Contract:
    token: int
    symbol: str
    underlying: str
    exchange: str
    segment: str
    option_type: str
    expiry: date
    strike: Decimal
    tick: Decimal
    lot_size: int


@dataclass(frozen=True)
class Snapshot:
    tick: Mapping
    received_ms: int
    epoch: int


@dataclass(frozen=True)
class Candidate:
    contract: Contract
    depth: DepthEstimate
    capital: Decimal
    friction_points: Decimal


def _decimal(value) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("invalid number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError("invalid number") from None
    if not result.is_finite():
        raise ValueError("nonfinite number")
    return result


def _levels(rows) -> tuple[Level, ...]:
    if not isinstance(rows, list) or len(rows) > 5:
        raise ValueError("invalid Kite depth")
    result = []
    empty = False
    for row in rows:
        p, q = _decimal(row["price"]), row["quantity"]
        if type(q) is not int:
            raise ValueError("invalid quantity")
        if p == 0 and q == 0:
            empty = True
            continue
        if empty:
            raise ValueError("nonempty level after empty slot")
        result.append(Level(p, q))
    return tuple(result)


def assess(contract: Contract, snapshot: Snapshot, *,
           stock_tokens: Mapping[str, int], session_date: date,
           active_epoch: int, now_ms: int, now_unix_ms: int,
           max_receipt_age_ms: int, max_exchange_age_ms: int,
           capital_limit: Decimal, max_friction_points: Decimal,
           min_lot: int = 1000) -> Candidate:
    """Fail closed on missing metadata, invalid clocks or insufficient depth.

    stock_tokens must be built from verified cash-equity underlyings, not a
    guessed symbol prefix or an index-inclusive instrument master.
    Caller must separately enforce exchange session and subscription health.
    """
    c, t = contract, snapshot.tick
    if c.exchange != "NFO" or c.segment != "NFO-OPT" or c.option_type not in {"CE", "PE"}:
        raise ValueError("not eligible stock option")
    underlying_token = stock_tokens.get(c.underlying)
    if type(underlying_token) is not int or underlying_token <= 0:
        raise ValueError("unverified stock underlying")
    if type(c.token) is not int or c.token <= 0 or not c.symbol:
        raise ValueError("invalid contract identity")
    if type(min_lot) is not int or min_lot <= 0 or type(c.lot_size) is not int or c.lot_size < min_lot:
        raise ValueError("lot size below minimum")
    if c.expiry <= session_date:
        raise ValueError("expired or expiry-day contract")
    if _decimal(c.strike) <= 0 or _decimal(c.tick) <= 0:
        raise ValueError("invalid contract metadata")
    if any(type(v) is not int or v < 0 for v in
           (snapshot.epoch, active_epoch, now_unix_ms, max_exchange_age_ms)):
        raise ValueError("invalid epoch or exchange clock")
    if snapshot.epoch != active_epoch:
        raise ValueError("obsolete connection epoch")
    if t.get("instrument_token") != c.token or t.get("mode") != "full" or t.get("tradable") is not True:
        raise ValueError("not a matching full tradable tick")
    ts = t.get("exchange_timestamp")
    if type(ts) is not int or ts <= 0:
        raise ValueError("missing exchange timestamp")
    age = now_unix_ms - ts * 1000
    if age < 0 or age > max_exchange_age_ms:
        raise ValueError("future or stale exchange timestamp")
    depth = t.get("depth")
    if not isinstance(depth, dict):
        raise ValueError("missing depth")
    try:
        book = Book(str(c.token), snapshot.received_ms,
                    _levels(depth["buy"]), _levels(depth["sell"]))
    except (KeyError, TypeError):
        raise ValueError("malformed depth") from None
    d = estimate_depth(book, instrument_id=str(c.token), quantity=c.lot_size,
                       tick=c.tick, now_ms=now_ms, max_age_ms=max_receipt_age_ms)
    if _decimal(capital_limit) <= 0 or _decimal(max_friction_points) < 0:
        raise ValueError("invalid scanner limits")
    capital = d.worst_buy * c.lot_size
    friction = d.buy_vwap - d.sell_vwap
    if capital > capital_limit:
        raise ValueError("capital limit")
    if friction > max_friction_points:
        raise ValueError("depth friction limit")
    return Candidate(c, d, capital, friction)


def rank(candidates: list[Candidate]) -> list[Candidate]:
    """Liquidity baseline only; never interpreted as probability of profit."""
    return sorted(candidates, key=lambda c: (c.friction_points,
                   -c.contract.lot_size, c.capital, c.contract.token))
