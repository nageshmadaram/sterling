"""Compose scanner, causal features and entry baseline for paper research.

No order calls. The caller supplies an authoritative, owner-scoped instrument
master and a complete timestamped observation window from one feed epoch.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Mapping, Sequence

from .entry import EntryDecision, Rules, evaluate
from .momentum import Momentum, Observation, features
from .scanner import Candidate, Contract, Snapshot, assess


@dataclass(frozen=True)
class Evaluation:
    candidate: Candidate
    momentum: Momentum
    entry: EntryDecision


def evaluate_snapshot(contract: Contract, snapshot: Snapshot,
                      history: Sequence[Observation], rules: Rules, *,
                      stock_tokens: Mapping[str, int], session_date: date,
                      active_epoch: int, now_ms: int, now_unix_ms: int,
                      max_receipt_age_ms: int, max_exchange_age_ms: int,
                      max_gap_ms: int, capital_limit: Decimal,
                      max_friction_points: Decimal,
                      min_lot: int = 1000) -> Evaluation:
    candidate = assess(contract, snapshot, stock_tokens=stock_tokens,
                       session_date=session_date, active_epoch=active_epoch,
                       now_ms=now_ms, now_unix_ms=now_unix_ms,
                       max_receipt_age_ms=max_receipt_age_ms,
                       max_exchange_age_ms=max_exchange_age_ms,
                       capital_limit=capital_limit,
                       max_friction_points=max_friction_points, min_lot=min_lot)
    if not history:
        raise ValueError("missing causal momentum history")
    last = history[-1]
    if (last.instrument_id != str(contract.token) or
            last.epoch != snapshot.epoch or last.received_ms != snapshot.received_ms or
            last.bid_vwap != candidate.depth.sell_vwap or
            last.ask_vwap != candidate.depth.buy_vwap or
            last.cumulative_volume != snapshot.tick.get("volume_traded")):
        raise ValueError("momentum history does not match current snapshot")
    m = features(history, now_ms=now_ms, max_age_ms=max_receipt_age_ms,
                 max_gap_ms=max_gap_ms, option_type=contract.option_type)
    return Evaluation(candidate, m, evaluate(candidate, m, rules))
