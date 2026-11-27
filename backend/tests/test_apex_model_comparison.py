from datetime import date
from decimal import Decimal as D

from app.engines.apex.calibration import Trial
from app.engines.apex.dataset import ResearchRow
from app.engines.apex.labels import Outcome
from app.engines.apex.model_comparison import compare_option_side


def row(key, day, side, outcome):
    return ResearchRow(Trial(key,date(2026,11,day),outcome),12,{"option_type":side},"UNRESOLVED")


def run(rows, **overrides):
    kwargs = dict(test_start=date(2026,11,20),min_train_sessions=2,
                  min_test_sessions=1,min_train_known=2,min_side_known=1,prior_strength=1)
    kwargs.update(overrides)
    return compare_option_side(rows, **kwargs)


def train():
    return [row("a",17,"CE",Outcome.TARGET),row("b",18,"PE",Outcome.STOP)]


def test_holdout_cannot_change_side_forecasts():
    a = run(train()+[row("c",20,"CE",Outcome.TARGET)])
    b = run(train()+[row("c",20,"CE",Outcome.STOP)])
    assert a.side_probabilities == b.side_probabilities == {"CE":D(".75"),"PE":D(".25")}
    assert a.paired_delta_bounds == (D("-.1875"),D("-.1875"))
    assert b.paired_delta_bounds == (D(".3125"),D(".3125"))
    assert not a.calibrated and not a.live_eligible


def test_unknown_labels_are_coupled_in_comparison():
    result = run(train()+[row("c",20,"CE",Outcome.CENSORED)])
    assert result.holdout_known_brier is None
    assert result.holdout_brier_bounds == (D(".0625"),D(".5625"))
    assert result.paired_delta_bounds == (D("-.1875"),D(".3125"))


def test_unsupported_side_falls_back_to_global_probability():
    result = run(train()+[row("c",20,"CE",Outcome.TARGET)],min_side_known=2)
    assert result.side_probabilities == {"CE":D(".5"),"PE":D(".5")}
    assert result.paired_delta_bounds == (D(0),D(0))
