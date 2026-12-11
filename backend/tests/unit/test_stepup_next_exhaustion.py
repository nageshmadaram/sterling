from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES, rank_economics
from scripts.stepup_next_exit_ablation import protection


def row(px):
    return {"symbol":"INFY","data_eligible":True,"trigger_time":"09:20:00",
            "transitions":1,"status":"WATCH","direction":"BUY","entry":1000,
            "ltp":px,"stop":995,"target":1020,"momentum_r":.5,
            "efficiency":.7,"reward_risk":2.0}


def test_exhaustion_is_separate_from_confirmed_control():
    p = [ExhaustionPolicy(l,20000,25,lambda _:None) for l in LANES]
    assert all(x.eligible(row(1003)) for x in p)
    assert p[0].eligible(row(1015))
    assert not p[1].eligible(row(1015))
    assert not p[2].eligible(row(1015))


def test_friction_rank_penalizes_more_expensive_execution():
    c = {"key":"NFO:INFYCE","lot_size":500}
    a = rank_economics(row(1003),c,(19.95,20,500,500),.0025)
    b = rank_economics(row(1003),c,(19.75,20,500,500),.0025)
    assert a["required_cash_inr"] == b["required_cash_inr"]
    assert a["friction_weighted_score"] > b["friction_weighted_score"]
    assert a["initial_friction_inr"] < b["initial_friction_inr"]


def test_leading_exit_never_trails():
    u,p = protection("initial_only","BUY",100,95,120,100,100)
    assert p.observe(2000) is None and p.stop_net_inr == -500
    assert u.observe(115) is None and u.stop == 95
    assert u.observe(120) == "underlying_target"
