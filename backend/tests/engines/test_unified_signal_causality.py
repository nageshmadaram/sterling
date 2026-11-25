import pandas as pd
import pytest

from app.engines.backtest.unified_engine import generate_strategy_signals


@pytest.mark.parametrize("version", ["v1_baseline", "v2_hardened"])
@pytest.mark.parametrize("side", [0, 1], ids=["long", "short"])
@pytest.mark.parametrize(
    "length, prefix_volume, appended_volume, expected_last_signal",
    [
        (21, 0, 100, True),
        (21, 0, 0, True),
        (21, 100, 100, True),
        (14, 0, 0, False),
    ],
    ids=["future-volume", "zero-volume", "positive-volume", "warmup"],
)
def test_adaptive_edge_signal_prefix_is_independent_of_later_candles(
    version, side, length, prefix_volume, appended_volume, expected_last_signal
):
    breakout = (100, 113, 98, 112) if side == 0 else (100, 102, 87, 88)
    extension = (breakout[3], breakout[3] + 1, breakout[3] - 1, breakout[3])
    rows = (
        [(100, 101, 99, 100, prefix_volume)] * (length - 1)
        + [(*breakout, prefix_volume), (*extension, appended_volume)]
    )
    tape = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])
    tape["dt"] = pd.date_range("2025-01-02 10:00", periods=len(tape), freq="5min")
    params = {"strategy_version": version}
    full = generate_strategy_signals(tape, "adaptive_edge", params)[side]
    for end in range(1, len(tape)):
        prefix = generate_strategy_signals(tape.iloc[:end], "adaptive_edge", params)[side]
        pd.testing.assert_series_equal(prefix, full.iloc[:end])
    assert bool(full.iloc[length - 1]) is expected_last_signal
