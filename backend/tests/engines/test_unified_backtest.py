"""
Unit tests for the Unified Institutional Multi-Strategy Backtesting Engine.
"""

import math
import pytest
import pandas as pd
import numpy as np

from app.schemas.backtest import UnifiedBacktestRequest, UnifiedBacktestResult
from app.engines.backtest.unified_engine import (
    run_unified_backtest,
    generate_strategy_signals,
    calculate_atr,
    calculate_supertrend,
    calculate_rsi,
    calculate_bollinger_bands,
)


@pytest.fixture
def synthetic_candles():
    """Generate deterministic synthetic 5-minute OHLCV fixtures."""
    np.random.seed(42)
    n = 150
    timestamps = pd.date_range("2026-05-01 09:15:00", periods=n, freq="5min")
    price = 24500.0
    candles = []
    for i in range(n):
        ret = np.random.normal(0.0002, 0.0015)
        price = price * (1.0 + ret)
        o = price + np.random.uniform(-5, 5)
        h = max(o, price) + abs(np.random.normal(0, 10))
        l = min(o, price) - abs(np.random.normal(0, 10))
        c = price
        v = float(np.random.randint(1000, 10000))
        candles.append({
            "timestamp": timestamps[i].isoformat(),
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(c, 2),
            "volume": v,
        })
    return candles


def test_indicator_calculations(synthetic_candles):
    df = pd.DataFrame(synthetic_candles)
    df["open"] = pd.to_numeric(df["open"])
    df["high"] = pd.to_numeric(df["high"])
    df["low"] = pd.to_numeric(df["low"])
    df["close"] = pd.to_numeric(df["close"])

    atr = calculate_atr(df, 14)
    assert len(atr) == len(df)
    assert not atr.iloc[-1] == 0.0

    st_trend, st_line = calculate_supertrend(df, 10, 3.0)
    assert len(st_trend) == len(df)

    rsi = calculate_rsi(df["close"], 14)
    assert len(rsi) == len(df)
    assert 0.0 <= rsi.dropna().iloc[-1] <= 100.0

    upper, mid, lower = calculate_bollinger_bands(df["close"], 20, 2.0)
    assert len(upper) == len(df)
    assert (upper.dropna() >= lower.dropna()).all()


def test_generate_strategy_signals_all_strategies(synthetic_candles):
    df = pd.DataFrame(synthetic_candles)
    strategies = ["adaptive_edge", "supertrend", "navigator", "directional", "mean_reversion"]
    for strat in strategies:
        long_sigs, short_sigs = generate_strategy_signals(df, strat)
        assert len(long_sigs) == len(df)
        assert len(short_sigs) == len(df)
        assert isinstance(long_sigs.iloc[0], (bool, np.bool_))
        assert isinstance(short_sigs.iloc[0], (bool, np.bool_))


def _force_long_signals(monkeypatch, indices):
    def signals(df, strategy, params):
        long = pd.Series(False, index=df.index)
        long.iloc[indices] = True
        return long, pd.Series(False, index=df.index)

    monkeypatch.setattr("app.engines.backtest.unified_engine.generate_strategy_signals", signals)


def test_unified_backtest_execution_and_frictions(synthetic_candles, monkeypatch):
    _force_long_signals(monkeypatch, [20])
    req = UnifiedBacktestRequest(
        strategy="adaptive_edge",
        symbol="NIFTY 50",
        timeframe="5m",
        lookback_days=10,
        starting_capital=4_000_000.0,
        num_lots=2,
        slippage_points=0.5,
        brokerage_per_order=20.0,
        stt_pct=0.00125,
        stop_points=40.0,
        target_points=80.0,
        trail_points=25.0,
    )

    result = run_unified_backtest(synthetic_candles, req)
    assert isinstance(result, UnifiedBacktestResult)
    assert result.strategy == "adaptive_edge"
    assert result.symbol == "NIFTY 50"
    assert result.candles_evaluated == len(synthetic_candles)
    assert len(result.equity_curve) == len(synthetic_candles)
    assert result.starting_capital == 4_000_000.0

    # Friction is strictly deducted
    metrics = result.metrics
    assert metrics.total_friction_inr >= 0.0
    assert result.trades
    t = result.trades[0]
    assert t.gross_pnl != 0.0
    assert t.friction_cost > 0.0
    assert t.net_pnl == round(t.gross_pnl - t.friction_cost, 2)
    assert t.exit_reason in ["TARGET", "STOP_LOSS", "TRAILING_STOP", "SESSION_CUTOFF", "SIGNAL_REVERSAL", "MANUAL_EXIT", "END_OF_DATA", "STAGNATION_DECAY"]


def test_unified_backtest_dynamic_mode(synthetic_candles, monkeypatch):
    _force_long_signals(monkeypatch, [20])
    req = UnifiedBacktestRequest(
        strategy="supertrend",
        symbol="NIFTY 50",
        dynamic_mode=True,
        timeframe="5m",
        lookback_days=10,
        starting_capital=4_000_000.0,
        num_lots=2,
    )
    result = run_unified_backtest(synthetic_candles, req)
    assert isinstance(result, UnifiedBacktestResult)
    assert result.trades
    t = result.trades[0]
    assert t.sl_points is not None
    assert t.sl_points > 0
    assert t.tp_points is not None
    assert t.tp_points > t.sl_points


def test_unified_backtest_insufficient_candles():
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50")
    with pytest.raises(ValueError, match="Insufficient candle history"):
        run_unified_backtest([], req)


def test_monte_carlo_resampling_on_sufficient_trades(synthetic_candles, monkeypatch):
    signals = [20, 25, 30, 35, 40, 45]
    _force_long_signals(monkeypatch, signals)
    for index in signals:
        fill_bar = synthetic_candles[index + 1]
        fill_bar["low"] = min(fill_bar["low"], fill_bar["open"] - 10)
        fill_bar["high"] = max(fill_bar["high"], fill_bar["open"] + 10)
    req = UnifiedBacktestRequest(
        strategy="mean_reversion",
        dynamic_mode=False,
        symbol="NIFTY 50",
        timeframe="5m",
        lookback_days=10,
        starting_capital=4_000_000.0,
        stop_points=2.0,
        target_points=4.0,
    )
    result = run_unified_backtest(synthetic_candles, req)
    assert len(result.trades) == len(signals)
    assert result.monte_carlo is not None
    assert result.monte_carlo.simulations == 500
    assert isinstance(result.monte_carlo.mean_return_pct, float)
    assert 0.0 <= result.monte_carlo.prob_profit_pct <= 100.0


def test_adaptive_edge_v1_vs_v2_signals():
    # Build series with 09:15 candle and high wick
    dts = pd.date_range("2026-05-01 09:15:00", periods=30, freq="5min")
    df = pd.DataFrame({
        "open": [24500.0] * 30,
        "high": [24550.0] * 30,
        "low": [24490.0] * 30,
        "close": [24510.0] * 30, # lower close, long upper wick
        "volume": [50000.0] * 30,
        "dt": dts,
    })
    # V1 generates signals indiscriminately
    long_v1, _ = generate_strategy_signals(df, "adaptive_edge", {"strategy_version": "v1_baseline"})
    long_v2, _ = generate_strategy_signals(df, "adaptive_edge", {"strategy_version": "v2_hardened"})
    # First candle at 09:15 should be locked out in V2
    assert not bool(long_v2.iloc[0])


def test_adaptive_edge_comparison_run(synthetic_candles):
    from app.engines.backtest.unified_engine import run_adaptive_edge_comparison
    req = UnifiedBacktestRequest(
        strategy="adaptive_edge",
        symbol="NIFTY 50",
        timeframe="5m",
        starting_capital=150000.0,
        num_lots=2,
    )
    res = run_adaptive_edge_comparison(synthetic_candles, req, data_source_label="TEST")
    assert "v1" in res
    assert "v2" in res
    assert "comparison" in res
    cmp = res["comparison"]
    assert "net_pnl_delta_inr" in cmp
    assert "trade_count_delta" in cmp
    assert "stagnation_exits" in cmp



def test_monte_carlo_drawdown_includes_starting_equity():
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _run_monte_carlo

    trades = [SimpleNamespace(net_pnl=-10.0, required_entry_capital=1.0) for _ in range(5)]
    result = _run_monte_carlo(trades, 100.0, n_sims=10)
    assert result.p95_max_drawdown_pct == 50.0
    assert result.mean_return_pct == -50.0


def test_monte_carlo_does_not_mutate_numpy_global_rng():
    from types import SimpleNamespace
    import numpy as np
    from app.engines.backtest.unified_engine import _run_monte_carlo

    trades = [SimpleNamespace(net_pnl=float(x), required_entry_capital=1.0) for x in (-10, 5, 20, -2, 1)]
    before = np.random.get_state()
    first = _run_monte_carlo(trades, 100.0, n_sims=10)
    second = _run_monte_carlo(trades, 100.0, n_sims=10)
    after = np.random.get_state()
    assert before[0] == after[0] and np.array_equal(before[1], after[1])
    assert before[2:] == after[2:]
    assert first == second


@pytest.mark.parametrize("direction,opening,high,low,stop,trail,target,expected", [
    ("LONG", 100, 115, 85, 90, 95, 110, (94.5, "TRAILING_STOP")),
    ("SHORT", 100, 115, 85, 110, 105, 90, (105.5, "TRAILING_STOP")),
    ("LONG", 85, 115, 80, 90, 95, 110, (84.5, "TRAILING_STOP")),
    ("SHORT", 115, 120, 85, 110, 105, 90, (115.5, "TRAILING_STOP")),
    ("LONG", 112, 115, 85, 90, 95, 110, (111.5, "TARGET")),
    ("SHORT", 88, 115, 85, 110, 105, 90, (88.5, "TARGET")),
    ("LONG", 100, 105, 97, 90, 95, 110, (None, None)),
    ("LONG", 100, 115, 85, 90, 90, 110, (89.5, "STOP_LOSS")),
])
def test_standing_order_chronology(direction, opening, high, low, stop, trail, target, expected):
    from app.engines.backtest.unified_engine import _standing_bar_exit

    assert _standing_bar_exit(direction, opening, high, low, stop, trail, target, 0.5) == expected


def _controlled_candles():
    return [
        dict(timestamp=t.isoformat(), open=100.0, high=101.0, low=99.0,
             close=100.0, volume=1000.0)
        for t in pd.date_range("2026-05-04 09:15", periods=20, freq="5min")
    ]


def _controlled_request():
    return UnifiedBacktestRequest(
        strategy="supertrend", symbol="NIFTY 50", lot_size=1,
        dynamic_mode=False, stop_points=10.0, target_points=30.0,
        trail_points=5.0, slippage_points=0, brokerage_per_order=0)


def test_new_trailing_stop_not_retroactive(monkeypatch):
    from app.engines.backtest import unified_engine as engine

    def signals(df, *_):
        long = pd.Series(False, index=df.index)
        long.iloc[0] = True
        return long, pd.Series(False, index=df.index)

    monkeypatch.setattr(engine, "generate_strategy_signals", signals)
    bars = _controlled_candles()
    bars[1].update(high=112.0, low=99.0, close=110.0)
    bars[2].update(open=110.0, high=111.0, low=104.0, close=106.0)
    result = engine.run_unified_backtest(bars, _controlled_request())
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.exit_time_kind == "INTRABAR_ASSUMED"
    assert trade.exit_time_lower_bound == bars[2]["timestamp"]
    assert pd.Timestamp(trade.exit_time) == pd.Timestamp(bars[2]["timestamp"]) + pd.Timedelta(minutes=5)
    assert trade.exit_time_upper_bound == trade.exit_time
    assert result.trades[0].exit_price == 105.0
    assert result.trades[0].exit_reason == "TRAILING_STOP"


def test_end_of_data_reconciles_remaining_position(monkeypatch):
    from app.engines.backtest import unified_engine as engine

    def signals(df, *_):
        long = pd.Series(False, index=df.index)
        long.iloc[0] = True
        return long, pd.Series(False, index=df.index)

    monkeypatch.setattr(engine, "generate_strategy_signals", signals)
    bars = _controlled_candles()
    bars[-1].update(high=104.0, close=103.0)
    result = engine.run_unified_backtest(bars, _controlled_request())
    assert result.trades == [] and result.metrics.total_trades == 0
    position = result.open_positions[0]
    assert pd.Timestamp(position.mark_time) == pd.Timestamp(bars[-1]["timestamp"]) + pd.Timedelta(minutes=5)
    assert result.ending_capital == pytest.approx(result.starting_capital + position.modelled_equity_pnl_inr)
    assert result.equity_curve[-1].equity == result.ending_capital


def test_cagr_uses_actual_calendar_duration():
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _compute_metrics

    trade = SimpleNamespace(net_pnl=100.0, return_pct=10.0, friction_cost=0.0)
    result = _compute_metrics(
        [trade], 1000.0, 1100.0,
        start_dt=pd.Timestamp("2025-01-01"), end_dt=pd.Timestamp("2026-01-01"))
    assert result.cagr_pct == pytest.approx(10.01, abs=0.02)


def test_short_futures_stt_follows_sell_entry_date(monkeypatch):
    from datetime import date
    from app.engines.backtest import unified_engine as engine

    entry_day, exit_day = date(2026, 3, 31), date(2026, 4, 1)
    seen = []

    def rate(kind, day):
        seen.append(day)
        return 0.001 if day == entry_day else 0.002

    monkeypatch.setattr(engine._charges, "stt_sell_rate", rate)
    short = engine._futures_charges(
        100, 80, 10, brokerage_per_order=0, exit_day=exit_day,
        bse=False, stt_override=None, direction="SHORT", entry_day=entry_day)
    long = engine._futures_charges(
        80, 100, 10, brokerage_per_order=0, exit_day=exit_day,
        bse=False, stt_override=None, direction="LONG", entry_day=entry_day)
    assert seen == [entry_day, exit_day]
    assert long - short == pytest.approx(1.0)


def _one_long_signal(df, *_):
    long = pd.Series(False, index=df.index)
    long.iloc[0] = True
    return long, pd.Series(False, index=df.index)


def test_funding_rejection_is_explicit(monkeypatch):
    from app.engines.backtest import unified_engine as engine

    monkeypatch.setattr(engine, "generate_strategy_signals", _one_long_signal)
    req = _controlled_request().model_copy(update={"starting_capital": 1000, "lot_size": 100})
    result = engine.run_unified_backtest(_controlled_candles(), req)
    assert not result.trades
    assert result.funding_rejections == 1
    assert result.ending_capital == 1000


def test_open_position_mark_changes_drawdown_before_final_exit(monkeypatch):
    from app.engines.backtest import unified_engine as engine

    monkeypatch.setattr(engine, "generate_strategy_signals", _one_long_signal)
    bars = _controlled_candles()
    bars[2].update(low=94.0, close=95.0)
    result = engine.run_unified_backtest(bars, _controlled_request())
    assert result.equity_curve[2].equity < result.equity_curve[1].equity
    assert result.metrics.max_drawdown_inr >= 5.0
    assert result.metrics.max_drawdown_pct == max(p.drawdown_pct for p in result.equity_curve)
    assert result.equity_curve[-1].equity == result.ending_capital


@pytest.mark.parametrize("lots,expected_qty", [(1, 0), (2, 1), (3, 1)])
def test_partial_exit_is_whole_lot_and_reported(monkeypatch, lots, expected_qty):
    from app.engines.backtest import unified_engine as engine

    monkeypatch.setattr(engine, "generate_strategy_signals", _one_long_signal)
    bars = _controlled_candles()
    bars[1].update(high=111.0, close=110.0)
    for bar in bars[2:]:
        bar.update(open=110.0, high=111.0, low=109.0, close=110.0)
    req = _controlled_request().model_copy(update={
        "strategy": "adaptive_edge", "num_lots": lots, "trail_points": None})
    result = engine.run_unified_backtest(bars, req)
    assert result.trades == []
    position = result.open_positions[0]
    assert position.partial_exit_qty == expected_qty
    assert position.qty == lots - expected_qty
    assert result.ending_capital == pytest.approx(
        result.starting_capital + position.modelled_equity_pnl_inr)


def test_leg_fees_charge_one_entry_and_each_exit(monkeypatch):
    from datetime import date
    from app.engines.backtest import unified_engine as engine

    calls = []
    def fee(price, qty, **kwargs):
        calls.append((price, qty, kwargs["buy"]))
        return 20.0
    monkeypatch.setattr(engine, "_order_charge", fee)
    req = _controlled_request()
    trade = dict(direction="LONG", entry_price=100.0, qty=3, lot_size=1,
                 entry_bar_idx=1, entry_fee=20.0, exit_legs=[])
    day = date(2026, 5, 4)
    trade["exit_legs"].append(engine._exit_leg(
        trade, req, price=110.0, qty=1, atr=1.0, bar_idx=2, day=day, bse=False))
    gross, fees = engine._position_value(
        trade, req, price=90.0, atr=1.0, bar_idx=3, day=day, bse=False)
    assert gross == -10.0
    assert fees == 60.0
    assert calls == [(110.0, 1, False), (90.0, 2, False)]


def test_bought_option_cannot_have_negative_modelled_premium():
    from datetime import date
    from app.engines.backtest import unified_engine as engine

    req = _controlled_request().model_copy(update={"contract_type": "options_atm"})
    trade = dict(direction="LONG", entry_price=100.0, qty=1, entry_bar_idx=0)
    leg = engine._exit_leg(trade, req, price=1.0, qty=1, atr=100.0,
                          bar_idx=10, day=date(2026, 5, 4), bse=False)
    assert leg["gross"] == -5.0


def test_session_ratios_use_flat_sessions_and_downside_rms():
    from types import SimpleNamespace
    from app.engines.backtest import unified_engine as engine

    points = [SimpleNamespace(timestamp=f"2026-05-0{day}T15:15:00", equity=value)
              for day, value in [(4, 110.0), (5, 110.0), (6, 99.0)]]
    sharpe, sortino = engine._session_ratios(100.0, points)
    assert sharpe == pytest.approx(0.0)
    assert sortino == pytest.approx(0.0)
    points[-1].equity = 104.5
    returns = np.array([0.1, 0.0, -0.05])
    assert engine._session_ratios(100.0, points) == (
        round(float(returns.mean() / returns.std(ddof=1) * math.sqrt(252)), 2),
        round(float(returns.mean() / np.sqrt(np.mean(np.minimum(returns, 0)**2))
                    * math.sqrt(252)), 2))


@pytest.mark.parametrize("symbol,day,master", [
    ("RELIANCE", "2024-06-01", {"RELIANCE": 999}),
    ("NIFTY", "2020-01-01", {"NIFTY": 999}),
])
def test_historical_lot_requires_coverage_or_override(symbol, day, master):
    from datetime import date
    from app.engines.backtest.unified_engine import _resolve_lot_size, LotSizeUnavailable
    with pytest.raises(LotSizeUnavailable, match="No historical lot-size coverage"):
        _resolve_lot_size(symbol, day=date.fromisoformat(day), master=master)


def test_current_master_never_overrides_historical_band():
    from datetime import date
    from app.engines.backtest.unified_engine import _resolve_lot_size
    from app.services import lot_sizes
    day = date(2026, 5, 1)
    assert _resolve_lot_size("NIFTY", day=day, master={"NIFTY": 999}) == (
        lot_sizes.dated_lot_size("NIFTY", day))
    assert _resolve_lot_size("RELIANCE", 25, day=day, master={"RELIANCE": 999}) == (25, "override")


def test_trade_reports_lot_size_assumption(synthetic_candles, monkeypatch):
    _force_long_signals(monkeypatch, [20])
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50",
                                 starting_capital=4_000_000, lot_size=5, num_lots=2)
    result = run_unified_backtest(synthetic_candles, req, master_lot_sizes={"NIFTY": 999})
    assert result.trades
    assert result.lot_size == 5
    assert all(t.qty == 10 and t.lot_size == 5 and t.lot_size_source == "override"
               for t in result.trades)


@pytest.mark.parametrize("pnls,expected", [
    ([100.0, 0.0, -50.0, 0.0, -25.0], (1, 2, 2, 1.33, 2.67, 5.0, 1)),
    ([100.0, 0.0, 25.0], (2, 0, 1, None, None, 41.67, 0)),
    ([0.0, 0.0], (0, 0, 2, None, None, 0.0, 0)),
    ([-20.0, -10.0], (0, 2, 0, 0.0, None, -15.0, 2)),
])
def test_metrics_distinguish_break_even_and_undefined_ratios(pnls, expected):
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _compute_metrics
    trades = [SimpleNamespace(net_pnl=p, friction_cost=0.0) for p in pnls]
    result = _compute_metrics(trades, 1000.0, 1000.0 + sum(pnls),
                              start_dt=pd.Timestamp("2025-01-01"), end_dt=pd.Timestamp("2026-01-01"))
    assert (result.winning_trades, result.losing_trades, result.breakeven_trades,
            result.profit_factor, result.payoff_ratio, result.expectancy_inr,
            result.max_consecutive_losses) == expected


def test_undefined_session_ratios_are_null():
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _session_ratios
    assert _session_ratios(100.0, []) == (None, None)
    flat = [SimpleNamespace(timestamp=f"2026-05-0{d}T15:15:00", equity=100.0) for d in (4, 5)]
    assert _session_ratios(100.0, flat) == (None, None)


def test_cagr_overflow_is_not_false_zero():
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _compute_metrics
    result = _compute_metrics([SimpleNamespace(net_pnl=100.0, friction_cost=0.0)], 100.0, 200.0,
                              start_dt=pd.Timestamp("2026-05-04 09:15"), end_dt=pd.Timestamp("2026-05-04 09:16"))
    assert result.cagr_pct is None and result.calmar_ratio is None


def test_bootstrap_resamples_contiguous_nonwrapping_blocks():
    from app.engines.backtest.unified_engine import _bootstrap_indices
    indices = _bootstrap_indices(np.random.default_rng(42), 10, 3)
    assert len(indices) == 10
    assert np.all((indices >= 0) & (indices < 10))
    assert np.all(np.diff(indices[:9].reshape(3, 3), axis=1) == 1)


def test_stress_path_skips_unaffordable_trade_without_crediting_profit():
    from app.engines.backtest.unified_engine import _stress_path
    result = _stress_path(np.array([-30., 200., 5.]), np.array([100., 80., 50.]),
                          np.arange(3), 100.)
    assert result == (-25., 30., True, False)


def test_stress_path_stops_at_exhaustion_and_preserves_debt():
    from app.engines.backtest.unified_engine import _stress_path
    result = _stress_path(np.array([-120., 300.]), np.array([100., 1.]),
                          np.arange(2), 100.)
    assert result == (-120., 120., False, True)


def test_monte_carlo_reports_exhaustion_and_funding_rejection_paths():
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _run_monte_carlo
    insolvent = [SimpleNamespace(net_pnl=-120., required_entry_capital=100.)] * 5
    report = _run_monte_carlo(insolvent, 100., n_sims=10)
    assert report.capital_exhaustion_path_pct == 100.
    assert report.mean_return_pct == -120.
    unfunded = [SimpleNamespace(net_pnl=10., required_entry_capital=200.)] * 5
    report = _run_monte_carlo(unfunded, 100., n_sims=10)
    assert report.funding_rejection_path_pct == 100.
    assert report.mean_return_pct == 0.


@pytest.mark.parametrize("funding", [None, 0., float("nan"), -1.])
def test_monte_carlo_requires_positive_finite_funding(funding):
    from types import SimpleNamespace
    from app.engines.backtest.unified_engine import _run_monte_carlo
    with pytest.raises(ValueError):
        _run_monte_carlo([SimpleNamespace(net_pnl=10., required_entry_capital=funding)], 100.)


def test_terminal_mark_is_open_exposure_not_a_completed_win(monkeypatch):
    from app.engines.backtest import unified_engine as engine
    monkeypatch.setattr(engine, 'generate_strategy_signals', _one_long_signal)
    bars = _controlled_candles()
    bars[-1].update(high=104.0, close=103.0)
    result = engine.run_unified_backtest(bars, _controlled_request())
    assert result.metrics.total_trades == 0
    assert result.trades == []
    assert result.monte_carlo is None
    assert len(result.open_positions) == 1
    position = result.open_positions[0]
    assert position.qty == 1 and position.partial_exit_qty == 0
    assert pd.Timestamp(position.mark_time) == pd.Timestamp(bars[-1]['timestamp']) + pd.Timedelta(minutes=5)
    assert position.modelled_realized_pnl_inr + position.modelled_unrealized_pnl_inr == pytest.approx(position.modelled_equity_pnl_inr)
    assert result.ending_capital == pytest.approx(result.starting_capital + position.modelled_equity_pnl_inr)
    assert result.metrics.net_pnl_inr == pytest.approx(position.modelled_equity_pnl_inr)
    assert result.metrics.winning_trades == result.metrics.losing_trades == 0


def test_terminal_mark_retains_partial_cashflow_and_remaining_quantity(monkeypatch):
    from app.engines.backtest import unified_engine as engine
    dates = pd.date_range('2026-05-04 10:00', periods=22, freq='5min')
    bars = [dict(timestamp=t.isoformat(), open=100, high=101, low=99, close=100) for t in dates]
    for bar in bars[18:]:
        bar.update(open=105, high=106, low=104, close=105)
    def signals(df, *_):
        return pd.Series(df.index == 16), pd.Series(False, index=df.index)
    monkeypatch.setattr(engine, 'generate_strategy_signals', signals)
    monkeypatch.setattr(engine, '_order_charge', lambda *a, **kw: 10.0)
    req = _controlled_request().model_copy(update={'strategy':'adaptive_edge', 'num_lots':2,
        'stop_points':5.0, 'target_points':50.0, 'slippage_points':0.0,
        'strategy_params':{'strategy_version':'v2_hardened','tranche_a_r':1.0}})
    result = engine.run_unified_backtest(bars, req)
    assert result.trades == [] and result.metrics.total_trades == 0
    position = result.open_positions[0]
    assert position.qty == 1 and position.partial_exit_qty == 1
    assert position.modelled_realized_pnl_inr == pytest.approx(5.0 - 20.0)
    assert position.estimated_exit_cost_inr == 10.0
    assert position.modelled_unrealized_pnl_inr == pytest.approx(5.0 - 10.0)
    assert position.modelled_equity_pnl_inr == pytest.approx(-20.0)
    assert result.metrics.net_pnl_inr == pytest.approx(-20.0)
    assert result.metrics.max_drawdown_inr >= 20.0

@pytest.mark.parametrize("params,version,partial", [
    ({"version": "v1_baseline"}, "v1_baseline", 0),
    ({"strategy_version": None}, "v2_hardened", 1),
    ({"strategy_version": "v2_hardened", "version": "v2_hardened"}, "v2_hardened", 1),
])
def test_sibling_adaptive_edge_version_controls_signal_and_scale_out(monkeypatch, params, version, partial):
    """Retain #836's alias/exit parity regression using the current open-exposure contract."""
    from app.engines.backtest import unified_engine as engine

    def signal(df, strategy, effective):
        assert strategy == "adaptive_edge"
        assert effective["strategy_version"] == version
        return _one_long_signal(df)

    monkeypatch.setattr(engine, "generate_strategy_signals", signal)
    bars = _controlled_candles()
    bars[1].update(high=111.0, close=110.0)
    for bar in bars[2:]:
        bar.update(open=110.0, high=111.0, low=109.0, close=110.0)
    req = _controlled_request().model_copy(update={
        "strategy": "adaptive_edge", "strategy_params": params, "num_lots": 2, "trail_points": None,
    })
    result = engine.run_unified_backtest(bars, req)
    assert not result.trades
    assert len(result.open_positions) == 1
    assert result.open_positions[0].partial_exit_qty == partial
    assert result.open_positions[0].qty == 2 - partial


@pytest.mark.parametrize("direction", ["LONG", "SHORT"])
def test_sibling_option_opening_gap_ignores_future_bar_range(monkeypatch, direction):
    """Retain #836's option-price causality regression under current timestamp semantics."""
    from app.engines.backtest import unified_engine as engine

    def signal(df, *_):
        longs, shorts = _one_long_signal(df)
        return (longs, shorts) if direction == "LONG" else (shorts, longs)

    monkeypatch.setattr(engine, "generate_strategy_signals", signal)
    req = _controlled_request().model_copy(update={
        "contract_type": "options_atm", "stop_points": 2.0, "trail_points": None,
    })
    opening = 95 if direction == "LONG" else 105
    trades = []
    for later_range in (1, 45):
        bars = _controlled_candles()
        bars[13].update(open=opening, close=opening, high=opening + later_range, low=opening - later_range)
        result = engine.run_unified_backtest(bars, req)
        assert len(result.trades) == 1 and not result.open_positions
        trades.append(result.trades[0])
    assert trades[0].exit_price == trades[1].exit_price == opening
    assert trades[0].exit_time_kind == trades[1].exit_time_kind == "BAR_OPEN"
    assert trades[0].exit_reason == trades[1].exit_reason == "STOP_LOSS"
    assert trades[0].gross_pnl == trades[1].gross_pnl
    assert trades[0].friction_cost == trades[1].friction_cost

