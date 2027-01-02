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
    assert len(archive) >= 3
    archive_dates = {r["session_date"] for r in archive}
    assert {"2026-08-24", "2026-08-25", "2026-08-27"}.issubset(archive_dates)

    for row in archive:
        assert row["action"] == "BUY"
        assert row["side"] in ("CE", "PE")
        assert row["historical"] is True
        assert row["order_eligible"] is False
        assert row["stop_loss"] < row["entry_price"] < row["target"]
        assert row["stop_loss"] == pytest.approx(
            round(row["entry_price"] * (1.0 - row["sl_pct"] / 100.0), 2), abs=0.01
        )
        assert row["target"] == pytest.approx(
            round(row["entry_price"] * (1.0 + row["tgt_pct"] / 100.0), 2), abs=0.01
        )
        assert row["reward_risk"] >= 2.0
        assert row["spread_status"] == "n/a_historical"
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


def test_expand_carry_forward_gap_expiry_and_deduped_stats():
    from app.engines.nifty_regime import expand_carry_forward_signals

    origin = {
        "id": "kite-INFY-2026-12-30-1015-INFY27JAN1880PE",
        "session_date": "2026-12-30",
        "signal_time": "10:15 IST",
        "symbol": "INFY27JAN1880PE",
        "display_contract": "INFY 1880 PE",
        "underlying": "INFY",
        "asset_class": "stock",
        "strike": 1880.0,
        "side": "PE",
        "action": "BUY",
        "expiry": "2027-01-01",
        "lot_size": 400,
        "entry_price": 32.4,
        "current_price": 36.0,
        "points_diff": 3.6,
        "points_pct": 11.11,
        "pnl_per_lot_inr": 1440.0,
        "stop_loss": 25.92,
        "target": 45.36,
        "exit_price": 36.0,
        "exit_time": "15:15 IST",
        "status": "EOD_EXIT",
        "spot_at_entry": 1882.0,
        "spot_current": 1874.0,
        "reason": "Closed < OR low",
        "historical": True,
        "order_eligible": False,
    }
    bars_by_day = {
        # Day 1 stays inside SL/TGT -> CARRIED
        "2026-12-31": [
            {"date": "2026-12-31", "hhmm": "09:15", "open": 36.5, "high": 40.0, "low": 34.0, "close": 38.4},
            {"date": "2026-12-31", "hhmm": "15:15", "open": 38.4, "high": 41.0, "low": 37.0, "close": 40.0},
        ],
        # Day 2 hits target -> TARGET_HIT
        "2027-01-01": [
            {"date": "2027-01-01", "hhmm": "09:15", "open": 41.0, "high": 46.0, "low": 40.5, "close": 44.0},
        ],
        # After expiry -> must NOT carry past expiry
        "2027-01-02": [
            {"date": "2027-01-02", "hhmm": "09:15", "open": 50.0, "high": 55.0, "low": 49.0, "close": 52.0},
        ],
    }
    chain = expand_carry_forward_signals(
        dict(origin),
        bars_by_day,
        spot_by_day={"2026-12-31": 1865.0, "2027-01-01": 1852.0},
        exception_only=False,
    )
    assert len(chain) == 3
    d0, d1, d2 = chain
    assert d0["status"] == "EOD_EXIT"
    assert d0["carried_to_date"] == "2026-12-31"
    assert d0["carried_to_id"] == d1["id"]

    assert d1["carried_forward"] is True
    assert d1["status"] == "CARRIED"
    assert d1["days_held"] == 2
    assert d1["origin_id"] == d0["id"]
    assert d1["origin_date"] == "2026-12-30"
    assert d1["origin_time"] == "10:15 IST"
    assert d1["origin_entry_price"] == 32.4
    assert d1["origin_price_eod"] == 36.0
    assert d1["points_diff"] == pytest.approx(7.6, abs=0.01)
    assert d1["carried_to_date"] == "2027-01-01"
    assert d1["order_eligible"] is False

    assert d2["status"] == "TARGET_HIT"
    assert d2["days_held"] == 3
    assert d2["exit_price"] == 45.36
    assert d2["carried_to_date"] is None

    # Stats count each trade exactly once using terminal row (no triple-counting).
    feed = build_signals_feed(live_signals=chain, source_label="live_kite")
    assert feed["total_signals"] == 3
    assert feed["carried_count"] == 2
    assert feed["closed_count"] == 1
    assert feed["wins"] == 1
    assert feed["losses"] == 0
    assert feed["net_points"] == pytest.approx(d2["points_diff"], abs=0.01)

    # Gap-down below SL fills conservatively at open price.
    gap_chain = expand_carry_forward_signals(
        dict(origin),
        {"2026-12-31": [{"date": "2026-12-31", "hhmm": "09:15", "open": 22.0, "high": 28.0, "low": 21.0, "close": 24.0}]},
        exception_only=False,
    )
    assert len(gap_chain) == 2
    assert gap_chain[1]["status"] == "STOP_HIT"
    assert gap_chain[1]["exit_price"] == 22.0
    assert gap_chain[1]["points_diff"] == pytest.approx(-10.4, abs=0.01)


def test_overnight_carry_exception_gates():
    from app.engines.nifty_regime import evaluate_overnight_carry_exception, expand_carry_forward_signals

    base = {
        "id": "kite-MNM-2027-01-01-1015-MM27JAN3000CE",
        "session_date": "2027-01-01",
        "signal_time": "10:15 IST",
        "symbol": "MM27JAN3000CE",
        "display_contract": "M&M 3000 CE",
        "underlying": "M&M",
        "asset_class": "stock",
        "strike": 3000.0,
        "side": "CE",
        "action": "BUY",
        "expiry": "2027-01-08",  # 7 DTE
        "lot_size": 200,
        "entry_price": 100.0,
        "current_price": 115.0,  # +15%
        "points_diff": 15.0,
        "points_pct": 15.0,
        "pnl_per_lot_inr": 3000.0,
        "stop_loss": 80.0,
        "target": 140.0,
        "exit_price": 115.0,
        "exit_time": "15:15 IST",
        "status": "EOD_EXIT",
        "spot_at_entry": 3000.0,
        "spot_current": 3030.0,  # spot aligned
        "reason": "Closed > OR high",
        "historical": True,
        "order_eligible": False,
    }
    strong_day0 = [
        {"date": "2027-01-01", "hhmm": "10:15", "open": 98.0, "high": 102.0, "low": 96.0, "close": 100.0},
        {"date": "2027-01-01", "hhmm": "15:15", "open": 112.0, "high": 116.0, "low": 110.0, "close": 115.0},
    ]
    next_day = {
        "2027-01-01": strong_day0,
        "2027-01-02": [{"date": "2027-01-02", "hhmm": "09:15", "open": 118.0, "high": 124.0, "low": 116.0, "close": 122.0}],
    }

    # Qualifies for exception overnight carry-forward (half size / debit spread).
    ok = evaluate_overnight_carry_exception(base, strong_day0)
    assert ok["carry_eligible"] is True
    assert ok["carry_size_factor"] == 0.5
    assert ok["carry_structure"] == "half_size_or_debit_spread"
    assert ok["carry_event_checked"] is False
    carried = expand_carry_forward_signals(dict(base), next_day)
    assert len(carried) == 2
    assert carried[0]["carried_to_date"] == "2027-01-02"
    assert carried[1]["carry_size_factor"] == 0.5

    # Low DTE -> stays strictly intraday.
    low_dte = expand_carry_forward_signals({**base, "expiry": "2027-01-03"}, next_day)
    assert len(low_dte) == 1
    assert low_dte[0]["carry_eligible"] is False
    assert "DTE 2 < 4" in low_dte[0]["carry_reason"]

    # Weak/flat EOD return -> stays strictly intraday.
    weak_ret = expand_carry_forward_signals({**base, "current_price": 104.0}, next_day)
    assert len(weak_ret) == 1
    assert weak_ret[0]["carry_eligible"] is False
    assert "EOD +4.0% < +10%" in weak_ret[0]["carry_reason"]

    # Weak close off session high -> stays strictly intraday.
    weak_close_bars = [
        {"date": "2027-01-01", "hhmm": "10:15", "open": 98.0, "high": 135.0, "low": 96.0, "close": 130.0},
        {"date": "2027-01-01", "hhmm": "15:15", "open": 120.0, "high": 121.0, "low": 110.0, "close": 115.0},
    ]
    weak_close = expand_carry_forward_signals(dict(base), {**next_day, "2027-01-01": weak_close_bars})
    assert len(weak_close) == 1
    assert weak_close[0]["carry_eligible"] is False
    assert "Close" in weak_close[0]["carry_reason"]

    # Wrong spot side -> stays strictly intraday.
    bad_spot = expand_carry_forward_signals({**base, "spot_current": 2990.0}, next_day)
    assert len(bad_spot) == 1
    assert bad_spot[0]["carry_eligible"] is False
    assert "Spot below entry" in bad_spot[0]["carry_reason"]


def test_risk_controls_trailing_stop_and_analytics():
    from app.engines.nifty_regime.risk_controls import (
        compute_dynamic_trade_plan,
        compute_feed_analytics,
        evaluate_bid_ask_spread_gate,
        evaluate_entry_time_and_dte_gate,
        evaluate_market_regime_gate,
        evaluate_spot_rvol_gate,
    )
    from app.engines.nifty_regime.signals_feed import _evaluate_trade_lifecycle

    # 1. Entry time & DTE gates (14:00 cutoff, 0-DTE index & 1-DTE stock blocked).
    assert evaluate_entry_time_and_dte_gate(session_date="2027-01-05", hhmm="14:15", expiry="2027-01-12")["allowed"] is False
    assert evaluate_entry_time_and_dte_gate(session_date="2027-01-05", hhmm="10:30", expiry="2027-01-05", asset_class="index")["allowed"] is False
    assert evaluate_entry_time_and_dte_gate(session_date="2027-01-05", hhmm="10:30", expiry="2027-01-06", asset_class="stock")["allowed"] is False
    ok_dte = evaluate_entry_time_and_dte_gate(session_date="2027-01-05", hhmm="10:30", expiry="2027-01-06", asset_class="index")
    assert ok_dte["allowed"] is True and ok_dte["size_factor"] == 0.5

    # 2. Live VIX / IV regime gate (no fake passes when missing).
    unwired = evaluate_market_regime_gate()
    assert unwired["allowed"] is True and unwired["vix_checked"] is False and unwired["event_checked"] is False
    assert evaluate_market_regime_gate(vix=13.4)["status"] == "ALLOW"
    assert evaluate_market_regime_gate(vix=21.5)["size_factor"] == 0.5
    assert evaluate_market_regime_gate(vix=27.2)["allowed"] is False
    assert evaluate_market_regime_gate(vix=14.0, iv_decimal=0.72, asset_class="index")["allowed"] is False

    # 3. Spot RVOL gate (stocks enforced, zero-volume index honestly marked n/a_index).
    stock_bars = [{"volume": 100.0} for _ in range(6)] + [{"volume": 90.0}, {"volume": 160.0}]
    assert evaluate_spot_rvol_gate(stock_bars, 6, asset_class="stock")["allowed"] is False
    assert evaluate_spot_rvol_gate(stock_bars, 7, asset_class="stock")["allowed"] is True
    idx_bars = [{"volume": 0.0} for _ in range(7)]
    assert evaluate_spot_rvol_gate(idx_bars, 6, asset_class="index")["status"] == "n/a_index"

    # 4. Bid-ask spread gate (live checked, historical honestly n/a_historical).
    assert evaluate_bid_ask_spread_gate(None, historical=True)["status"] == "n/a_historical"
    wide_q = {"depth": {"buy": [{"price": 98.0}], "sell": [{"price": 102.0}]}}
    tight_q = {"depth": {"buy": [{"price": 99.5}], "sell": [{"price": 100.5}]}}
    assert evaluate_bid_ask_spread_gate(wide_q, asset_class="index")["allowed"] is False
    assert evaluate_bid_ask_spread_gate(tight_q, asset_class="index")["allowed"] is True

    # 5. Dynamic premium-tier SL/Target & advisory sizing (>=2R always).
    low_plan = compute_dynamic_trade_plan(entry_price=25.0, lot_size=65)
    std_plan = compute_dynamic_trade_plan(entry_price=100.0, lot_size=65)
    hi_plan = compute_dynamic_trade_plan(entry_price=300.0, lot_size=65)
    assert low_plan["sl_pct"] == 25.0 and low_plan["reward_risk"] >= 2.0
    assert std_plan["sl_pct"] == 18.0 and std_plan["reward_risk"] >= 2.0
    assert hi_plan["sl_pct"] == 14.0 and hi_plan["reward_risk"] >= 2.0

    # 6. Zero look-ahead BE lock (+1R -> entry+1%) & trailing stop (+1.5R -> peak-0.75R).
    opt_bars = [
        {"hhmm": "10:30", "open": 101.0, "high": 122.0, "low": 100.0, "close": 120.0},  # +1.2R -> locks BE 101.0
        {"hhmm": "10:45", "open": 120.0, "high": 132.0, "low": 119.0, "close": 130.0},  # +1.78R -> trails 132 - 13.5 = 118.5
        {"hhmm": "11:00", "open": 129.0, "high": 130.0, "low": 117.0, "close": 118.0},  # hits trailing stop 118.5
    ]
    life = _evaluate_trade_lifecycle(opt_bars, "10:15", 100.0, 82.0, 138.0)
    assert life["status"] == "STOP_HIT"
    assert life["exit_reason"] == "TRAILING_STOP"
    assert life["exit_price"] == 118.5
    assert life["r_multiple"] > 1.0

    # 7. Win-rate, profit factor, expectancy, avg R, max drawdown analytics.
    stats = compute_feed_analytics(
        [
            {"session_date": "2027-01-01", "signal_time": "10:00 IST", "points_diff": 30.0, "r_multiple": 1.6, "exit_reason": "TRAILING_STOP"},
            {"session_date": "2027-01-01", "signal_time": "11:00 IST", "points_diff": -10.0, "r_multiple": -1.0, "exit_reason": "INITIAL_STOP"},
            {"session_date": "2027-01-02", "signal_time": "10:15 IST", "points_diff": 1.0, "r_multiple": 0.05, "exit_reason": "BREAKEVEN_STOP"},
        ]
    )
    assert stats["win_rate_pct"] == 66.67
    assert stats["profit_factor"] == 3.1
    assert stats["expectancy_pts"] == 7.0
    assert stats["max_drawdown_pts"] == 10.0
    assert stats["trailing_stops"] == 1
    assert stats["breakeven_stops"] == 1


def test_signal_store_persistence_isolation_and_cold_load(tmp_path, monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    from zoneinfo import ZoneInfo

    from app.engines.nifty_regime import signal_store
    from app.engines.nifty_regime.universal_scanner import ensure_background_scan, reset_scan_cache

    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    reset_scan_cache()

    s_a = signal_store.scope_key("user-a", "acct-1")
    s_b = signal_store.scope_key("user-b", "acct-2")

    open_origin = {
        "id": "kite-INFY-2026-12-30-1015-INFY27JAN1880PE",
        "session_date": "2026-12-30",
        "signal_time": "10:15 IST",
        "symbol": "INFY27JAN1880PE",
        "option_token": 999001,
        "underlying": "INFY",
        "expiry": "2027-01-28",
        "status": "EOD_EXIT",
        "entry_price": 32.4,
        "current_price": 36.0,
        "points_diff": 3.6,
    }
    settled_origin = {
        "id": "kite-NIFTY-2026-12-29-1000-NIFTY2710525100CE",
        "session_date": "2026-12-29",
        "signal_time": "10:00 IST",
        "symbol": "NIFTY2710525100CE",
        "option_token": 999002,
        "underlying": "NIFTY",
        "expiry": "2027-01-05",
        "status": "TARGET_HIT",
        "entry_price": 150.0,
        "current_price": 210.0,
        "points_diff": 60.0,
    }
    old_pruned = {
        **settled_origin,
        "id": "kite-NIFTY-2026-06-01-1000-OLD",
        "session_date": "2026-06-01",
    }

    written = signal_store.upsert_signals(
        s_a,
        [open_origin, settled_origin, old_pruned],
        retention_days=90,
        today_iso="2026-12-31",
        universe_count=18,
        total_fno_underlyings=200,
        spot_coverage={"INFY": "2026-12-30", "NIFTY": "2026-12-29"},
    )
    assert written == 3

    loaded_a, meta_a = signal_store.load_signals(s_a, reference_date="2026-12-31")
    assert {r["id"] for r in loaded_a} == {open_origin["id"], settled_origin["id"]}
    assert meta_a is not None and meta_a["universe_count"] == 18

    # Strict tenant isolation: user-b sees zero rows from user-a.
    loaded_b, _ = signal_store.load_signals(s_b, reference_date="2026-12-31")
    assert loaded_b == []

    # Open vs settled tracking for incremental sweeps.
    assert [r["id"] for r in signal_store.load_open_origins(s_a, "2026-12-31")] == [open_origin["id"]]
    assert signal_store.load_settled_origin_ids(s_a) == {settled_origin["id"]}
    assert signal_store.load_spot_coverage(s_a) == {"INFY": "2026-12-30", "NIFTY": "2026-12-29"}

    # Simulate cold restart: empty in-memory cache + scheduler lane unavailable.
    from app.services.exchanges.kite import accounts as kite_accounts
    from app.services.scan_scheduler import scheduler as scan_scheduler

    monkeypatch.setattr(
        kite_accounts,
        "get_active",
        lambda uid: SimpleNamespace(id="acct-1", is_paper=False, connected=True, generation=1) if uid == "user-a" else None,
    )
    monkeypatch.setattr(scan_scheduler, "ensure", lambda *a, **kw: None)

    rows, meta = ensure_background_scan("user-a", "acct-1", datetime(2026, 12, 31, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    assert rows is not None and len(rows) == 2
    assert meta["scan_state"] == "ready"
    assert meta["universe_count"] == 18
    reset_scan_cache()
    signal_store.clear_scope()


def test_read_shared_spot_15m_reuses_fresh_ohlcv_store(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.engines.nifty_regime.universal_scanner import _read_shared_spot_15m
    from app.services import ohlcv_store

    ist = ZoneInfo("Asia/Kolkata")
    now = datetime(2026, 12, 31, 16, 0, tzinfo=ist)
    base = datetime(2026, 12, 31, 9, 15, tzinfo=ist)
    fresh_rows = [
        {
            "time": int(base.timestamp()) + i * 900,
            "open": 25000.0 + i,
            "high": 25020.0 + i,
            "low": 24990.0 + i,
            "close": 25010.0 + i,
            "volume": 100.0,
        }
        for i in range(25)
    ]
    monkeypatch.setattr(ohlcv_store, "get_candles", lambda *a, **kw: fresh_rows)
    parsed = _read_shared_spot_15m("NIFTY 50", now, 14)
    assert parsed is not None and len(parsed) == 25
    assert parsed[0]["hhmm"] == "09:15" and parsed[0]["date"] == "2026-12-31"

    # Stale store returns None so scanner falls back cleanly to Kite.
    stale_base = datetime(2026, 12, 20, 9, 15, tzinfo=ist)
    stale_rows = [{**r, "time": int(stale_base.timestamp()) + i * 900} for i, r in enumerate(fresh_rows)]
    monkeypatch.setattr(ohlcv_store, "get_candles", lambda *a, **kw: stale_rows)
    assert _read_shared_spot_15m("NIFTY 50", now, 14) is None


def test_describe_error_and_include_archive_false():
    from app.engines.nifty_regime.universal_scanner import _describe_error

    assert "session expired" in _describe_error(RuntimeError("401 Token expired")).lower()
    assert "rate limit" in _describe_error(RuntimeError("429 Too Many Requests")).lower()
    assert "timed out" in _describe_error(RuntimeError("Request timed out")).lower()
    assert "archive" not in _describe_error(RuntimeError("boom")).lower()

    empty_live = build_signals_feed(
        live_signals=None,
        source_label="disconnected",
        source_note="Connect Kite to load live option signals.",
        scan_state="disconnected",
        include_archive=False,
    )
    assert empty_live["total_signals"] == 0
    assert empty_live["signals"] == []
    assert empty_live["scan_state"] == "disconnected"
    assert empty_live["source_note"] == "Connect Kite to load live option signals."


def test_signal_store_purges_stale_rules_version(tmp_path, monkeypatch):
    from app.engines.nifty_regime import signal_store
    from app.engines.nifty_regime.risk_controls import RULES_VERSION

    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    scope = signal_store.scope_key("u-ver", "a-ver")
    old_row = {
        "id": "kite-BAJFINANCE-2027-01-01-1300-BAJFINANCE27JAN1100CE",
        "session_date": "2027-01-01",
        "symbol": "BAJFINANCE27JAN1100CE",
        "status": "EOD_EXIT",
        "entry_price": 31.0,
        "stop_loss": 24.8,
    }
    signal_store.upsert_signals(scope, [old_row], today_iso="2027-01-02", rules_version="v1-legacy")

    # Enforcing current RULES_VERSION never serves stale v1 ghost rows.
    rows, meta = signal_store.load_signals(scope, reference_date="2027-01-02", expected_rules_version=RULES_VERSION)
    assert rows == []
    assert meta is not None and meta["rules_version"] == "v1-legacy"
    assert signal_store.load_settled_origin_ids(scope, expected_rules_version=RULES_VERSION) == set()
    assert signal_store.load_open_origins(scope, "2027-01-02", expected_rules_version=RULES_VERSION) == []

    # Upserting under RULES_VERSION atomically removes the old-rule row.
    new_row = {
        "id": "kite-BAJFINANCE-2027-01-01-1315-BAJFINANCE27JAN1100CE",
        "session_date": "2027-01-01",
        "symbol": "BAJFINANCE27JAN1100CE",
        "status": "EOD_EXIT",
        "entry_price": 31.75,
        "stop_loss": 23.81,
        "rules_version": RULES_VERSION,
    }
    signal_store.upsert_signals(scope, [new_row], today_iso="2027-01-02", rules_version=RULES_VERSION)
    after_rows, after_meta = signal_store.load_signals(
        scope, reference_date="2027-01-02", expected_rules_version=RULES_VERSION
    )
    assert [r["id"] for r in after_rows] == [new_row["id"]]
    assert after_meta is not None and after_meta["rules_version"] == RULES_VERSION


