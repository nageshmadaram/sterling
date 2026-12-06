from copy import deepcopy
from datetime import datetime
import pytest
from app.engines.pcr import receipt_ablation as a
from app.engines.pcr.sampled_replay import ReplayError

T=int(datetime.fromisoformat("2026-12-03T10:00:00+05:30").timestamp()*1000)
EXP="2026-12-08"
PLAN=dict(expiry=EXP,window_size=6,min_spot_bps=10,min_imbalance=.1,lots=1,
          cost_low_rupees=5,cost_rupees=10,cost_high_rupees=20,target_rupees=50,stop_rupees=100,
          max_gap_ms=30000,min_delay_ms=1000,max_entry_delay_ms=20000)

def sample():
    data=[]
    for i,bid in enumerate((9,9,10,10,14,10)):
        t=T+i*2000
        row={"strike":100}
        for side,token,oi in (("call",1,100-i*10),("put",2,100+i*10)):
            row.update({side+"_symbol":side.upper(),side+"_token":token,side+"_units":50,
                        side+"_asof_ms":t,side+"_oi":oi,side+"_price":bid+.5,side+"_bid":bid,
                        side+"_ask":bid+1,side+"_tick_size":.05,side+"_depth":{
                        "buy":[{"price":bid,"quantity":50,"orders":1}],
                        "sell":[{"price":bid+1,"quantity":50,"orders":1}]}})
        f={"kind":"chain","provider":"kite","quote_evidence_version":1,"underlying":"NIFTY","exchange":"NFO",
           "asof_ms":t,"spot":100+i,"spot_asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]}
        r={"version":1,"origin":"rest_payload_available_after_reader","wire_receipt_known":False,"oi_event_time_known":False,
           "requested_ms":t-100,"payload_available_ms":t+50,"ready_ms":t+100,"persisted_ms":t+150}
        data.append((format(i,"064x"),f,r))
    return data

def run(data,plan=PLAN):
    return a.evaluate(data,plan,lambda *args:True)

def test_receipt_ordered_target_trigger_exits_only_at_later_book():
    x=run(sample())
    w=x["windows"][0]
    assert w["status"]=="eligible" and all(w["arms"].values())
    assert w["decision_ready_ms"]==T+4100
    for label,pnl in (("low",-55),("base",-60),("high",-70)):
        r=w["outcomes"][label]
        assert r["status"]=="completed" and r["trigger"]=="target"
        assert r["entry_ms"]==T+6000 and r["exit_ms"]==T+10000
        assert r["net_pnl"]==pnl and r["target_achieved"] is False
        assert x["summary"][label]["combined_continuation"]["observed_net_pnl"]==pnl
    assert x["actual_net_pnl"] is None and not x["qualified"]

def test_missing_receipt_rejects_shared_window_without_zero_filling():
    data=sample()
    i,f,_=data[2]
    data[2]=(i,f,None)
    x=run(data)
    assert x["windows"][0]["status"]=="rejected"
    assert x["summary"]["base"]["price_only"]["observed_net_pnl"] is None
    assert x["summary"]["base"]["price_only"]["rejected"]==1

def test_fresh_oi_ablation_filters_same_later_outcome():
    data=sample()
    data[2][1]["expiries"][0]["rows"][0]["put_oi"]=100
    x=run(data)
    w=x["windows"][0]
    assert w["arms"]["price_only"] and not w["arms"]["combined_continuation"]
    assert x["summary"]["base"]["price_only"]["completed"]==1
    assert x["summary"]["base"]["combined_continuation"]["observed_net_pnl"] is None

def test_bad_cost_or_overlapping_receipt_fails_closed():
    with pytest.raises(ReplayError):run(sample(),{**PLAN,"cost_low_rupees":10})
    data=deepcopy(sample())
    data[3][2]["requested_ms"]=T+4000
    x=run(data)
    assert x["windows"][0]["status"]=="rejected"


def test_omitted_feature_arms_use_same_frozen_window_and_outcome():
    x=run(sample())
    assert x["version"]=="pcr-receipt-ordered-ablation-v2"
    assert len(x["arms"])==10
    for c in ("low","base","high"):
        for r in x["matched_retention"][c].values():
            assert r["full_candidates"]==r["omitted_candidates"]==1
            assert r["candidate_retention"]==1
            assert r["additional_candidates"]==0
            assert r["additional_completed_net"] is None
