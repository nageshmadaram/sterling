"""Research-only admission accounting; no broker or database."""
from app.engines.snapback import validate
from app.engines.snapback.intraday import make_plan


def test_large_lot_does_not_bypass_risk_budget():
    cfg = validate({"trading_mode": "scalp"})
    result = make_plan(100.0, 1000, cfg)
    assert not result["accepted"]
    assert result["quantity"] == 0
    assert result["one_lot_risk_inr"] == 5040.0
    assert result["risk_budget_inr"] == 500.0
    assert "stop_risk" in result["binding_admission_limits"]
    assert "cash" in result["binding_admission_limits"]


def test_cash_constraint_distinct_from_stop_risk():
    cfg = validate({"trading_mode": "scalp"})
    result = make_plan(2000.0, 65, cfg)
    assert not result["accepted"]
    assert "cash" in result["binding_admission_limits"]
    assert "stop_risk" not in result["binding_admission_limits"]


def test_small_lot_preserves_baseline_admission():
    cfg = validate({"trading_mode": "scalp"})
    result = make_plan(100.0, 65, cfg)
    assert result["accepted"]
    assert result["quantity"] == 65
    assert result["binding_admission_limits"] == []
    assert result["one_lot_risk_inr"] == 365.0


def test_direction_experiment_does_not_raise_risk():
    baseline = validate({"trading_mode": "scalp"})
    experiment = validate({"trading_mode": "scalp",
                           "allow_fade_down": True, "hedge_mode": "none"})
    assert baseline.allow_fade_down is False
    assert experiment.allow_fade_down is True
    assert baseline.scalp_risk_pct == experiment.scalp_risk_pct
    assert baseline.capital_inr == experiment.capital_inr
    assert make_plan(100.0, 1000, experiment)["accepted"] is False
