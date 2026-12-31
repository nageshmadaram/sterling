"""30 Dec 2026 Nifty 50 Options Regime Strategy Baseline Snapshot.

Aligned with the NSE F&O bhavcopy & Index Close baseline from the
**Nifty Options Field Guide (@ViveKSingh_DC, 30 Dec 2026)**.
Educational only, not investment advice. SEBI RA INH000010812.

IMPORTANT: This is a static reference snapshot (``live_broker_feed: False``),
NOT a live broker feed. Lot size is resolved through Sterling's authoritative
dated table (``app.services.lot_sizes.dated_lot_size`` -> 65 for Nifty from
2025-12-30 onward). Option chain prices are modeled self-consistently via
Black-76 on the 5 Jan 2027 synthetic forward (25,145, r = 6.11%) so put-call
parity and Greeks remain internally coherent.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import exp, log
from typing import Any, Literal

from app.engines.nifty_regime.pricing import (
    black76_snapshot,
    daily_gamma_scalp_breakeven,
    dte_to_years,
    expected_move,
    put_call_parity_check,
)
from app.services.lot_sizes import dated_lot_size

GexRegime = Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]
Bias = Literal["BULLISH", "NEUTRAL", "BEARISH"]

BASELINE_DATE = date(2026, 12, 30)
BASELINE_LOT_SIZE, BASELINE_LOT_SOURCE = dated_lot_size("NIFTY", BASELINE_DATE)
NIFTY_LOT_SIZE: int = int(BASELINE_LOT_SIZE or 65)

# PDF 07/20: Nifty 25,100 ATM IV across 7 expiries (30 Dec 2026, Black-76, r = 6.11%).
# Intermediate weekly points (12 Jan, 19 Jan, 23 Feb) are interpolated from the plotted curve;
# labeled anchor points (05 Jan 11.80%, 25 Jan 12.62%, 02 Feb 13.89% Budget kink, 30 Mar 13.68%) are exact PDF figures.
TERM_STRUCTURE_2026_12_30: tuple[dict[str, Any], ...] = (
    {"expiry": "2027-01-05", "label": "05 Jan", "dte": 6, "atm_iv_pct": 11.80, "note": "Weekly (exact PDF)"},
    {"expiry": "2027-01-12", "label": "12 Jan", "dte": 13, "atm_iv_pct": 12.08, "note": "Weekly (chart curve)"},
    {"expiry": "2027-01-19", "label": "19 Jan", "dte": 20, "atm_iv_pct": 12.42, "note": "Weekly (chart curve)"},
    {"expiry": "2027-01-25", "label": "25 Jan", "dte": 26, "atm_iv_pct": 12.62, "note": "Monthly (exact PDF)"},
    {"expiry": "2027-02-02", "label": "02 Feb", "dte": 34, "atm_iv_pct": 13.89, "note": "Budget 2027 kink (+1.27 pts, exact PDF)"},
    {"expiry": "2027-02-23", "label": "23 Feb", "dte": 55, "atm_iv_pct": 13.78, "note": "Monthly (chart curve)"},
    {"expiry": "2027-03-30", "label": "30 Mar", "dte": 90, "atm_iv_pct": 13.68, "note": "Quarterly (exact PDF)"},
)

# PDF 05/20: 5 Jan 2027 Black-76 OTM IV smile anchors on synthetic forward 25,145.
SMILE_2026_12_30: dict[str, Any] = {
    "expiry": "2027-01-05",
    "synthetic_forward": 25145.0,
    "put_wing_strike": 24300,
    "put_wing_iv_pct": 14.05,
    "atm_strike": 25100,
    "atm_iv_pct": 11.80,
    "call_wing_strike": 25900,
    "call_wing_iv_pct": 13.68,
}

# PDF 08/20: Observed 2026 ex-post VRP (227 forward 21-trading-day windows).
EXPOST_VRP_2026: dict[str, Any] = {
    "windows": 227,
    "avg_spread_pts": 0.55,
    "positive_pct": 55.9,
    "latest_window_date": "2026-11-30",
    "latest_vix_pct": 16.16,
    "latest_next_21d_rv_pct": 9.17,
    "latest_spread_pts": 6.99,
}

# PDF 02/20: Union Budget 2026 observed IV crush reference event.
BUDGET_2026_IV_CRUSH: dict[str, Any] = {
    "peak_date": "2026-02-01",
    "peak_vix": 15.10,
    "post_date": "2026-02-05",
    "post_vix": 12.17,
    "drop_pct": -19.4,
    "drop_vol_pts": -2.93,
    "nifty_from": 24825,
    "nifty_to": 25643,
}


@dataclass(frozen=True)
class MarketInputs:
    as_of_date: str = "2026-12-30"
    spot: float = 25078.65
    forward: float = 25145.0
    weekly_expiry: str = "2027-01-05"
    next_weekly_expiry: str = "2027-01-12"
    monthly_expiry: str = "2027-01-25"
    dte: float = 6.0
    next_dte: float = 13.0
    monthly_dte: float = 26.0
    risk_free_rate: float = 0.0611
    vix: float = 13.39
    vix_52w_low: float = 9.19
    vix_52w_high: float = 27.89
    vix_sessions_below: int = 99
    vix_sessions_total: int = 248
    atm_iv: float = 0.1180
    atm_straddle_ref_pts: float = 305.15
    rv20: float = 0.0893
    rv30: float = 0.1403
    iv_rank: float = 22.5
    iv_percentile: float = 39.9
    pcr_oi: float = 0.53
    pcr_volume: float = 1.09
    pcr_all_expiry_oi: float = 0.71
    put_oi_cr: float = 9.97
    call_oi_cr: float = 18.98
    skew_25d_pts: float = 0.37
    term_spread_pts: float = 0.82
    gex_regime: GexRegime = "POSITIVE"
    gex_cr_est: float = 17334.0
    gamma_flip: float = 24905.0
    call_wall: float = 25300.0
    call_wall_gex_cr: float = 5860.0
    call_wall_raw_oi: float = 25500.0
    put_wall: float = 25200.0
    put_wall_gex_cr: float = 3935.0
    put_wall_otm_strike: float = 25000.0
    put_wall_otm_gex_cr: float = 2953.0
    put_wall_raw_oi: float = 24000.0
    max_pain: float = 25250.0
    max_pain_payout_cr: float = 824.0
    oi_cluster_strike: float = 25500.0
    oi_cluster_lakhs: float = 161.2
    oi_cluster_ce_lakhs: float = 128.6
    oi_cluster_pe_lakhs: float = 32.6
    lot_size: int = NIFTY_LOT_SIZE
    lots: int = 1
    bias: Bias = "NEUTRAL"


BASELINE_INPUTS = MarketInputs()


def atm_strike(forward: float, step: int = 50) -> float:
    return float(round(forward / step) * step)


def _strike_iv(base_iv: float, forward: float, strike: float, skew_25d_pts: float) -> float:
    """Smooth parametric smile matching PDF 05/20 (24,300: 14.05%, 25,100: 11.80%, 25,900: 13.68%)."""
    m = log(strike / forward)
    # Quadratic curvature calibrated to ~+2.07% mean wing lift at ±800 pts (m ≈ ±0.032)
    curvature = 21.0
    # Mild downside skew slope matched to skew_25d_pts
    skew_slope = -(skew_25d_pts / 100.0) / 0.064
    iv = base_iv + skew_slope * m + curvature * (m * m)
    return max(0.05, min(1.50, iv))


def build_baseline_chain(inputs: MarketInputs = BASELINE_INPUTS) -> dict[str, Any]:
    """Generate a Black-76 consistent baseline chain around ATM (100-pt grid)."""
    atm = atm_strike(inputs.forward, step=100)
    strikes = [atm + offset for offset in range(-500, 600, 100)]
    rows: list[dict[str, Any]] = []
    parity_ok = 0

    for k in strikes:
        # Use same IV per strike for CE/PE so Black-76 put-call parity holds cleanly.
        iv = _strike_iv(inputs.atm_iv, inputs.forward, k, inputs.skew_25d_pts)
        ce = black76_snapshot(
            forward=inputs.forward,
            strike=k,
            dte=inputs.dte,
            sigma=iv,
            risk_free_rate=inputs.risk_free_rate,
            side="CE",
        )
        pe = black76_snapshot(
            forward=inputs.forward,
            strike=k,
            dte=inputs.dte,
            sigma=iv,
            risk_free_rate=inputs.risk_free_rate,
            side="PE",
        )
        parity = put_call_parity_check(
            call_price=float(ce["price"]),
            put_price=float(pe["price"]),
            forward=inputs.forward,
            strike=k,
            dte=inputs.dte,
            risk_free_rate=inputs.risk_free_rate,
            tolerance_pts=0.05,
        )
        if parity["holds"]:
            parity_ok += 1

        # Illustrative strike OI shape peaking near the declared PDF OI landmarks.
        ce_dist = abs(k - inputs.oi_cluster_strike) / 100.0
        pe_dist = abs(k - inputs.put_wall) / 100.0
        ce_oi = int(round(12860000 * exp(-0.20 * ce_dist * ce_dist) + 950000))
        pe_oi = int(round(5200000 * exp(-0.22 * pe_dist * pe_dist) + 900000))

        rows.append(
            {
                "strike": k,
                "is_atm": abs(k - atm) < 1e-6,
                "iv_pct": round(iv * 100.0, 2),
                "ce": {
                    "price": ce["price"],
                    "bid": round(max(0.05, float(ce["price"]) - 0.35), 2),
                    "ask": round(float(ce["price"]) + 0.35, 2),
                    "oi": ce_oi,
                    "delta": ce["greeks"]["forward_delta"],
                    "gamma": ce["greeks"]["forward_gamma"],
                    "vega": ce["greeks"]["vega_per_vol_point"],
                    "theta": ce["greeks"]["theta_per_day"],
                },
                "pe": {
                    "price": pe["price"],
                    "bid": round(max(0.05, float(pe["price"]) - 0.35), 2),
                    "ask": round(float(pe["price"]) + 0.35, 2),
                    "oi": pe_oi,
                    "delta": pe["greeks"]["forward_delta"],
                    "gamma": pe["greeks"]["forward_gamma"],
                    "vega": pe["greeks"]["vega_per_vol_point"],
                    "theta": pe["greeks"]["theta_per_day"],
                },
                "parity_residual_pts": parity["residual_pts"],
                "parity_holds": parity["holds"],
            }
        )

    atm_row = next((r for r in rows if r["is_atm"]), rows[len(rows) // 2])
    atm_straddle = round(float(atm_row["ce"]["price"]) + float(atm_row["pe"]["price"]), 2)
    straddle_gamma = float(atm_row["ce"]["gamma"]) + float(atm_row["pe"]["gamma"])
    straddle_theta = float(atm_row["ce"]["theta"]) + float(atm_row["pe"]["theta"])
    em = expected_move(
        forward=inputs.forward,
        spot=inputs.spot,
        atm_iv=inputs.atm_iv,
        dte=inputs.dte,
        straddle_price=atm_straddle,
    )
    scalp_be = daily_gamma_scalp_breakeven(
        gamma=straddle_gamma,
        theta_per_day=straddle_theta,
        forward=inputs.spot,
        lot_size=inputs.lot_size,
    )
    return {
        "expiry": inputs.weekly_expiry,
        "dte": inputs.dte,
        "atm_strike": atm,
        "atm_straddle_pts": atm_straddle,
        "atm_straddle_ref_pts": inputs.atm_straddle_ref_pts,
        "parity_checked": len(rows),
        "parity_passed": parity_ok,
        "expected_move": em,
        "gamma_scalp_be": scalp_be,
        "rows": rows,
    }


def get_baseline_snapshot() -> dict[str, Any]:
    """Return the full 30 Dec 2026 PDF-aligned baseline snapshot and modeled chain."""
    inputs = BASELINE_INPUTS
    basis = round(inputs.forward - inputs.spot, 2)
    years = dte_to_years(inputs.dte)
    implied_carry_pct = round((log(inputs.forward / inputs.spot) / years) * 100.0, 2)
    vrp_pts = round((inputs.atm_iv - inputs.rv20) * 100.0, 2)
    vix_minus_rv20_pts = round(inputs.vix - inputs.rv20 * 100.0, 2)
    chain = build_baseline_chain(inputs)

    return {
        "baseline_date": inputs.as_of_date,
        "baseline_label": "30 Dec 2026 Nifty 50 Reference Baseline",
        "data_provenance": {
            "source": "nse_bhavcopy_2026_12_30_field_guide",
            "live_broker_feed": False,
            "lot_size_source": BASELINE_LOT_SOURCE or "dated_table",
            "expiry_convention": "NSE Tuesday weekly cycle (monthly adjusted off 2027-01-26 Republic Day holiday to 2027-01-25)",
            "attribution": "NSE F&O bhavcopy & Index Close, 30 Dec 2026 (Nifty Options Field Guide, @ViveKSingh_DC). Educational only, not investment advice. SEBI RA INH000010812.",
            "note": "Static 30 Dec 2026 baseline with Black-76 modeled strike chain on synthetic forward 25,145 (r = 6.11%); not live executable quotes.",
        },
        "market": {
            "symbol": "NIFTY 50",
            "as_of_date": inputs.as_of_date,
            "spot": inputs.spot,
            "forward": inputs.forward,
            "basis_pts": basis,
            "implied_carry_annual_pct": implied_carry_pct,
            "weekly_expiry": inputs.weekly_expiry,
            "next_weekly_expiry": inputs.next_weekly_expiry,
            "monthly_expiry": inputs.monthly_expiry,
            "dte": inputs.dte,
            "next_dte": inputs.next_dte,
            "monthly_dte": inputs.monthly_dte,
            "risk_free_rate": inputs.risk_free_rate,
            "vix": inputs.vix,
            "vix_52w_low": inputs.vix_52w_low,
            "vix_52w_high": inputs.vix_52w_high,
            "atm_iv": inputs.atm_iv,
            "atm_iv_pct": round(inputs.atm_iv * 100.0, 2),
            "atm_straddle_ref_pts": inputs.atm_straddle_ref_pts,
            "rv20": inputs.rv20,
            "rv20_pct": round(inputs.rv20 * 100.0, 2),
            "rv30": inputs.rv30,
            "rv30_pct": round(inputs.rv30 * 100.0, 2),
            "vrp_pts": vrp_pts,
            "vix_minus_rv20_pts": vix_minus_rv20_pts,
            "iv_rank": inputs.iv_rank,
            "iv_percentile": inputs.iv_percentile,
            "vix_sessions_below": inputs.vix_sessions_below,
            "vix_sessions_total": inputs.vix_sessions_total,
            "pcr_oi": inputs.pcr_oi,
            "pcr_volume": inputs.pcr_volume,
            "pcr_all_expiry_oi": inputs.pcr_all_expiry_oi,
            "put_oi_cr": inputs.put_oi_cr,
            "call_oi_cr": inputs.call_oi_cr,
            "skew_25d_pts": inputs.skew_25d_pts,
            "term_spread_pts": inputs.term_spread_pts,
            "term_structure_state": (
                "BACKWARDATION"
                if inputs.term_spread_pts < -0.5
                else "CONTANGO"
                if inputs.term_spread_pts > 0.5
                else "FLAT"
            ),
            "gex_regime": inputs.gex_regime,
            "gex_cr_est": inputs.gex_cr_est,
            "gamma_flip": inputs.gamma_flip,
            "call_wall": inputs.call_wall,
            "call_wall_gex_cr": inputs.call_wall_gex_cr,
            "call_wall_raw_oi": inputs.call_wall_raw_oi,
            "put_wall": inputs.put_wall,
            "put_wall_gex_cr": inputs.put_wall_gex_cr,
            "put_wall_otm_strike": inputs.put_wall_otm_strike,
            "put_wall_otm_gex_cr": inputs.put_wall_otm_gex_cr,
            "put_wall_raw_oi": inputs.put_wall_raw_oi,
            "max_pain": inputs.max_pain,
            "max_pain_payout_cr": inputs.max_pain_payout_cr,
            "oi_cluster_strike": inputs.oi_cluster_strike,
            "oi_cluster_lakhs": inputs.oi_cluster_lakhs,
            "oi_cluster_ce_lakhs": inputs.oi_cluster_ce_lakhs,
            "oi_cluster_pe_lakhs": inputs.oi_cluster_pe_lakhs,
            "lot_size": inputs.lot_size,
            "lots": inputs.lots,
            "bias": inputs.bias,
        },
        "term_structure": list(TERM_STRUCTURE_2026_12_30),
        "smile_anchors": dict(SMILE_2026_12_30),
        "expost_vrp_2026": dict(EXPOST_VRP_2026),
        "budget_2026_iv_crush": dict(BUDGET_2026_IV_CRUSH),
        "chain": chain,
        "read_only": True,
        "live_execution": False,
    }
