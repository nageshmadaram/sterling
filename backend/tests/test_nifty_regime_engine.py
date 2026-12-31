"""Unit tests for the read-only Nifty 50 Options Regime Strategy engine."""
from __future__ import annotations

import pytest

from app.engines.nifty_regime import (
    BASELINE_DATE,
    CONCEPT_FIELD_GUIDE,
    NIFTY_LOT_SIZE,
    PLAYBOOK_IDS,
    SIGNAL_SCHEMA,
    OptionLegSpec,
    black76_snapshot,
    build_sterling_signal,
    classify_regime,
    evaluate_all_playbooks,
    expected_move,
    get_baseline_snapshot,
    get_field_guide,
    multi_leg_analytics,
    put_call_parity_check,
    resolve_inputs,
)


def test_baseline_2026_12_30_integrity():
    snap = get_baseline_snapshot()
    assert snap["baseline_date"] == "2026-12-30"
    assert str(BASELINE_DATE) == "2026-12-30"
    assert snap["read_only"] is True
    assert snap["live_execution"] is False
    assert snap["market"]["lot_size"] == NIFTY_LOT_SIZE == 65
    assert snap["data_provenance"]["live_broker_feed"] is False
    chain = snap["chain"]
    assert chain["parity_checked"] >= 9
    assert chain["parity_passed"] == chain["parity_checked"]
    assert any(r["is_atm"] for r in chain["rows"])


def test_black76_pricing_iv_roundtrip_and_parity():
    ce = black76_snapshot(forward=24910, strike=24900, dte=6, sigma=0.146, risk_free_rate=0.065, side="CE")
    pe = black76_snapshot(forward=24910, strike=24900, dte=6, sigma=0.146, risk_free_rate=0.065, side="PE")

    assert ce["model"] == "Black-76"
    assert ce["read_only"] is True
    assert ce["live_execution"] is False
    assert ce["price"] > 0 and pe["price"] > 0
    assert 0.45 < ce["greeks"]["forward_delta"] < 0.60
    assert -0.55 < pe["greeks"]["forward_delta"] < -0.40

    iv_solved = black76_snapshot(
        forward=24910,
        strike=24900,
        dte=6,
        market_price=ce["price"],
        risk_free_rate=0.065,
        side="CE",
    )
    assert iv_solved["implied_vol"] == pytest.approx(0.146, abs=5e-4)

    parity = put_call_parity_check(
        call_price=ce["price"],
        put_price=pe["price"],
        forward=24910,
        strike=24900,
        dte=6,
        risk_free_rate=0.065,
        tolerance_pts=0.05,
    )
    assert parity["holds"] is True
    assert abs(parity["residual_pts"]) < 0.05


def test_black76_greeks_match_finite_differences():
    f, k, dte, sigma, r = 24910.0, 25000.0, 10.0, 0.16, 0.065
    base = black76_snapshot(forward=f, strike=k, dte=dte, sigma=sigma, risk_free_rate=r, side="CE")
    eps_f = 1.0
    up_f = black76_snapshot(forward=f + eps_f, strike=k, dte=dte, sigma=sigma, risk_free_rate=r, side="CE")
    dn_f = black76_snapshot(forward=f - eps_f, strike=k, dte=dte, sigma=sigma, risk_free_rate=r, side="CE")
    fd_delta = (up_f["price"] - dn_f["price"]) / (2 * eps_f)
    assert base["greeks"]["forward_delta"] == pytest.approx(fd_delta, abs=0.02)

    eps_s = 0.01
    up_s = black76_snapshot(forward=f, strike=k, dte=dte, sigma=sigma + eps_s, risk_free_rate=r, side="CE")
    dn_s = black76_snapshot(forward=f, strike=k, dte=dte, sigma=sigma - eps_s, risk_free_rate=r, side="CE")
    fd_vega = (up_s["price"] - dn_s["price"]) / 2.0
    assert base["greeks"]["vega_per_vol_point"] == pytest.approx(fd_vega, abs=0.15)


def test_black76_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        black76_snapshot(forward=24910, strike=24900, dte=6, side="CE")
    with pytest.raises(ValueError):
        black76_snapshot(forward=-100, strike=24900, dte=6, sigma=0.15, side="CE")
    with pytest.raises(ValueError):
        black76_snapshot(forward=24910, strike=24900, dte=6, market_price=999999, side="CE")


def test_expected_move_and_multileg_iron_condor():
    em = expected_move(forward=24910, atm_iv=0.146, dte=6, straddle_price=360.0)
    assert em["one_sigma_pts"] > 400
    assert em["straddle_08_pts"] == pytest.approx(288.0, abs=0.01)

    legs = [
        OptionLegSpec("BUY", "PE", 24300, 0.176),
        OptionLegSpec("SELL", "PE", 24500, 0.164),
        OptionLegSpec("SELL", "CE", 25300, 0.138),
        OptionLegSpec("BUY", "CE", 25500, 0.150),
    ]
    ic = multi_leg_analytics(legs=legs, forward=24910, dte=6, risk_free_rate=0.065, lot_size=65, lots=1)
    payoff = ic["payoff"]
    assert payoff["is_credit"] is True
    assert payoff["max_profit_pts"] is not None and payoff["max_profit_pts"] > 0
    assert payoff["max_loss_pts"] is not None and payoff["max_loss_pts"] < 0
    assert len(payoff["breakevens"]) == 2
    assert payoff["max_profit_pts"] + abs(payoff["max_loss_pts"]) == pytest.approx(200.0, abs=0.5)


def test_field_guide_has_exactly_20_unique_concepts():
    full = get_field_guide()
    assert full["total_concepts"] == 20
    assert full["returned_concepts"] == 20
    assert len(CONCEPT_FIELD_GUIDE) == 20
    ids = [c["id"] for c in full["concepts"]]
    slugs = [c["slug"] for c in full["concepts"]]
    assert ids == list(range(1, 21))
    assert len(set(slugs)) == 20
    assert len(full["categories"]) == 4

    filtered = get_field_guide(query="vanna")
    assert filtered["returned_concepts"] >= 1
    assert any(c["slug"] == "vanna-charm-flows" for c in filtered["concepts"])

    by_cat = get_field_guide(category="Volatility & Pricing")
    assert by_cat["returned_concepts"] == 5


def test_four_playbooks_selected_by_matching_regimes():
    # PB1: Low-vol directional trend
    r1 = classify_regime(resolve_inputs(vix=12.4, atm_iv=0.122, rv20=0.125, iv_rank=22, pcr_oi=0.72, gex_regime="NEGATIVE", bias="BEARISH", term_spread_pts=0.9))
    assert r1["recommended_playbook_id"] == "PB1_LOW_VOL_TREND"

    # PB2: Baseline 30 Dec 2026 high-vol/positive-VRP range
    r2 = classify_regime(resolve_inputs())
    assert r2["recommended_playbook_id"] == "PB2_HIGH_VOL_RANGE"

    # PB3: Compressed IV + steep contango calendar
    r3 = classify_regime(resolve_inputs(vix=13.5, atm_iv=0.115, rv20=0.118, iv_rank=24, term_spread_pts=2.8, gex_regime="POSITIVE", bias="NEUTRAL", dte=6))
    assert r3["recommended_playbook_id"] == "PB3_EVENT_VOL_EXPANSION"

    # PB4: Elevated VIX + steep skew + backwardation stress
    r4 = classify_regime(resolve_inputs(vix=24.5, atm_iv=0.25, rv20=0.22, iv_rank=88, skew_25d_pts=6.8, term_spread_pts=-2.8, gex_regime="NEGATIVE"))
    assert r4["recommended_playbook_id"] == "PB4_STRESS_DEFENSIVE"
    assert r4["stand_aside_advised"] is True

    all_pbs = evaluate_all_playbooks(resolve_inputs())
    assert tuple(pb["id"] for pb in all_pbs) == PLAYBOOK_IDS


def test_sterling_signal_determinism_and_readonly_invariants():
    s1 = build_sterling_signal(as_of="2026-12-30T10:00:00+00:00")
    s2 = build_sterling_signal(as_of="2026-12-31T10:00:00+00:00")
    assert s1["schema"] == SIGNAL_SCHEMA == "STERLING_SIGNAL/v1"
    assert s1["read_only"] is True
    assert s1["live_execution"] is False
    assert s1["order_eligible"] is False
    assert s1["audit_hash"] == s2["audit_hash"]
    assert len(s1["playbooks"]) == 4
    assert s1["pricing_summary"]["parity_check"]["holds"] is True

    override = build_sterling_signal(playbook_id="PB1_LOW_VOL_TREND", bias="BULLISH")
    assert override["active_playbook_id"] == "PB1_LOW_VOL_TREND"
    assert override["playbook_override_applied"] is True
    assert override["audit_hash"] != s1["audit_hash"]
