"""Causal momentum features for paper research, not calibrated probabilities."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from . import _positive


@dataclass(frozen=True)
class Observation:
    instrument_id: str
    epoch: int
    received_ms: int
    bid_vwap: Decimal
    ask_vwap: Decimal
    underlying_price: Decimal
    cumulative_volume: int


@dataclass(frozen=True)
class Momentum:
    option_bid_change: Decimal
    underlying_return: Decimal
    option_velocity: Decimal
    acceleration: Decimal
    volume_delta: int
    spread: Decimal


def features(rows: Sequence[Observation], *, now_ms: int,
             max_age_ms: int, max_gap_ms: int, option_type: str) -> Momentum:
    """Only past observations from one contract and connection generation."""
    if option_type not in {"CE", "PE"} or len(rows) < 3:
        raise ValueError("insufficient history or invalid direction")
    if any(type(v) is not int or v < 0 for v in (now_ms, max_age_ms, max_gap_ms)):
        raise ValueError("invalid timing parameters")
    first = rows[0]
    if not first.instrument_id:
        raise ValueError("missing instrument identity")
    for i, row in enumerate(rows):
        if (row.instrument_id, row.epoch) != (first.instrument_id, first.epoch):
            raise ValueError("mixed contract or connection history")
        for value in (row.bid_vwap, row.ask_vwap, row.underlying_price):
            _positive(value)
        if row.ask_vwap <= row.bid_vwap:
            raise ValueError("invalid spread")
        if any(type(v) is not int or v < 0 for v in
               (row.received_ms, row.cumulative_volume, row.epoch)):
            raise ValueError("invalid observation")
        if i:
            prev = rows[i - 1]
            dt = row.received_ms - prev.received_ms
            if not 0 < dt <= max_gap_ms or row.cumulative_volume < prev.cumulative_volume:
                raise ValueError("discontinuous history")
    a, b, c = rows[-3:]
    if not 0 <= now_ms - c.received_ms <= max_age_ms:
        raise ValueError("stale or future observation")
    v1 = (b.bid_vwap - a.bid_vwap) * 1000 / (b.received_ms - a.received_ms)
    v2 = (c.bid_vwap - b.bid_vwap) * 1000 / (c.received_ms - b.received_ms)
    direction = 1 if option_type == "CE" else -1
    return Momentum(c.bid_vwap - first.bid_vwap,
                    direction * (c.underlying_price / first.underlying_price - 1),
                    v2, (v2 - v1) * 2000 / (c.received_ms - a.received_ms),
                    c.cumulative_volume - first.cumulative_volume,
                    c.ask_vwap - c.bid_vwap)
