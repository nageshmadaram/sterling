import pytest
from pydantic import ValidationError

from app.engines.backtest.unified_engine import run_unified_backtest
from app.schemas.backtest import UnifiedBacktestRequest


@pytest.mark.parametrize(
    "field, value",
    [
        ("starting_capital", float("inf")),
        ("brokerage_per_order", float("inf")),
        ("stt_pct", float("inf")),
        ("stop_points", float("inf")),
        ("stop_points", -5),
        ("stop_points", 0),
        ("target_points", -10),
        ("trail_points", 0),
        ("num_lots", True),
        ("lot_size", True),
        ("lookback_days", "30"),
        ("session_cutoff_min", 15.0),
        ("slippage_points", "0.5"),
        ("dynamic_mode", "false"),
        ("dynamic_mode", 0),
        ("dynamic_mode", 1),
        ("contract_type", "futurse"),
        ("contract_type", "option"),
        ("contract_type", "options_typo"),
        ("expiry_cycle", "weakly"),
    ],
)
def test_rejects_invalid_explicit_backtest_configuration(field, value):
    with pytest.raises(ValidationError):
        UnifiedBacktestRequest(strategy="supertrend", **{field: value})


def test_accepts_explicit_ema_contract_types_and_indicative_option_cycles():
    ema = UnifiedBacktestRequest(strategy="ema_trend", contract_type="option")
    assert ema.contract_type == "option"
    indicative = UnifiedBacktestRequest(
        contract_type="options_itm_1", expiry_cycle="next_week", stop_points=5,
        target_points=None, brokerage_per_order=0,
    )
    assert indicative.stop_points == 5
    assert indicative.target_points is None
    assert indicative.brokerage_per_order == 0


def test_engine_revalidates_copied_request_before_using_candle_data():
    request = UnifiedBacktestRequest().model_copy(update={"stop_points": -5})
    with pytest.raises(ValidationError, match="stop_points"):
        run_unified_backtest([], request)
