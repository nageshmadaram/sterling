"""Unit tests for cost calculation, target feasibility, and trade planning."""

import pytest
from app.engines.snapback.config import SnapbackConfig
from app.engines.snapback.intraday_models import SetupDecision
from app.engines.snapback.intraday_economics import (
    calculate_cost_estimate,
    calculate_required_target,
    evaluate_feasibility,
    build_trade_plan,
)


def test_calculate_cost_estimate():
    cfg = SnapbackConfig(trading_mode="scalp")
    cost = calculate_cost_estimate(quantity=50, ask_entry=100.0, bid_exit=99.0, cfg=cfg)

    assert cost.quantity == 50
    assert cost.spread_points == 1.0
    assert cost.total_round_trip_cost > 0
    assert cost.cost_per_unit_points > 1.0


def test_calculate_required_target_formula():
    # Example from spec: u=1.8, d=4, min_rr=1.0 -> T_required = 1.8 + 1.0 * (4 + 1.8) = 7.6
    req_target = calculate_required_target(stop_points=4.0, cost_per_unit_points=1.8, min_net_rr=1.0)
    assert req_target == pytest.approx(7.6)


def test_evaluate_feasibility():
    assert evaluate_feasibility(effective_target=7.6, feasible_ceiling=10.0) == "FEASIBLE"
    assert evaluate_feasibility(effective_target=12.0, feasible_ceiling=10.0) == "UNATTAINABLE"
    assert evaluate_feasibility(effective_target=7.6, feasible_ceiling=0.0) == "UNMEASURED"


def test_build_trade_plan_success():
    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    setup = SetupDecision(
        setup_id="s1",
        timestamp_ms=1700000000000,
        symbol="NIFTY",
        side="PE",
        trigger_price=20000.0,
        mean_target=19900.0,
        invalidation_reference=20050.0,
        band_reentry_confirmed=True,
        is_eligible=True,
    )

    plan = build_trade_plan(
        setup=setup,
        contract_symbol="NIFTY_PE",
        ask_entry=100.0,
        bid_exit=99.0,
        lot_size=50,
        cfg=cfg,
        available_cash=100000.0,
        remaining_day_loss=2000.0,
        feasible_ceiling=15.0,
        now_ms=1700000000000,
    )

    assert plan.quantity == 50
    assert plan.lots == 1
    assert plan.feasibility_status == "FEASIBLE"
    assert plan.effective_target_points >= 5.0
    assert plan.cash_required > 5000.0
    assert plan.risk_amount > 200.0


def test_build_trade_plan_unaffordable_risk():
    cfg = SnapbackConfig(trading_mode="scalp")
    setup = SetupDecision(
        setup_id="s1",
        timestamp_ms=1700000000000,
        symbol="NIFTY",
        side="PE",
        trigger_price=20000.0,
        mean_target=19900.0,
        invalidation_reference=20050.0,
        band_reentry_confirmed=True,
        is_eligible=True,
    )

    # Remaining day loss limit of 10 INR is way too low for 1 lot risk
    plan = build_trade_plan(
        setup=setup,
        contract_symbol="NIFTY_PE",
        ask_entry=100.0,
        bid_exit=99.0,
        lot_size=50,
        cfg=cfg,
        available_cash=100000.0,
        remaining_day_loss=10.0,
        now_ms=1700000000000,
    )

    assert plan.quantity == 0
    assert plan.lots == 0


def test_target_tick_rounding_cannot_weaken_minimum_or_exceed_ceiling(monkeypatch):
    import app.engines.snapback.intraday_economics as economics

    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    setup = SetupDecision("s", 1700000000000, "NIFTY", "PE",
                          20000.0, 19900.0, 20050.0, True, True)
    monkeypatch.setattr(economics, "calculate_required_target", lambda *args: 7.51)
    kwargs = dict(setup=setup, contract_symbol="TEST_PE", ask_entry=100.0,
                  bid_exit=99.0, lot_size=50, cfg=cfg,
                  available_cash=100000.0, remaining_day_loss=2000.0)
    plan = build_trade_plan(**kwargs, feasible_ceiling=8.0, tick_size=0.05)
    assert plan.effective_target_points == pytest.approx(7.55)
    assert plan.quantity == 50
    rejected = build_trade_plan(**kwargs, feasible_ceiling=7.53, tick_size=0.05)
    assert rejected.quantity == 0
    assert rejected.feasibility_status == "UNATTAINABLE"


def test_shared_option_costs_use_venue_and_effective_sell_stt():
    from datetime import date
    from app.engines.snapback.intraday_economics import modeled_option_order_charges

    before = modeled_option_order_charges("NFO", "SELL", 50, 100, date(2026, 3, 31))
    after = modeled_option_order_charges("NFO", "SELL", 50, 100, date(2026, 4, 1))
    bfo = modeled_option_order_charges("BFO", "SELL", 50, 100, date(2026, 4, 1))
    buy = modeled_option_order_charges("NFO", "BUY", 50, 100, date(2026, 4, 1))
    assert before.stt == 5.0
    assert after.stt == 7.5
    assert buy.stt == 0
    assert buy.brokerage == before.brokerage == after.brokerage == 20.0
    assert bfo.exchange_txn != after.exchange_txn
    assert buy.stamp > 0 and after.stamp == 0
    with pytest.raises(ValueError):
        modeled_option_order_charges("UNKNOWN", "BUY", 50, 100, date(2026, 4, 1))

@pytest.mark.parametrize("field", ["available_cash", "remaining_day_loss", "feasible_ceiling"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_economic_inputs_cannot_admit_a_trade(field, value):
    import math

    cfg = SnapbackConfig(trading_mode="scalp", scalp_target_points=5.0, scalp_stop_points=4.0)
    setup = SetupDecision(
        setup_id="s1", timestamp_ms=1700000000000, symbol="NIFTY",
        side="PE", trigger_price=20000.0, mean_target=19900.0,
        invalidation_reference=20050.0, band_reentry_confirmed=True, is_eligible=True,
    )
    kwargs = dict(setup=setup, contract_symbol="TEST_PE", ask_entry=100.0,
                  bid_exit=99.0, lot_size=50, cfg=cfg,
                  available_cash=100000.0, remaining_day_loss=2000.0,
                  feasible_ceiling=15.0)
    kwargs[field] = value
    plan = build_trade_plan(**kwargs)
    assert plan.quantity == plan.lots == 0
    assert plan.policy_hash == "rejected"
    assert math.isfinite(plan.feasible_target_ceiling)
    assert math.isfinite(plan.risk_amount)
    assert math.isfinite(plan.cash_required)
