"""Synthetic deterministic specification acceptance fixtures; never broker I/O."""
from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.engines.apex.fixed_time_reference import (
    CompletedBin, CostScenario, POLICY_ID, features, plan,
)

TICK = D(".05")
STOCK_TICK = D(".05")
LOT = 500
COST = CostScenario("synthetic-fixed-v1", lambda e,x,q: D("100"),
                    D("50"), D("50"), D("50"), D("50"))


def series(side="CE"):
    values = []
    for i in range(31):
        boundary = 1000*(i+1)
        utc = 1796610000000 + boundary
        bid = D("98.80") if i==0 else D("99.00") if i<=25 else D("99.90")
        stock = D("1000") + (D(".05")*i if side=="CE" else -D(".05")*i)
        values.append(CompletedBin(
            boundary, 1, "synthetic-option", LOT, boundary-100, boundary-200,
            utc-1000, utc-1000, utc, f"option-{i}", f"stock-{i}",
            bid, bid+D(".20"), stock, 1000+i*500, True, True))
    return values


def calculate(rows, side="CE", costs=COST, limit=D("200")):
    return plan(rows, side=side, option_tick=TICK, stock_tick=STOCK_TICK,
                lot=LOT, costs=costs, max_target_price=limit)


@pytest.mark.parametrize("side", ["CE","PE"])
def test_worked_economics_and_direction(side):
    p = calculate(series(side), side)
    assert p.policy_id == POLICY_ID
    assert (p.entry,p.bid,p.friction,p.stop,p.target) == (
        D("100.10"), D("99.90"), D(".55"), D("98.70"), D("102.95"))
    assert p.planned_loss == D("850")
    assert p.target_net == D("1275")
    assert p.premium_zero_loss == D("50200")
    assert not p.failed_gates


@pytest.mark.parametrize("mutation", [
    lambda rows: rows[:20]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], epoch=2)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], option_source_id=rows[19].option_source_id)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], capture_continuous=False)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], stock_exchange_ms=rows[20].option_exchange_ms+1)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], option_exchange_ms=rows[20].boundary_utc_ms-6000)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], volume_units_verified=False)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], volume_units=0)]+rows[21:],
    lambda rows: rows[:20]+[replace(rows[20], ask=rows[20].bid)]+rows[21:],
])
def test_invalid_provenance_cannot_produce_plan(mutation):
    with pytest.raises(ValueError):
        calculate(mutation(series()))


def test_packet_burst_does_not_pass_sustained_momentum():
    rows = series()
    rows[-6:] = [replace(b, bid=D("99.90"), ask=D("100.10")) for b in rows[-6:]]
    assert "OPTION_MOMENTUM" in calculate(rows).failed_gates


def test_short_stock_reversal_blocks_even_with_positive_longer_returns():
    rows = series()
    rows[-1] = replace(rows[-1], stock=D("1001.20"))
    f = features(rows, side="CE", option_tick=TICK, stock_tick=STOCK_TICK, lot=LOT)
    assert f.stock_returns[0] < 0 < f.stock_returns[1]
    assert "STOCK_CONFIRMATION" in calculate(rows).failed_gates


def test_no_volume_increment_blocks():
    rows = series()
    rows[-5:] = [replace(b, volume_units=rows[-6].volume_units) for b in rows[-5:]]
    assert "NO_VOLUME_INCREMENT" in calculate(rows).failed_gates


def test_nonlinear_fees_target_is_first_satisfying_tick():
    def fees(e,x,q):
        return D("100") + (D("23") if x>=D("102.50") else D("0"))
    costs = replace(COST, version="synthetic-step-fees", fees=fees)
    p = calculate(series(), costs=costs)
    assert p.target_net >= D("1.5")*p.planned_loss
    previous = p.target-TICK
    assert LOT*(previous-p.entry)-fees(p.entry,previous,LOT)-costs.target_reserve < D("1.5")*p.planned_loss
    assert p.target == D("103.00")


def test_missing_target_limit_refuses():
    with pytest.raises(ValueError,match="TARGET_NOT_FEASIBLE"):
        calculate(series(), limit=D("102"))


def test_confirmation_and_refresh_never_extend_original_opportunity():
    from app.engines.apex.fixed_time_episode import arm, advance, admission_deadline
    p = calculate(series())
    episode = arm("episode", "contract", "CE", 31000, p, TICK)
    assert episode.chase_ceiling == D("100.20")
    confirmed = advance(episode, contract_id="contract", side="CE", boundary_ms=32000, plan=p)
    assert confirmed.state == "QUALIFIED" and confirmed.valid_until_ms == 47000
    revised = advance(confirmed, contract_id="contract", side="CE", boundary_ms=33000, plan=p)
    assert revised.valid_until_ms == confirmed.valid_until_ms
    assert revised.episode_id == episode.episode_id
    assert admission_deadline(revised, decision_ms=33500, quote_valid_until_ms=34200) == 34200
    assert admission_deadline(revised, decision_ms=46900, quote_valid_until_ms=47900) == 47000
    with pytest.raises(ValueError, match="ADMISSION_EXPIRED"):
        admission_deadline(revised, decision_ms=33500, quote_valid_until_ms=33500)
    with pytest.raises(ValueError, match="OPPORTUNITY_NOT_CURRENT"):
        admission_deadline(revised, decision_ms=47000, quote_valid_until_ms=47900)


def test_chase_and_duplicate_bin_and_cooldown():
    from app.engines.apex.fixed_time_episode import arm, advance, can_rearm
    p = calculate(series())
    episode = arm("episode", "contract", "CE", 31000, p, TICK)
    with pytest.raises(ValueError, match="NEW_COMPLETED_BIN_REQUIRED"):
        advance(episode, contract_id="contract", side="CE", boundary_ms=31000, plan=p)
    invalid = advance(episode, contract_id="contract", side="CE", boundary_ms=32000,
                      plan=replace(p, entry=D("100.25")))
    assert invalid.state == "INVALIDATED"
    assert not can_rearm(now_ms=61999, terminal_ms=32000, consecutive_nonqualifying_bins=5)
    assert not can_rearm(now_ms=62000, terminal_ms=32000, consecutive_nonqualifying_bins=4)
    assert can_rearm(now_ms=62000, terminal_ms=32000, consecutive_nonqualifying_bins=5)


def test_account_budget_refusal_preserves_market_qualification():
    from app.engines.apex.fixed_time_admission import BudgetSnapshot, evaluate
    p = calculate(series())
    snapshot = BudgetSnapshot(
        account_scope="owner-account", as_of_ms=30000, valid_until_ms=32000,
        available_cash_after_reservations=D("60000"),cash_buffer=D("100"),
        entry_charge_reserve=D("50"),per_trade_stop_budget=D("1000"),
        per_trade_premium_budget=D("20000"),aggregate_stop_budget=D("5000"),
        aggregate_premium_budget=D("100000"),existing_reserved_stop=D("0"),
        existing_reserved_premium=D("0"),daily_loss=D("0"),daily_loss_limit=D("1000"),
        existing_apex_exposure=False,existing_underlying_exposure=False,
        concentration_permitted=True,settlement_margin_sufficient=True,authority_permitted=True)
    d = evaluate(p,snapshot,account_scope="owner-account",now_ms=31000,exchange_lot=500)
    assert not p.failed_gates
    assert d.state == "BLOCKED" and d.quantity == 0
    assert d.failed_gates == ("PREMIUM_BUDGET_EXCEEDED",)
    assert d.minimum_cash_required == D("50200")
    d = evaluate(p,replace(snapshot,per_trade_premium_budget=D("55000")),
                 account_scope="owner-account",now_ms=31000,exchange_lot=500)
    assert d.state == "BUDGET_CHECK_PASSED" and d.quantity == 500
    d = evaluate(p,replace(snapshot,existing_underlying_exposure=True,
                           authority_permitted=None,available_cash_after_reservations=None),
                 account_scope="owner-account",now_ms=32000,exchange_lot=1000)
    assert {"ACCOUNT_SNAPSHOT_STALE","EXACTLY_ONE_LOT_REQUIRED",
            "UNKNOWN_AVAILABLE_CASH_AFTER_RESERVATIONS","UNDERLYING_EXPOSURE_EXISTS",
            "UNKNOWN_AUTHORITY_PERMITTED","PREMIUM_BUDGET_EXCEEDED"} <= set(d.failed_gates)
    assert d.quantity == 0
    assert evaluate(p,snapshot,account_scope="other",now_ms=31000,exchange_lot=500).failed_gates == ("ACCOUNT_SCOPE_MISMATCH",)
