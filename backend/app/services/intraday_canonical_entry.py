"""Canonical entry bridge for the Intraday Pack.

Only exposure-increasing BUYs cross this module. Exits, scale-outs and protective
mutations remain in ``intraday_runner`` so an admission halt can never strand an
open position.

The bridge binds the strategy generation, signal identity, authenticated account,
quantity, price and fresh broker capital into the canonical risk proof. It does
not decide whether the signal is valid; ``intraday_runner.arm`` has already run
the strategy/session/liquidity/sizing gates before calling here.
"""
from __future__ import annotations

from typing import Any

from app.engines.intraday import CONTRACT_VERSION, STRATEGY_ID
from app.services.execution_service import ExecutionResult


async def _available_entry_capital(client: Any) -> float:
    """Share the canonical transport-specific capital evidence contract."""
    from app.services.canonical_strategy_entry import available_entry_capital

    return await available_entry_capital(client)


async def submit_entry(
    *,
    client: Any,
    uid: str,
    signal_id: str,
    sub_strategy: str,
    exchange: str,
    symbol: str,
    quantity: int,
    limit_price: float,
) -> ExecutionResult:
    """Submit one long-option Intraday entry through the canonical authority."""
    from app.services.canonical_strategy_entry import submit_entry as canonical_submit

    return await canonical_submit(
        client=client,
        uid=uid,
        strategy_id=STRATEGY_ID,
        generation_id=f"{CONTRACT_VERSION}:{str(sub_strategy or 'unknown')}",
        signal_id=signal_id,
        exchange=exchange,
        symbol=symbol,
        quantity=quantity,
        capital_price=limit_price,
        order_type="limit_order",
        limit_price=limit_price,
        product="MIS",
        reason="Intraday strategy, session, liquidity, sizing and account safety gates passed",
        payload={"product": "MIS", "sub_strategy": str(sub_strategy or "")},
    )
