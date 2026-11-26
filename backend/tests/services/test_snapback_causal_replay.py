"""Unit and integration tests for causal intraday replay and ablation runner."""

import pytest
from app.engines.snapback.config import SnapbackConfig
from app.services.snapback_replay import run_intraday_causal_replay, _replay_observed_quote


def test_run_intraday_causal_replay_execution():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)

    # Generate 40 synthetic spot bars (with upper band stretch and re-entry around bar 32)
    spot_bars = []
    base_time = 1700000000
    for i in range(40):
        if i == 31:
            close_price = 120.0  # stretch above band
        elif i == 32:
            close_price = 100.0  # re-entry back inside band
        else:
            close_price = 100.0 + (i % 3) * 0.5

        spot_bars.append({
            "time": base_time + i * 60,
            "open": 100.0,
            "high": max(100.0, close_price + 1.0),
            "low": min(100.0, close_price - 1.0),
            "close": close_price,
            "volume": 1000,
        })

    option_quotes = [
        {"timestamp_ms": (base_time + i * 60) * 1000, "bid": 99.0, "ask": 100.0}
        for i in range(40)
    ]

    res = run_intraday_causal_replay(spot_bars, option_quotes, cfg, symbol="NIFTY", lot_size=50)

    assert "opportunities" in res
    assert "completed_trades" in res
    assert "total_net_pnl" in res
    assert res["opportunities"] > 0
    assert res["completed_trades"] == 0
    assert res["trades"] == []
    assert res["total_net_pnl"] is None
    assert res["authoritative_profitability"] is False
    assert "ENTRY_QUOTE_UNAVAILABLE_OR_UNIDENTIFIED" in res["rejections"]


def _quote(ts, **changes):
    return {
        "exchange": "NFO", "exchange_token": 123, "underlying_id": "NIFTY",
        "tradingsymbol": "TEST_PE", "option_type": "PE", "strike": 20000,
        "expiry_date": "2023-11-30", "lot_size": 50, "tick_size": 0.05,
        "timestamp_ms": ts, "received_at_ms": ts, "bid": 99.0, "ask": 100.0,
        "bid_quantity": 50, "ask_quantity": 50, **changes,
    }


@pytest.mark.parametrize("changes", [
    {"bid": float("nan")}, {"ask": float("inf")}, {"bid": 101.0},
    {"bid": 0.0}, {"ask": None},
    {"received_at_ms": 1700000000001}, {"expiry_date": "2023-11-01"},
    {"exchange_token": 0}, {"option_type": "CE"},
])
def test_invalid_quote_never_becomes_observation(changes):
    ts = 1700000000000
    quote, reason = _replay_observed_quote([_quote(ts, **changes)], ts, "NIFTY", "PE")
    assert quote is None
    assert reason


def test_latest_invalid_quote_does_not_fall_back():
    ts = 1700000000000
    quote, reason = _replay_observed_quote(
        [_quote(ts - 1000), _quote(ts, bid=101.0)], ts, "NIFTY", "PE"
    )
    assert quote is None
    assert reason == "QUOTE_INVALID_OR_CROSSED"


def test_contract_identity_fence_and_ambiguity():
    from app.services.snapback_replay import _replay_contract_key

    ts = 1700000000000
    original = _quote(ts)
    other = _quote(ts, exchange_token=456, tradingsymbol="OTHER_PE")
    quote, reason = _replay_observed_quote([original, other], ts, "NIFTY", "PE")
    assert quote is None
    assert reason == "QUOTE_CONTRACT_OR_OBSERVATION_AMBIGUOUS"
    quote, _ = _replay_observed_quote(
        [original, other], ts, "NIFTY", "PE", _replay_contract_key(original)
    )
    assert quote == original


def _spot_tape():
    base_time = 1700000000
    bars = []
    for i in range(40):
        close = 120.0 if i == 31 else 100.0
        bars.append({"time": base_time + i * 60, "open": 100.0,
                     "high": close + 1.0, "low": 99.0,
                     "close": close, "volume": 1000})
    return bars


def test_missing_exit_quote_retains_unresolved_position():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    bars = _spot_tape()
    entry_ts = bars[32]["time"] * 1000
    res = run_intraday_causal_replay(bars, [_quote(entry_ts)], cfg)
    assert res["completed_trades"] == 0
    assert len(res["unresolved_positions"]) == 1
    position = res["unresolved_positions"][0]
    assert position["reason"] == "QUOTE_NOT_NEW_SINCE_PREVIOUS_OBSERVATION"
    assert position["unrealized_pnl"] is None
    assert position["position"]["target_price"] == pytest.approx(
        100.0 + position["trade_plan"]["effective_target_points"]
    )
    assert res["total_net_pnl"] is None


def test_stop_gap_uses_observed_bid_not_desired_stop():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    bars = _spot_tape()
    entry_ts = bars[32]["time"] * 1000
    exit_ts = bars[33]["time"] * 1000
    res = run_intraday_causal_replay(
        bars, [_quote(entry_ts), _quote(exit_ts, bid=90.0, ask=91.0)], cfg
    )
    assert res["completed_trades"] == 1
    trade = res["trades"][0]
    assert trade["exit_price"] == 90.0
    assert trade["gross_pnl"] == -500.0
    assert trade["modeled_net_pnl"] < trade["gross_pnl"]
    assert trade["net_pnl"] is None
    assert res["authoritative_profitability"] is False
