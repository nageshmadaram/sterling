"""Research boundaries: no future bars, no test-driven candidate selection."""
from types import SimpleNamespace

import pandas as pd
import pytest

from app.schemas.backtest import UnifiedWalkForwardRequest
from app.engines.backtest import walk_forward as wf


def plan(**changes):
    data = dict(replay=dict(strategy="supertrend", symbol="NIFTY", timeframe="5m",
                            lot_size=1, starting_capital=100000),
                candidates=[dict(period1=10, mult1=1.5), dict(period1=20, mult1=1.5)],
                warmup_sessions=1, validation_sessions=1, embargo_sessions=1,
                holdout_sessions=1, folds=2, min_validation_trades=2)
    data.update(changes)
    return UnifiedWalkForwardRequest.model_validate(data)


def bars():
    return [dict(timestamp=(d + pd.Timedelta(hours=9, minutes=15 + 5*i)).isoformat(),
                 open=100., high=101., low=99., close=100., volume=1.)
            for d in pd.date_range("2026-05-04", periods=8, freq="B") for i in range(60)]


def test_validation_selects_and_only_winner_reaches_holdout(monkeypatch):
    calls = []
    def run(rows, req, *, data_source_label, evaluation_start):
        calls.append((rows[0]["timestamp"][:10], rows[-1]["timestamp"][:10],
                      evaluation_start.isoformat(), req.strategy_params["period1"]))
        metrics = SimpleNamespace(total_trades=2, net_pnl_inr=100. if req.strategy_params["period1"] == 20 else 5.)
        metrics.model_dump = lambda: dict(total_trades=metrics.total_trades, net_pnl_inr=metrics.net_pnl_inr)
        return SimpleNamespace(metrics=metrics, funding_rejections=0,
                               model_dump=lambda **kw: {"metrics": metrics.model_dump()})
    monkeypatch.setattr(wf.engine, "run_unified_backtest", run)
    result = wf.run_supertrend_walk_forward(bars(), plan())
    assert result["promotion_authorized"] is False
    assert result["holdout_independence_attested"] is False
    assert len(calls) == 6
    assert [fold["selected_candidate_index"] for fold in result["folds"]] == [1, 1]
    assert calls[:3] == [("2026-05-04", "2026-05-05", "2026-05-05", 10),
                         ("2026-05-04", "2026-05-05", "2026-05-05", 20),
                         ("2026-05-04", "2026-05-07", "2026-05-07", 20)]
    assert calls[3][0] > calls[2][1]


def test_insufficient_validation_trades_never_run_holdout(monkeypatch):
    calls = []
    def run(rows, req, **kw):
        calls.append(kw["evaluation_start"])
        metrics = SimpleNamespace(total_trades=1, net_pnl_inr=100.)
        metrics.model_dump = lambda: dict(total_trades=1, net_pnl_inr=100.)
        return SimpleNamespace(metrics=metrics, funding_rejections=0)
    monkeypatch.setattr(wf.engine, "run_unified_backtest", run)
    report = wf.run_supertrend_walk_forward(bars(), plan())
    assert len(calls) == 4
    assert all(f["holdout"] is None for f in report["folds"])


@pytest.mark.parametrize("mutation", ["duplicate", "reverse", "short"])
def test_invalid_dataset_rejected(mutation):
    data = bars()
    if mutation == "duplicate":
        data.insert(1, data[0])
    elif mutation == "reverse":
        data.reverse()
    else:
        data = data[:60]
    with pytest.raises(ValueError):
        wf.run_supertrend_walk_forward(data, plan())


def test_warmup_only_prefix_has_no_trades_or_equity(monkeypatch):
    from app.engines.backtest import unified_engine as engine
    data = bars()[:120]
    def signals(df, strategy, params):
        long = pd.Series(False, index=df.index)
        long.iloc[[20, 59]] = True
        return long, pd.Series(False, index=df.index)
    monkeypatch.setattr(engine, "generate_strategy_signals", signals)
    result = engine.run_unified_backtest(data, plan().replay,
                                       evaluation_start=pd.Timestamp("2026-05-05").date())
    assert not result.trades
    assert result.candles_evaluated == 60
    assert len(result.equity_curve) == 60
    assert result.start_date.startswith("2026-05-05")
    assert result.ending_capital == result.starting_capital
