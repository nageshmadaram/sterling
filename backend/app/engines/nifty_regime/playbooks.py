"""Four Nifty 50 Options Regime Playbooks (read-only research models)."""
from __future__ import annotations

from typing import Any

from app.engines.nifty_regime.baseline import MarketInputs, atm_strike
from app.engines.nifty_regime.pricing import OptionLegSpec, multi_leg_analytics

PLAYBOOK_IDS: tuple[str, ...] = (
    "PB1_LOW_VOL_TREND",
    "PB2_HIGH_VOL_RANGE",
    "PB3_EVENT_VOL_EXPANSION",
    "PB4_STRESS_DEFENSIVE",
)


def _round50(value: float) -> float:
    return float(round(value / 50.0) * 50.0)


def _build_pb1_legs(inputs: MarketInputs) -> tuple[str, list[OptionLegSpec]]:
    atm = atm_strike(inputs.forward, step=50)
    spread = _round50(max(200.0, inputs.forward * inputs.atm_iv * ((inputs.dte / 365.0) ** 0.5) * 0.75))
    direction = "BEARISH" if inputs.bias == "BEARISH" or (inputs.bias == "NEUTRAL" and inputs.pcr_oi < 0.85) else "BULLISH"
    if direction == "BEARISH":
        legs = [
            OptionLegSpec("BUY", "PE", atm, inputs.atm_iv, label=f"BUY {int(atm)}PE (ATM)"),
            OptionLegSpec("SELL", "PE", atm - spread, max(0.05, inputs.atm_iv + 0.014), label=f"SELL {int(atm - spread)}PE (Wing)"),
        ]
        return "Bear Put Debit Spread", legs
    legs = [
        OptionLegSpec("BUY", "CE", atm, inputs.atm_iv, label=f"BUY {int(atm)}CE (ATM)"),
        OptionLegSpec("SELL", "CE", atm + spread, max(0.05, inputs.atm_iv - 0.008), label=f"SELL {int(atm + spread)}CE (Wing)"),
    ]
    return "Bull Call Debit Spread", legs


def _build_pb2_legs(inputs: MarketInputs) -> tuple[str, list[OptionLegSpec]]:
    atm = atm_strike(inputs.forward, step=50)
    em = inputs.forward * inputs.atm_iv * ((inputs.dte / 365.0) ** 0.5)
    short_offset = _round50(max(200.0, em * 0.85))
    wing = 200.0
    short_pe = atm - short_offset
    long_pe = short_pe - wing
    short_ce = atm + short_offset
    long_ce = short_ce + wing
    legs = [
        OptionLegSpec("BUY", "PE", long_pe, max(0.05, inputs.atm_iv + 0.030), label=f"BUY {int(long_pe)}PE (Wing)"),
        OptionLegSpec("SELL", "PE", short_pe, max(0.05, inputs.atm_iv + 0.018), label=f"SELL {int(short_pe)}PE (Short)"),
        OptionLegSpec("SELL", "CE", short_ce, max(0.05, inputs.atm_iv - 0.008), label=f"SELL {int(short_ce)}CE (Short)"),
        OptionLegSpec("BUY", "CE", long_ce, max(0.05, inputs.atm_iv + 0.004), label=f"BUY {int(long_ce)}CE (Wing)"),
    ]
    return "Defined-Risk Iron Condor", legs


def _build_pb3_legs(inputs: MarketInputs) -> tuple[str, list[OptionLegSpec]]:
    atm = atm_strike(inputs.forward, step=50)
    back_dte = max(inputs.dte + 7.0, inputs.next_dte)
    # Calendar debit spread captures cheap front vol + back-month positive vega.
    legs = [
        OptionLegSpec("SELL", "CE", atm, inputs.atm_iv, dte=inputs.dte, label=f"SELL {int(atm)}CE ({int(inputs.dte)}d)"),
        OptionLegSpec(
            "BUY",
            "CE",
            atm,
            max(0.05, inputs.atm_iv + inputs.term_spread_pts / 100.0),
            dte=back_dte,
            label=f"BUY {int(atm)}CE ({int(back_dte)}d)",
        ),
    ]
    return "ATM Call Calendar Spread", legs


def _build_pb4_legs(inputs: MarketInputs) -> tuple[str, list[OptionLegSpec]]:
    atm = atm_strike(inputs.forward, step=50)
    em = inputs.forward * inputs.atm_iv * ((inputs.dte / 365.0) ** 0.5)
    long_pe = _round50(atm - max(50.0, em * 0.25))
    short_pe = _round50(long_pe - max(250.0, em * 0.70))
    legs = [
        OptionLegSpec("BUY", "PE", long_pe, max(0.05, inputs.atm_iv + 0.012), label=f"BUY {int(long_pe)}PE (Hedge)"),
        OptionLegSpec("SELL", "PE", short_pe, max(0.05, inputs.atm_iv + 0.032), label=f"SELL {int(short_pe)}PE (Cap)"),
    ]
    return "Defensive Put Debit Spread", legs


_PLAYBOOK_META: dict[str, dict[str, Any]] = {
    "PB1_LOW_VOL_TREND": {
        "id": "PB1_LOW_VOL_TREND",
        "code": "PB1",
        "name": "Low-Vol Directional Trend",
        "regime_label": "LOW_VOL_TREND",
        "posture": "DIRECTIONAL_DEBIT",
        "target_iv_profile": "Low IV Rank (≤ 38), calm VIX (< 15), neutral/negative GEX allowing trend follow-through.",
        "entry_criteria": [
            "India VIX < 15.5 and IV Rank ≤ 40",
            "Realized volatility holding near or above ATM IV (VRP ≤ 1.8 pts)",
            "Directional conviction via PCR skew (< 0.85 bearish / > 1.15 bullish) or trend bias",
        ],
        "target_greeks": "Positive |Δ| (0.20–0.40 net), positive Γ, controlled negative Θ via short wing.",
        "kill_criteria": [
            "Close/stand aside if debit loses 45–50% or underlying breaks invalidation pivot",
            "Exit before DTE ≤ 1 if target move fails to materialize",
        ],
        "adjustment_rules": "Roll short wing outward only after underlying clears short strike with intact momentum; never widen risk into adverse reversals.",
        "concept_ids": [1, 3, 4, 6, 9, 10, 11, 12, 15, 17, 18, 19],
    },
    "PB2_HIGH_VOL_RANGE": {
        "id": "PB2_HIGH_VOL_RANGE",
        "code": "PB2",
        "name": "High-Vol Mean Reversion",
        "regime_label": "HIGH_VOL_RANGE",
        "posture": "DEFINED_RISK_CREDIT",
        "target_iv_profile": "Moderate-to-high IV Rank (40–75), positive VRP (> +2.0 pts), positive GEX dampening range.",
        "entry_criteria": [
            "VRP (ATM IV − RV20) ≥ +2.0 pts confirming seller edge",
            "Balanced PCR OI (0.85–1.30) and positive/neutral dealer GEX",
            "Normal skew (< +5.0 pts) and contango/flat term structure (> −0.8 pts)",
        ],
        "target_greeks": "Near-neutral Δ (|Δ| ≤ 0.12), positive Θ, negative Γ & ν capped by protective wings.",
        "kill_criteria": [
            "Exit/defend if short strike is breached or unrealized loss reaches 1.5×–2.0× net credit",
            "Stand aside if VIX spikes above 20 or term structure flips into steep backwardation",
        ],
        "adjustment_rules": "Roll untested wing inward toward ATM only once without crossing short strikes; close early at 50–60% of max credit.",
        "concept_ids": [1, 2, 4, 5, 6, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19],
    },
    "PB3_EVENT_VOL_EXPANSION": {
        "id": "PB3_EVENT_VOL_EXPANSION",
        "code": "PB3",
        "name": "Vol Expansion & Term Play",
        "regime_label": "VOL_EXPANSION",
        "posture": "LONG_VEGA_CALENDAR",
        "target_iv_profile": "Compressed near-term IV or kinked term structure ahead of catalysts.",
        "entry_criteria": [
            "IV Rank ≤ 42 with steep contango (TermSpread ≥ +1.7 pts) or catalyst window",
            "Avoid selling cheap weekly premium when VRP collapses (< +1.0 pts)",
            "Defined debit cap sized ≤ 1.5% of reference capital",
        ],
        "target_greeks": "Near-neutral Δ, positive ν (back-month weighted), positive near-term Θ carry.",
        "kill_criteria": [
            "Cut structure if underlying exits the breakeven tent by > 1.0σ expected move",
            "Close immediately post-event if front-back IV spread collapses below thesis",
        ],
        "adjustment_rules": "Convert untested leg into diagonal only when directional shift stabilizes; avoid adding naked short front legs.",
        "concept_ids": [1, 2, 4, 6, 7, 13, 14, 20],
    },
    "PB4_STRESS_DEFENSIVE": {
        "id": "PB4_STRESS_DEFENSIVE",
        "code": "PB4",
        "name": "High-Stress Defensive",
        "regime_label": "STRESS_DEFENSIVE",
        "posture": "DEFENSIVE_OR_CASH",
        "target_iv_profile": "Elevated/spiking VIX (≥ 20), steep put skew (≥ +5.0 pts), backwardation, or negative GEX cascade.",
        "entry_criteria": [
            "India VIX ≥ 20.0 OR term spread ≤ −1.5 pts OR 25Δ skew ≥ +5.0 pts",
            "Negative GEX warning of trend amplification and intraday gap risk",
            "Default posture is reduced size (≤ 0.5× normal) or NO_TRADE cash",
        ],
        "target_greeks": "Negative Δ hedge tilt, positive ν & Γ convexity, capped debit loss.",
        "kill_criteria": [
            "Mandatory cash/NO_TRADE override when bid/ask spreads widen or parity breaks",
            "Monetize put spread when VIX mean-reverts sharply and skew normalizes",
        ],
        "adjustment_rules": "Take partial profit on downside acceleration; never sell naked puts to finance crash hedges during backwardation.",
        "concept_ids": [3, 5, 7, 8, 9, 10, 11, 12, 17],
    },
}


def build_playbook(playbook_id: str, inputs: MarketInputs) -> dict[str, Any]:
    if playbook_id not in _PLAYBOOK_META:
        raise ValueError(f"Unknown playbook_id: {playbook_id}")
    meta = dict(_PLAYBOOK_META[playbook_id])
    if playbook_id == "PB1_LOW_VOL_TREND":
        structure_name, leg_specs = _build_pb1_legs(inputs)
    elif playbook_id == "PB2_HIGH_VOL_RANGE":
        structure_name, leg_specs = _build_pb2_legs(inputs)
    elif playbook_id == "PB3_EVENT_VOL_EXPANSION":
        structure_name, leg_specs = _build_pb3_legs(inputs)
    else:
        structure_name, leg_specs = _build_pb4_legs(inputs)

    modeled = multi_leg_analytics(
        legs=leg_specs,
        forward=inputs.forward,
        dte=inputs.dte,
        risk_free_rate=inputs.risk_free_rate,
        lot_size=inputs.lot_size,
        lots=inputs.lots,
    )
    return {
        **meta,
        "structure_name": structure_name,
        "legs": modeled["legs"],
        "portfolio_greeks": modeled["portfolio_greeks_per_unit"],
        "portfolio_greeks_position": modeled["portfolio_greeks_position"],
        "payoff": modeled["payoff"],
        "read_only": True,
        "live_execution": False,
    }


def evaluate_all_playbooks(inputs: MarketInputs) -> list[dict[str, Any]]:
    return [build_playbook(pid, inputs) for pid in PLAYBOOK_IDS]
