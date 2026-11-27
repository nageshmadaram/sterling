from decimal import Decimal as D
import pytest

from app.engines.apex.adaptive_trail import VolatilityTrail


def test_warmup_spread_floor_and_cap():
    t = VolatilityTrail(2,D("2"),D("3"),D("3"))
    assert t.distance([D("10")],spread=D(".3"),minimum=D(".5")) == D(".9")
    assert t.distance([D("10"),D("10.1"),D("10.2")],spread=D(".05"),minimum=D(".5")) == D(".5")
    assert t.distance([D("10"),D("11"),D("14")],spread=D(".05"),minimum=D(".5")) == D("3")


def test_rolling_window_ignores_old_prices_and_invalid_parameters_fail():
    t = VolatilityTrail(2,D("2"),D("2"),D("3"))
    assert t.distance([D("99"),D("10"),D("10.1"),D("10.2")],spread=D(".05"),minimum=D(".5")) == D(".5")
    with pytest.raises(ValueError):
        t.distance([D("10")],spread=D(".05"),minimum=D("4"))
    with pytest.raises(ValueError):
        VolatilityTrail(65,D("2"),D("2"),D("3"))
