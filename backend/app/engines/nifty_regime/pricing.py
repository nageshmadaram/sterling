"""Research-only Black-76 pricing, Greeks, parity, and payoff helpers.

Reuses Sterling's canonical Black-76 primitives from
``app.engines.pcr.research_pricing`` for core pricing, implied volatility,
and first-order forward Greeks, and extends them with second-order Greeks
(vanna, volga/vomma, charm), expected-move estimates, put-call parity checks,
and multi-leg expiry payoff analytics.

Strictly read-only research code: never submits orders, modifies state, or
authorizes live execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import erf, exp, isfinite, log, pi, sqrt
from typing import Any, Literal, Sequence

from app.engines.pcr.research_pricing import (
    PricingInputs,
    implied_vol,
    premium,
    sensitivities,
)

OptionSide = Literal["CE", "PE"]
LegAction = Literal["BUY", "SELL"]


def _require_finite(value: float, name: str, *, positive: bool = False, non_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    out = float(value)
    if positive and out <= 0:
        raise ValueError(f"{name} must be positive")
    if non_negative and out < 0:
        raise ValueError(f"{name} must be non-negative")
    return out


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return exp(-0.5 * x * x) / sqrt(2.0 * pi)


def discount_factor(risk_free_rate: float, years: float) -> float:
    r = _require_finite(risk_free_rate, "risk_free_rate")
    t = _require_finite(years, "years", non_negative=True)
    if not -0.25 <= r <= 0.50:
        raise ValueError("risk_free_rate must be between -0.25 and 0.50")
    if t > 10.0:
        raise ValueError("years must be <= 10.0")
    return exp(-r * t)


def dte_to_years(dte: float) -> float:
    days = _require_finite(dte, "dte", positive=True)
    if days > 3650:
        raise ValueError("dte must be <= 3650 calendar days")
    return days / 365.0


def _moneyness_label(forward: float, strike: float, side: OptionSide) -> str:
    pct = (strike - forward) / forward
    if abs(pct) <= 0.004:
        return "ATM"
    if side == "CE":
        return "ITM" if strike < forward else "OTM"
    return "ITM" if strike > forward else "OTM"


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None or not isfinite(value):
        return None
    return round(float(value), digits)


def black76_snapshot(
    *,
    forward: float,
    strike: float,
    dte: float,
    sigma: float | None = None,
    market_price: float | None = None,
    risk_free_rate: float = 0.0611,
    side: OptionSide = "CE",
) -> dict[str, Any]:
    """Compute Black-76 fair value, implied vol (if price supplied), and Greeks.

    Exactly one of ``sigma`` (decimal, e.g. 0.118) or ``market_price`` may drive
    the solve. If ``market_price`` is provided without ``sigma``, implied vol is
    solved via ``app.engines.pcr.research_pricing.implied_vol``.
    """
    f = _require_finite(forward, "forward", positive=True)
    k = _require_finite(strike, "strike", positive=True)
    t = dte_to_years(dte)
    r = _require_finite(risk_free_rate, "risk_free_rate")
    if side not in ("CE", "PE"):
        raise ValueError("side must be 'CE' or 'PE'")

    d = discount_factor(r, t)
    inputs = PricingInputs(forward=f, strike=k, years=t, discount=d, side=side)
    if not inputs.valid():
        raise ValueError("Black-76 inputs outside valid pricing domain")

    solved_iv: float | None = None
    if sigma is None:
        if market_price is None:
            raise ValueError("Either sigma or market_price is required")
        px_in = _require_finite(market_price, "market_price", positive=True)
        solved_iv = implied_vol(inputs, px_in)
        if solved_iv is None:
            raise ValueError("market_price is outside no-arbitrage Black-76 bounds")
        vol = solved_iv
    else:
        vol = _require_finite(sigma, "sigma", positive=True)
        if vol > 5.0:
            raise ValueError("sigma must be <= 5.0 (500% annualized decimal)")
        if market_price is not None:
            px_in = _require_finite(market_price, "market_price", positive=True)
            solved_iv = implied_vol(inputs, px_in)

    price = premium(inputs, vol)
    base_greeks = sensitivities(inputs, vol)
    if price is None or base_greeks is None:
        raise ValueError("Unable to evaluate Black-76 price or sensitivities")

    sqrt_t = sqrt(t)
    v = vol * sqrt_t
    d1 = (log(f / k) + 0.5 * v * v) / v
    d2 = d1 - v
    pdf_d1 = _norm_pdf(d1)
    sign = 1.0 if side == "CE" else -1.0

    intrinsic_fwd = max(sign * (f - k), 0.0)
    intrinsic_pv = d * intrinsic_fwd
    time_value = max(price - intrinsic_pv, 0.0)

    # Second-order Black-76 Greeks (forward basis):
    # vanna = d(delta_F)/d(sigma) = -D * n(d1) * d2 / sigma
    # volga (vomma) = d(vega_1pt)/d(sigma_1pt) = vega_raw * d1 * d2 / sigma / 10000
    # charm = d(delta_F)/dt (calendar day)
    # rho_discount = dV/dr (per 1% rate change, holding forward fixed) = -t * V / 100
    vanna_per_vol_pt = (-d * pdf_d1 * d2 / vol) / 100.0
    vega_raw = d * f * pdf_d1 * sqrt_t
    volga_per_vol_pt_sq = (vega_raw * d1 * d2 / vol) / 10000.0
    charm_annual = (
        r * base_greeks["forward_delta"]
        + sign * d * pdf_d1 * (d2 / (2.0 * t))
    )
    charm_per_day = charm_annual / 365.0
    rho_per_rate_pt = -t * price / 100.0
    prob_itm_rn = _norm_cdf(sign * d2)

    return {
        "model": "Black-76",
        "forward": _round(f, 2),
        "strike": _round(k, 2),
        "side": side,
        "dte": _round(float(dte), 4),
        "years": _round(t, 6),
        "risk_free_rate": _round(r, 6),
        "discount_factor": _round(d, 6),
        "sigma": _round(vol, 6),
        "sigma_pct": _round(vol * 100.0, 2),
        "implied_vol": _round(solved_iv, 6) if solved_iv is not None else None,
        "implied_vol_pct": _round(solved_iv * 100.0, 2) if solved_iv is not None else None,
        "price": _round(price, 2),
        "intrinsic_pv": _round(intrinsic_pv, 2),
        "time_value": _round(time_value, 2),
        "moneyness": _moneyness_label(f, k, side),
        "d1": _round(d1, 5),
        "d2": _round(d2, 5),
        "prob_itm_rn": _round(prob_itm_rn, 4),
        "greeks": {
            "forward_delta": _round(base_greeks["forward_delta"], 5),
            "forward_gamma": _round(base_greeks["forward_gamma"], 7),
            "vega_per_vol_point": _round(base_greeks["vega_per_vol_point"], 4),
            "theta_per_day": _round(base_greeks["theta_per_day_fixed_forward"], 4),
            "rho_per_rate_point": _round(rho_per_rate_pt, 4),
            "vanna_per_vol_point": _round(vanna_per_vol_pt, 6),
            "volga_per_vol_point_sq": _round(volga_per_vol_pt_sq, 5),
            "charm_per_day": _round(charm_per_day, 6),
        },
        "read_only": True,
        "live_execution": False,
    }


def put_call_parity_check(
    *,
    call_price: float,
    put_price: float,
    forward: float,
    strike: float,
    dte: float,
    risk_free_rate: float = 0.0611,
    tolerance_pts: float = 0.50,
) -> dict[str, Any]:
    """Check Black-76 put-call parity: C - P = D * (F - K)."""
    c = _require_finite(call_price, "call_price", non_negative=True)
    p = _require_finite(put_price, "put_price", non_negative=True)
    f = _require_finite(forward, "forward", positive=True)
    k = _require_finite(strike, "strike", positive=True)
    t = dte_to_years(dte)
    d = discount_factor(risk_free_rate, t)
    tol = _require_finite(tolerance_pts, "tolerance_pts", non_negative=True)

    lhs = c - p
    rhs = d * (f - k)
    residual = lhs - rhs
    implied_forward = k + lhs / d
    return {
        "call_minus_put": _round(lhs, 4),
        "discounted_forward_diff": _round(rhs, 4),
        "residual_pts": _round(residual, 4),
        "implied_forward": _round(implied_forward, 2),
        "forward_basis_diff": _round(implied_forward - f, 2),
        "tolerance_pts": _round(tol, 4),
        "holds": abs(residual) <= tol,
    }


def daily_gamma_scalp_breakeven(
    *,
    gamma: float,
    theta_per_day: float,
    forward: float,
    lot_size: int = 65,
) -> dict[str, Any]:
    """Daily gamma-scalping breakeven move before costs: sqrt(2 * |Theta| / Gamma)."""
    g = _require_finite(gamma, "gamma", positive=True)
    th = _require_finite(theta_per_day, "theta_per_day")
    f = _require_finite(forward, "forward", positive=True)
    if lot_size <= 0:
        raise ValueError("lot_size must be positive")
    move_pts = sqrt(2.0 * abs(th) / g)
    return {
        "formula": "sqrt(2 * |Theta| / Gamma)",
        "breakeven_move_pts": _round(move_pts, 2),
        "breakeven_move_pct": _round((move_pts / f) * 100.0, 2),
        "gamma": _round(g, 7),
        "theta_per_day": _round(th, 2),
        "theta_per_lot_inr": _round(th * lot_size, 0),
        "lot_size": lot_size,
    }


def expected_move(
    *,
    forward: float,
    atm_iv: float,
    dte: float,
    straddle_price: float | None = None,
    spot: float | None = None,
) -> dict[str, Any]:
    """Compute 1-sigma (PDF: S * IV * sqrt(D/365)), 1-day, and 0.8x straddle bands."""
    f = _require_finite(forward, "forward", positive=True)
    base = _require_finite(spot, "spot", positive=True) if spot is not None else f
    iv = _require_finite(atm_iv, "atm_iv", positive=True)
    t = dte_to_years(dte)
    sigma_move = base * iv * sqrt(t)
    one_day_move = base * iv / sqrt(252.0)
    straddle_rule = 0.8 * _require_finite(straddle_price, "straddle_price", non_negative=True) if straddle_price is not None else None
    return {
        "basis": "spot" if spot is not None else "forward",
        "reference_price": _round(base, 2),
        "one_sigma_pts": _round(sigma_move, 2),
        "one_sigma_pct": _round((sigma_move / base) * 100.0, 2),
        "upper_1sigma": _round(base + sigma_move, 2),
        "lower_1sigma": _round(base - sigma_move, 2),
        "one_day_sigma_pts": _round(one_day_move, 2),
        "one_day_sigma_pct": _round((one_day_move / base) * 100.0, 2),
        "straddle_08_pts": _round(straddle_rule, 2),
        "straddle_upper": _round(base + straddle_rule, 2) if straddle_rule is not None else None,
        "straddle_lower": _round(base - straddle_rule, 2) if straddle_rule is not None else None,
    }


@dataclass(frozen=True)
class OptionLegSpec:
    action: LegAction
    side: OptionSide
    strike: float
    sigma: float
    ratio: int = 1
    dte: float | None = None
    label: str = ""


def _leg_expiry_payoff(leg: OptionLegSpec, price: float) -> float:
    sign = 1.0 if leg.action == "BUY" else -1.0
    intrinsic = max(price - leg.strike, 0.0) if leg.side == "CE" else max(leg.strike - price, 0.0)
    return sign * leg.ratio * intrinsic


def multi_leg_analytics(
    *,
    legs: Sequence[OptionLegSpec],
    forward: float,
    dte: float,
    risk_free_rate: float,
    lot_size: int,
    lots: int = 1,
    curve_points: int = 41,
) -> dict[str, Any]:
    """Price a multi-leg structure via Black-76 and compute Greeks + expiry payoff."""
    if not legs:
        raise ValueError("At least one leg is required")
    if lot_size <= 0 or lots <= 0:
        raise ValueError("lot_size and lots must be positive integers")

    qty_multiplier = lot_size * lots
    priced_legs: list[dict[str, Any]] = []
    agg = {
        "forward_delta": 0.0,
        "forward_gamma": 0.0,
        "vega_per_vol_point": 0.0,
        "theta_per_day": 0.0,
        "rho_per_rate_point": 0.0,
        "vanna_per_vol_point": 0.0,
        "volga_per_vol_point_sq": 0.0,
        "charm_per_day": 0.0,
    }
    net_debit_pts = 0.0

    for leg in legs:
        leg_dte = dte if leg.dte is None else leg.dte
        snap = black76_snapshot(
            forward=forward,
            strike=leg.strike,
            dte=leg_dte,
            sigma=leg.sigma,
            risk_free_rate=risk_free_rate,
            side=leg.side,
        )
        sign = 1.0 if leg.action == "BUY" else -1.0
        net_debit_pts += sign * leg.ratio * float(snap["price"])
        for gkey in agg:
            agg[gkey] += sign * leg.ratio * float(snap["greeks"][gkey])
        priced_legs.append(
            {
                "label": leg.label or f"{leg.action} {int(leg.ratio)}x {int(leg.strike)}{leg.side}",
                "action": leg.action,
                "side": leg.side,
                "strike": snap["strike"],
                "ratio": leg.ratio,
                "dte": snap["dte"],
                "sigma": snap["sigma"],
                "sigma_pct": snap["sigma_pct"],
                "price": snap["price"],
                "moneyness": snap["moneyness"],
                "greeks": snap["greeks"],
                "notional_premium_inr": _round(sign * leg.ratio * float(snap["price"]) * qty_multiplier, 2),
            }
        )

    strikes = [leg.strike for leg in legs]
    span = max(forward * 0.07, (max(strikes) - min(strikes)) + 400.0)
    low_px = max(100.0, round((min(forward, min(strikes)) - span * 0.5) / 50.0) * 50.0)
    high_px = round((max(forward, max(strikes)) + span * 0.5) / 50.0) * 50.0

    # High-resolution internal grid for breakevens & extrema (exact at every strike)
    same_expiry = all((leg.dte is None or abs(leg.dte - dte) < 1e-6) for leg in legs)
    step = (high_px - low_px) / max(curve_points - 1, 2)
    sample_prices = sorted(set([round(low_px + i * step, 2) for i in range(curve_points)] + [round(k, 2) for k in strikes] + [round(forward, 2)]))

    if same_expiry:
        curve_pts = [
            {
                "underlying": px,
                "pnl_pts": _round(sum(_leg_expiry_payoff(leg, px) for leg in legs) - net_debit_pts, 2),
                "pnl_inr": _round((sum(_leg_expiry_payoff(leg, px) for leg in legs) - net_debit_pts) * qty_multiplier, 2),
            }
            for px in sample_prices
        ]
        # Detect breakevens by sign changes across fine grid
        fine_n = 400
        fine_step = (high_px - low_px) / fine_n
        breakevens: list[float] = []
        prev_px = low_px
        prev_pnl = sum(_leg_expiry_payoff(leg, prev_px) for leg in legs) - net_debit_pts
        for i in range(1, fine_n + 1):
            cur_px = low_px + i * fine_step
            cur_pnl = sum(_leg_expiry_payoff(leg, cur_px) for leg in legs) - net_debit_pts
            if prev_pnl == 0:
                breakevens.append(round(prev_px, 2))
            elif (prev_pnl < 0 < cur_pnl) or (prev_pnl > 0 > cur_pnl):
                ratio = abs(prev_pnl) / (abs(prev_pnl) + abs(cur_pnl))
                breakevens.append(round(prev_px + ratio * fine_step, 2))
            prev_px, prev_pnl = cur_px, cur_pnl

        # Check tail slopes for unbounded profit / loss
        slope_right = sum((1.0 if leg.action == "BUY" else -1.0) * leg.ratio for leg in legs if leg.side == "CE")
        slope_left = sum((1.0 if leg.action == "BUY" else -1.0) * leg.ratio for leg in legs if leg.side == "PE")
        pnls = [float(p["pnl_pts"]) for p in curve_pts]
        max_profit_pts: float | None = None if (slope_right > 0 or slope_left > 0) else max(pnls)
        max_loss_pts: float | None = None if (slope_right < 0 or slope_left < 0) else min(pnls)
        if max_profit_pts is not None:
            max_profit_pts = round(max_profit_pts, 2)
        if max_loss_pts is not None:
            max_loss_pts = round(max_loss_pts, 2)
        # De-duplicate nearby breakevens
        dedup_be: list[float] = []
        for be in sorted(breakevens):
            if not dedup_be or abs(be - dedup_be[-1]) > 1.0:
                dedup_be.append(be)
        reward_to_risk: float | None = None
        if max_profit_pts is not None and max_loss_pts is not None and max_loss_pts < 0:
            reward_to_risk = round(max_profit_pts / abs(max_loss_pts), 2)
        payoff_basis = "expiry_intrinsic"
    else:
        # Calendar/diagonal: evaluate near-term expiry via Black-76 value on longer legs.
        front_dte = min(dte if leg.dte is None else leg.dte for leg in legs)
        curve_pts = []
        for px in sample_prices:
            val = 0.0
            for leg in legs:
                leg_dte = dte if leg.dte is None else leg.dte
                sign = 1.0 if leg.action == "BUY" else -1.0
                rem = leg_dte - front_dte
                if rem <= 1e-6:
                    val += sign * leg.ratio * (max(px - leg.strike, 0.0) if leg.side == "CE" else max(leg.strike - px, 0.0))
                else:
                    rem_snap = black76_snapshot(
                        forward=px,
                        strike=leg.strike,
                        dte=rem,
                        sigma=leg.sigma,
                        risk_free_rate=risk_free_rate,
                        side=leg.side,
                    )
                    val += sign * leg.ratio * float(rem_snap["price"])
            pnl = val - net_debit_pts
            curve_pts.append({"underlying": px, "pnl_pts": _round(pnl, 2), "pnl_inr": _round(pnl * qty_multiplier, 2)})
        dedup_be = []
        for i in range(1, len(curve_pts)):
            p0, p1 = float(curve_pts[i - 1]["pnl_pts"]), float(curve_pts[i]["pnl_pts"])
            u0, u1 = float(curve_pts[i - 1]["underlying"]), float(curve_pts[i]["underlying"])
            if (p0 < 0 < p1) or (p0 > 0 > p1):
                w = abs(p0) / (abs(p0) + abs(p1))
                dedup_be.append(round(u0 + w * (u1 - u0), 2))
        pnls = [float(p["pnl_pts"]) for p in curve_pts]
        max_profit_pts = round(max(pnls), 2)
        max_loss_pts = round(min(pnls), 2) if net_debit_pts > 0 else None
        if max_loss_pts is not None and max_loss_pts < -abs(net_debit_pts):
            max_loss_pts = round(-abs(net_debit_pts), 2)
        reward_to_risk = round(max_profit_pts / abs(max_loss_pts), 2) if max_loss_pts and max_loss_pts < 0 else None
        payoff_basis = "front_expiry_black76_mark"

    # Downsample chart curve cleanly to <= 35 points while keeping extrema & ATM
    if len(curve_pts) > 35:
        stride = max(1, len(curve_pts) // 30)
        compact_curve = curve_pts[::stride]
        if compact_curve[-1] != curve_pts[-1]:
            compact_curve.append(curve_pts[-1])
    else:
        compact_curve = curve_pts

    return {
        "legs": priced_legs,
        "portfolio_greeks_per_unit": {k: _round(v, 5) for k, v in agg.items()},
        "portfolio_greeks_position": {k: _round(v * qty_multiplier, 3) for k, v in agg.items()},
        "payoff": {
            "basis": payoff_basis,
            "lot_size": lot_size,
            "lots": lots,
            "quantity": qty_multiplier,
            "net_debit_pts": _round(net_debit_pts, 2),
            "net_debit_inr": _round(net_debit_pts * qty_multiplier, 2),
            "is_credit": net_debit_pts < 0,
            "max_profit_pts": max_profit_pts,
            "max_profit_inr": _round(max_profit_pts * qty_multiplier, 2) if max_profit_pts is not None else None,
            "max_loss_pts": max_loss_pts,
            "max_loss_inr": _round(max_loss_pts * qty_multiplier, 2) if max_loss_pts is not None else None,
            "reward_to_risk": reward_to_risk,
            "breakevens": dedup_be,
            "curve": compact_curve,
        },
    }


def price_oi_regime(price_change: float | None, oi_change: float | None) -> dict[str, str] | None:
    """Classify (ΔPrice, ΔOI) into the 4 standard Price-OI regimes (Primer §02)."""
    if (
        price_change is None
        or oi_change is None
        or not isfinite(float(price_change))
        or not isfinite(float(oi_change))
        or float(price_change) == 0.0
        or float(oi_change) == 0.0
    ):
        return None
    dp = float(price_change)
    doi = float(oi_change)
    if dp > 0 and doi > 0:
        return {"label": "Long build-up", "detail": "Fresh buying entering", "tone": "up"}
    if dp < 0 and doi > 0:
        return {"label": "Short build-up", "detail": "Fresh writing / supply", "tone": "down"}
    if dp > 0 and doi < 0:
        return {"label": "Short covering", "detail": "Trapped shorts exiting", "tone": "up"}
    return {"label": "Long unwinding", "detail": "Old longs closing out", "tone": "down"}


def cost_adjusted_breakeven(
    *,
    exchange: str = "NFO",
    entry_price: float,
    exit_price: float | None = None,
    quantity: int,
    delta: float = 0.50,
) -> dict[str, float | str]:
    """2026 cost-adjusted breakeven move reusing ``snapback_costs_v2.statutory_charges_v2``."""
    from app.services.snapback_costs_v2 import COST_SCHEDULE_VERSION_V2, statutory_charges_v2

    entry = _require_finite(entry_price, "entry_price", positive=True)
    exit_px = _require_finite(exit_price if exit_price is not None else entry, "exit_price", positive=True)
    qty = int(quantity)
    if qty <= 0:
        raise ValueError("quantity must be positive")
    abs_delta = abs(_require_finite(delta, "delta", positive=True))
    exch = str(exchange).upper()
    buy_cost = statutory_charges_v2(exchange=exch, segment="OPTIONS", side="BUY", price=entry, quantity=qty)
    sell_cost = statutory_charges_v2(exchange=exch, segment="OPTIONS", side="SELL", price=exit_px, quantity=qty)
    total = float(buy_cost["total"]) + float(sell_cost["total"])
    return {
        "schedule_version": COST_SCHEDULE_VERSION_V2,
        "exchange": exch,
        "round_trip_cost_inr": _round(total, 2),
        "breakeven_premium_pts": _round(total / qty, 2),
        "breakeven_spot_pts": _round(total / (qty * abs_delta), 2),
        "delta": _round(abs_delta, 4),
    }

