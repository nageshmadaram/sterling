"""Regime classifier and STERLING_SIGNAL/v1 JSON builder (read-only)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
from typing import Any

from app.engines.nifty_regime.baseline import (
    BASELINE_INPUTS,
    BASELINE_LOT_SOURCE,
    BUDGET_2026_IV_CRUSH,
    EXPOST_VRP_2026,
    SMILE_2026_12_30,
    TERM_STRUCTURE_2026_12_30,
    MarketInputs,
    atm_strike,
    build_baseline_chain,
)
from app.engines.nifty_regime.playbooks import PLAYBOOK_IDS, evaluate_all_playbooks
from app.engines.nifty_regime.pricing import (
    black76_snapshot,
    daily_gamma_scalp_breakeven,
    expected_move,
    put_call_parity_check,
)

SIGNAL_SCHEMA = "STERLING_SIGNAL/v1"
STRATEGY_ID = "nifty_options_regime"


def _round(v: float, n: int = 2) -> float:
    return round(float(v), n)


def resolve_inputs(**overrides: Any) -> MarketInputs:
    """Apply validated scenario overrides onto the 30 Dec 2026 PDF baseline."""
    allowed = {
        "spot",
        "forward",
        "dte",
        "risk_free_rate",
        "vix",
        "atm_iv",
        "rv20",
        "rv30",
        "iv_rank",
        "iv_percentile",
        "pcr_oi",
        "pcr_volume",
        "pcr_all_expiry_oi",
        "skew_25d_pts",
        "term_spread_pts",
        "gex_regime",
        "gex_cr_est",
        "gamma_flip",
        "call_wall",
        "put_wall",
        "max_pain",
        "lot_size",
        "lots",
        "bias",
    }
    clean = {k: v for k, v in overrides.items() if k in allowed and v is not None}
    inputs = replace(BASELINE_INPUTS, **clean)
    if inputs.spot <= 0 or inputs.forward <= 0:
        raise ValueError("spot and forward must be positive")
    if not 0.25 <= inputs.dte <= 365:
        raise ValueError("dte must be between 0.25 and 365 days")
    if not 0.03 <= inputs.atm_iv <= 2.0 or not 0.01 <= inputs.rv20 <= 2.0:
        raise ValueError("atm_iv and rv20 must be decimal volatilities within valid range")
    if not 0.0 <= inputs.iv_rank <= 100.0 or not 0.0 <= inputs.iv_percentile <= 100.0:
        raise ValueError("iv_rank and iv_percentile must be between 0 and 100")
    if not 1 <= inputs.lots <= 100:
        raise ValueError("lots must be between 1 and 100")
    if inputs.lot_size <= 0:
        raise ValueError("lot_size must be positive")
    if inputs.gex_regime not in ("POSITIVE", "NEUTRAL", "NEGATIVE"):
        raise ValueError("gex_regime must be POSITIVE, NEUTRAL, or NEGATIVE")
    if inputs.bias not in ("BULLISH", "NEUTRAL", "BEARISH"):
        raise ValueError("bias must be BULLISH, NEUTRAL, or BEARISH")
    return inputs


def classify_regime(inputs: MarketInputs) -> dict[str, Any]:
    """Deterministically score the 4 regimes and select the active playbook."""
    vrp_pts = (inputs.atm_iv - inputs.rv20) * 100.0
    scores: dict[str, float] = {
        "PB1_LOW_VOL_TREND": 0.0,
        "PB2_HIGH_VOL_RANGE": 0.0,
        "PB3_EVENT_VOL_EXPANSION": 0.0,
        "PB4_STRESS_DEFENSIVE": 0.0,
    }
    reasons: dict[str, list[str]] = {pid: [] for pid in PLAYBOOK_IDS}
    warnings: list[str] = []
    no_trade_reasons: list[str] = []

    # --- PB4: Stress / Defensive ---
    if inputs.vix >= 20.0:
        scores["PB4_STRESS_DEFENSIVE"] += 4.5
        reasons["PB4_STRESS_DEFENSIVE"].append(f"India VIX elevated at {inputs.vix:.2f} (≥ 20)")
        warnings.append("ELEVATED_VIX_STRESS")
    elif inputs.vix >= 18.0:
        scores["PB4_STRESS_DEFENSIVE"] += 1.5
        warnings.append("RISING_VIX_CAUTION")

    if inputs.skew_25d_pts >= 5.0:
        scores["PB4_STRESS_DEFENSIVE"] += 3.0
        reasons["PB4_STRESS_DEFENSIVE"].append(f"Steep put skew at +{inputs.skew_25d_pts:.2f} pts (≥ 5.0)")
        warnings.append("STEEP_PUT_SKEW")

    if inputs.term_spread_pts <= -1.5:
        scores["PB4_STRESS_DEFENSIVE"] += 3.5
        reasons["PB4_STRESS_DEFENSIVE"].append(f"Term structure in backwardation ({inputs.term_spread_pts:+.2f} pts)")
        warnings.append("TERM_BACKWARDATION")

    if inputs.gex_regime == "NEGATIVE" and inputs.vix >= 18.0:
        scores["PB4_STRESS_DEFENSIVE"] += 2.0
        reasons["PB4_STRESS_DEFENSIVE"].append("Negative dealer GEX amplifying stressed swings")

    if inputs.vix >= 26.0 or (inputs.vix >= 22.0 and inputs.term_spread_pts <= -2.5):
        no_trade_reasons.append("EXTREME_VOL_STRESS_CASH_PREFERRED")

    # --- PB2: High-Vol Mean Reversion / Iron Condor ---
    if vrp_pts >= 2.0:
        scores["PB2_HIGH_VOL_RANGE"] += 3.0
        reasons["PB2_HIGH_VOL_RANGE"].append(f"Positive VRP at {vrp_pts:+.2f} pts (ATM IV vs 20D RV) favors defined-risk selling")
    if 38.0 <= inputs.iv_rank <= 82.0:
        scores["PB2_HIGH_VOL_RANGE"] += 2.5
        reasons["PB2_HIGH_VOL_RANGE"].append(f"IV Rank in harvesting zone ({inputs.iv_rank:.1f}%)")
    if inputs.gex_regime == "POSITIVE":
        scores["PB2_HIGH_VOL_RANGE"] += 2.5
        reasons["PB2_HIGH_VOL_RANGE"].append(f"Positive modeled GEX (+₹{inputs.gex_cr_est:,.0f} Cr/1%, flip ~{inputs.gamma_flip:,.0f}) dampens intraday drift")
    if 0.85 <= inputs.pcr_oi <= 1.30:
        scores["PB2_HIGH_VOL_RANGE"] += 1.5
        reasons["PB2_HIGH_VOL_RANGE"].append(f"Balanced PCR OI ({inputs.pcr_oi:.2f})")
    if inputs.term_spread_pts > -0.5 and inputs.skew_25d_pts < 5.0:
        scores["PB2_HIGH_VOL_RANGE"] += 1.0
        reasons["PB2_HIGH_VOL_RANGE"].append(f"Term structure contango ({inputs.term_spread_pts:+.2f} pts) and calm skew")

    # --- PB1: Low-Vol Directional Trend ---
    if inputs.vix < 15.5 and inputs.iv_rank <= 40.0:
        scores["PB1_LOW_VOL_TREND"] += 3.0
        reasons["PB1_LOW_VOL_TREND"].append(f"Calm vol backdrop (VIX {inputs.vix:.2f}, IVR {inputs.iv_rank:.1f}%)")
    if vrp_pts <= 1.8:
        scores["PB1_LOW_VOL_TREND"] += 2.5
        reasons["PB1_LOW_VOL_TREND"].append(f"Compressed VRP ({vrp_pts:+.2f} pts) lowers debit drag")
    if inputs.bias in ("BULLISH", "BEARISH") or inputs.pcr_oi < 0.85 or inputs.pcr_oi > 1.25:
        scores["PB1_LOW_VOL_TREND"] += 2.0
        reasons["PB1_LOW_VOL_TREND"].append(f"Directional bias / skewed OI PCR ({inputs.pcr_oi:.2f}) supports vertical debit spread")
    if inputs.gex_regime in ("NEGATIVE", "NEUTRAL"):
        scores["PB1_LOW_VOL_TREND"] += 1.5
        reasons["PB1_LOW_VOL_TREND"].append(f"{inputs.gex_regime} GEX allows cleaner trend extension")

    # --- PB3: Event / Vol Expansion Calendar ---
    if inputs.term_spread_pts >= 2.0:
        scores["PB3_EVENT_VOL_EXPANSION"] += 3.5
        reasons["PB3_EVENT_VOL_EXPANSION"].append(f"Steep contango ({inputs.term_spread_pts:+.2f} pts) favors calendar structure")
    if inputs.iv_rank <= 38.0 and vrp_pts <= 0.5:
        scores["PB3_EVENT_VOL_EXPANSION"] += 3.0
        reasons["PB3_EVENT_VOL_EXPANSION"].append(f"Cheap ATM vol vs RV20 (IVR {inputs.iv_rank:.1f}%, VRP {vrp_pts:+.2f} pts)")
    if inputs.dte <= 7.0 and inputs.term_spread_pts >= 1.8:
        scores["PB3_EVENT_VOL_EXPANSION"] += 2.0
        reasons["PB3_EVENT_VOL_EXPANSION"].append("Near-term theta accelerates relative to back-month vega")
    if inputs.bias == "NEUTRAL" and inputs.iv_rank <= 35.0:
        scores["PB3_EVENT_VOL_EXPANSION"] += 1.5
        reasons["PB3_EVENT_VOL_EXPANSION"].append("Neutral spot bias with compressed IV favors vega-positive carry")

    if inputs.dte <= 1.0:
        warnings.append("EXPIRY_GAMMA_PIN_RISK")
        no_trade_reasons.append("DTE_AT_OR_BELOW_1_GAMMA_PIN_RISK")

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    winner_id, winner_score = ranked[0]
    runner_score = ranked[1][1]
    total_score = sum(max(0.0, s) for s in scores.values()) or 1.0
    margin = max(0.0, winner_score - runner_score)
    confidence = min(0.96, max(0.35, round(0.45 + (winner_score / total_score) * 0.35 + min(margin, 4.0) * 0.06, 2)))
    if margin < 1.0:
        warnings.append("TRANSITION_ZONE_CLOSE_SCORES")

    label_map = {
        "PB1_LOW_VOL_TREND": "LOW_VOL_TREND",
        "PB2_HIGH_VOL_RANGE": "HIGH_VOL_RANGE",
        "PB3_EVENT_VOL_EXPANSION": "VOL_EXPANSION",
        "PB4_STRESS_DEFENSIVE": "STRESS_DEFENSIVE",
    }
    return {
        "code": label_map[winner_id],
        "recommended_playbook_id": winner_id,
        "confidence": confidence,
        "score_margin": _round(margin, 2),
        "scores": {k: _round(v, 2) for k, v in scores.items()},
        "rationale": reasons[winner_id] or ["Selected on composite volatility & positioning score."],
        "warnings": warnings,
        "no_trade_reasons": no_trade_reasons,
        "stand_aside_advised": bool(no_trade_reasons),
    }


def build_sterling_signal(
    *,
    playbook_id: str | None = None,
    as_of: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Build a deterministic, read-only ``STERLING_SIGNAL/v1`` JSON payload."""
    inputs = resolve_inputs(**overrides)
    is_baseline = len({k: v for k, v in overrides.items() if v is not None}) == 0
    regime = classify_regime(inputs)
    playbooks = evaluate_all_playbooks(inputs)
    active_id = playbook_id if playbook_id in PLAYBOOK_IDS else regime["recommended_playbook_id"]
    if playbook_id is not None and playbook_id not in PLAYBOOK_IDS:
        raise ValueError(f"Unknown playbook_id: {playbook_id}")
    active_playbook = next(p for p in playbooks if p["id"] == active_id)

    atm = atm_strike(inputs.forward, step=100)
    atm_ce = black76_snapshot(
        forward=inputs.forward,
        strike=atm,
        dte=inputs.dte,
        sigma=inputs.atm_iv,
        risk_free_rate=inputs.risk_free_rate,
        side="CE",
    )
    atm_pe = black76_snapshot(
        forward=inputs.forward,
        strike=atm,
        dte=inputs.dte,
        sigma=inputs.atm_iv,
        risk_free_rate=inputs.risk_free_rate,
        side="PE",
    )
    parity = put_call_parity_check(
        call_price=float(atm_ce["price"]),
        put_price=float(atm_pe["price"]),
        forward=inputs.forward,
        strike=atm,
        dte=inputs.dte,
        risk_free_rate=inputs.risk_free_rate,
        tolerance_pts=0.05,
    )
    straddle = round(float(atm_ce["price"]) + float(atm_pe["price"]), 2)
    straddle_gamma = float(atm_ce["greeks"]["forward_gamma"]) + float(atm_pe["greeks"]["forward_gamma"])
    straddle_theta = float(atm_ce["greeks"]["theta_per_day"]) + float(atm_pe["greeks"]["theta_per_day"])
    em = expected_move(
        forward=inputs.forward,
        spot=inputs.spot,
        atm_iv=inputs.atm_iv,
        dte=inputs.dte,
        straddle_price=straddle,
    )
    gamma_scalp_be = daily_gamma_scalp_breakeven(
        gamma=straddle_gamma,
        theta_per_day=straddle_theta,
        forward=inputs.spot,
        lot_size=inputs.lot_size,
    )

    vrp_pts = round((inputs.atm_iv - inputs.rv20) * 100.0, 2)
    vix_minus_rv20_pts = round(inputs.vix - inputs.rv20 * 100.0, 2)
    basis_pts = round(inputs.forward - inputs.spot, 2)
    chain_summary = build_baseline_chain(inputs)

    core_payload: dict[str, Any] = {
        "schema": SIGNAL_SCHEMA,
        "signal_type": "NIFTY_OPTIONS_REGIME",
        "strategy_id": STRATEGY_ID,
        "read_only": True,
        "live_execution": False,
        "order_eligible": False,
        "baseline_date": inputs.as_of_date,
        "scenario_mode": "BASELINE" if is_baseline else "SCENARIO_OVERRIDE",
        "as_of": as_of or datetime.now(timezone.utc).isoformat(),
        "data_provenance": {
            "source": "nse_bhavcopy_2026_12_30_field_guide" if is_baseline else "user_scenario_over_2026_12_30_pdf_baseline",
            "live_broker_feed": False,
            "lot_size_source": BASELINE_LOT_SOURCE or "dated_table",
            "pricing_model": "Black-76 (app.engines.pcr.research_pricing)",
            "attribution": "NSE F&O bhavcopy & Index Close, 30 Dec 2026 (Nifty Options Field Guide, @ViveKSingh_DC). Educational only, not investment advice. SEBI RA INH000010812.",
        },
        "market": {
            "symbol": "NIFTY 50",
            "spot": _round(inputs.spot, 2),
            "forward": _round(inputs.forward, 2),
            "basis_pts": basis_pts,
            "weekly_expiry": inputs.weekly_expiry,
            "monthly_expiry": inputs.monthly_expiry,
            "dte": _round(inputs.dte, 2),
            "risk_free_rate": _round(inputs.risk_free_rate, 6),
            "vix": _round(inputs.vix, 2),
            "vix_52w_low": _round(inputs.vix_52w_low, 2),
            "vix_52w_high": _round(inputs.vix_52w_high, 2),
            "atm_iv": _round(inputs.atm_iv, 6),
            "atm_iv_pct": _round(inputs.atm_iv * 100.0, 2),
            "atm_straddle_ref_pts": _round(inputs.atm_straddle_ref_pts, 2),
            "rv20": _round(inputs.rv20, 6),
            "rv20_pct": _round(inputs.rv20 * 100.0, 2),
            "rv30": _round(inputs.rv30, 6),
            "rv30_pct": _round(inputs.rv30 * 100.0, 2),
            "vrp_pts": vrp_pts,
            "vix_minus_rv20_pts": vix_minus_rv20_pts,
            "iv_rank": _round(inputs.iv_rank, 1),
            "iv_percentile": _round(inputs.iv_percentile, 1),
            "pcr_oi": _round(inputs.pcr_oi, 2),
            "pcr_volume": _round(inputs.pcr_volume, 2),
            "pcr_all_expiry_oi": _round(inputs.pcr_all_expiry_oi, 2),
            "put_oi_cr": _round(inputs.put_oi_cr, 2),
            "call_oi_cr": _round(inputs.call_oi_cr, 2),
            "skew_25d_pts": _round(inputs.skew_25d_pts, 2),
            "term_spread_pts": _round(inputs.term_spread_pts, 2),
            "term_structure_state": (
                "BACKWARDATION"
                if inputs.term_spread_pts < -0.5
                else "CONTANGO"
                if inputs.term_spread_pts > 0.5
                else "FLAT"
            ),
            "gex_regime": inputs.gex_regime,
            "gex_cr_est": _round(inputs.gex_cr_est, 0),
            "gamma_flip": _round(inputs.gamma_flip, 0),
            "call_wall": _round(inputs.call_wall, 0),
            "call_wall_gex_cr": _round(inputs.call_wall_gex_cr, 0),
            "call_wall_raw_oi": _round(inputs.call_wall_raw_oi, 0),
            "put_wall": _round(inputs.put_wall, 0),
            "put_wall_gex_cr": _round(inputs.put_wall_gex_cr, 0),
            "put_wall_raw_oi": _round(inputs.put_wall_raw_oi, 0),
            "max_pain": _round(inputs.max_pain, 0),
            "max_pain_payout_cr": _round(inputs.max_pain_payout_cr, 0),
            "oi_cluster_strike": _round(inputs.oi_cluster_strike, 0),
            "oi_cluster_lakhs": _round(inputs.oi_cluster_lakhs, 1),
            "lot_size": inputs.lot_size,
            "lots": inputs.lots,
            "bias": inputs.bias,
        },
        "regime": regime,
        "active_playbook_id": active_id,
        "playbook_override_applied": playbook_id is not None and playbook_id != regime["recommended_playbook_id"],
        "active_playbook": active_playbook,
        "playbooks": playbooks,
        "term_structure": list(TERM_STRUCTURE_2026_12_30),
        "smile_anchors": dict(SMILE_2026_12_30),
        "expost_vrp_2026": dict(EXPOST_VRP_2026),
        "budget_2026_iv_crush": dict(BUDGET_2026_IV_CRUSH),
        "pricing_summary": {
            "model": "Black-76",
            "atm_strike": atm,
            "atm_call": atm_ce,
            "atm_put": atm_pe,
            "atm_straddle_pts": straddle,
            "atm_straddle_ref_pts": inputs.atm_straddle_ref_pts,
            "gamma_scalp_be": gamma_scalp_be,
            "parity_check": parity,
            "chain_parity_passed": chain_summary["parity_passed"],
            "chain_parity_checked": chain_summary["parity_checked"],
        },
        "expected_move": em,
        "legs": active_playbook["legs"],
        "portfolio_greeks": active_playbook["portfolio_greeks"],
        "portfolio_greeks_position": active_playbook["portfolio_greeks_position"],
        "payoff": active_playbook["payoff"],
        "risk_guardrails": {
            "max_capital_risk_pct": 1.5 if regime["code"] != "STRESS_DEFENSIVE" else 0.5,
            "no_trade_reasons": regime["no_trade_reasons"],
            "warnings": regime["warnings"],
            "stand_aside_advised": regime["stand_aside_advised"],
            "kill_criteria": active_playbook["kill_criteria"],
            "read_only_notice": "Research signal only (educational; not investment advice). Execution, broker routing, and automated sizing are disabled.",
        },
    }

    # Hash excludes wall-clock `as_of` so identical inputs always yield identical audit hashes.
    hashable = {k: v for k, v in core_payload.items() if k != "as_of"}
    digest = hashlib.sha256(json.dumps(hashable, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    core_payload["audit_hash"] = digest
    return core_payload
