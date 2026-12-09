from datetime import datetime

from scripts.stepup_option_quotes import choose_contracts, summarize_option_quote
from scripts.evaluate_stepup_next_options import Policy, depth

DAY = "2026-12-10"


def dt(clock):
    return datetime.fromisoformat(f"{DAY}T{clock}+05:30")


def metadata(side, strike, token, expiry="2026-12-29"):
    return {"name": "INFY", "instrument_type": side, "exchange": "NFO", "segment": "NFO-OPT",
            "expiry": expiry, "strike": strike, "lot_size": 50, "instrument_token": token,
            "tradingsymbol": f"INFY{strike}{side}{token}"}


def test_frozen_same_strike_pair_requires_actual_metadata():
    rows = [metadata("CE", 1000, 1), metadata("PE", 1000, 2),
            metadata("CE", 1010, 3), metadata("PE", 1020, 4),
            metadata("CE", 1010, 5, DAY), metadata("PE", 1010, 6, DAY)]
    chosen = choose_contracts({"NFO": rows}, {"INFY": {"last_price": 1010}}, DAY)
    assert len(chosen) == 2
    assert {v["strike"] for v in chosen.values()} == {1000}
    assert {v["side"] for v in chosen.values()} == {"CE", "PE"}


def option_quote(clock, bid=99, ask=100, quantity=50):
    return summarize_option_quote({"instrument_token": 1, "timestamp": dt(clock).isoformat(),
                                  "last_price": 100, "depth": {
                                      "buy": [{"price": bid, "quantity": quantity}],
                                      "sell": [{"price": ask, "quantity": quantity}]}})


def test_quote_depth_rejects_missing_crossed_and_future_timestamp():
    contract = {"instrument_token": 1}
    assert depth(option_quote("09:20:00"), contract, dt("09:20:01")) == (99, 100, 50, 50)
    assert depth(option_quote("09:20:00", bid=101), contract, dt("09:20:01")) is None
    assert depth(option_quote("09:20:02"), contract, dt("09:20:01")) is None
    assert depth(option_quote("09:20:00"), contract, dt("09:20:16")) is None
    assert depth(None, contract, dt("09:20:01")) is None


def test_paper_fill_requires_future_request_and_deducts_costs():
    contract = {"key": "NFO:INFYTESTCE", "symbol": "INFY", "side": "CE",
                "lot_size": 50, "instrument_token": 1}
    row = {"symbol": "INFY", "direction": "BUY", "data_eligible": True,
           "trigger_time": "09:19:50", "transitions": 1, "status": "WATCH",
           "ltp": 1001, "stop": 995, "target": 1019, "reward_risk": 3}
    rows = {"INFY": row}
    policy = Policy("confirmed", 20000, 0)
    policy.decide(rows, {("INFY", "CE"): contract}, dt("09:20:00"))
    policy.fill_frame(rows, {contract["key"]: option_quote("09:20:00")},
                      dt("09:20:00"), dt("09:20:01"))
    assert policy.position is None
    policy.fill_frame(rows, {contract["key"]: option_quote("09:20:15")},
                      dt("09:20:15"), dt("09:20:16"))
    assert policy.position is not None
    policy.request_exit("test_target", int(dt("09:20:17").timestamp() * 1000))
    policy.fill_frame(rows, {contract["key"]: option_quote("09:20:30", bid=105, ask=106)},
                      dt("09:20:30"), dt("09:20:31"))
    assert policy.position is None
    result = policy.result()
    assert result["closed_trades"] == 1
    assert result["trades"][0]["gross"] == 250
    assert 0 < result["net_closed_pnl"] < 250
