from datetime import datetime

from scripts.stepup_next_quality import quality, sustained, LANES, QualityPolicy
from scripts.stepup_next_economic import observation

C = {"symbol": "INFY", "side": "CE", "key": "NFO:INFYCE", "lot_size": 500, "instrument_token": 1}


def row(px=1004, **kwargs):
    return {"symbol": "INFY", "direction": "BUY", "data_eligible": True, "status": "WATCH",
            "entry": 1000, "ltp": px, "stop": 995, "target": 1020,
            "momentum_r": .5, "efficiency": .7, "reward_risk": 2,
            "transitions": 1, "trigger_time": "09:20:00", **kwargs}


def sample(second, px, bid, ask, **kwargs):
    t = datetime.fromisoformat(f"2026-12-10T09:20:{second:02d}+05:30")
    r = row(px, received_at=t.isoformat(), **kwargs)
    q = {"instrument_token": 1, "timestamp": t.isoformat(),
         "bid": {"price": bid, "quantity": 500}, "ask": {"price": ask, "quantity": 500}}
    return observation(r, q, C, t)


def test_exhaustion_and_weak_direction_are_rejected():
    assert quality(row())
    assert not quality(row(1015))
    assert not quality(row(999))
    r = row()
    r["momentum_r"] = .1
    assert not quality(r)


def test_sustained_requires_three_consecutive_aligned_observations():
    a, b, c = sample(1, 1001, 19.9, 20), sample(10, 1002, 20.5, 20.6), sample(20, 1004, 21.5, 21.6)
    assert sustained([a,b,c], C)
    assert not sustained([a,b,b], C)
    assert not sustained([a,None,c], C)
    assert not sustained([a,b,sample(20, 1001, 21.5, 21.6)], C)
    assert not sustained([a,b,sample(20, 1004, 20.5, 20.6)], C)


def test_all_lanes_have_same_entry_gate():
    for lane in LANES:
        p = QualityPolicy(lane, 20000, 25, lambda _: None)
        assert p.eligible(row())
        assert not p.eligible(row(1015))
