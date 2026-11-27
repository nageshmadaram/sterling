from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.engines.apex import PricePlan
from app.engines.apex.momentum import Observation, features
from app.engines.apex.entry import Rules, evaluate, continuation
from app.engines.apex.labels import Mark, Outcome, first_passage
from tests.test_apex_scanner import fixtures
from app.engines.apex.scanner import assess


def tape():
    return [Observation("123", 2, 100, D("9.80"), D("9.85"), D("100"), 100),
            Observation("123", 2, 200, D("9.90"), D("9.95"), D("100.1"), 200),
            Observation("123", 2, 300, D("10"), D("10.05"), D("100.2"), 400)]


def momentum(rows=None, option_type="CE"):
    return features(tape() if rows is None else rows, now_ms=310,
                    max_age_ms=20, max_gap_ms=150, option_type=option_type)


def test_momentum_direction_and_velocity():
    m = momentum()
    assert m.option_velocity == D("1")
    assert m.acceleration == 0
    assert m.volume_delta == 300
    assert m.underlying_return == D(".002")
    assert momentum(option_type="PE").underlying_return == D("-.002")
    assert continuation(m)
    assert not continuation(momentum(option_type="PE"))


@pytest.mark.parametrize("change", [
    {"epoch": 3}, {"instrument_id": "other"}, {"received_ms": 200},
    {"received_ms": 400}, {"cumulative_volume": 1},
    {"bid_vwap": D("NaN")}, {"ask_vwap": D("9")},
])
def test_bad_history(change):
    rows = tape()
    rows[-1] = replace(rows[-1], **change)
    with pytest.raises(ValueError):
        momentum(rows)


def test_entry_gate_and_risk():
    c, s, args = fixtures()
    candidate = assess(c, s, **args)
    rules = Rules(D(".5"), D(".001"), 100, D(".10"), D(".50"), D("1000"), D(".5"))
    decision = evaluate(candidate, momentum(), rules)
    assert decision.eligible
    assert decision.hypothetical_plan.entry == D("10.05")
    assert decision.hypothetical_plan.initial_stop == D("9.55")
    assert "PLANNED_LOSS_LIMIT" in evaluate(candidate, momentum(), replace(rules, max_loss_inr=D("100"))).reasons
    assert "UNDERLYING" in evaluate(candidate, momentum(option_type="PE"), rules).reasons


def label(marks):
    return first_passage(PricePlan(D("10"), D(".05"), D("9")),
                         marks=marks, entry_ms=100, horizon_ms=300,
                         max_gap_ms=100, epoch=2)


def test_first_passage_and_censoring():
    assert label([Mark(200,D("11"),2)]).outcome is Outcome.TARGET
    assert label([Mark(200,D("8.9"),2),Mark(300,D("11"),2)]).outcome is Outcome.STOP
    assert label([Mark(201,D("11"),2)]).outcome is Outcome.CENSORED
    assert label([Mark(200,D("11"),3)]).outcome is Outcome.CENSORED
    assert label([Mark(200,D("10"),2)]).outcome is Outcome.CENSORED
    assert label([Mark(200,D("10"),2),Mark(300,D("10"),2),Mark(400,D("10.2"),2)]).outcome is Outcome.TIMEOUT

def test_pipeline_binds_features_to_current_snapshot():
    from app.engines.apex.pipeline import evaluate_snapshot
    c, s, args = fixtures()
    s = replace(s, received_ms=300, tick={**s.tick, "volume_traded": 400})
    args["now_ms"] = 310
    rules = Rules(D(".5"), D(".001"), 100, D(".10"), D(".50"), D("1000"), D(".5"))
    assert evaluate_snapshot(c, s, tape(), rules, max_gap_ms=150, **args).entry.eligible
    rows = tape()
    rows[-1] = replace(rows[-1], bid_vwap=D("9.95"))
    with pytest.raises(ValueError, match="does not match"):
        evaluate_snapshot(c, s, rows, rules, max_gap_ms=150, **args)

def test_evidence_does_not_hide_missing_data():
    from app.engines.apex.evidence import summarize
    from app.engines.apex.labels import Label
    empty = summarize([])
    assert empty.observed_rate is None
    assert empty.worst_case_rate is None
    e = summarize([Label(Outcome.TARGET, 100, D("1")),
                   Label(Outcome.STOP, 100, D("-1")),
                   Label(Outcome.CENSORED, None, None)])
    assert e.observed_rate == D(".5")
    assert e.worst_case_rate == D(1)/3
    assert e.best_case_rate == D(2)/3


def test_optional_deceleration_veto_is_causal_and_preserves_baseline():
    c, s, args = fixtures()
    candidate = assess(c, s, **args)
    rules = Rules(D(".5"), D(".001"), 100, D(".10"), D(".50"), D("1000"), D(".5"))
    m = replace(momentum(), acceleration=D("-3"))
    assert continuation(m)
    assert evaluate(candidate, m, rules).eligible
    strict = replace(rules, max_deceleration=D("2"))
    assert not continuation(m, strict)
    assert "MOMENTUM_EXHAUSTION" in evaluate(candidate,m,strict).reasons
    assert continuation(replace(m,acceleration=D("-2")),strict)
    with pytest.raises(ValueError):
        replace(rules,max_deceleration=D("0"))


def test_parse_rules_preserves_optional_setting():
    from app.engines.apex.entry import parse_rules
    raw = dict(min_velocity=".5",min_underlying_return=".001",min_volume_delta=100,
               max_spread=".1",max_chase_points=".5",max_loss_inr="1000",stop_points=".5")
    assert parse_rules(raw).max_deceleration is None
    assert parse_rules(dict(raw,max_deceleration="2")).max_deceleration == D("2")
    with pytest.raises(ValueError):
        parse_rules(dict(raw,max_deceleration="NaN"))
