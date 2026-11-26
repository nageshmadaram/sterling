"""Owner-selected shared risk caps; separate account/safety halts always apply."""

from __future__ import annotations
import json
from math import isfinite
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.services import db

Strategy = Literal["snapback", "gamma_unwind", "supertrend"]
ALIASES = {
    "sterling-kite": "supertrend",
    "sterling_kite_engine": "supertrend",
    "gamma_move": "gamma_unwind",
    "gamma-unwind": "gamma_unwind",
}
KEY = "shared_risk:"


class SharedRiskConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, revalidate_instances="always"
    )
    revision: int = Field(default=0, ge=0)
    enabled: bool = Field(default=False, strict=True)
    strategies: list[Strategy] = Field(default_factory=list)
    allocation_inr: float | None = Field(default=None, gt=0, strict=True)
    max_daily_loss_inr: float | None = Field(default=None, gt=0, strict=True)
    per_trade_risk_inr: float | None = Field(default=None, gt=0, strict=True)

    @model_validator(mode="after")
    def coherent(self):
        if len(self.strategies) != len(set(self.strategies)):
            raise ValueError("Select each strategy once")
        amounts = [
            self.allocation_inr,
            self.max_daily_loss_inr,
            self.per_trade_risk_inr,
        ]
        if self.enabled and (
            not self.strategies or not any(v is not None for v in amounts)
        ):
            raise ValueError(
                "Enabled shared risk needs a strategy and at least one limit"
            )
        if (
            self.allocation_inr is not None
            and self.per_trade_risk_inr is not None
            and self.per_trade_risk_inr > self.allocation_inr
        ):
            raise ValueError("Per-trade risk cannot exceed allocation")
        return self

    def applies(self, strategy):
        return (
            self.enabled
            and ALIASES.get(str(strategy).lower(), str(strategy).lower())
            in self.strategies
        )


class RevisionConflict(ValueError):
    pass


def _decode(raw):
    return SharedRiskConfig.model_validate_json(raw) if raw else SharedRiskConfig()


def get_config(uid):
    if not uid:
        raise ValueError("Authenticated user required")
    if not db.is_available():
        raise RuntimeError("Risk configuration database unavailable")
    with db._conn() as conn:
        row = conn.execute(
            "SELECT value FROM system_config WHERE key=?", (KEY + uid,)
        ).fetchone()
    return _decode(row[0] if row else None)


def save_config(uid, config):
    config = SharedRiskConfig.model_validate(config)
    if not uid or not db.is_available():
        raise RuntimeError("Risk configuration database unavailable")
    with db._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT value FROM system_config WHERE key=?", (KEY + uid,)
        ).fetchone()
        old = _decode(row[0] if row else None)
        if config.revision != old.revision:
            raise RevisionConflict("Risk settings changed; reload before saving")
        new = config.model_copy(update={"revision": old.revision + 1})
        conn.execute(
            "INSERT OR REPLACE INTO system_config(key,value) VALUES(?,?)",
            (KEY + uid, new.model_dump_json()),
        )
    return new


def selected(uid, strategy):
    cfg = get_config(uid)
    return cfg if cfg.applies(strategy) else None


def snapback_config(uid, base):
    if not uid or not db.is_available():
        return base
    from dataclasses import replace

    try:
        cfg = selected(uid, "snapback")
    except Exception:
        return base  # Entry authority still refuses; protection keeps local config.
    if not cfg:
        return base
    update = {}
    capital = cfg.allocation_inr or base.capital_inr
    if cfg.allocation_inr is not None:
        update["capital_inr"] = capital
    if cfg.per_trade_risk_inr is not None:
        update["premium_pct_of_capital"] = (
            min(cfg.per_trade_risk_inr, capital) / capital * 100
        )
    return replace(base, **update)


def supertrend_config(uid, base):
    if not db.is_available():
        return base
    try:
        cfg = selected(uid, "supertrend")
    except Exception:
        return base  # Do not interrupt exits when risk storage is unreadable.
    if not cfg:
        return base
    update = {}
    if cfg.per_trade_risk_inr is not None:
        update.update(risk_sizing=True, allow_min_lot_over_risk=False)
    if cfg.max_daily_loss_inr is not None:
        update["max_daily_loss_pct"] = (
            cfg.max_daily_loss_inr / cfg.allocation_inr * 100
            if cfg.allocation_inr
            else 100.0
        )
    return base.model_copy(update=update)


def sizing_inputs(uid, capital, risk_pct):
    """SuperTrend sizing inputs; effective risk never exceeds ``MAX_RISK_PCT``.

    A per-trade INR budget is converted to a percentage of capital, and on a
    small allocation that percentage can be large (₹1,000 of ₹10,000 is 10%).
    The schema clamps the configured ``risk_pct``; this clamps the derived one.
    """
    from app.engines.sterling_kite_engine.schemas import MAX_RISK_PCT

    cfg = selected(uid, "supertrend")
    if not cfg:
        return capital, min(MAX_RISK_PCT, risk_pct)
    if cfg.allocation_inr is not None:
        capital = min(capital, cfg.allocation_inr)
    if cfg.per_trade_risk_inr is not None and capital > 0:
        risk_pct = cfg.per_trade_risk_inr / capital * 100
    return capital, min(MAX_RISK_PCT, risk_pct)


def committed_value(request, capital_required):
    """Margin is not a notional cap; retain the order's executable ceiling."""
    from app.core.quantities import exact_quantity

    raw_price = getattr(request, "price", 0)
    if isinstance(capital_required, bool) or isinstance(raw_price, bool):
        return float("nan")
    try:
        capital = float(0 if capital_required is None else capital_required)
        price = float(0 if raw_price is None else raw_price)
    except (TypeError, ValueError, OverflowError):
        return float("nan")
    quantity = exact_quantity(request.quantity)
    if not quantity or not all(isfinite(v) and v >= 0 for v in (capital, price)):
        return float("nan")
    if str(request.symbol).upper().endswith("FUT") and price <= 0:
        return float("nan")
    notional = price * quantity
    return max(capital, notional) if isfinite(notional) else float("nan")


def entry_refusal(request, order_value, *, ignore_intent_key=""):
    """Called under canonical account lock, including immediately before send.

    Allocation measures the whole account's deployed and reserved capital; daily
    loss is account-wide. Only selected strategies inherit these new caps.
    Per-trade risk conservatively caps committed premium/notional, not a promised
    stop fill. Proven already-armed Snapback hedge continuation stays protective.
    """
    from app.services.live_minimum_gate import (
        _is_replay_of_placed_intent,
        _read_inventory,
        open_gross_exposure,
        _daily_loss,
    )

    if _is_replay_of_placed_intent(request):
        return None
    if str(request.strategy_id).lower() == "snapback":
        from app.services import protection_health, snapback_live_positions

        if any(
            protection_health._protected_snapback_hedge(p, request)
            for p in snapback_live_positions.open_positions(request.uid)
        ):
            return None
    cfg = selected(request.uid, request.strategy_id)
    if not cfg:
        return None
    amount = committed_value(request, order_value)
    if (cfg.allocation_inr is not None or cfg.per_trade_risk_inr is not None) and (
        not isfinite(amount) or amount <= 0
    ):
        return "Shared risk: committed capital is unavailable"
    if cfg.per_trade_risk_inr is not None and amount > cfg.per_trade_risk_inr:
        return "Shared per-trade risk cap exceeded"
    if cfg.allocation_inr is not None:
        from app.services.kite_engine.order_journal import (
            CAPITAL_HOLD_FILTER,
            CAPITAL_HOLD_STATES,
        )

        # Read holds before inventory. A projection acknowledged between reads
        # can conservatively count twice, but must never disappear from both.
        with db._conn() as conn:
            reservations = conn.execute(
                f"""SELECT capital_required,payload_json,symbol FROM kite_order_intents
                    WHERE uid=? AND account_id=? AND intent_key<>? AND {CAPITAL_HOLD_FILTER}""",
                (
                    request.uid,
                    request.account_id,
                    ignore_intent_key,
                    *CAPITAL_HOLD_STATES,
                ),
            ).fetchall()
        gross = open_gross_exposure(_read_inventory(request))
        if gross is None or not isfinite(gross) or gross < 0:
            return "Shared allocation: account exposure is unreadable"
        pending = 0.0
        for row in reservations:
            try:
                payload = json.loads(row[1] or "{}")
            except (TypeError, ValueError):
                return "Shared allocation: reservations are unreadable"
            if not isinstance(payload, dict):
                return "Shared allocation: reservations are unreadable"
            # Legacy futures reservations lack a verified notional ceiling.
            # Reconcile them before authorizing more exposure under a new cap.
            if (
                str(row[2]).upper().endswith("FUT")
                and "_shared_committed_value" not in payload
            ):
                return "Shared allocation: futures reservation notional is unreadable"
            try:
                if row[0] is None or isinstance(row[0], bool):
                    return "Shared allocation: reservations are unreadable"
                capital = float(row[0])
                raw_notional = payload.get("_shared_committed_value", capital)
                if isinstance(raw_notional, bool):
                    return "Shared allocation: reservations are unreadable"
                notional = float(raw_notional)
            except (TypeError, ValueError, OverflowError):
                return "Shared allocation: reservations are unreadable"
            if not all(isfinite(v) and v >= 0 for v in (capital, notional)):
                return "Shared allocation: reservations are unreadable"
            pending += max(capital, notional)
        if not isfinite(float(pending)) or float(pending) < 0:
            return "Shared allocation: reservations are unreadable"
        if gross + float(pending) + amount > cfg.allocation_inr:
            return "Shared allocation cap exceeded"
    if cfg.max_daily_loss_inr is not None:
        loss, _ = _daily_loss(request.uid)
        if loss is None or not isfinite(loss):
            return "Shared daily loss: account loss is unreadable"
        if loss >= cfg.max_daily_loss_inr:
            return "Shared daily loss cap reached"
    return None


def bounded_quantity(uid, strategy, quantity, unit_price, lot_size):
    cfg = selected(uid, strategy)
    if not cfg:
        return quantity
    caps = [v for v in (cfg.allocation_inr, cfg.per_trade_risk_inr) if v is not None]
    if not caps:
        return quantity
    from app.core.quantities import exact_quantity

    quantity = exact_quantity(quantity)
    lot_size = exact_quantity(lot_size)
    if not quantity or not lot_size or isinstance(unit_price, bool):
        return 0
    try:
        lot_cost = float(unit_price) * lot_size
    except (TypeError, ValueError, OverflowError):
        return 0
    if not isfinite(lot_cost) or lot_cost <= 0:
        return 0
    # Bound by requested lots first, avoiding overflow of cap / tiny lot cost.
    requested_lots = quantity // lot_size
    if requested_lots * lot_cost <= min(caps):
        return requested_lots * lot_size
    maximum_lots = int(min(caps) // lot_cost)
    return min(requested_lots, maximum_lots) * lot_size


def daily_loss_limit(uid, capital, local_pct):
    cfg = selected(uid, "supertrend")
    if cfg and cfg.max_daily_loss_inr is not None:
        return cfg.max_daily_loss_inr
    return capital * local_pct / 100
