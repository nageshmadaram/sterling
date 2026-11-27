"""Predeclared option-side baseline comparison on chronological holdout data."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from .calibration import chronological_baseline, Baseline
from .dataset import ResearchRow
from .labels import Outcome


@dataclass(frozen=True)
class Comparison:
    baseline: Baseline
    side_probabilities: dict[str, Decimal]
    side_train_known: dict[str, int]
    holdout_known_brier: Decimal | None
    holdout_brier_bounds: tuple[Decimal, Decimal]
    paired_delta_bounds: tuple[Decimal, Decimal]
    calibrated: bool = False
    live_eligible: bool = False


def compare_option_side(
    rows: Iterable[ResearchRow], *, test_start: date,
    min_train_sessions: int, min_test_sessions: int, min_train_known: int,
    min_side_known: int, prior_strength: int,
) -> Comparison:
    """Compare one fixed CE/PE grouping against the global constant forecast.

    Fit only on resolved training outcomes, with shrinkage toward the global
    baseline. Unseen/undersupported sides use the global probability. Report
    paired Brier loss differences (side minus global), keeping each unknown
    label's possible values coupled across both forecasts. Bounds are not
    confidence intervals. The holdout must not be reused for model selection.
    """
    if any(type(x) is not int or x < 1 for x in (min_side_known, prior_strength)):
        raise ValueError("invalid grouping support")
    rows = list(rows)
    for row in rows:
        if not isinstance(row, ResearchRow) or row.features.get("option_type") not in {"CE", "PE"}:
            raise ValueError("invalid side feature")
    base = chronological_baseline((r.trial for r in rows), test_start=test_start,
                                  min_train_sessions=min_train_sessions,
                                  min_test_sessions=min_test_sessions,
                                  min_train_known=min_train_known)
    p = base.probability
    known = {"CE": 0, "PE": 0}
    wins = {"CE": 0, "PE": 0}
    for row in rows:
        t = row.trial
        if t.session < test_start and t.outcome is not Outcome.CENSORED:
            side = row.features["option_type"]
            known[side] += 1
            wins[side] += int(t.outcome is Outcome.TARGET)
    predictions = {s: (Decimal(wins[s]) + prior_strength * p) /
                      (known[s] + prior_strength) if known[s] >= min_side_known else p
                   for s in known}
    lo = hi = dlo = dhi = observed = Decimal(0)
    n = resolved = 0
    for row in rows:
        t = row.trial
        if t.session < test_start:
            continue
        n += 1
        q = predictions[row.features["option_type"]]
        options = (0, 1) if t.outcome is Outcome.CENSORED else (int(t.outcome is Outcome.TARGET),)
        errors = [(q-y)**2 for y in options]
        deltas = [(q-y)**2 - (p-y)**2 for y in options]
        lo += min(errors)
        hi += max(errors)
        dlo += min(deltas)
        dhi += max(deltas)
        if len(options) == 1:
            observed += errors[0]
            resolved += 1
    return Comparison(base, predictions, known, observed/resolved if resolved else None,
                      (lo/n, hi/n), (dlo/n, dhi/n))
