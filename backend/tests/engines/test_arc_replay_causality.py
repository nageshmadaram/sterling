"""Causality and configuration contracts for the unified research replay."""
import pandas as pd
import pytest

from app.engines.backtest import unified_engine as replay
from app.schemas.backtest import UnifiedBacktestRequest


def _prices(length, side, volume=0):
    bars = [dict(open=100, high=101, low=99, close=100, volume=volume) for _ in range(length)]
    if side == "long":
        bars[-1].update(high=113, low=98, close=112)
    else:
        bars[-1].update(high=102, low=87, close=88)
    return bars


@pytest.mark.parametrize("strategy,params", [
    ("directional", {}),
    ("adaptive_edge", {"strategy_version": "v1_baseline"}),
    ("adaptive_edge", {"strategy_version": "v2_hardened"}),
])
@pytest.mark.parametrize("side", ["long", "short"])
def test_future_volume_does_not_change_earlier_signals(strategy, params, side):
    bars = _prices(21, side)
    last = bars[-1]["close"]
    future = dict(open=last, high=last + 1, low=last - 1, close=last, volume=100)
    before = replay.generate_strategy_signals(pd.DataFrame(bars), strategy, params)
    after = replay.generate_strategy_signals(pd.DataFrame([*bars, future]), strategy, params)
    assert before[0 if side == "long" else 1].iloc[-1]
    for old, new in zip(before, after):
        pd.testing.assert_series_equal(old, new.iloc[:len(old)])


@pytest.mark.parametrize("version", ["v1_baseline", "v2_hardened"])
@pytest.mark.parametrize("side", ["long", "short"])
def test_warmup_requires_fifteen_observations_at_signal_time(version, side):
    bars = _prices(14, side)
    last = bars[-1]["close"]
    future = dict(open=last, high=last + 1, low=last - 1, close=last, volume=0)
    params = {"strategy_version": version}
    for length in range(1, 16):
        history = pd.DataFrame([*bars, future][:length])
        long, short = replay.generate_strategy_signals(history, "adaptive_edge", params)
        assert not long.iloc[:14].any()
        assert not short.iloc[:14].any()
    eligible = replay.generate_strategy_signals(pd.DataFrame(_prices(15, side)), "adaptive_edge", params)
    assert eligible[0 if side == "long" else 1].iloc[-1]


@pytest.mark.parametrize("field", ["version", "strategy_version"])
def test_v1_version_alias_disables_v2_partial_exits(field, monkeypatch):
    timestamps = pd.date_range("2026-05-04 10:00", periods=22, freq="5min")
    candles = [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100)
               for ts in timestamps]
    candles[17].update(high=110, close=110)

    def signals(df, strategy, params):
        long = pd.Series(False, index=df.index)
        long.iloc[16] = True
        return long, pd.Series(False, index=df.index)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    request = UnifiedBacktestRequest(
        strategy="adaptive_edge", symbol="NIFTY 50", num_lots=2, lot_size=1,
        dynamic_mode=False, stop_points=5, target_points=8, slippage_points=0,
        strategy_params={field: "v1_baseline"},
    )
    v1 = replay.run_unified_backtest(candles, request)
    assert len(v1.trades) == 1
    assert v1.trades[0].exit_reason == "TARGET"
    assert v1.trades[0].partial_exit_qty == 0
    v2 = replay.run_unified_backtest(
        candles, request.model_copy(update={"strategy_params": {"strategy_version": "v2_hardened"}}),
    )
    assert len(v2.trades) == 1
    assert v2.trades[0].partial_exit_qty == 1


@pytest.mark.parametrize("params", [
    {"version": "v3_unknown"}, {"strategy_version": ""},
    {"version": "v1_baseline", "strategy_version": "v2_hardened"},
])
def test_invalid_or_conflicting_adaptive_edge_versions_fail_closed(params):
    with pytest.raises(ValueError, match="Adaptive Edge"):
        replay.generate_strategy_signals(pd.DataFrame(_prices(21, "long")), "adaptive_edge", params)


def test_adaptive_edge_comparison_requires_the_adaptive_edge_strategy():
    request = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50")
    with pytest.raises(ValueError, match="Adaptive Edge"):
        replay.run_adaptive_edge_comparison([], request)


def test_session_exit_is_identical_for_kolkata_and_utc_candles(monkeypatch):
    dates = pd.date_range("2026-05-04 12:00", periods=41, freq="5min", tz="Asia/Kolkata")

    def bars(timestamps):
        return [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100)
                for ts in timestamps]

    def signals(df, strategy, params):
        long = pd.Series(False, index=df.index)
        long.iloc[15] = True
        return long, pd.Series(False, index=df.index)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    request = UnifiedBacktestRequest(
        strategy="supertrend", symbol="NIFTY 50", lot_size=1, dynamic_mode=False,
        stop_points=10, target_points=20, trail_points=None, slippage_points=0,
        session_cutoff_hour=14, session_cutoff_min=45,
    )
    ist = replay.run_unified_backtest(bars(dates), request)
    utc = replay.run_unified_backtest(bars(dates.tz_convert("UTC")), request)
    assert len(ist.trades) == len(utc.trades) == 1
    assert ist.trades[0].exit_reason == utc.trades[0].exit_reason == "SESSION_CUTOFF"
    assert pd.Timestamp(ist.trades[0].exit_time) == pd.Timestamp(utc.trades[0].exit_time) == dates[33]


def test_comparison_uses_same_dated_lot_assumption_instead_of_current_master():
    timestamps = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    candles = [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100)
               for ts in timestamps]
    request = UnifiedBacktestRequest(strategy="adaptive_edge", symbol="NIFTY 50")
    master = {"NIFTY": 75}
    single = replay.run_unified_backtest(candles, request, master_lot_sizes=master)
    pair = replay.run_adaptive_edge_comparison(candles, request, master_lot_sizes=master)
    assert single.lot_size == pair["v1"].lot_size == pair["v2"].lot_size == 65
    assert single.lot_size_source == pair["v1"].lot_size_source == pair["v2"].lot_size_source
    assert single.lot_size_source != "current_instrument_master"


@pytest.mark.parametrize("defect", ["missing", "null", "duplicate"])
def test_replay_refuses_unverifiable_bar_chronology(defect):
    bars = _prices(21, "long", volume=100)
    for row, timestamp in zip(bars, pd.date_range("2026-05-04 10:00", periods=len(bars), freq="5min")):
        row["timestamp"] = timestamp.isoformat()
    if defect == "missing":
        for row in bars:
            row.pop("timestamp")
    elif defect == "null":
        bars[1]["timestamp"] = None
    else:
        bars[1]["timestamp"] = bars[0]["timestamp"]
    request = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50")
    with pytest.raises(ValueError, match="candle timestamps"):
        replay.run_unified_backtest(bars, request)


@pytest.mark.parametrize("name,value", [
    ("vol_surge_mult", -1),
    ("atr_mult", 0),
    ("atr_mult", float("inf")),
    ("min_body_ratio", -0.5),
    ("min_body_ratio", 1.1),
    ("min_body_ratio", float("nan")),
    ("min_body_ratio", True),
    ("min_body_rato", 0.95),
    ("tranche_a_r", 0),
    ("stagnation_bars", 1.5),
    ("stagnation_bars", True),
])
def test_invalid_adaptive_edge_v2_parameters_are_refused(name, value):
    with pytest.raises(ValueError, match="Adaptive Edge"):
        replay.generate_strategy_signals(
            pd.DataFrame(_prices(21, "long", volume=100)),
            "adaptive_edge", {"strategy_version": "v2_hardened", name: value},
        )


@pytest.mark.parametrize("ratio", [0, 1])
def test_adaptive_edge_v2_accepts_closed_body_ratio_boundaries(ratio):
    long, short = replay.generate_strategy_signals(
        pd.DataFrame(_prices(21, "long", volume=100)),
        "adaptive_edge", {"min_body_ratio": ratio, "stagnation_bars": 1, "atr_mult": 0.5},
    )
    assert len(long) == len(short) == 21


def test_v1_refuses_parameters_that_only_v2_can_use():
    with pytest.raises(ValueError, match="Adaptive Edge"):
        replay.generate_strategy_signals(
            pd.DataFrame(_prices(21, "long", volume=100)),
            "adaptive_edge", {"strategy_version": "v1_baseline", "tranche_a_r": 2},
        )


def test_comparison_applies_v2_overrides_only_to_v2():
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    candles = [dict(timestamp=ts.isoformat(), **row) for ts, row in zip(dates, _prices(21, "long"))]
    req = UnifiedBacktestRequest(
        strategy="adaptive_edge", symbol="NIFTY 50", strategy_params={"min_body_ratio": 0.95},
    )
    result = replay.run_adaptive_edge_comparison(candles, req)
    assert any("v1_baseline" in note for note in result["v1"].model_notes)
    assert any("v2_hardened" in note for note in result["v2"].model_notes)


def test_comparison_reports_a_signed_trade_count_delta():
    dates = pd.date_range("2026-05-04 10:00", periods=23, freq="5min")
    bars = _prices(21, "long", volume=100)
    bars[-1].update(high=120, low=90, close=112)
    bars.append(dict(open=112, close=112, high=113, low=111, volume=100))
    # Include an actual target/stop exit rather than counting a terminal mark.
    bars.append(dict(open=112, close=100, high=150, low=50, volume=100))
    candles = [dict(timestamp=ts.isoformat(), **row) for ts, row in zip(dates, bars)]
    req = UnifiedBacktestRequest(
        strategy="adaptive_edge", symbol="NIFTY 50", lot_size=1,
        strategy_params={"min_body_ratio": 1},
    )
    report = replay.run_adaptive_edge_comparison(candles, req)["comparison"]
    assert report["trades_v1"] == 1
    assert report["trades_v2"] == 0
    assert report["trade_count_delta"] == -1
    assert "toxic_trades_avoided" not in report


def _chronology_request():
    return UnifiedBacktestRequest(
        strategy="supertrend", symbol="NIFTY 50", lot_size=1, timeframe="5m",
        starting_capital=100_000, dynamic_mode=False, stop_points=20,
        target_points=20, slippage_points=1, session_cutoff_hour=14, session_cutoff_min=45,
    )


@pytest.mark.parametrize(("next_bar", "accepted"), [
    ("2026-05-04 11:20", True),
    ("2026-05-04 11:25", False),
    ("2026-05-04 14:50", False),
    ("2026-05-05 09:15", False),
])
def test_pending_entry_requires_contiguous_same_day_open(next_bar, accepted, monkeypatch):
    dates = [*pd.date_range("2026-05-04 10:00", periods=16, freq="5min"),
             *pd.date_range(next_bar, periods=5, freq="5min")]
    candles = [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100) for ts in dates]

    def signals(df, strategy, params):
        return pd.Series(df.index == 15), pd.Series(False, index=df.index)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    result = replay.run_unified_backtest(candles, _chronology_request())
    assert bool(result.trades or result.open_positions) is accepted
    assert result.funding_rejections == 0


@pytest.mark.parametrize("side", ["LONG", "SHORT"])
def test_reversal_executes_at_the_following_open(side, monkeypatch):
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    candles = [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100) for ts in dates]
    price = 90 if side == "LONG" else 110
    candles[18].update(open=price, high=price + 1, low=price - 1, close=price)

    def signals(df, strategy, params):
        entry, reversal = pd.Series(df.index == 15), pd.Series(df.index == 17)
        return (entry, reversal) if side == "LONG" else (reversal, entry)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    result = replay.run_unified_backtest(candles, _chronology_request())
    first = result.trades[0]
    assert first.exit_reason == "SIGNAL_REVERSAL"
    assert first.exit_time == dates[18].isoformat()
    assert first.exit_price == (89 if side == "LONG" else 111)


@pytest.mark.parametrize(("opening", "expected_reason", "expected_price"), [
    (90, "SIGNAL_REVERSAL", 89),
    (75, "STOP_LOSS", 74),
])
def test_reversal_open_respects_gap_protection_without_intrabar_lookahead(
    opening, expected_reason, expected_price, monkeypatch,
):
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    candles = [dict(timestamp=ts.isoformat(), open=100, high=101, low=99, close=100) for ts in dates]
    candles[18].update(open=opening, high=140, low=70, close=100)

    def signals(df, strategy, params):
        return pd.Series(df.index == 15), pd.Series(df.index == 17)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    trade = replay.run_unified_backtest(candles, _chronology_request()).trades[0]
    assert (trade.exit_reason, trade.exit_price) == (expected_reason, expected_price)
    assert trade.mfe_points == 0


@pytest.mark.parametrize("side", ["LONG", "SHORT"])
def test_option_opening_gap_valuation_ignores_later_bar_extrema(side, monkeypatch):
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")

    def run(width):
        candles = [dict(timestamp=ts.isoformat(), open=1000, high=1001, low=999, close=1000)
                   for ts in dates]
        gap = 1030 if side == "LONG" else 970
        candles[17].update(high=1015, low=985, close=1000)
        candles[18].update(open=gap, high=gap + width, low=gap - width, close=gap)

        def signals(df, strategy, params):
            signal = pd.Series(df.index == 15)
            empty = pd.Series(False, index=df.index)
            return (signal, empty) if side == "LONG" else (empty, signal)

        monkeypatch.setattr(replay, "generate_strategy_signals", signals)
        request = _chronology_request().model_copy(update={"contract_type": "options_atm"})
        return replay.run_unified_backtest(candles, request).trades[0]

    narrow, wide = run(1), run(50)
    assert narrow.exit_time == wide.exit_time == dates[18].isoformat()
    assert narrow.exit_price == wide.exit_price
    assert narrow.net_pnl == wide.net_pnl


@pytest.mark.parametrize("quantity", [-1, 0, 1.5, True, 3, 10, 12])
def test_position_valuation_refuses_invalid_partial_exit_legs(quantity):
    trade = {
        "qty": 10, "lot_size": 2, "entry_price": 100, "direction": "LONG",
        "entry_fee": 2, "entry_bar_idx": 0,
        "exit_legs": [{"qty": quantity, "gross": 5, "fee": 2}],
    }
    with pytest.raises(ValueError, match="quantity"):
        replay._position_value(
            trade, _chronology_request(), price=110, atr=2, bar_idx=4,
            day=pd.Timestamp("2026-05-04").date(), bse=False,
        )


@pytest.mark.parametrize(("field", "value"), [
    ("starting_capital", float("inf")),
    ("brokerage_per_order", float("inf")),
    ("stt_pct", float("inf")),
    ("num_lots", True),
    ("lot_size", 1.5),
    ("lookback_days", "10"),
    ("stop_points", 0),
    ("target_points", -10),
    ("trail_points", float("inf")),
    ("contract_type", "futurse"),
    ("contract_type", "option"),
    ("expiry_cycle", "weeekly"),
])
def test_invalid_replay_requests_fail_before_calculation(field, value):
    with pytest.raises(ValueError, match=field):
        UnifiedBacktestRequest.model_validate({field: value})


def test_direct_replay_revalidates_request_copied_with_unchecked_updates():
    request = UnifiedBacktestRequest().model_copy(update={"num_lots": True})
    with pytest.raises(ValueError, match="num_lots"):
        replay.run_unified_backtest([], request)


def test_ema_exact_instrument_aliases_and_omitted_distances_remain_valid():
    req = UnifiedBacktestRequest(strategy="ema_trend", contract_type="option")
    assert req.contract_type == "option"
    assert req.stop_points is None and req.target_points is None and req.trail_points is None


@pytest.mark.parametrize(("field", "value"), [
    ("open", float("nan")), ("high", float("inf")), ("low", 0), ("close", 1000),
    ("high", 1), ("volume", -1), ("volume", float("inf")),
])
def test_unified_replay_refuses_invalid_historical_bar_values(field, value):
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    bars = [dict(timestamp=t.isoformat(), open=100, high=101, low=99, close=100, volume=100) for t in dates]
    bars[18][field] = value
    with pytest.raises(ValueError, match="historical candle"):
        replay.run_unified_backtest(bars, _chronology_request())


def test_invalid_funding_evidence_is_distinct_from_insufficient_capital(monkeypatch):
    dates = pd.date_range("2026-05-04 10:00", periods=21, freq="5min")
    bars = [dict(timestamp=t.isoformat(), open=100, high=101, low=99, close=100, volume=100) for t in dates]

    def signals(df, strategy, params):
        return pd.Series(df.index == 15), pd.Series(False, index=df.index)

    monkeypatch.setattr(replay, "generate_strategy_signals", signals)
    original_fee = replay._order_charge
    try:
        monkeypatch.setattr(replay, "_order_charge", lambda *a, **k: float("nan"))
        with pytest.raises(ValueError, match="funding evidence"):
            replay.run_unified_backtest(bars, _chronology_request())
    finally:
        monkeypatch.setattr(replay, "_order_charge", original_fee)
