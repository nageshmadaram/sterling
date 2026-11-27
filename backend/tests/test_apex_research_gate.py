from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from app.engines.apex import PricePlan
from app.engines.apex.paper import Policy, Quote
from app.engines.apex.policy_comparison import Path, Scenario
from app.engines.apex.research_gate import Specification, evaluate


def cohort():
    plan = PricePlan(D("10"), D(".05"), D("9"))
    policy = Policy(1000, 10, 10, 100, 100, D("10"), D("1"), D("0"), D("10"), True)
    scenario = Scenario("fixed", True, D("1"))
    paths, sides = [], {}
    for day in range(1, 5):
        for side, token in (("CE", 1), ("PE", 2)):
            identity = f"{day}:{side}"
            prices = (D("9.95"), D("11.1"), D("11.1")) if side == "CE" else (
                D("9.95"), D("8.8"), D("8.7"))
            quotes = tuple(Quote(token, 1, i*10, b+D(".05"), b, True)
                           for i, b in enumerate(prices, 1))
            paths.append(Path(identity, date(2026, 11, day), plan, token, 1, 0, quotes, policy))
            sides[identity] = side
    spec = Specification(date(2026, 11, 3), D(".7"), 2, 2, 4, 2, 1, 2, 2)
    return paths, sides, scenario, spec


def test_frozen_gate_improves_synthetic_holdout_not_live_authority():
    paths, sides, scenario, spec = cohort()
    report = evaluate(paths, sides, scenario, spec)
    assert report["holdout_signals"] == 4
    assert report["selected_signals"] == 2
    assert report["descriptive_gate_pass"]
    assert D(report["net_delta_inr"]) > 0
    assert not report["live_eligible"]
    assert not report["calibrated"]
    assert not report["portfolio_validated"]


def test_missing_holdout_execution_blocks_gate():
    paths, sides, scenario, spec = cohort()
    paths[-1] = replace(paths[-1], quotes=())
    report = evaluate(paths, sides, scenario, spec)
    assert report["unresolved"] == 1
    assert report["net_delta_inr"] is None
    assert not report["descriptive_gate_pass"]
    assert "UNRESOLVED_HOLDOUT_EXECUTIONS" in report["failures"]


def test_holdout_outcome_cannot_change_fitted_probabilities():
    paths, sides, scenario, spec = cohort()
    before = evaluate(paths, sides, scenario, spec)
    paths[-1] = replace(paths[-1], quotes=())
    after = evaluate(paths, sides, scenario, spec)
    assert before["side_probability"] == after["side_probability"]


def test_insufficient_selected_support_and_duplicate_identity():
    paths, sides, scenario, spec = cohort()
    report = evaluate(paths, sides, scenario, replace(spec, min_selected_signals=3))
    assert "INSUFFICIENT_SELECTED_SUPPORT" in report["failures"]
    with pytest.raises(ValueError, match="cohort identity"):
        evaluate(paths+[paths[0]], sides, scenario, spec)


def test_probability_portfolio_gate_reallocates_capital_and_keeps_denominator():
    from app.engines.apex.probability_portfolio import evaluate as evaluate_portfolio
    from app.engines.apex.portfolio_replay import Budget
    paths,sides,scenario,spec = cohort()
    # Distinct clocks within each session; each shifted path retains its quotes.
    paths = [replace(p,signal_ms=100,quotes=tuple(replace(q,time_ms=q.time_ms+100)
                for q in p.quotes)) if sides[p.identity]=="CE" else p for p in paths]
    underlyings = {p.identity:f"STOCK{p.token}" for p in paths}
    report = evaluate_portfolio(paths,sides,underlyings,scenario,
        Budget(D("50000"),D("50000"),10),spec,
        sessions=[date(2026,11,3),date(2026,11,4),date(2026,11,5)])
    assert report["gated"]["original_signals"] == 4
    assert report["gated"]["probability_rejections"] == 2
    assert report["gated"]["sessions"] == 3
    assert report["gated"]["zero_opportunity_sessions"] == 1
    assert not report["live_eligible"] and not report["portfolio_validated"]


def test_probability_gate_never_fits_from_holdout_outcomes():
    from app.engines.apex.research_gate import fit_selection
    paths,sides,scenario,spec = cohort()
    before,_,selected = fit_selection(paths,sides,spec)
    paths[-1] = replace(paths[-1],quotes=())
    after,_,selected_after = fit_selection(paths,sides,spec)
    assert before.side_probabilities == after.side_probabilities
    assert [p.identity for p in selected] == [p.identity for p in selected_after]
