"""Unit and integration tests for causal intraday replay and ablation runner."""

from datetime import datetime, timedelta, timezone

import pytest

# A verified regular exchange session; timestamps are completed-bar boundaries.
BASE = int(datetime(2026, 10, 5, 9, 16, tzinfo=timezone(timedelta(hours=5, minutes=30))).timestamp())
from app.engines.snapback.config import SnapbackConfig
from app.services.snapback_replay import run_intraday_causal_replay, _replay_observed_quote


def test_run_intraday_causal_replay_execution():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)

    # Generate 40 synthetic spot bars (with upper band stretch and re-entry around bar 32)
    spot_bars = []
    base_time = BASE
    for i in range(40):
        if i == 31:
            close_price = 120.0  # stretch above band
        elif i == 32:
            close_price = 102.0  # reversal stays above the prior mean
        else:
            close_price = 100.0 + (i % 3) * 0.5

        spot_bars.append({
            "time": base_time + i * 60,
            "open": 104.0 if i == 32 else 100.0,
            "high": max(104.0 if i == 32 else 100.0, close_price + 1.0),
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
        "expiry_date": "2026-10-29", "lot_size": 50, "tick_size": 0.05,
        "timestamp_ms": ts, "received_at_ms": ts, "bid": 99.0, "ask": 100.0,
        "bid_quantity": 50, "ask_quantity": 50, **changes,
    }


@pytest.mark.parametrize("changes", [
    {"bid": float("nan")}, {"ask": float("inf")}, {"bid": 101.0},
    {"bid": 0.0}, {"ask": None},
    {"received_at_ms": BASE * 1000 + 1}, {"expiry_date": "2026-10-01"},
    {"exchange_token": 0}, {"option_type": "CE"},
])
def test_invalid_quote_never_becomes_observation(changes):
    ts = BASE * 1000
    quote, reason = _replay_observed_quote([_quote(ts, **changes)], ts, "NIFTY", "PE")
    assert quote is None
    assert reason


def test_latest_invalid_quote_does_not_fall_back():
    ts = BASE * 1000
    quote, reason = _replay_observed_quote(
        [_quote(ts - 1000), _quote(ts, bid=101.0)], ts, "NIFTY", "PE"
    )
    assert quote is None
    assert reason == "QUOTE_INVALID_OR_CROSSED"


def test_contract_identity_fence_and_ambiguity():
    from app.services.snapback_replay import _replay_contract_key

    ts = BASE * 1000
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
    base_time = BASE
    bars = []
    for i in range(40):
        close = 120.0 if i == 31 else 102.0 if i == 32 else 100.0+(i%3)*0.5
        opened = 104.0 if i == 32 else 100.0
        bars.append({"time": base_time + i * 60, "open": opened,
                     "high": max(opened,close) + 1.0, "low": 99.0,
                     "close": close, "volume": 1000})
    return bars


def test_missing_exit_quote_retains_unresolved_position():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    bars = _spot_tape()
    entry_ts = bars[32]["time"] * 1000
    res = run_intraday_causal_replay(bars, [_quote(entry_ts)], cfg, assumed_target_ceiling=15.0)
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
        bars, [_quote(entry_ts), _quote(exit_ts, bid=90.0, ask=91.0)], cfg, assumed_target_ceiling=15.0
    )
    assert res["completed_trades"] == 1
    trade = res["trades"][0]
    assert trade["exit_price"] == 90.0
    assert trade["gross_pnl"] == -500.0
    assert trade["modeled_net_pnl"] < trade["gross_pnl"]
    assert trade["net_pnl"] is None
    assert res["authoritative_profitability"] is False


def test_no_empirical_target_ceiling_no_modeled_entry():
    cfg = SnapbackConfig(trading_mode="scalp")
    bars = _spot_tape()
    entry_ts = bars[32]["time"] * 1000
    result = run_intraday_causal_replay(bars, [_quote(entry_ts)], cfg)
    assert result["target_ceiling_status"] == "UNMEASURED"
    assert "PLAN_REJECTED:UNMEASURED" in result["rejections"]
    assert result["unresolved_positions"] == []
    assert result["completed_trades"] == 0


def test_session_entry_window_is_enforced():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_entry_start_minute=600)
    bars = _spot_tape()
    result = run_intraday_causal_replay(bars, [], cfg, assumed_target_ceiling=15.0)
    assert "ENTRY_OUTSIDE_CONFIGURED_WINDOW" in result["rejections"]
    assert result["completed_trades"] == 0


def test_closed_session_refuses_entry():
    cfg = SnapbackConfig(trading_mode="scalp")
    bars = _spot_tape()
    # Monday fixture -> preceding Sunday.
    for bar in bars:
        bar["time"] -= 86400
    entry_ts = bars[32]["time"] * 1000
    result = run_intraday_causal_replay(bars, [_quote(entry_ts)], cfg, assumed_target_ceiling=15.0)
    assert "ENTRY_session_closed" in result["rejections"]
    assert not result["unresolved_positions"]


def test_spot_candle_cannot_promote_premium_runner():
    cfg = SnapbackConfig(trading_mode="scalp")
    bars = _spot_tape()
    entry_ts = bars[32]["time"] * 1000
    exit_ts = bars[33]["time"] * 1000
    bars[33].update(high=100.1, low=99.0, close=100.0)
    result = run_intraday_causal_replay(
        bars, [_quote(entry_ts), _quote(exit_ts, bid=115.0, ask=116.0)], cfg,
        assumed_target_ceiling=15.0,
    )
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["exit_reason"] == "target_reached_no_continuation"
    assert trade["frozen_execution_policy"]["config_hash"] == result["config_hash"]
    assert trade["exit_observation_ms"] == exit_ts
    assert result["premium_continuation_status"] == "NOT_OBSERVED_RUNNER_DISABLED"


def test_coarse_interval_reports_impossible_same_session_warmup():
    cfg = SnapbackConfig(trading_mode="intraday", scalp_timeframe_minutes=15)
    result = run_intraday_causal_replay([], [], cfg)
    assert result["warmup_status"] == "UNSUPPORTED_SESSION_WARMUP"
    assert "SAME_SESSION_WARMUP_EXCEEDS_ENTRY_WINDOW" in result["rejections"]
    assert result["total_net_pnl"] is None


@pytest.mark.parametrize("change", [{"bid":True},{"ask":100.03},{"tick_size":True},{"strike":True}])
def test_quote_model_requires_numeric_tick_aligned_prices_and_identity(change):
    ts=BASE*1000
    assert _replay_observed_quote([_quote(ts,**change)],ts,"NIFTY","PE")[0] is None


def test_canonical_signal_does_not_accept_simple_band_cross_without_reversal():
    bars=_spot_tape()
    bars[32].update(open=102.0,close=102.0)
    cfg=SnapbackConfig(trading_mode="scalp")
    ts=bars[32]["time"]*1000
    result=run_intraday_causal_replay(bars,[_quote(ts)],cfg,assumed_target_ceiling=15)
    assert result["signal_basis"]=="CANONICAL_INTRADAY_EVALUATOR"
    assert not result["unresolved_positions"] and not result["trades"]


def test_unsupported_experiment_is_not_silently_replayed_as_baseline():
    result=run_intraday_causal_replay(_spot_tape(),[],SnapbackConfig(trading_mode="scalp",use_pcr_filter=True))
    assert result["unsupported_entry_filters"]==["use_pcr_filter"]
    assert "UNSUPPORTED_ENTRY_FILTER:use_pcr_filter" in result["rejections"]
    assert result["opportunities"]==0


def test_verified_adjacent_session_warmup_for_coarse_bars():
    from app.engines.snapback.intraday_features import build_feature_snapshot
    ist=timezone(timedelta(hours=5,minutes=30))
    # Friday to Monday is one verified session transition. Both are regular
    # NSE sessions; use completed close boundaries, not candle open stamps.
    friday=datetime(2026,10,9,9,30,tzinfo=ist)
    monday=datetime(2026,10,12,9,30,tzinfo=ist)
    closes=[friday+timedelta(minutes=15*i) for i in range(25)]
    closes += [monday+timedelta(minutes=15*i) for i in range(8)]
    bars=[dict(time=int(t.timestamp()),open=100,high=102,low=99,close=100+i%2,volume=1000) for i,t in enumerate(closes)]
    cfg=SnapbackConfig(trading_mode="intraday",scalp_timeframe_minutes=15)
    assert build_feature_snapshot(bars,cfg) is None
    snapshot=build_feature_snapshot(bars,cfg,warmup_exchange="NSE")
    assert snapshot and snapshot.warmup_bars==33
    # Omit the final Friday candle: the overnight gap is not legitimate.
    assert build_feature_snapshot(bars[:24]+bars[25:],cfg,warmup_exchange="NSE") is None
