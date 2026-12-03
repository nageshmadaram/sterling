from copy import deepcopy
from app.engines.pcr.research_parity import parity_scenario
from app.engines.pcr.research_pricing import PricingInputs, premium


def fixture():
    now = 1_800_000_000_000
    expiry = now + 7*86_400_000
    d = .999
    rows = []
    for i, k in enumerate([98, 100, 102]):
        r = {"strike": k}
        for j, (side, code) in enumerate([("call", "CE"), ("put", "PE")]):
            p = premium(PricingInputs(100,k,7/365,d,code),.25)
            r.update({side+"_symbol":f"{k}{code}",side+"_token":2*i+j+1,
                      side+"_asof_ms":now,side+"_bid":p-.01,side+"_ask":p+.01})
        rows.append(r)
    return rows, d, expiry, now


def test_conditional_parity_iv_bounds_include_known_fixture():
    rows,d,expiry,_ = fixture()
    got = parity_scenario(rows, discount=d, expiry_ms=expiry)
    assert got["forward_low"] <= 100 <= got["forward_high"]
    assert abs(got["forward_mid_scenario"]-100)<1e-9
    assert got["signal_eligible"] is False
    for r in got["contracts"]:
        assert abs(r["iv_at_mid_forward"]["iv_mid"]-.25)<1e-9
        assert r["conditional_iv_bounds"][0]<=.25<=r["conditional_iv_bounds"][1]


def test_parity_rejects_inconsistent_missing_or_unsynchronized_inputs():
    rows,d,expiry,now = fixture()
    for change in ("skew","duplicate","crossed","inconsistent","token","missing"):
        bad=deepcopy(rows)
        if change=="skew":bad[0]["put_asof_ms"]+=2001
        if change=="duplicate":bad[1]["strike"]=bad[0]["strike"]
        if change=="crossed":bad[0]["call_bid"]=bad[0]["call_ask"]+1
        if change=="inconsistent":bad[0]["call_bid"]+=2;bad[0]["call_ask"]+=2
        if change=="token":bad[0]["put_token"]=None
        if change=="missing":bad[0]["put_bid"]=None
        assert parity_scenario(bad,discount=d,expiry_ms=expiry) is None
    assert parity_scenario(rows,discount=0,expiry_ms=expiry) is None
    assert parity_scenario(rows,discount=d,expiry_ms=now) is None
