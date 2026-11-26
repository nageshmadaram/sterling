"""Descriptive target-first estimates, not live trade recommendations."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .labels import Label, Outcome


@dataclass(frozen=True)
class Evidence:
    total: int
    target: int
    stop: int
    timeout: int
    censored: int
    observed_rate: Decimal | None
    worst_case_rate: Decimal | None
    best_case_rate: Decimal | None


def summarize(labels: Iterable[Label]) -> Evidence:
    """Report identification bounds; these are not confidence intervals.

    Censored observations may be selectively missing. Never discard them
    from the denominator when claiming a conservative target-hit rate.
    Correlated events require session-aware statistical validation elsewhere.
    """
    counts = {state: 0 for state in Outcome}
    for label in labels:
        if not isinstance(label.outcome, Outcome):
            raise ValueError("unknown outcome")
        counts[label.outcome] += 1
    total = sum(counts.values())
    wins = counts[Outcome.TARGET]
    censored = counts[Outcome.CENSORED]
    known = total - censored
    return Evidence(total, wins, counts[Outcome.STOP], counts[Outcome.TIMEOUT],
                    censored, Decimal(wins) / known if known else None,
                    Decimal(wins) / total if total else None,
                    Decimal(wins + censored) / total if total else None)
