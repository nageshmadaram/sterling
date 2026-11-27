from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.ranking import Ranking, validate_window


def candidate(token, underlying="ABC", friction=".1"):
    return NS(contract=NS(token=token,underlying=underlying),
              friction_points=D(friction),capital=D("10000"))


def momentum(velocity="2"):
    return NS(option_velocity=D(velocity),underlying_return=D(".002"))


def test_relative_rank_friction_and_expiration():
    r = Ranking(100)
    r.observe(candidate(1),momentum(),100)
    r.observe(candidate(2,"XYZ",".2"),momentum("3"),120)
    assert r.position(2,120) == {"rank":2,"peers":2,"score":"15"}
    assert r.position(2,201)["rank"] == 1
    r.invalidate_underlying("XYZ")
    assert r.ordered(201) == []


def test_ties_and_future_observations():
    r = Ranking(100)
    r.observe(candidate(2),momentum(),100)
    r.observe(candidate(1),momentum(),100)
    assert [x.token for x in r.ordered(100)] == [1,2]
    assert r.ordered(99) == []
    with pytest.raises(ValueError):
        validate_window(101,100)


def test_rank_gate_is_explicit_and_unknown_evidence_rejected():
    from app.engines.apex.policy_comparison import Scenario, rank_admitted
    p = NS(opportunity_rank={"rank":2,"peers":3})
    assert rank_admitted(p,Scenario("base",True,D("1")))
    gate = Scenario("rank",True,D("1"),require_top_rank=True)
    assert not rank_admitted(p,gate)
    p.opportunity_rank = {"rank":1,"peers":3}
    assert rank_admitted(p,gate)
    p.opportunity_rank = None
    with pytest.raises(ValueError,match="ranking evidence"):
        rank_admitted(p,gate)


def test_abstention_is_not_execution_nonfill():
    from datetime import date
    from app.engines.apex.policy_comparison import Scenario, _trial
    from app.engines.apex.validation import summarize
    p = NS(session=date(2026,11,27),identity="a",opportunity_rank={"rank":2,"peers":3})
    t = _trial(p,Scenario("rank",True,D("1"),require_top_rank=True))
    result = summarize([t])
    assert result["signals"] == 1 and result["abstained"] == 1
    assert result["no_fill"] == 0 and result["unresolved"] == 0
    assert D(result["observed_net_per_signal_inr"]) == 0


def test_status_snapshot_never_mutates_strategy_state():
    r = Ranking(100)
    r.observe(candidate(1),momentum(),100)
    before = dict(r.rows)
    assert r.snapshot(201) == []
    assert r.snapshot(99) == []
    assert r.rows == before
    assert r.position(1,100)["rank"] == 1
    assert r.ordered(201) == []
    assert not r.rows
