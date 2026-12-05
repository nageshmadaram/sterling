from copy import deepcopy
import pytest
from app.engines.pcr.continuation import discover, experiment
from app.engines.pcr.sampled_replay import ReplayError

T=1796272200000
EXP="2026-12-08"

def frame(i,spot,c,p,bid=9,ask=10):
    t=T+i*1000
    row={"strike":100}
    for side,token,oi in (("call",1,c),("put",2,p)):
        row.update({side+"_symbol":side.upper(),side+"_token":token,side+"_units":50,
                    side+"_asof_ms":t,side+"_oi":oi,side+"_price":(bid+ask)/2,
                    side+"_bid":bid,side+"_ask":ask,side+"_tick_size":.05,
                    side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                  "sell":[{"price":ask,"quantity":50,"orders":1}]}})
    return {"kind":"chain","provider":"kite","quote_evidence_version":1,"underlying":"NIFTY","exchange":"NFO",
            "asof_ms":t,"spot":spot,"spot_asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]}

def sample():
    return [frame(0,100,100,100),frame(1,101,90,110),
            frame(2,102,80,120,10,11),frame(3,103,70,130,10,11),frame(4,104,60,140,13,14)]

def args():
    return dict(expiry=EXP,min_spot_bps=10,min_imbalance=.1,session_allowed=lambda t,e: True)

def trial(frames):
    return experiment(frames,**args(),lots=1,cost_rupees=10,target_rupees=50,stop_rupees=100,
                      max_gap_ms=30000,min_delay_ms=1000,max_entry_delay_ms=20000)

def test_matched_candidate_and_outcome():
    r=trial(sample())
    assert r["decision"]["challenger_candidate"] and not r["decision"]["qualified"]
    assert r["shared_outcome"]["net_pnl"]==90
    assert r["shared_outcome"]["entry_ms"]==T+3000

def test_future_data_never_changes_candidate():
    a=sample();b=deepcopy(a);b[4]["expiries"][0]["rows"][0]["call_depth"]=None
    assert trial(a)["decision"]==trial(b)["decision"]
    assert trial(b)["shared_outcome"]["net_pnl"] is None

def test_baseline_retained_when_oi_filter_fails():
    a=sample();a[2]["expiries"][0]["rows"][0]["put_oi"]=100
    r=trial(a)
    assert r["baseline_status"]=="candidate" and r["challenger_status"]=="no_candidate"

def test_no_candidate_on_reversal():
    a=sample();a[2]["spot"]=100
    r=trial(a)
    assert r["shared_outcome"] is None and not r["decision"]["baseline_candidate"]

def test_bad_context_fails_closed():
    a=sample();a[2]["spot_asof_ms"]=None
    with pytest.raises(ReplayError):discover(a[:3],**args())
    a=sample();a[2]["expiries"][0]["rows"][0]["call_token"]=99
    with pytest.raises(ReplayError):discover(a[:3],**args())

def test_entry_after_all_decision_evidence():
    a=sample();a[2]["spot_asof_ms"]=T+2500
    r=trial(a)
    assert r["decision"]["decision_evidence_ms"]==T+2500
    assert r["shared_outcome"]["status"]=="incomplete" and r["shared_outcome"]["entry_ms"]==T+4000

def test_symmetric_put_hypothesis():
    a=[frame(0,100,100,100),frame(1,99,110,90),frame(2,98,120,80,10,11)]
    r=discover(a,**args())
    assert r["side"]=="put" and r["challenger_candidate"]
