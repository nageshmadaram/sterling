import pytest
from pydantic import ValidationError

from app.schemas.backtest import UnifiedBacktestRequest


@pytest.mark.parametrize("params", [
    {"vol_surge_mult": -1},
    {"atr_mult": 0},
    {"min_body_ratio": -0.5},
    {"min_body_ratio": 1.1},
    {"min_body_ratio": float("nan")},
    {"atr_mult": float("inf")},
    {"min_body_ratio": True},
    {"min_body_rato": 0.95},
    {"stagnation_bars": 2.5},
    {"tranche_a_r": 0},
    {"version": "v3_unknown"},
    {"version": "v1_baseline", "strategy_version": "v2_hardened"},
    {"strategy_version": "v1_baseline", "atr_mult": 1.3},
])
def test_adaptive_edge_rejects_unknown_and_out_of_range_parameters(params):
    with pytest.raises(ValidationError):
        UnifiedBacktestRequest(strategy="adaptive_edge", strategy_params=params)


def test_legacy_version_alias_is_normalized_for_signal_and_execution():
    request = UnifiedBacktestRequest(strategy_params={"version": "v1_baseline"})
    assert request.strategy_params == {"strategy_version": "v1_baseline"}


@pytest.mark.parametrize("ratio", [0, 1])
def test_adaptive_edge_accepts_bounded_v2_body_ratio(ratio):
    request = UnifiedBacktestRequest(strategy_params={
        "strategy_version": "v2_hardened",
        "vol_surge_mult": 2,
        "atr_mult": 1.5,
        "min_body_ratio": ratio,
        "stagnation_bars": 6,
        "tranche_a_r": 1.0,
    })
    assert request.strategy_params["min_body_ratio"] == ratio
