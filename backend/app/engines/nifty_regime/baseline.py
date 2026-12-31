"""30 Dec 2026 Nifty 50 Options Regime Strategy Baseline Snapshot.

IMPORTANT: This is an explicit, deterministic **illustrative reference baseline**
dated 2026-12-30 IST — NOT a live broker feed and NOT historical exchange
settlement evidence. Lot size is resolved through Sterling's authoritative
dated table (``app.services.lot_sizes.dated_lot_size`` -> 65 for Nifty from
2025-12-30 onward).

Option chain prices are generated self-consistently via Black-76 so put-call
parity and Greeks remain internally coherent for study, scenario modeling, and
unit tests.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import exp, log
from typing import Any, Literal

from app.engines.nifty_regime.pricing import (
    black76_snapshot,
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


@dataclass(frozen=True)
class MarketInputs:
    as_of_date: str = "2026-12-30"
    spot: float = 24850.0
    forward: float = 24910.0
    weekly_expiry: str = "2027-01-05"
    next_weekly_expiry: str = "2027-01-12"
    monthly_expiry: str = "2027-01-25"
    dte: float = 6.0
    next_dte: float = 13.0
    monthly_dte: float = 26.0
    risk_free_rate: float = 0.065
    vix: float = 14.80
    atm_iv: float = 0.1460
    rv20: float = 0.1180
    iv_rank: float = 48.0
    iv_percentile: float = 54.0
    pcr_oi: float = 1.08
    pcr_volume: float = 1.02
    skew_25d_pts: float = 2.90
    term_spread_pts: float = 1.35
    gex_regime: GexRegime = "POSITIVE"
    gex_cr_est: float = 1420.0
    call_wall: float = 25200.0
    put_wall: float = 24600.0
    max_pain: float = 24900.0
    lot_size: int = NIFTY_LOT_SIZE
    lots: int = 1
    bias: Bias = "NEUTRAL"


BASELINE_INPUTS = MarketInputs()


def atm_strike(forward: float, step: int = 50) -> float:
    return float(round(forward / step) * step)


def _strike_iv(base_iv: float, forward: float, strike: float, skew_25d_pts: float) -> float:
    """Smooth parametric smile + put skew (decimal IV)."""
    m = log(strike / forward)
    # Negative slope matches Nifty equity put skew; gentle convexity for wings
    skew_slope = -(skew_25d_pts / 100.0) / 0.055
    curvature = 1.65
    iv = base_iv + skew_slope * m * 0.5 + curvature * (m * m)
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

        # Deterministic illustrative OI profile peaking at the declared walls.
        ce_dist = abs(k - inputs.call_wall) / 100.0
        pe_dist = abs(k - inputs.put_wall) / 100.0
        ce_oi = int(round(6800000 * exp(-0.28 * ce_dist * ce_dist) + 950000))
        pe_oi = int(round(7300000 * exp(-0.28 * pe_dist * pe_dist) + 900000))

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
    em = expected_move(
        forward=inputs.forward,
        atm_iv=inputs.atm_iv,
        dte=inputs.dte,
        straddle_price=atm_straddle,
    )
    return {
        "expiry": inputs.weekly_expiry,
        "dte": inputs.dte,
        "atm_strike": atm,
        "atm_straddle_pts": atm_straddle,
        "parity_checked": len(rows),
        "parity_passed": parity_ok,
        "expected_move": em,
        "rows": rows,
    }


def get_baseline_snapshot() -> dict[str, Any]:
    """Return the full 30 Dec 2026 baseline snapshot and modeled chain."""
    inputs = BASELINE_INPUTS
    basis = round(inputs.forward - inputs.spot, 2)
    years = dte_to_years(inputs.dte)
    implied_carry_pct = round((log(inputs.forward / inputs.spot) / years) * 100.0, 2)
    vrp_pts = round((inputs.atm_iv - inputs.rv20) * 100.0, 2)
    chain = build_baseline_chain(inputs)

    return {
        "baseline_date": inputs.as_of_date,
        "baseline_label": "30 Dec 2026 Nifty 50 Reference Baseline",
        "data_provenance": {
            "source": "illustrative_baseline_snapshot_2026_12_30",
            "live_broker_feed": False,
            "lot_size_source": BASELINE_LOT_SOURCE or "dated_table",
            "expiry_convention": "NSE Tuesday weekly cycle (monthly adjusted off 2027-01-26 Republic Day holiday to 2027-01-25)",
            "note": "Static research baseline with Black-76 consistent chain; not executable quotes or exchange settlement evidence.",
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
            "atm_iv": inputs.atm_iv,
            "atm_iv_pct": round(inputs.atm_iv * 100.0, 2),
            "rv20": inputs.rv20,
            "rv20_pct": round(inputs.rv20 * 100.0, 2),
            "vrp_pts": vrp_pts,
            "iv_rank": inputs.iv_rank,
            "iv_percentile": inputs.iv_percentile,
            "pcr_oi": inputs.pcr_oi,
            "pcr_volume": inputs.pcr_volume,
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
            "call_wall": inputs.call_wall,
            "put_wall": inputs.put_wall,
            "max_pain": inputs.max_pain,
            "lot_size": inputs.lot_size,
            "lots": inputs.lots,
            "bias": inputs.bias,
        },
        "chain": chain,
        "read_only": True,
        "live_execution": False,
    }
