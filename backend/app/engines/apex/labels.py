"""First-passage labels for observed research paths, never broker fills."""
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Sequence

from . import PricePlan, _positive


class Outcome(str, Enum):
    TARGET = "TARGET_OBSERVED"
    STOP = "STOP_OBSERVED"
    TIMEOUT = "TIMEOUT_OBSERVED"
    CENSORED = "CENSORED"


@dataclass(frozen=True)
class Mark:
    time_ms: int
    bid_vwap: Decimal
    epoch: int


@dataclass(frozen=True)
class Label:
    outcome: Outcome
    elapsed_ms: int | None
    observed_points: Decimal | None


def first_passage(plan: PricePlan, *, marks: Sequence[Mark], entry_ms: int,
                  horizon_ms: int, max_gap_ms: int, epoch: int) -> Label:
    """Label a single exact-contract, full-lot observation path.

    The caller must establish instrument identity and the causal entry point.
    Gaps/disconnections before a known outcome are censored, not losses or
    successes. A timeout requires an observation at the horizon, not after it.
    """
    if any(type(v) is not int or v < 0 for v in
           (entry_ms, horizon_ms, max_gap_ms, epoch)) or not horizon_ms or not max_gap_ms:
        raise ValueError("invalid label clocks")
    prev = entry_ms
    unknown = Label(Outcome.CENSORED, None, None)
    for mark in marks:
        _positive(mark.bid_vwap)
        if (type(mark.time_ms) is not int or type(mark.epoch) is not int or
                mark.epoch != epoch or not 0 < mark.time_ms - prev <= max_gap_ms):
            return unknown
        elapsed = mark.time_ms - entry_ms
        if elapsed > horizon_ms:
            return unknown
        points = mark.bid_vwap - plan.entry
        if mark.bid_vwap <= plan.initial_stop:
            return Label(Outcome.STOP, elapsed, points)
        if plan.target_observed(mark.bid_vwap):
            return Label(Outcome.TARGET, elapsed, points)
        if elapsed == horizon_ms:
            return Label(Outcome.TIMEOUT, elapsed, points)
        prev = mark.time_ms
    return unknown
