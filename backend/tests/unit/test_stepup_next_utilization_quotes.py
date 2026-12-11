from scripts.stepup_next_utilization_quotes import UtilizationPolicy, LANES


def test_cash_rank_is_separate_from_stagnation_and_rotation():
    a,b,c=(UtilizationPolicy(l,20000,25,lambda _:None) for l in LANES)
    econ={"underlying_rr":2,"required_cash_inr":10000}
    assert a.ranking_score(econ)==2/1.5
    assert b.ranking_score(econ)==c.ranking_score(econ)==2


def test_missing_position_cannot_trigger_stagnation():
    p=UtilizationPolicy(LANES[1],20000,25,lambda _:None)
    assert p.mark({}, {}, None) is None
    p.evaluate_stagnation(None,None)
    assert not p.audit
