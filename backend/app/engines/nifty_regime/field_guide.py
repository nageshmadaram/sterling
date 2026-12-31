"""20-concept Nifty 50 Options Regime Strategy Field Guide.

Pure read-only educational reference data linking quantitative concepts directly
to fields emitted by ``STERLING_SIGNAL/v1`` and the 4 regime playbooks.
"""
from __future__ import annotations

from typing import Any

FIELD_GUIDE_CATEGORIES: tuple[str, ...] = (
    "Volatility & Pricing",
    "Greeks & Convexity",
    "Positioning & Microstructure",
    "Regime & Risk Discipline",
)

CONCEPT_FIELD_GUIDE: tuple[dict[str, Any], ...] = (
    # --- Volatility & Pricing (1..5) ---
    {
        "id": 1,
        "slug": "spot-vs-forward-black76",
        "title": "Spot vs Forward (Black-76 Foundation)",
        "category": "Volatility & Pricing",
        "formula": "C = D·[F·N(d1) − K·N(d2)],  D = e^(−r·T)",
        "summary": "European index options on NSE price directly off the expiry-matched forward F rather than spot S, folding carry and dividend yield cleanly into F.",
        "nifty_application": "Use the Nifty near-month future or parity-implied forward for each expiry instead of spot when computing ATM strike, moneyness, and Greeks.",
        "pitfall": "Mixing spot S with an unadjusted r produces artificial put-call parity drift and skewed deltas around dividend ex-dates or high basis.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.forward",
    },
    {
        "id": 2,
        "slug": "put-call-parity",
        "title": "Put-Call Parity & Synthetic Forward",
        "category": "Volatility & Pricing",
        "formula": "C − P = D·(F − K)  ⇒  F_imp = K + (C − P)/D",
        "summary": "No-arbitrage identity locking European call and put values at the same strike and expiry to the discounted forward difference.",
        "nifty_application": "Cross-check live option chain mids against Nifty futures; wide residuals signal stale quotes, liquidity gaps, or dividend/basis repricing.",
        "pitfall": "Computing parity from LTP instead of synchronized bid/ask mids manufactures phantom arbitrage signals during fast moves.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION"],
        "signal_field": "pricing_summary.parity_check",
    },
    {
        "id": 3,
        "slug": "implied-volatility",
        "title": "Implied Volatility (IV) & Annualization",
        "category": "Volatility & Pricing",
        "formula": "σ_daily = σ_annual / √252",
        "summary": "The forward-looking annualized standard deviation that equates Black-76 model value to an option's observed market price.",
        "nifty_application": "India VIX approximates 30-day variance; compare weekly ATM IV against India VIX to judge near-term event risk premium.",
        "pitfall": "Annualizing with 365 calendar days for intraday variance while quoting VIX on trading-day dynamics distorts expected daily moves.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.atm_iv",
    },
    {
        "id": 4,
        "slug": "vrp-realized-vol",
        "title": "Realized Volatility (RV) & Variance Risk Premium",
        "category": "Volatility & Pricing",
        "formula": "VRP = ATM_IV − RV_20",
        "summary": "VRP captures the spread between option-implied variance and actual trailing movement — the structural compensation option sellers harvest.",
        "nifty_application": "Positive VRP (> +2.5 pts) favors defined-risk short-gamma structures (PB2). Near-zero or negative VRP warns against selling cheap premium.",
        "pitfall": "Selling high raw IV during a realized vol breakout ignores that VRP can turn sharply negative as RV accelerates past IV.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB1_LOW_VOL_TREND", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.vrp_pts",
    },
    {
        "id": 5,
        "slug": "iv-rank-percentile",
        "title": "IV Rank vs IV Percentile",
        "category": "Volatility & Pricing",
        "formula": "IVR = (IV − IV_low) / (IV_high − IV_low) × 100",
        "summary": "IV Rank measures where current IV sits within its 52-week range; IV Percentile counts the share of historical sessions with lower IV.",
        "nifty_application": "Combine IVR with VRP: low IVR (< 30) supports debit spreads/calendars (PB1/PB3), high IVR (> 60) supports credit condors (PB2) unless stress rules trigger.",
        "pitfall": "A single one-day crash spike inflates IV_high for a full year, depressing IVR even when vol is genuinely elevated.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION"],
        "signal_field": "market.iv_rank",
    },
    # --- Greeks & Convexity (6..10) ---
    {
        "id": 6,
        "slug": "volatility-skew",
        "title": "Volatility Skew (25Δ Risk Reversal)",
        "category": "Greeks & Convexity",
        "formula": "Skew_25Δ = IV(25Δ Put) − IV(25Δ Call)",
        "summary": "Measures relative expensiveness of downside crash protection versus upside calls across strikes of the same expiry.",
        "nifty_application": "Nifty normally carries positive put skew (+2 to +4 pts). Steepening beyond +5.5 pts flags institutional hedging demand and crash stress.",
        "pitfall": "Assuming symmetric smile strikes for an iron condor collects far less credit on the call wing or over-concentrates tail risk on the put wing.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.skew_25d_pts",
    },
    {
        "id": 7,
        "slug": "term-structure",
        "title": "Term Structure (Contango vs Backwardation)",
        "category": "Greeks & Convexity",
        "formula": "TermSpread = IV_monthly − IV_weekly",
        "summary": "Compares implied volatility across expiries. Contango (> 0) indicates calm near-term risk; backwardation (< 0) flags imminent shock or event pricing.",
        "nifty_application": "Persistent backwardation (≤ −1.5 pts) shifts preference away from short weekly gamma toward defensive or calendarized positioning.",
        "pitfall": "Buying short-dated straddles straight into extreme front-month backwardation pays peak event premium that collapses immediately post-event.",
        "related_playbooks": ["PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.term_spread_pts",
    },
    {
        "id": 8,
        "slug": "expected-move",
        "title": "Expected Move (1σ & 0.8× Straddle)",
        "category": "Greeks & Convexity",
        "formula": "EM_1σ = F·σ·√T,   EM_straddle ≈ 0.8 × (C_ATM + P_ATM)",
        "summary": "Translates annualized IV into concrete Nifty point boundaries over the remaining option lifetime (~68% risk-neutral probability envelope).",
        "nifty_application": "Anchor short iron condor strikes outside the 1σ band and check whether directional breakout targets lie realistically inside 1–1.25× EM.",
        "pitfall": "Using 1σ expected move as a hard stop guarantees whipsaw during fat-tailed Nifty gap sessions.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION"],
        "signal_field": "expected_move.one_sigma_pts",
    },
    {
        "id": 9,
        "slug": "delta-probability-proxy",
        "title": "Forward Delta & Probability Proxy",
        "category": "Greeks & Convexity",
        "formula": "Δ_C = D·N(d1),  Δ_P = −D·N(−d1),  P(ITM) ≈ N(±d2)",
        "summary": "First derivative of option price with respect to forward F; |N(d2)| provides the risk-neutral probability of expiring in the money.",
        "nifty_application": "Target ~0.55–0.65Δ long legs for PB1 debit trends and ~0.16–0.22Δ short wings for PB2 defined-risk condors.",
        "pitfall": "Equating delta with real-world directional win rate ignores drift, skew, intraday path dependence, and early stop-outs.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "portfolio_greeks.forward_delta",
    },
    {
        "id": 10,
        "slug": "gamma-pin-risk",
        "title": "Gamma & Expiry Pin Risk",
        "category": "Greeks & Convexity",
        "formula": "Γ = D·n(d1) / (F·σ·√T)",
        "summary": "Rate of change of delta per 1-point forward move. Gamma surges near ATM as DTE approaches zero, amplifying both gains and gap losses.",
        "nifty_application": "Avoid holding naked or narrow short ATM strikes into Tuesday expiry afternoon when dealer hedging intensifies pin/whipsaw risk.",
        "pitfall": "Backtesting weekly short straddles with static EOD closes masks huge intraday gamma-driven drawdown spikes.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION"],
        "signal_field": "portfolio_greeks.forward_gamma",
    },
    # --- Positioning & Microstructure (11..15) ---
    {
        "id": 11,
        "slug": "vega-vol-crush",
        "title": "Vega & Volatility Crush",
        "category": "Positioning & Microstructure",
        "formula": "ν_1pt = D·F·n(d1)·√T / 100",
        "summary": "Rupee/point sensitivity per 1 percentage-point shift in implied volatility. Higher DTE means greater vega exposure.",
        "nifty_application": "Check net position vega against expected IV move: PB3 longs want cheap IV rising; PB2 shorts benefit from post-peak IV compression.",
        "pitfall": "Holding long-vega debit structures across major scheduled announcements can lose money even when Nifty moves in the right direction.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "portfolio_greeks.vega_per_vol_point",
    },
    {
        "id": 12,
        "slug": "theta-convexity-curve",
        "title": "Theta Decay & Convexity Curve",
        "category": "Positioning & Microstructure",
        "formula": "Θ/day ≈ (r·V − D·F·n(d1)·σ/(2√T)) / 365",
        "summary": "Daily time-value erosion holding forward and IV fixed. Accelerates sharply inside 7–10 DTE for ATM options.",
        "nifty_application": "Match holding horizon to the theta curve: PB2 targets optimal positive Θ/Γ balance at 5–10 DTE; PB1 offsets Θ via short higher/lower wings.",
        "pitfall": "Chasing high raw theta forgets the exact gamma trade-off — theta is strictly the rent paid or earned for gamma exposure.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE"],
        "signal_field": "portfolio_greeks.theta_per_day",
    },
    {
        "id": 13,
        "slug": "vanna-charm-flows",
        "title": "Vanna & Charm Dealer Flows",
        "category": "Positioning & Microstructure",
        "formula": "Vanna = ∂Δ/∂σ,   Charm = ∂Δ/∂t",
        "summary": "Cross-Greeks explaining how falling IV (vanna) and passing time (charm) force option dealers to buy or sell futures without spot moving.",
        "nifty_application": "Post-event vol crush in positive GEX triggers systematic vanna-driven drift higher as put deltas shrink and dealers cover shorts.",
        "pitfall": "Treating delta as constant while IV drops 3 vol points after an RBI/Budget event causes surprise directional drift.",
        "related_playbooks": ["PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION"],
        "signal_field": "portfolio_greeks.vanna_per_vol_point",
    },
    {
        "id": 14,
        "slug": "volga-wing-convexity",
        "title": "Volga (Vomma) & Wing Convexity",
        "category": "Positioning & Microstructure",
        "formula": "Volga = ∂ν/∂σ = ν·d1·d2 / σ",
        "summary": "Measures how vega itself grows as IV spikes. Far OTM wings carry high positive volga — crucial during regime shocks.",
        "nifty_application": "Long protective wings in PB2 iron condors and PB4 put spreads gain convexity precisely when panic sends both spot down and IV higher.",
        "pitfall": "Naked short OTM strangles look high-win-rate in calm tapes but suffer compounding losses from simultaneous gamma + vega + volga expansion.",
        "related_playbooks": ["PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "portfolio_greeks.volga_per_vol_point_sq",
    },
    {
        "id": 15,
        "slug": "oi-walls-max-pain",
        "title": "Open Interest Walls & Max Pain",
        "category": "Positioning & Microstructure",
        "formula": "MaxPain = argmin_K Σ_i [OI_C(i)·max(K−K_i,0) + OI_P(i)·max(K_i−K,0)]",
        "summary": "Concentrated call/put OI marks strikes with large dealer/writer inventory; Max Pain estimates the expiry level minimizing total option payout.",
        "nifty_application": "Compare PB2 short strikes against Call/Put OI walls and watch for fast unwinding if spot breaches a heavy wall intraday.",
        "pitfall": "Assuming OI walls never break — forced short-covering turns a breached OI wall into acceleration fuel rather than support/resistance.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE"],
        "signal_field": "market.call_wall",
    },
    # --- Regime & Risk Discipline (16..20) ---
    {
        "id": 16,
        "slug": "pcr-oi-vs-volume",
        "title": "Put-Call Ratio (OI vs Volume)",
        "category": "Positioning & Microstructure",
        "formula": "PCR_OI = Σ Put_OI / Σ Call_OI",
        "summary": "Gauges positioning balance between put writers and call writers. Extreme readings can flag crowded sentiment or hedging surges.",
        "nifty_application": "Balanced PCR (0.85–1.25) aligns with range regimes (PB2); sub-0.70 signals call dominance/bearish pressure; > 1.40 warns of stretched euphoria or panic puts.",
        "pitfall": "Reading raw PCR without checking whether puts are being bought (bearish hedge) or written (bullish support) flips the interpretation.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.pcr_oi",
    },
    {
        "id": 17,
        "slug": "dealer-gex-regime",
        "title": "Dealer Gamma Exposure (GEX) Regime",
        "category": "Regime & Risk Discipline",
        "formula": "GEX_net ∝ Σ (Call_OI·Γ_C − Put_OI·Γ_P)·F²",
        "summary": "Positive GEX dampens realized volatility via counter-trend dealer hedging (buy dips, sell rips). Negative GEX amplifies intraday swings.",
        "nifty_application": "Gate playbook choice by GEX sign: positive GEX supports PB2 mean-reversion; negative GEX prioritizes PB1 trend or PB4 defensive risk control.",
        "pitfall": "GEX is an estimate based on assumed dealer customer polarity; confirm with actual realized range expansion before trusting the flip level.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "market.gex_regime",
    },
    {
        "id": 18,
        "slug": "four-regime-taxonomy",
        "title": "Market Regime Taxonomy (4 Core Playbooks)",
        "category": "Regime & Risk Discipline",
        "formula": "Regime = f(IVR, VRP, VIX, Skew, TermSpread, GEX)",
        "summary": "Classifies every session into one of four mutually exclusive operating regimes: Low-Vol Trend, High-Vol Range, Vol Expansion, or Stress Defensive.",
        "nifty_application": "Select only the playbook matching the active regime score rather than forcing a favorite structure onto hostile volatility conditions.",
        "pitfall": "Over-trading regime transitions where two playbook scores sit within a narrow tie band causes whipsaw losses.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "regime.code",
    },
    {
        "id": 19,
        "slug": "defined-risk-sizing",
        "title": "Defined-Risk Structures & Lot Sizing",
        "category": "Regime & Risk Discipline",
        "formula": "Lots = floor(RiskBudget_INR / MaxLoss_per_lot_INR)",
        "summary": "Size every multi-leg trade strictly from capped worst-case loss at wing width minus credit (or full debit paid), never from win-rate optimism.",
        "nifty_application": "Use Nifty's authoritative lot size (65 units effective 30 Dec 2025 onward) and cap per-setup risk at 1–2% of capital.",
        "pitfall": "Using stale lot sizes (e.g. 25 or 75) silently rescales actual INR delta, theta, and max loss exposure.",
        "related_playbooks": ["PB1_LOW_VOL_TREND", "PB2_HIGH_VOL_RANGE", "PB3_EVENT_VOL_EXPANSION", "PB4_STRESS_DEFENSIVE"],
        "signal_field": "payoff.max_loss_inr",
    },
    {
        "id": 20,
        "slug": "regime-transitions-no-trade",
        "title": "Regime Transitions & No-Trade Filters",
        "category": "Regime & Risk Discipline",
        "formula": "NO_TRADE if stale_quote OR wide_spread OR event_blackout OR shock_vix",
        "summary": "Capital preservation relies on explicit kill-criteria that force a cash/stand-aside posture when assumptions break or data quality degrades.",
        "nifty_application": "Read-only strategy desk marks NO_TRADE warnings whenever VIX surges into stress thresholds, term structure inverts sharply, or parity residuals widen.",
        "pitfall": "Treating a read-only research model output as an automated execution signal ignores slippage, broker margin, and intraday liquidity shocks.",
        "related_playbooks": ["PB4_STRESS_DEFENSIVE"],
        "signal_field": "risk_guardrails.no_trade_reasons",
    },
)


def get_field_guide(
    *,
    category: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    """Return the filtered 20-concept field guide payload."""
    items = list(CONCEPT_FIELD_GUIDE)
    if category and category.strip() and category.strip().lower() != "all":
        cat_norm = category.strip().lower()
        items = [c for c in items if c["category"].lower() == cat_norm]
    if query and query.strip():
        q = query.strip().lower()
        items = [
            c
            for c in items
            if q in c["title"].lower()
            or q in c["summary"].lower()
            or q in c["nifty_application"].lower()
            or q in c["formula"].lower()
            or q in c["slug"].lower()
            or q in c["category"].lower()
        ]
    return {
        "title": "Nifty 50 Options Regime Strategy — 20-Concept Field Guide",
        "total_concepts": len(CONCEPT_FIELD_GUIDE),
        "returned_concepts": len(items),
        "categories": list(FIELD_GUIDE_CATEGORIES),
        "concepts": items,
        "read_only": True,
        "live_execution": False,
    }
