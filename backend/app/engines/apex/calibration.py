"""Chronological research baseline; no admission or order authority."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from .labels import Outcome


@dataclass(frozen=True)
class Trial:
    trial_id: str
    session: date
    outcome: Outcome

    def __post_init__(self):
        if not isinstance(self.trial_id, str) or not self.trial_id.strip():
            raise ValueError("missing trial identity")
        if type(self.session) is not date or not isinstance(self.outcome, Outcome):
            raise ValueError("invalid session or outcome")


@dataclass(frozen=True)
class Baseline:
    train_sessions: int
    train_total: int
    train_known: int
    test_sessions: int
    test_total: int
    test_known: int
    probability: Decimal
    train_target_bounds: tuple[Decimal, Decimal]
    test_target_bounds: tuple[Decimal, Decimal]
    test_brier_known: Decimal | None
    test_brier_bounds: tuple[Decimal, Decimal]
    # A fitted descriptive baseline is not a validated probability model.
    calibrated: bool = False
    live_eligible: bool = False


def chronological_baseline(
    trials: Iterable[Trial], *, test_start: date,
    min_train_sessions: int, min_test_sessions: int, min_train_known: int,
) -> Baseline:
    """Fit a Laplace-smoothed constant forecast on strictly earlier sessions.

    The cutoff and minimum support must be fixed before inspecting outcomes.
    One input trial represents one unique signal with an outcome observable
    within its session. Censored outcomes are unknown, not failures. The
    returned bounds are partial-identification bounds, not confidence intervals.
    Do not optimize or choose trading thresholds using the held-out results.
    """
    if type(test_start) is not date:
        raise ValueError("invalid holdout date")
    if any(type(n) is not int or n < 1 for n in
           (min_train_sessions, min_test_sessions, min_train_known)):
        raise ValueError("invalid minimum support")
    train, test = [], []
    seen = set()
    for trial in trials:
        if not isinstance(trial, Trial) or trial.trial_id in seen:
            raise ValueError("invalid or duplicate trial")
        seen.add(trial.trial_id)
        (train if trial.session < test_start else test).append(trial)
    ts = len({x.session for x in train})
    vs = len({x.session for x in test})
    if ts < min_train_sessions or vs < min_test_sessions:
        raise ValueError("insufficient distinct sessions")

    def counts(rows):
        wins = sum(x.outcome is Outcome.TARGET for x in rows)
        unknown = sum(x.outcome is Outcome.CENSORED for x in rows)
        return wins, unknown, len(rows) - unknown

    def bounds(rows, wins, unknown):
        return Decimal(wins) / len(rows), Decimal(wins + unknown) / len(rows)

    tw, tu, tk = counts(train)
    vw, vu, vk = counts(test)
    if tk < min_train_known:
        raise ValueError("insufficient resolved training trials")
    p = Decimal(tw + 1) / (tk + 2)
    win_error, loss_error = (1 - p) ** 2, p ** 2
    known_error = vw * win_error + (vk - vw) * loss_error
    lo = (known_error + vu * min(win_error, loss_error)) / len(test)
    hi = (known_error + vu * max(win_error, loss_error)) / len(test)
    return Baseline(ts, len(train), tk, vs, len(test), vk, p,
                    bounds(train, tw, tu), bounds(test, vw, vu),
                    known_error / vk if vk else None, (lo, hi))
