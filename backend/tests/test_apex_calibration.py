from datetime import date
from decimal import Decimal

import pytest

from app.engines.apex.calibration import Trial, chronological_baseline
from app.engines.apex.labels import Outcome


def d(day):
    return date(2026, 11, day)


def evaluate(rows):
    return chronological_baseline(rows, test_start=d(20),
                                  min_train_sessions=2,
                                  min_test_sessions=1,
                                  min_train_known=2)


def trial(key, day, outcome):
    return Trial(key, d(day), outcome)


def base():
    return [trial("a", 17, Outcome.TARGET),
            trial("b", 18, Outcome.STOP),
            trial("c", 18, Outcome.CENSORED)]


def test_holdout_outcomes_do_not_change_forecast():
    win = evaluate(base() + [trial("d", 20, Outcome.TARGET)])
    loss = evaluate(base() + [trial("d", 20, Outcome.STOP)])
    assert win.probability == loss.probability == Decimal("0.5")
    assert win.train_target_bounds == (Decimal(1)/3, Decimal(2)/3)
    assert not win.calibrated and not win.live_eligible


def test_censored_holdout_preserves_denominator_and_brier_bounds():
    rows = [trial("a", 17, Outcome.TARGET),
            trial("b", 18, Outcome.TARGET),
            trial("c", 20, Outcome.CENSORED),
            trial("d", 20, Outcome.STOP)]
    result = evaluate(rows)
    assert result.probability == Decimal("0.75")
    assert result.test_target_bounds == (Decimal(0), Decimal("0.5"))
    assert result.test_brier_known == Decimal("0.5625")
    assert result.test_brier_bounds == (Decimal("0.3125"), Decimal("0.5625"))


def test_all_censored_holdout_is_not_false_evidence():
    result = evaluate(base() + [trial("d", 20, Outcome.CENSORED)])
    assert result.test_brier_known is None
    assert result.test_target_bounds == (Decimal(0), Decimal(1))


def test_insufficient_sessions_and_duplicates_rejected():
    with pytest.raises(ValueError, match="sessions"):
        evaluate(base())
    with pytest.raises(ValueError, match="duplicate"):
        evaluate(base() + [trial("a", 20, Outcome.STOP)])
    with pytest.raises(ValueError, match="resolved"):
        evaluate([trial("a", 17, Outcome.CENSORED),
                  trial("b", 18, Outcome.STOP),
                  trial("c", 20, Outcome.TARGET)])
