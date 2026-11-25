"""Canonical exposure-increasing entry bridge for strategy runners.

The strategy runner owns signal validity, sizing, session rules and protection.
This bridge binds those decisions to authenticated account identity, fresh
capital evidence, the durable execution journal and the global admission
authority. It never weakens the global live-entry floor.
"""
from __future__ import annotations

import math
import time
from typing import Any, Mapping, Optional

from app.services.execution_service import (
    CanonicalExecutionService,
    ExecutionRequest,
    ExecutionResult,
    ExposureEffect,
    RiskApproval,
)


async def available_entry_capital(client: Any) -> float:
    """Fresh margins; only legacy instant paper may use its own balance fallback."""
    from app.services.kite_engine.service import available_fo_capital
    from app.services.simulation.seam import is_instant_paper

    try:
        raw = await available_fo_capital(client)
        available = 0.0 if isinstance(raw, bool) else float(raw)
    except Exception:
        available = 0.0
    if math.isfinite(available) and available > 0:
        return available

    # A virtual exchange has an authoritative margin book, just like live.
    # Do not replace zero or unreadable margins with a separate observation.
    if not is_instant_paper(client):
        return 0.0
    reader = getattr(client, "get_balances", None)
    if not callable(reader):
        return 0.0
    try:
        balances = await reader()
        if not isinstance(balances, (list, tuple)):
            return 0.0
        matches = [balance for balance in balances
                   if str(getattr(balance, "asset", "") or "").strip().lower() == "inr (equity)"]
        if len(matches) != 1:
            return 0.0
        raw = getattr(matches[0], "available", None)
        if isinstance(raw, bool):
            return 0.0
        value = float(raw)
        return value if math.isfinite(value) and value > 0 else 0.0
    except Exception:
        return 0.0


async def submit_entry(
    *,
    client: Any,
    uid: str,
    strategy_id: str,
    generation_id: str,
    signal_id: str,
    exchange: str,
    symbol: str,
    quantity: int,
    capital_price: float,
    order_type: str = "limit_order",
    limit_price: float = 0.0,
    product: str = "MIS",
    tag: str = "",
    reason: str = "Strategy admission and risk gates passed",
    payload: Optional[Mapping[str, Any]] = None,
) -> ExecutionResult:
    """Submit one BUY exposure increase through the canonical authority."""
    account_id = str(getattr(client, "_account_id", "") or "").strip()
    if not account_id:
        return ExecutionResult(
            success=False,
            status="REJECTED",
            error="Authenticated broker account identity is unavailable",
        )

    # This bridge issues a strategy attestation, not independent risk proof.
    # Validate before coercion: a fractional or boolean quantity must not
    # silently become a different executable order.
    from app.core.quantities import exact_quantity

    qty = exact_quantity(quantity)
    try:
        if isinstance(capital_price, bool) or isinstance(limit_price, bool):
            raise ValueError("boolean price")
        price = float(capital_price)
        limit = float(limit_price)
        if not qty or not math.isfinite(price) or price <= 0 or not math.isfinite(limit) or limit < 0:
            raise ValueError("invalid quantity or price")
        if str(order_type).strip().upper() in {"LIMIT", "LIMIT_ORDER", "SL", "STOP_LOSS"}:
            if limit <= 0:
                raise ValueError("priced order requires positive limit")
            # A BUY limit bounds the premium payable; do not reserve less.
            price = max(price, limit)
        required = price * qty
        if not math.isfinite(required) or required <= 0:
            raise ValueError("invalid commitment")
    except (TypeError, ValueError, OverflowError):
        return ExecutionResult(
            success=False,
            status="REJECTED",
            error="Canonical entry requires exact positive quantity and finite positive commitment",
        )

    available = await available_entry_capital(client)
    if not math.isfinite(available) or available <= 0:
        return ExecutionResult(
            success=False,
            status="REJECTED",
            error="Fresh broker F&O capital is unavailable",
        )

    now_ms = int(time.time() * 1000)
    request_payload = dict(payload or {})
    request_payload.setdefault("product", product)
    request_payload.setdefault("intent_type", "ENTRY")

    request = ExecutionRequest(
        uid=uid,
        account_id=account_id,
        strategy_id=str(strategy_id),
        generation_id=str(generation_id),
        signal_id=str(signal_id),
        exchange=str(exchange),
        symbol=str(symbol),
        side="BUY",
        quantity=qty,
        tag=str(tag or strategy_id)[:20],
        exposure_effect=ExposureEffect.INCREASE_EXPOSURE,
        order_type=str(order_type),
        price=limit,
        capital_required=required,
        available_capital=available,
        payload=request_payload,
    )
    approval = RiskApproval(
        approval_id=f"{strategy_id}-{now_ms}",
        uid=uid,
        account_id=account_id,
        symbol=str(symbol),
        side="BUY",
        quantity=qty,
        generation_id=str(generation_id),
        approved=True,
        reason=str(reason),
        timestamp_ms=now_ms,
        available_capital=available,
        capital_required=required,
        strategy_id=str(strategy_id),
        signal_id=str(signal_id),
    )
    return await CanonicalExecutionService().submit_order(
        request,
        broker_client=client,
        risk_approval=approval,
    )
