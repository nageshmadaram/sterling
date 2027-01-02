from copy import deepcopy
import pytest

from app.services.pcr_card_intelligence import build
from app.engines.pcr.sampled_replay import ReplayError

# Tuesday, 09:45 IST; three aligned snapshots, not a provider replay.
T=1796098500000
EXP="2026-12-29"


def frame(t, spot, call_price, call_oi, put_oi):
    row={"strike":1400}
    for s,token,price,oi in (("call",1,call_price,call_oi),("put",2,20,put_oi)):
        row.update({s+"_symbol":s,s+"_token":token,s+"_units":100,
                    s+"_asof_ms":t,s+"_oi":oi,s+"_price":price})
    return {"kind":"chain","provider":"kite","quote_evidence_version":1,
            "underlying":"AXISBANK","exchange":"NFO","spot":spot,
            "spot_asof_ms":t,"asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]}


def fixture():
    frames=[frame(T,1393,24,9000,9500),frame(T+35000,1395,24.5,10000,10500),
            frame(T+70000,1398,25,10520,11782)]
    card={"expiry":EXP,"strike":1400,"side":"call","underlying":"AXISBANK",
          "exchange":"NFO","spot":1398,"symbol":"call","quote_ms":T+70000,
          "signal_ms":T+70000,"ltp":25}
    return frames,card


def test_compact_evidence():
    frames,card=fixture()
    e=build(frames,card,session_allowed=lambda *_:True)
    assert e["qualified"] is False
    assert e["scope"] == {k:card[k] for k in ("underlying","exchange","expiry","symbol","strike","side")}

    assert e["premium_change"]==.5 and e["spot_change"]==3
    assert e["oi"]==10520 and e["oi_change"]==520
    assert e["totals"]=={"call":10520,"put":11782}
    assert e["additions"]=={"call":520,"put":1282}
    assert e["reductions"]=={"call":0,"put":0}
    assert e["call_iv"] is None
    assert e["max_pain"]==[1400]
    assert e["source_ms"]==card["quote_ms"]


def test_reject_mismatched_card_or_contract():
    frames,card=fixture()
    with pytest.raises(ReplayError):
        build(frames,{**card,"symbol":"other"},session_allowed=lambda *_:True)
    altered=deepcopy(frames)
    altered[1]["expiries"][0]["rows"][0]["call_token"]=99
    with pytest.raises(ReplayError):
        build(altered,card,session_allowed=lambda *_:True)


def test_dual_evidence_is_combined_and_scope_bound():
    frames,card=fixture()
    pair={**card,"side":"dual","symbol":"call + put","ltp":45}
    e=build(frames,pair,session_allowed=lambda *_:True)
    assert e["premium_change"]==.5
    assert e["oi"]==22302
    assert e["oi_change"]==1802
    assert e["scope"]["side"]=="dual"
    with pytest.raises(ReplayError):
        build(frames,{**pair,"ltp":25},session_allowed=lambda *_:True)


def test_dynamic_levels_follow_range_spread_and_contract():
    from app.services.pcr_card_intelligence import dynamic_levels
    frames,card=fixture()
    card["entry_reference"]=25
    last=frames[-1]["expiries"][0]["rows"][0]
    last.update(call_bid=24.95,call_ask=25,call_tick_size=.05)
    assert dynamic_levels(frames,card)==dict(stop_reference=24,target_reference=27)
    last["call_bid"]=23
    assert dynamic_levels(frames,card)==dict(stop_reference=23,target_reference=29)
    last["call_symbol"]="different"
    assert dynamic_levels(frames,card) is None
