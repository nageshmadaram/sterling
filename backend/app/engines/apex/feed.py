"""Normalize a paired stock/option observation from Sterling Kite full ticks.

This is a pure adapter, not a WebSocket subscriber. It preserves per-instrument
receipt clocks and rejects data from the wrong connection or cash instrument.
"""
from decimal import Decimal
from typing import Mapping

from .momentum import Observation
from .scanner import Candidate, Snapshot, _decimal


def pair(candidate: Candidate, option: Snapshot, spot: Snapshot, *,
         stock_tokens: Mapping[str, int], active_epoch: int,
         now_ms: int, now_unix_ms: int, max_spot_age_ms: int,
         max_exchange_age_ms: int) -> Observation:
    c = candidate.contract
    s, o = spot.tick, option.tick
    token = stock_tokens.get(c.underlying)
    if type(token) is not int or token <= 0 or token == c.token:
        raise ValueError("unverified underlying")
    if any(type(v) is not int or v < 0 for v in
           (option.epoch, spot.epoch, active_epoch, option.received_ms,
            spot.received_ms, now_ms, now_unix_ms,
            max_spot_age_ms, max_exchange_age_ms)):
        raise ValueError("invalid paired observation clocks")
    if not (spot.epoch == option.epoch == active_epoch):
        raise ValueError("mixed feed epochs")
    if o.get("instrument_token") != c.token or s.get("instrument_token") != token:
        raise ValueError("paired instrument mismatch")
    if s.get("tradable") is not True or s.get("mode") != "full" or o.get("mode") != "full":
        raise ValueError("full tradable paired data required")
    if not 0 <= now_ms - option.received_ms <= max_spot_age_ms:
        raise ValueError("stale option receipt")
    if not 0 <= option.received_ms - spot.received_ms <= max_spot_age_ms:
        raise ValueError("future or stale underlying receipt")
    for tick in (s, o):
        ts = tick.get("exchange_timestamp")
        if type(ts) is not int or ts <= 0 or not 0 <= now_unix_ms - ts * 1000 <= max_exchange_age_ms:
            raise ValueError("stale or missing exchange timestamp")
    if s["exchange_timestamp"] > o["exchange_timestamp"]:
        raise ValueError("underlying exchange observation from future")
    price = _decimal(s.get("last_price"))
    volume = o.get("volume_traded")
    if price <= 0 or type(volume) is not int or volume < 0:
        raise ValueError("invalid underlying price or option volume")
    # Caller must obtain candidate from assess(contract, option, ...) immediately
    # before pair; evaluate_snapshot revalidates matching depth and volume.
    return Observation(str(c.token), active_epoch, option.received_ms,
                       candidate.depth.sell_vwap, candidate.depth.buy_vwap,
                       price, volume)
