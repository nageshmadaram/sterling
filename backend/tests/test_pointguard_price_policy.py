"""Focused regression cases for PointGuard pure price policy."""
from decimal import Decimal as D
import pytest
from app.engines.pointguard import PricePlan

def plan():
    return PricePlan(D("10"), D("0.05"), D("9"))

def test_first_target_uses_executable_bid():
    p = plan()
    assert p.first_target == D("11")
    assert not p.target_observed(D("10.95"))
    assert p.target_observed(D("11"))

def test_one_point_ladder_and_no_lowering():
    p = plan()
    assert p.runner_stop(D("10.95"), D("9")) == D("9")
    assert p.runner_stop(D("11"), D("9")) == D("10")
    assert p.runner_stop(D("12"), D("10")) == D("11")
    assert p.runner_stop(D("13"), D("11")) == D("12")
    assert p.runner_stop(D("11"), D("12")) == D("12")

def test_weighted_fill_tick_rounding():
    p = PricePlan(D("10.03"), D("0.05"), D("9"))
    assert p.first_target == D("11.05")
    assert p.runner_stop(D("11.05"), D("9")) == D("10.05")

@pytest.mark.parametrize("invalid", [D("NaN"), D("Infinity"), D("0"), D("-1")])
def test_invalid_bid_rejected(invalid):
    with pytest.raises(ValueError):
        plan().target_observed(invalid)

def test_invalid_stop_rejected():
    with pytest.raises(ValueError):
        PricePlan(D("10"), D("0.05"), D("10"))
    with pytest.raises(ValueError):
        PricePlan(D("10"), D("0.05"), D("9.01"))
