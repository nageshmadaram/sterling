from datetime import datetime, timedelta

import pandas as pd
import pytest

from app.engines.backtest import unified_engine
from app.schemas.backtest import UnifiedBacktestRequest


def candles():
    start = datetime(2026, 11, 23, 9, 15)
    return [
        {"timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
         "open": 100, "high": 101, "low": 99, "close": 100}
        for i in range(20)
    ]


def test_replay_has_no_synthetic_timestamp_fallback():
    tape = candles()
    for row in tape:
        del row["timestamp"]
    with pytest.raises(ValueError, match="Missing candle timestamps"):
        unified_engine.run_unified_backtest(tape, UnifiedBacktestRequest())


def test_replay_rejects_missing_timestamp_with_other_rows_dated():
    tape = candles()
    del tape[-1]["timestamp"]
    with pytest.raises(ValueError, match="Missing or duplicate candle timestamps"):
        unified_engine.run_unified_backtest(tape, UnifiedBacktestRequest())


def test_replay_rejects_duplicate_timestamps():
    tape = candles()
    tape[-1]["timestamp"] = tape[-2]["timestamp"]
    with pytest.raises(ValueError, match="Missing or duplicate candle timestamps"):
        unified_engine.run_unified_backtest(tape, UnifiedBacktestRequest())


def test_replay_marks_absent_volume_without_fabricating_trading_activity(monkeypatch):
    def capture_volume(frame, strategy, params):
        assert "volume" not in frame  # absent evidence is not a synthetic volume column
        no_signal = pd.Series(False, index=frame.index)
        return no_signal, no_signal

    monkeypatch.setattr(unified_engine, "generate_strategy_signals", capture_volume)
    result = unified_engine.run_unified_backtest(candles(), UnifiedBacktestRequest())
    assert result.metrics.total_trades == 0
