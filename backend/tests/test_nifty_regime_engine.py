"""Unit tests for the read-only Nifty 50 Options Regime Strategy engine (PDF-aligned)."""
from __future__ import annotations

import pytest

from app.engines.nifty_regime import (
    BASELINE_DATE,
    CONCEPT_FIELD_GUIDE,
    INDEX_SPECS,
    NIFTY_LOT_SIZE,
    PLAYBOOK_IDS,
    SIGNAL_SCHEMA,
    OptionLegSpec,
    black76_snapshot,
    build_pdf_baseline_watch_signals,
    build_signals_feed,
    build_sterling_signal,
    build_universe_from_master,
    classify_regime,
    daily_gamma_scalp_breakeven,
    evaluate_all_playbooks,
    expected_move,
    get_baseline_snapshot,
    get_field_guide,
    multi_leg_analytics,
    pick_nearest_option_row,
    put_call_parity_check,
    resolve_inputs,
    scan_archive_sessions,
)


def test_baseline_2026_12_30_matches_pdf_exact_values():
    snap = get_baseline_snapshot()
    assert snap["baseline_date"] == "2026-12-30"
    assert str(BASELINE_DATE) == "2026-12-30"
    assert snap["read_only"] is True
    assert snap["live_execution"] is False
    assert snap["data_provenance"]["live_broker_feed"] is False
    assert "INH000010812" in snap["data_provenance"]["attribution"]

    m = snap["market"]
    assert m["lot_size"] == NIFTY_LOT_SIZE == 65
    assert m["spot"] == pytest.approx(25078.65, abs=0.01)
    assert m["forward"] == pytest.approx(25145.0, abs=0.01)
    assert m["risk_free_rate"] == pytest.approx(0.0611, abs=1e-5)
    assert m["vix"] == pytest.approx(13.39, abs=0.01)
    assert m["atm_iv_pct"] == pytest.approx(11.80, abs=0.01)
    assert m["rv20_pct"] == pytest.approx(8.93, abs=0.01)
    assert m["rv30_pct"] == pytest.approx(14.03, abs=0.01)
    assert m["iv_rank"] == pytest.approx(22.5, abs=0.1)
    assert m["iv_percentile"] == pytest.approx(39.9, abs=0.1)
    assert m["pcr_oi"] == pytest.approx(0.53, abs=0.01)
    assert m["pcr_volume"] == pytest.approx(1.09, abs=0.01)
    assert m["pcr_all_expiry_oi"] == pytest.approx(0.71, abs=0.01)
    assert m["gex_cr_est"] == pytest.approx(17334.0, abs=1.0)
    assert m["gamma_flip"] == pytest.approx(24905.0, abs=1.0)
    assert m["call_wall"] == 25300.0
    assert m["put_wall"] == 25200.0
    assert m["call_wall_raw_oi"] == 25500.0
    assert m["put_wall_raw_oi"] == 24000.0
    assert m["max_pain"] == 25250.0
    assert m["max_pain_payout_cr"] == 824.0
    assert m["oi_cluster_strike"] == 25500.0
    assert m["oi_cluster_lakhs"] == pytest.approx(161.2, abs=0.1)

    term = snap["term_structure"]
    assert len(term) == 7
    budget_pt = next(p for p in term if p["expiry"] == "2027-02-02")
    assert budget_pt["atm_iv_pct"] == pytest.approx(13.89, abs=0.01)

    chain = snap["chain"]
    assert chain["atm_strike"] == 25100.0
    assert chain["parity_checked"] >= 9
    assert chain["parity_passed"] == chain["parity_checked"]
    assert any(r["is_atm"] for r in chain["rows"])


def test_black76_pricing_iv_roundtrip_and_parity():
    ce = black76_snapshot(forward=25145, strike=25100, dte=6, sigma=0.118, risk_free_rate=0.0611, side="CE")
    pe = black76_snapshot(forward=25145, strike=25100, dte=6, sigma=0.118, risk_free_rate=0.0611, side="PE")

    assert ce["model"] == "Black-76"
    assert ce["read_only"] is True
    assert ce["live_execution"] is False
    assert ce["price"] > 0 and pe["price"] > 0
    assert 0.45 < ce["greeks"]["forward_delta"] < 0.60
    assert -0.55 < pe["greeks"]["forward_delta"] < -0.40

    iv_solved = black76_snapshot(
        forward=25145,
        strike=25100,
        dte=6,
        market_price=ce["price"],
        risk_free_rate=0.0611,
        side="CE",
    )
    assert iv_solved["implied_vol"] == pytest.approx(0.118, abs=5e-4)

    parity = put_call_parity_check(
        call_price=ce["price"],
        put_price=pe["price"],
        forward=25145,
        strike=25100,
        dte=6,
        risk_free_rate=0.0611,
        tolerance_pts=0.05,
    )
    assert parity["holds"] is True
    assert abs(parity["residual_pts"]) < 0.05


def test_black76_greeks_match_finite_differences():
    f, k, dte, sigma, r = 25145.0, 25300.0, 10.0, 0.14, 0.0611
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
        black76_snapshot(forward=25145, strike=25100, dte=6, side="CE")
    with pytest.raises(ValueError):
        black76_snapshot(forward=-100, strike=25100, dte=6, sigma=0.118, side="CE")
    with pytest.raises(ValueError):
        black76_snapshot(forward=25145, strike=25100, dte=6, market_price=999999, side="CE")


def test_expected_move_gamma_scalp_be_and_iron_condor():
    em = expected_move(forward=25145, spot=25078.65, atm_iv=0.118, dte=6, straddle_price=305.15)
    assert em["one_sigma_pts"] == pytest.approx(379.5, abs=0.8)
    assert em["straddle_08_pts"] == pytest.approx(244.12, abs=0.05)

    # PDF 20/20: Gamma = 0.00208, Theta = -25.03/day -> ±155 pts (±0.62%)
    be = daily_gamma_scalp_breakeven(gamma=0.00208, theta_per_day=-25.03, forward=25078.65, lot_size=65)
    assert be["breakeven_move_pts"] == pytest.approx(155.1, abs=0.5)
    assert be["breakeven_move_pct"] == pytest.approx(0.62, abs=0.02)
    assert be["theta_per_lot_inr"] == pytest.approx(-1627.0, abs=1.0)

    legs = [
        OptionLegSpec("BUY", "PE", 24500, 0.140),
        OptionLegSpec("SELL", "PE", 24700, 0.130),
        OptionLegSpec("SELL", "CE", 25500, 0.122),
        OptionLegSpec("BUY", "CE", 25700, 0.132),
    ]
    ic = multi_leg_analytics(legs=legs, forward=25145, dte=6, risk_free_rate=0.0611, lot_size=65, lots=1)
    payoff = ic["payoff"]
    assert payoff["is_credit"] is True
    assert payoff["max_profit_pts"] is not None and payoff["max_profit_pts"] > 0
    assert payoff["max_loss_pts"] is not None and payoff["max_loss_pts"] < 0
    assert len(payoff["breakevens"]) == 2
    assert payoff["max_profit_pts"] + abs(payoff["max_loss_pts"]) == pytest.approx(200.0, abs=0.5)


def test_field_guide_matches_exact_20_pdf_concepts():
    full = get_field_guide()
    assert full["total_concepts"] == 20
    assert full["returned_concepts"] == 20
    assert len(CONCEPT_FIELD_GUIDE) == 20
    expected_titles = [
        "Expected Move",
        "IV Crush",
        "Dealer Hedging",
        "Implied vs. Realized Volatility",
        "Volatility Skew",
        "IV Rank vs. Percentile",
        "Volatility Term Structure",
        "Volatility Risk Premium",
        "Gamma Exposure (GEX)",
        "Gamma Squeeze",
        "Positive vs. Negative Gamma",
        "Gamma Flip Levels",
        "Vanna",
        "Charm",
        "Theta Decay Acceleration",
        "Max Pain",
        "Put-Call Ratio (PCR)",
        "Open Interest Concentration",
        "Call Walls & Put Walls",
        "Gamma Scalping",
    ]
    assert [c["title"] for c in full["concepts"]] == expected_titles
    assert [c["id"] for c in full["concepts"]] == list(range(1, 21))
    assert all(c.get("worked_example") and c.get("key_takeaway") for c in full["concepts"])

    filtered = get_field_guide(query="gamma flip")
    assert any(c["slug"] == "gamma-flip-levels" for c in filtered["concepts"])

    by_cat = get_field_guide(category="Volatility & Events")
    assert by_cat["returned_concepts"] == 6


def test_four_playbooks_selected_by_matching_regimes():
    r1 = classify_regime(resolve_inputs(vix=12.4, atm_iv=0.112, rv20=0.115, iv_rank=22, pcr_oi=0.72, gex_regime="NEGATIVE", bias="BEARISH", term_spread_pts=0.9))
    assert r1["recommended_playbook_id"] == "PB1_LOW_VOL_TREND"

    r2 = classify_regime(resolve_inputs())
    assert r2["recommended_playbook_id"] == "PB2_HIGH_VOL_RANGE"

    r3 = classify_regime(resolve_inputs(vix=13.5, atm_iv=0.115, rv20=0.118, iv_rank=24, term_spread_pts=2.8, gex_regime="POSITIVE", bias="NEUTRAL", dte=6))
    assert r3["recommended_playbook_id"] == "PB3_EVENT_VOL_EXPANSION"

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
    assert len(s1["term_structure"]) == 7
    assert s1["pricing_summary"]["gamma_scalp_be"]["breakeven_move_pts"] > 100
    assert s1["pricing_summary"]["parity_check"]["holds"] is True

    override = build_sterling_signal(playbook_id="PB1_LOW_VOL_TREND", bias="BULLISH")
    assert override["active_playbook_id"] == "PB1_LOW_VOL_TREND"
    assert override["playbook_override_applied"] is True
    assert override["audit_hash"] != s1["audit_hash"]


def test_signals_feed_archive_and_baseline_watch():
    archive = scan_archive_sessions()
    assert len(archive) >= 4
    archive_dates = {r["session_date"] for r in archive}
    assert {"2026-08-24", "2026-08-25", "2026-08-27"}.issubset(archive_dates)

    for row in archive:
        assert row["action"] == "BUY"
        assert row["side"] in ("CE", "PE")
        assert row["historical"] is True
        assert row["order_eligible"] is False
        assert row["stop_loss"] < row["entry_price"] < row["target"]
        assert row["stop_loss"] == pytest.approx(round(row["entry_price"] * 0.80, 2), abs=0.01)
        assert row["target"] == pytest.approx(round(row["entry_price"] * 1.40, 2), abs=0.01)
        assert row["points_diff"] == pytest.approx(round(row["current_price"] - row["entry_price"], 2), abs=0.01)

    watch = build_pdf_baseline_watch_signals()
    assert len(watch) == 2
    assert {w["side"] for w in watch} == {"CE", "PE"}
    assert all(w["session_date"] == "2026-12-30" for w in watch)
    assert all(w["status"] == "BASELINE_REF" for w in watch)
    assert all(w["historical"] is True and w["order_eligible"] is False for w in watch)
    assert all(w["stop_loss"] < w["entry_price"] < w["target"] for w in watch)

    feed = build_signals_feed()
    assert feed["source"] == "historical_archive"
    assert feed["read_only"] is True
    assert feed["auto_execution"] is False
    assert feed["total_signals"] == len(archive)
    assert all(r["status"] != "BASELINE_REF" for r in feed["signals"])
    assert len(feed["sessions"]) >= 3

    feed_with_watch = build_signals_feed(include_watch=True)
    assert feed_with_watch["total_signals"] == len(archive) + len(watch)

    aug24 = build_signals_feed(session_date="2026-08-24")
    assert aug24["total_signals"] >= 1
    assert all(r["session_date"] == "2026-08-24" for r in aug24["signals"])
    assert aug24["net_points"] == pytest.approx(
        round(sum(r["points_diff"] for r in aug24["signals"] if r["status"] in ("TARGET_HIT", "STOP_HIT", "EOD_EXIT")), 2),
        abs=0.01,
    )


def test_universal_scanner_universe_and_scope_filter():
    assert {s.option_name for s in INDEX_SPECS} == {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"}
    master = [
        {"name": "NIFTY", "instrument_type": "CE", "expiry": "2027-01-05", "strike": 25100, "instrument_token": 101, "tradingsymbol": "NIFTY2710525100CE", "lot_size": 65},
        {"name": "BANKNIFTY", "instrument_type": "PE", "expiry": "2027-01-28", "strike": 51200, "instrument_token": 201, "tradingsymbol": "BANKNIFTY27JAN51200PE", "lot_size": 30},
        {"name": "FINNIFTY", "instrument_type": "CE", "expiry": "2027-01-28", "strike": 24000, "instrument_token": 301, "tradingsymbol": "FINNIFTY27JAN24000CE", "lot_size": 40},
        {"name": "MIDCPNIFTY", "instrument_type": "PE", "expiry": "2027-01-28", "strike": 12425, "instrument_token": 401, "tradingsymbol": "MIDCPNIFTY27JAN12425PE", "lot_size": 75},
        {"name": "RELIANCE", "instrument_type": "CE", "expiry": "2027-01-28", "strike": 1280, "instrument_token": 501, "tradingsymbol": "RELIANCE27JAN1280CE", "lot_size": 500},
        {"name": "RELIANCE", "instrument_type": "CE", "expiry": "2027-01-28", "strike": 1300, "instrument_token": 502, "tradingsymbol": "RELIANCE27JAN1300CE", "lot_size": 500},
        # Expired row & malformed strike row must be ignored safely.
        {"name": "TCS", "instrument_type": "CE", "expiry": "2026-12-01", "strike": 4000, "instrument_token": 601, "tradingsymbol": "TCS26DEC4000CE", "lot_size": 175},
        {"name": "INFY", "instrument_type": "CE", "expiry": "2027-01-28", "strike": "bad", "instrument_token": 701, "tradingsymbol": "INFYBAD", "lot_size": 400},
    ]
    universe, total_fno = build_universe_from_master(master, "2027-01-01")
    names = [spec.option_name for spec, _, _ in universe]
    assert names == ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "RELIANCE"]
    assert total_fno == 6  # TCS expired excluded; INFY present in master before bad strike skip

    # Verify canonical high-liquidity registry reused (no duplicate thin stocks).
    from app.engines.nifty_regime import PRIORITY_FNO_STOCKS
    from app.engines.nifty_regime.universal_scanner import parse_15m_candles
    assert "RELIANCE" in PRIORITY_FNO_STOCKS and "HDFCBANK" in PRIORITY_FNO_STOCKS
    assert "ONGC" not in PRIORITY_FNO_STOCKS
    nested = {"data": {"candles": [["2027-01-01T09:15:00+05:30", 25000, 25050, 24980, 25020, 100]]}}
    parsed = parse_15m_candles(nested)
    assert len(parsed) == 1 and parsed[0]["close"] == 25020.0

    rel_chain = next(chain for spec, _, chain in universe if spec.option_name == "RELIANCE")
    picked = pick_nearest_option_row(rel_chain, 1294.0, "CE")
    assert picked is not None and picked["tradingsymbol"] == "RELIANCE27JAN1300CE"

    mixed = [
        {"id": "1", "session_date": "2027-01-01", "signal_time": "10:00 IST", "underlying": "NIFTY", "asset_class": "index", "status": "TARGET_HIT", "points_diff": 30.0},
        {"id": "2", "session_date": "2027-01-01", "signal_time": "10:15 IST", "underlying": "RELIANCE", "asset_class": "stock", "status": "STOP_HIT", "points_diff": -12.0},
    ]
    all_feed = build_signals_feed(live_signals=mixed, source_label="live_kite", scan_state="ready", scanned_count=5, universe_count=5)
    assert all_feed["index_count"] == 1
    assert all_feed["stock_count"] == 1
    assert all_feed["scan_state"] == "ready"
    assert build_signals_feed(live_signals=mixed, scope="indices")["total_signals"] == 1
    assert build_signals_feed(live_signals=mixed, scope="stocks")["signals"][0]["underlying"] == "RELIANCE"


