from datetime import date
from decimal import Decimal as D
import pytest

from app.engines.apex import PricePlan
from app.engines.apex.paper import Policy, Quote
from app.engines.apex.policy_comparison import Path, Scenario, compare


def path(key, day, quotes):
    return Path(key,date(2026,11,day),PricePlan(D("10"),D(".05"),D("9")),12,1,0,
                tuple(Quote(12,1,t,D(b),D(s),True) for t,b,s in quotes),
                Policy(1000,100,100,1000,250,D("10"),D(".5"),D(".05"),D("100")))


FULL = [(100,"9.95","9.9"),(200,"11.2","11.1"),(300,"13.1","13"),
        (400,"12.5","12.4"),(500,"12.4","12.3")]
BASE = Scenario("target",True,D(".5"))
ADAPTIVE = Scenario("adaptive",False,D(".5"))


def run(paths, scenarios=(BASE,ADAPTIVE)):
    return compare(paths,scenarios,first_test_day=date(2026,11,20),min_test_sessions=1)


def test_paired_comparison_uses_holdout_only():
    r = run([path("dev",17,[]),path("test",20,FULL)])
    assert r["holdout_signals"] == 1
    assert r["scenarios"]["target"]["net_observed_inr"] == "2850.00"
    assert r["scenarios"]["adaptive"]["net_observed_inr"] == "2150.00"
    assert D(r["scenarios"]["adaptive"]["paired_net_delta_per_signal_inr"]) == -700
    assert not r["live_eligible"] and not r["portfolio_validated"]


def test_truncated_paths_prevent_claimed_paired_expectancy():
    r = run([path("dev",17,FULL),path("test",20,FULL[:3])])
    a = r["scenarios"]["adaptive"]
    assert a["paired_missing"] == 1
    assert a["paired_net_delta_per_signal_inr"] is None


def test_empty_path_is_unknown_not_zero_return():
    r = run([path("dev",17,FULL),path("test",20,[])])
    assert r["scenarios"]["target"]["unresolved"] == 1


def test_cost_stress_and_duplicate_paths():
    stressed = Scenario("cost",True,D(".5"),additional_cost_inr=D("200"))
    a,b = path("dev",17,FULL),path("test",20,FULL)
    assert D(run([a,b],(BASE,stressed))["scenarios"]["cost"]["paired_net_delta_per_signal_inr"]) == -200
    with pytest.raises(ValueError,match="duplicate"):
        run([a,b,b])


def test_adaptive_scenario_uses_same_compiler_as_portfolio():
    from app.engines.apex.adaptive_trail import VolatilityTrail
    from app.engines.apex.policy_comparison import scenario_policy
    from app.engines.apex.portfolio_replay import Budget, simulate
    candidate = path("test",20,FULL)
    spec = Scenario("volatility",False,D(".5"),
                    volatility_trail=VolatilityTrail(2,D("2"),D("2"),D("3")),
                    protect_net_point=True)
    compiled = scenario_policy(candidate,spec)
    assert compiled.volatility_trail == spec.volatility_trail
    assert compiled.protect_net_point
    report = run([path("dev",17,FULL),candidate],(BASE,spec))
    portfolio = simulate([candidate],{"test":"STOCK"},spec,Budget(D("50000"),D("50000"),10))
    assert report["scenarios"][spec.name]["net_observed_inr"] == portfolio["observed_net_inr"]
