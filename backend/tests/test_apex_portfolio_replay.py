from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from app.engines.apex import PricePlan
from app.engines.apex.paper import Policy, Quote
from app.engines.apex.policy_comparison import Path, Scenario
from app.engines.apex.portfolio_replay import Budget, simulate


def path(name, start, token=1, day=1):
    plan = PricePlan(D("10"), D(".05"), D("9"))
    policy = Policy(1000, 10, 10, 100, 100, D("10"), D("1"), D("0"), D("10"), True)
    quotes = tuple(Quote(token, 1, start+i*10, bid+D(".05"), bid, True)
                   for i,bid in enumerate(map(D, ("9.95","11.1","11.1")),1))
    return Path(name,date(2026,11,day),plan,token,1,start,quotes,policy)


def evaluate(paths, budget=Budget(D("50000"),D("50000"),10,1)):
    return simulate(paths,{p.identity:f"STOCK{p.token}" for p in paths},
                    Scenario("fixed",True,D("1")),budget)


def test_overlapping_trade_rejected_until_causal_exit():
    report = evaluate([path("a",100),path("b",120,2),path("c",130,3),path("d",131,4)])
    assert [x["status"] for x in report["ledger"]] == [
        "CLOSED","RISK_REJECTED","RISK_REJECTED","CLOSED"]
    assert report["ledger"][0]["resolved_ms"] == 130
    assert report["complete_net_inr"] == "2180.00"
    assert not report["live_eligible"]


def test_reserve_full_premium_and_cost_not_stop_distance():
    report = evaluate([path("a",100),path("b",120,2)],
                      Budget(D("20020"),D("15000"),10,2))
    assert report["risk_rejections"] == 1
    assert report["ledger"][0]["reserved_inr"] == "10010"


def test_missing_quotes_retain_capital_and_block_next_session():
    report = evaluate([replace(path("a",100),quotes=()),path("b",120,2),path("c",100,3,2)])
    assert [x["status"] for x in report["ledger"]] == [
        "UNRESOLVED","RISK_REJECTED","BLOCKED_PRIOR_SESSION"]
    assert report["complete_net_inr"] is None
    assert report["daily"][0]["retained_reservations"] == 1


def test_reject_ambiguous_signal_clock_and_duplicate_identity():
    with pytest.raises(ValueError,match="simultaneous"):
        evaluate([path("a",100),path("b",100,2)])
    with pytest.raises(ValueError,match="identities"):
        evaluate([path("a",100),path("a",200,2)])


def test_reject_reversed_quote_clock():
    p = path("a",100)
    with pytest.raises(ValueError,match="nonmonotonic"):
        evaluate([replace(p,quotes=tuple(reversed(p.quotes)))])


def test_loss_reduces_available_capital_next_session():
    p = path("a",100)
    q = tuple(Quote(1,1,100+i*10,bid+D(".05"),bid,True)
              for i,bid in enumerate(map(D,("9.95","8.8","8.7")),1))
    report = evaluate([replace(p,quotes=q),path("b",100,2,2)],
                      Budget(D("11000"),D("11000"),10,1))
    assert report["ledger"][0]["status"] == "CLOSED"
    assert report["ledger"][1]["status"] == "RISK_REJECTED"
    assert D(report["realized_drawdown_inr"]) == D("1310")


def test_zero_opportunity_sessions_remain_in_denominator():
    p = path("a",100)
    result = simulate([p],{"a":"STOCK"},Scenario("fixed",True,D("1")),
                      Budget(D("50000"),D("50000"),10),sessions=[p.session,date(2026,11,2)])
    assert result["sessions"] == 2
    assert result["zero_opportunity_sessions"] == 1
    assert D(result["observed_net_per_session_inr"]) == D("545")
    assert result["daily"][1]["opportunities"] == 0
    assert not result["portfolio_validated"]


def test_empty_observed_cohort_is_not_a_validated_strategy():
    result = simulate([],{},Scenario("fixed",True,D("1")),
                      Budget(D("50000"),D("50000"),10),sessions=[date(2026,11,1)])
    assert result["observed_net_per_session_inr"] == "0"
    assert result["zero_opportunity_sessions"] == 1
    assert not result["full_opportunity_universe"]
    assert not result["live_eligible"]


def test_declared_sessions_cannot_exclude_observed_signal():
    p = path("a",100)
    with pytest.raises(ValueError,match="declared session"):
        simulate([p],{"a":"STOCK"},Scenario("fixed",True,D("1")),
                 Budget(D("50000"),D("50000"),10),sessions=[date(2026,11,2)])


def test_simultaneous_signals_use_capture_sequence_not_input_order():
    a = replace(path("a",100),signal_sequence=4)
    b = replace(path("b",100,2),signal_sequence=5)
    report = evaluate([b,a])
    assert [(r["identity"],r["status"]) for r in report["ledger"]] == [
        ("a","CLOSED"),("b","RISK_REJECTED")]
    assert report == evaluate([a,b])


def test_sequence_does_not_release_same_clock_settlement_early():
    a = replace(path("a",100),signal_sequence=1)
    b = replace(path("b",130,2),signal_sequence=10)
    c = replace(path("c",131,3),signal_sequence=11)
    assert [r["status"] for r in evaluate([c,b,a])["ledger"]] == [
        "CLOSED","RISK_REJECTED","CLOSED"]


def test_invalid_or_conflicting_capture_sequence_is_rejected():
    a = replace(path("a",100),signal_sequence=2)
    b = replace(path("b",101,2),signal_sequence=1)
    with pytest.raises(ValueError,match="inconsistent capture"):
        evaluate([a,b])
    with pytest.raises(ValueError,match="simultaneous"):
        evaluate([a,replace(b,signal_ms=100,signal_sequence=2)])
    with pytest.raises(ValueError,match="invalid capture"):
        evaluate([replace(a,signal_sequence=True)])
