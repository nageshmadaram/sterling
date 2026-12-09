from datetime import datetime

from scripts.stepup_option_quotes import choose_contracts, summarize_option_quote
from scripts.evaluate_stepup_next_options import Policy, depth, premium_confirmation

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

def test_premium_confirmation_requires_new_full_lot_strength():
    contract = {"instrument_token": 1, "lot_size": 50}
    prev = (option_quote("09:20:00"), dt("09:20:01"))
    now = dt("09:20:16")
    assert premium_confirmation(prev, option_quote("09:20:15", bid=101, ask=102), contract, now)
    assert not premium_confirmation(prev, option_quote("09:20:15", bid=100, ask=101), contract, now)
    assert not premium_confirmation(prev, option_quote("09:20:15", bid=101, ask=102, quantity=49), contract, now)
    assert not premium_confirmation(prev, option_quote("09:20:00", bid=101, ask=102), contract, dt("09:20:10"))
    assert not premium_confirmation(prev, option_quote("09:20:15", bid=101, ask=105), contract, now)
    assert not premium_confirmation(None, option_quote("09:20:15"), contract, now)


def test_premium_challenger_buys_put_with_fixed_exit():
    contract = {"key": "NFO:INFYTESTPE", "symbol": "INFY", "side": "PE",
                "lot_size": 50, "instrument_token": 1}
    row = {"symbol": "INFY", "direction": "SELL", "data_eligible": True,
           "trigger_time": "09:19:50", "transitions": 1, "status": "WATCH",
           "ltp": 999, "stop": 1005, "target": 981, "reward_risk": 3}
    rows = {"INFY": row}
    key = contract["key"]
    policy = Policy("confirmed_premium", 20000, 0)
    contracts = {("INFY", "PE"): contract}
    policy.decide(rows, contracts, dt("09:20:01"))
    assert policy.pending is None
    policy.decide(rows, contracts, dt("09:20:16"),
                  previous_options={key: (option_quote("09:20:00"), dt("09:20:01"))},
                  options={key: option_quote("09:20:15", bid=101, ask=102)})
    assert policy.pending is not None
    policy.fill_frame(rows, {key: option_quote("09:20:30", bid=102, ask=103)},
                      dt("09:20:30"), dt("09:20:31"))
    assert policy.position is not None
    assert policy.position.contract["side"] == "PE"
    assert policy.position.premium_protection is None
    policy.request_exit("test", int(dt("09:20:32").timestamp() * 1000))
    policy.fill_frame(rows, {key: option_quote("09:20:45", bid=108, ask=109)},
                      dt("09:20:45"), dt("09:20:46"))
    trade = policy.result()["trades"][0]
    assert trade["entry_action"] == "BUY PE"
    assert trade["exit_action"] == "SELL_TO_CLOSE PE"
    assert trade["gross"] == 250


def test_no_closed_trades_is_not_a_profit_measurement():
    result = Policy("confirmed_premium", 20000, 10).result()
    assert result["closed_trades"] == 0
    assert result["complete_net_pnl"] is None
    assert result["evaluation_status"] == "NO_CLOSED_TRADES"


def test_standalone_can_admit_raw_transition_without_php_or_watch():
    contract = {"key": "NFO:INFYTESTCE", "symbol": "INFY", "side": "CE",
                "lot_size": 50, "instrument_token": 1}
    row = {"symbol": "INFY", "direction": "BUY", "data_eligible": True,
           "trigger_time": "09:19:50", "transitions": 1, "status": "WAIT",
           "ltp": 1001, "stop": 995, "target": 1019, "reward_risk": 3}
    rows = {"INFY": row}
    contracts = {("INFY", "CE"): contract}
    quotes = {contract["key"]: option_quote("09:20:00", bid=99.9, ask=100)}
    raw = Policy("standalone_raw_5", 20000, 0)
    confirmed = Policy("standalone_confirmed_5", 20000, 0)
    raw.decide(rows, contracts, dt("09:20:01"), options=quotes)
    confirmed.decide(rows, contracts, dt("09:20:01"), options=quotes)
    assert raw.pending is not None and confirmed.pending is None
    raw.fill_frame(rows, {contract["key"]: option_quote("09:20:15", bid=99.9, ask=100)},
                   dt("09:20:15"), dt("09:20:16"))
    assert raw.position is not None
    assert raw.position.premium_protection.risk_inr == 250
    assert raw.position.underlying_protection is not None


def test_standalone_rejects_unaffordable_and_excessive_friction_at_entry():
    contract = {"key": "NFO:INFYTESTCE", "symbol": "INFY", "side": "CE",
                "lot_size": 50, "instrument_token": 1}
    policy = Policy("standalone_raw_5", 20000, 0)
    stamp = dt("09:20:01")
    assert policy.standalone_depth(option_quote("09:20:00", bid=98, ask=100), contract, stamp) is None
    assert policy.standalone_depth(option_quote("09:20:00", bid=99.9, ask=100, quantity=49), contract, stamp) is None
    assert Policy("standalone_raw_5", 4000, 0).standalone_depth(
        option_quote("09:20:00", bid=99.9, ask=100), contract, stamp) is None


def test_reference_benchmark_requires_premarket_change_and_known_receipt():
    from scripts.evaluate_stepup_next_options import ReferenceBook
    book = ReferenceBook(dt("09:15:00").date())
    row = {"direction": "BUY", "entry": 1000, "exit": 1020, "stoploss": 990, "signal_time": "09:15:20"}
    underlying = {"INFY": {"data_eligible": True, "ltp": 1005}}
    def source(stamp, values):
        return {"complete": True, "response_received": dt(stamp).isoformat(), "rows": {"INFY": values}}
    book.observe(source("09:14:55", row))
    book.observe(source("09:15:25", row))
    assert not book.rows(underlying, dt("09:15:25"))["INFY"]["data_eligible"]
    changed = {**row, "entry": 1001, "signal_time": "09:15:30"}
    book.observe(source("09:15:35", changed))
    assert not book.rows(underlying, dt("09:15:34"))["INFY"]["data_eligible"]
    assert book.rows(underlying, dt("09:15:35"))["INFY"]["data_eligible"]
    assert book.rows(underlying, dt("09:15:35"))["INFY"]["transitions"] == 1
    assert not book.rows(underlying, dt("09:16:06"))["INFY"]["data_eligible"]


def test_reference_price_monitor_is_independent_of_opening_ladder():
    from types import SimpleNamespace
    from scripts.evaluate_stepup_next_options import FreshTickerBook
    book = FreshTickerBook(dt("09:15:00").date())
    def sample(clock, price):
        t = dt(clock)
        return SimpleNamespace(source="ticker", from_post_close_feed=False,
            received_ms=int(t.timestamp()*1000)+100, ts_s=int(t.timestamp()),
            ltp=price, hms=clock)
    book.observe("INFY", sample("10:00:00", 1000))
    assert book.rows(dt("10:00:01"))["INFY"]["data_eligible"]
    assert not book.rows(dt("10:00:12"))["INFY"]["data_eligible"]
    book.observe("INFY", sample("10:02:00", 1010))
    assert not book.rows(dt("10:02:01"))["INFY"]["data_eligible"]
    book.observe("INFY", sample("10:02:02", 1011))
    assert book.rows(dt("10:02:03"))["INFY"]["data_eligible"]
