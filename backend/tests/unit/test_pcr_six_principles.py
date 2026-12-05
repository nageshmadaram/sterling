from copy import deepcopy
from datetime import datetime
import pytest

from app.engines.pcr.six_principles import evaluate, pain_reference
from app.engines.pcr.sampled_replay import ReplayError

T = int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
EXP = "2026-11-26"


def frame(i):
    t = T+i*60_000
    row = {"strike":100}
    for side,token,oi,price,vol,iv in (
        ("call",1,100-i*10,10+i,100+i*10,15+i),
        ("put",2,100+i*10,10-i,200+i*20,18+i),
    ):
        row.update({side+"_symbol":side.upper(),side+"_token":token,
                    side+"_units":50,side+"_asof_ms":t,side+"_oi":oi,
                    side+"_price":price,side+"_volume":vol,side+"_iv":iv})
    return {"kind":"chain","provider":"kite","quote_evidence_version":1,
            "underlying":"NIFTY","exchange":"NFO","asof_ms":t,
            "spot":100+i,"spot_asof_ms":t,
            "expiries":[{"expiry":EXP,"rows":[row]}]}


def sample():
    return [frame(i) for i in range(3)]


def run(frames):
    return evaluate(frames,expiry=EXP,session_allowed=lambda t,e:True)


def test_canonical_dynamics_and_quadrants():
    r=run(sample())
    assert r["qualified"] is False
    assert r["fresh_oi"]["addition_imbalance"]==1
    assert r["fresh_oi"]["reduction_imbalance"]==1
    assert r["fresh_oi"]["addition_pcr"] is None
    assert r["fresh_oi"]["reduction_pcr"]==0
    assert r["fresh_oi"]["addition_sign_persistent"] is True
    assert r["fresh_oi"]["reduction_sign_persistent"] is True
    assert r["oi_dynamics"]["absolute_change"]=={"call":-10,"put":10}
    assert r["oi_dynamics"]["relative_change"]["call"]==pytest.approx(-10/90)
    assert r["oi_dynamics"]["pcr_velocity_per_minute"]==pytest.approx(1.5-110/90)
    assert r["oi_dynamics"]["pcr_acceleration_per_minute2"]==pytest.approx(1.5-2*(110/90)+1)
    assert r["price_oi"]["rows"][0]["call"]["quadrant"]=="premium_up_oi_down"
    assert r["price_oi"]["rows"][0]["put"]["quadrant"]=="premium_down_oi_up"
    assert r["pcr_iv"]["oi_pcr"]==1.5
    assert r["pcr_iv"]["cumulative_volume_pcr"]==2
    assert r["pcr_iv"]["interval_volume_pcr"]==2
    assert r["pcr_iv"]["reported_atm_skew_pp"]==3
    assert r["pcr_iv"]["reported_atm_call_change_pp"]==1
    assert r["pcr_iv"]["iv_term_structure"] is None
    assert r["price_action"]["futures"] is None
    assert r["price_action"]["breadth"] is None
    assert r["max_pain"]["settlement_prediction"] is False


def test_zero_oi_missing_iv_and_regressing_volume_are_unknown():
    frames=sample()
    for f in frames:
        row=f["expiries"][0]["rows"][0]
        row.update(call_oi=0,put_oi=0,call_iv=None,put_iv=None)
    frames[-1]["expiries"][0]["rows"][0]["put_volume"]=10
    r=run(frames)
    assert r["fresh_oi"]["addition_imbalance"] is None
    assert r["fresh_oi"]["reduction_imbalance"] is None
    assert r["pcr_iv"]["oi_pcr"] is None
    assert r["pcr_iv"]["interval_volume_pcr"] is None
    assert r["pcr_iv"]["reported_atm_skew_pp"] is None
    assert r["oi_dynamics"]["pcr_velocity_per_minute"] is None
    assert r["oi_dynamics"]["pcr_acceleration_per_minute2"] is None
    assert r["max_pain"] is None


def test_visible_pain_objective_matches_brute_force_and_preserves_ties():
    rows={90:{"call":{"oi":100},"put":{"oi":0}},
          100:{"call":{"oi":10},"put":{"oi":20}},
          110:{"call":{"oi":0},"put":{"oi":100}}}
    result=pain_reference({"rows":rows})
    assert result["minimizing_listed_strikes"]==[100]
    assert result["objective"]==2000
    rows={100:{"call":{"oi":20},"put":{"oi":0}},
          110:{"call":{"oi":0},"put":{"oi":20}}}
    result=pain_reference({"rows":rows})
    assert result["minimizing_listed_strikes"]==[100,110]
    assert result["objective"]==200


@pytest.mark.parametrize("mutation",[
    lambda f:f[-1]["expiries"][0]["rows"][0].update(call_token=99),
    lambda f:f[-1].update(spot_asof_ms=None),
    lambda f:f[-1]["expiries"][0]["rows"][0].update(call_asof_ms=T),
    lambda f:f[-1].update(exchange="BFO"),
    lambda f:f.reverse(),
    lambda f:f.append(deepcopy(f[-1])),
])
def test_scope_identity_chronology_fail_closed(mutation):
    frames=sample()
    mutation(frames)
    with pytest.raises(ReplayError):
        run(frames)
