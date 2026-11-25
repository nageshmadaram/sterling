from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import intraday_canonical_entry as bridge
from app.services import canonical_strategy_entry as canonical
from app.services.execution_service import ExecutionResult


@pytest.mark.asyncio
async def test_missing_authenticated_account_identity_fails_closed():
    client = SimpleNamespace(_is_paper=False)

    result = await bridge.submit_entry(
        client=client, uid="u1", signal_id="sig-1", sub_strategy="pivot_break",
        exchange="NFO", symbol="NIFTYOPT", quantity=75, limit_price=100.0,
    )

    assert result.success is False
    assert result.status == "REJECTED"
    assert "account identity" in result.error.lower()


@pytest.mark.asyncio
async def test_sessionless_paper_uses_adapter_simulated_equity_balance(monkeypatch):
    client = SimpleNamespace(
        _is_paper=True,
        _account_id="paper-acct",
    )

    async def no_live_capital(_client):
        return 0.0

    async def balances():
        return [
            SimpleNamespace(
                asset="INR (equity)",
                available=500_000.0,
                locked=0.0,
                total=500_000.0,
            )
        ]

    client.get_balances = balances
    captured = {}

    async def submit(self, request, broker_client=None, risk_approval=None, **_kwargs):
        captured["approval"] = risk_approval
        return ExecutionResult(success=True, status="ACKNOWLEDGED", order_id="PAPER-1")

    monkeypatch.setattr(
        "app.services.kite_engine.service.available_fo_capital", no_live_capital
    )
    monkeypatch.setattr(canonical.CanonicalExecutionService, "submit_order", submit)

    result = await bridge.submit_entry(
        client=client, uid="u1", signal_id="sig-paper",
        sub_strategy="pivot_break", exchange="NFO", symbol="NIFTYOPT",
        quantity=75, limit_price=100.0,
    )

    assert result.success is True
    assert captured["approval"].available_capital == 500_000.0


@pytest.mark.asyncio
async def test_live_transport_never_falls_back_to_simulated_balance(monkeypatch):
    client = SimpleNamespace(
        _is_paper=False,
        _account_id="live-acct",
    )

    async def no_live_capital(_client):
        return 0.0

    async def balances():
        raise AssertionError("live capital must not fall back to paper balances")

    client.get_balances = balances
    monkeypatch.setattr(
        "app.services.kite_engine.service.available_fo_capital", no_live_capital
    )

    result = await bridge.submit_entry(
        client=client, uid="u1", signal_id="sig-live",
        sub_strategy="pivot_break", exchange="NFO", symbol="NIFTYOPT",
        quantity=75, limit_price=100.0,
    )

    assert result.success is False
    assert "capital" in result.error.lower()


@pytest.mark.asyncio
async def test_missing_fresh_broker_capital_fails_closed(monkeypatch):
    client = SimpleNamespace(_is_paper=False, _account_id="acct-1")

    async def no_capital(_client):
        return 0.0

    monkeypatch.setattr(
        "app.services.kite_engine.service.available_fo_capital", no_capital
    )

    result = await bridge.submit_entry(
        client=client, uid="u1", signal_id="sig-1", sub_strategy="pivot_break",
        exchange="NFO", symbol="NIFTYOPT", quantity=75, limit_price=100.0,
    )

    assert result.success is False
    assert result.status == "REJECTED"
    assert "capital" in result.error.lower()


@pytest.mark.asyncio
async def test_request_and_risk_proof_are_bound_to_same_intraday_intent(monkeypatch):
    client = SimpleNamespace(_is_paper=False, _account_id="acct-1")
    captured = {}

    async def capital(_client):
        return 500_000.0

    async def submit(self, request, broker_client=None, risk_approval=None, **_kwargs):
        captured["request"] = request
        captured["client"] = broker_client
        captured["approval"] = risk_approval
        return ExecutionResult(success=True, status="ACKNOWLEDGED", order_id="OID-1")

    monkeypatch.setattr(
        "app.services.kite_engine.service.available_fo_capital", capital
    )
    monkeypatch.setattr(canonical.CanonicalExecutionService, "submit_order", submit)

    result = await bridge.submit_entry(
        client=client, uid="u1", signal_id="sig-1", sub_strategy="pivot_break",
        exchange="NFO", symbol="NIFTYOPT", quantity=75, limit_price=100.0,
    )

    assert result.success is True
    request = captured["request"]
    approval = captured["approval"]
    assert captured["client"] is client
    assert request.account_id == approval.account_id == "acct-1"
    assert request.strategy_id == approval.strategy_id == "intraday"
    assert request.signal_id == approval.signal_id == "sig-1"
    assert request.generation_id == approval.generation_id == "A400.1:pivot_break"
    assert request.quantity == approval.quantity == 75
    assert request.side == approval.side == "BUY"
    assert request.price == 100.0
    assert request.payload["product"] == "MIS"
    assert request.payload["sub_strategy"] == "pivot_break"
    assert request.capital_required == approval.capital_required == 7_500.0
    assert approval.available_capital == 500_000.0


@pytest.mark.asyncio
@pytest.mark.parametrize("changes", [
    {"quantity": True}, {"quantity": 2.5},
    {"quantity": "1.00000000000000001"}, {"quantity": 0},
    {"quantity": -1}, {"quantity": 2**63},
    {"limit_price": True}, {"limit_price": 0}, {"limit_price": -1},
    {"limit_price": float("nan")}, {"limit_price": float("inf")},
    {"limit_price": 1e308}, {"limit_price": "bad"},
])
async def test_intraday_rejects_invalid_intent_before_capital_or_submission(monkeypatch, changes):
    from unittest.mock import AsyncMock

    capital = AsyncMock(return_value=500000.0)
    send = AsyncMock(return_value=ExecutionResult(True, "ACKNOWLEDGED"))
    monkeypatch.setattr(canonical, "available_entry_capital", capital)
    monkeypatch.setattr(canonical.CanonicalExecutionService, "submit_order", send)
    params = dict(client=SimpleNamespace(_account_id="acct"), uid="u1", signal_id="sig",
                  sub_strategy="pivot_break", exchange="NFO", symbol="NIFTYOPT",
                  quantity=75, limit_price=100.0)
    result = await bridge.submit_entry(**{**params, **changes})
    assert not result.success and result.status == "REJECTED"
    capital.assert_not_awaited()
    send.assert_not_awaited()
