from datetime import datetime

from scripts.stepup_next_economic import observation, scenario, EconomicPolicy
from scripts.stepup_option_quotes import summarize_option_quote

DAY = "2026-12-10"
C = {"symbol": "INFY", "side": "CE", "key": "NFO:INFYCE", "instrument_token": 1,
     "lot_size": 500, "strike": 1000, "expiry": "2026-12-29"}


def dt(t):
    return datetime.fromisoformat(DAY + "T" + t + "+05:30")


def obs(t, px, bid, ask, **kwargs):
    row = {"symbol": "INFY", "direction": "BUY", "transitions": 1, "status": "WATCH",
           "data_eligible": True, "ltp": px, "stop": 995, "target": 1040,
           "trigger_time": "09:20:00", "received_at": dt(t).isoformat(), "reward_risk": 4, **kwargs}
    quote = summarize_option_quote({"instrument_token": 1, "timestamp": dt(t).isoformat(),
        "depth": {"buy": [{"price": bid, "quantity": 500}], "sell": [{"price": ask, "quantity": 500}]}})
    return observation(row, quote, C, dt(t))


def test_scenario_uses_net_economics_and_observed_price_transmission():
    a = obs("09:20:01", 1000, 19.9, 20)
    b = obs("09:20:10", 1004, 21.9, 22)
    result = scenario(a, b, C, .0025)
    assert result is not None
    assert 0 < result["observed_sensitivity"] < 1
    assert result["estimated_net_reward"] > 0
    assert result["estimated_net_risk"] >= 22 * 500 * .05


def test_no_scenario_without_aligned_new_observations():
    a = obs("09:20:01", 1000, 19.9, 20)
    assert scenario(a, a, C, 0) is None
    assert scenario(a, obs("09:20:10", 999, 21.9, 22), C, 0) is None
    assert scenario(a, obs("09:20:10", 1004, 19.9, 20), C, 0) is None
    assert scenario(a, obs("09:20:10", 1004, 21.9, 22, transitions=2), C, 0) is None
    assert obs("09:20:10", 1004, 21.9, 22, received_at=dt("09:20:01").isoformat()) is None


def test_economic_lanes_preserve_adaptive_exit_policy_and_require_confirmation():
    events = []
    raw = EconomicPolicy("economic_raw_v1", 20000, 25, events.append)
    confirmed = EconomicPolicy("economic_confirmed_v1", 20000, 25, events.append)
    sample = obs("09:20:01", 1000, 19.9, 20, status="WAIT")
    assert raw.eligible(sample["row"])
    assert not confirmed.eligible(sample["row"])
    assert raw.name == confirmed.name == "standalone_raw_5"
