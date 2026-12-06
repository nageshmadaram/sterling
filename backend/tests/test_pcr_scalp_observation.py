from types import SimpleNamespace
from app.services.pcr_scalp_observation import evidence


def fixture():
    ticks=[SimpleNamespace(contract="same",stream_id="capture:1",sequence=i,
             source_ms=1000+i*1000,receipt_ms=1100+i*1000,spot=100+i,
             bid=10+i*.5,ask=10.1+i*.5) for i in range(5)]
    decision={"status":"candidate","decision_receipt_ms":3100,
              "decision_ask_vwap":11.2,"entry_cap":12,
              "bid_velocity_points_per_second":.5,"bid_acceleration_points_per_second2":.2}
    return ticks,decision


def test_uses_first_decision_window_not_later_prices():
    ticks,d=fixture()
    x=evidence(ticks,d)
    assert x["prior_spot"]==101 and x["prior_bid"]==10.5
    assert x["entry_reference"]==11.2
    assert x["prior_callback_ms"]==2100
    ticks[4].spot=999
    assert evidence(ticks,d)==x


def test_rejects_discontinuity_or_mismatched_decision():
    ticks,d=fixture()
    assert evidence(ticks,{**d,"decision_receipt_ms":4100}) is None
    ticks[2].stream_id="other"
    assert evidence(ticks,d) is None


def test_rejects_nonfinite_and_impossible_depth_reference():
    ticks,d=fixture()
    assert evidence(ticks,{**d,"decision_ask_vwap":float("nan")}) is None
    assert evidence(ticks,{**d,"decision_ask_vwap":10}) is None
    assert evidence(ticks,{**d,"entry_cap":10}) is None


def test_unavailable_or_wait_does_not_create_evidence():
    ticks,d=fixture()
    assert evidence(ticks[:2],d) is None
    assert evidence(ticks,{**d,"status":"wait"}) is None
