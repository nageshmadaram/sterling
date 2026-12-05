import pytest
from app.engines.pcr.sampled_replay import replay, ReplayError

T=1796272200000  # 2026-12-03 10:00 IST
EXP="2026-12-03"

def frame(t, bid=9, ask=10, *, token=1, depth=True):
    row={"strike":100}
    for side, offset in (("call",0),("put",1)):
        row.update({side+"_symbol":side.upper(),side+"_token":token+offset,side+"_units":50,
                    side+"_asof_ms":t,side+"_bid":bid,side+"_ask":ask,side+"_tick_size":.05,
                    side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                  "sell":[{"price":ask,"quantity":50,"orders":1}]} if depth else None})
    return {"kind":"chain","provider":"kite","quote_evidence_version":1,"underlying":"NIFTY",
            "exchange":"NFO","asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]}

def run(frames, **kw):
    args=dict(expiry=EXP,strike=100,side="call",lots=1,cost_rupees=10,target_rupees=50,
              stop_rupees=100,max_gap_ms=30000,min_delay_ms=1000,max_entry_delay_ms=20000,
              session_allowed=lambda stamp, exchange: T <= stamp <= T+60000 and exchange=="NFO")
    return replay(frames,**{**args,**kw})

def test_later_entry_and_net_target():
    r=run([frame(T,4,5),frame(T+1000),frame(T+2000,12,13)])
    assert r["entry_debit"]==500 and r["exit_credit"]==600
    assert r["net_pnl"]==90 and r["reason"]=="target_observed"
    assert r["entry_ms"]==T+1000 and r["sampled_mae"]==-60

def test_dual_economics():
    r=run([frame(T),frame(T+1000),frame(T+2000,12,13)],side="dual")
    assert r["entry_debit"]==1000 and r["net_pnl"]==190

def test_censor_missing_quotes_and_identity():
    for bad in (frame(T+2000,depth=False),frame(T+2000,token=4),frame(T+32000),frame(T+1000)):
        r=run([frame(T),frame(T+1000),bad])
        assert r["status"]=="incomplete" and r["net_pnl"] is None

def test_no_same_frame_exit_or_late_entry():
    r=run([frame(T),frame(T+100),frame(T+1000)])
    assert r["status"]=="incomplete" and r["net_pnl"] is None
    assert run([frame(T),frame(T+21000),frame(T+22000)])["entry_ms"] is None

def test_fixed_last_exit_and_stop():
    assert run([frame(T),frame(T+1000),frame(T+2000)])["reason"]=="last_observation_exit"
    assert run([frame(T),frame(T+1000),frame(T+2000,7,8)])["reason"]=="stop_observed"

def test_no_assumed_cost():
    with pytest.raises(ReplayError):run([frame(T),frame(T+1000),frame(T+2000)],cost_rupees=-1)


def test_session_admission_required_for_all_legs():
    r=run([frame(T),frame(T+1000),frame(T+2000)],session_allowed=lambda stamp, exchange: stamp<T+2000)
    assert r["status"]=="incomplete" and r["reason"]=="Quote outside admitted research session"
    with pytest.raises(ReplayError):run([frame(T),frame(T+1000),frame(T+2000)],session_allowed=None)
