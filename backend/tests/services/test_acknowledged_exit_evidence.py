"""Validate the acknowledged exit boundary with broker-shaped fixtures."""
from __future__ import annotations

import pytest

from app.services.canonical_fill_reconciliation import resolve_acknowledged_order


class Broker:
    _is_paper = False

    def __init__(self, evidence, trades=(), *, after_cancel=None):
        self.evidence = evidence
        self.trades = list(trades)
        self.after_cancel = after_cancel
        self.cancelled = 0

    async def get_order_history(self, order_id):
        assert order_id == "EXIT-1"
        return [self.evidence]

    async def get_order_trades(self, order_id):
        assert order_id == "EXIT-1"
        return self.trades

    async def cancel_order(self, order_id):
        assert order_id == "EXIT-1"
        self.cancelled += 1
        self.evidence = self.after_cancel


def history(status, quantity, price):
    evidence = {"order_id": "EXIT-1", "status": status, "average_price": price}
    if quantity is not None:
        evidence["filled_quantity"] = quantity
    return evidence


def trade(identity, quantity=5, price=100, order_id="EXIT-1"):
    return {"trade_id": identity, "order_id": order_id, "quantity": quantity, "price": price}


async def resolve(client, *, cancel=False, quantity=10, reference_price=100):
    return await resolve_acknowledged_order(
        client=client,
        order_id="EXIT-1",
        expected_quantity=quantity,
        reference_price=reference_price,
        timeout_s=0,
        cancel_unfilled=cancel,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "quantity", "price", "trades", "settled"),
    [
        ("COMPLETE", 10, 100, [], True),
        ("COMPLETE", 10, 100, [trade("T1", 10)], True),
        ("COMPLETE", 10, 100, [trade("T1"), trade("T1"), trade("T2")], True),
        ("CANCELLED", 4, 100, [], True),
        ("CANCELLED", 0, 0, [], True),
        ("CANCELLED", 0, None, [], True),
        ("REJECTED", 0, 0, [], True),
        ("REJECTED", 4, 100, [], False),
        ("COMPLETE", 4, 100, [], False),
        ("OPEN", 4, 100, [], False),
        ("OPEN", 10, 100, [], False),
        ("COMPLETE", None, 100, [], False),
        ("COMPLETE", None, 100, [trade("T1", 10)], False),
        ("COMPLETE", 0, 100, [], False),
        ("COMPLETE", 0, 0, [], False),
        ("COMPLETE", 11, 100, [], False),
        ("OPEN", 11, 100, [], False),
        ("COMPLETE", 10.9, 100, [], False),
        ("COMPLETE", 10, 0, [], False),
        ("COMPLETE", 10, None, [], False),
        ("COMPLETE", 10, float("inf"), [], False),
        ("COMPLETE", 10, True, [], False),
        ("CANCELLED", None, 0, [], False),
        ("COMPLETE", 5, 100, [trade("T1"), trade("T1")], False),
        ("COMPLETE", 10, 100, [trade("T1"), trade("T1", price=101)], False),
        ("COMPLETE", 10, 100, [trade(None, 10)], False),
        ("COMPLETE", 10, 100, [trade("T1", 10, order_id="OTHER")], False),
        ("COMPLETE", 10, 100, [trade("T1", 10, price=110)], False),
        ("COMPLETE", 10, 100, [trade("T1")], False),
    ],
)
async def test_exit_evidence(status, quantity, price, trades, settled):
    result = await resolve(Broker(history(status, quantity, price), trades))
    assert result.order_id == "EXIT-1"
    assert result.settled is settled
    if settled:
        assert result.filled_quantity == quantity
        assert result.average_price == (price or 0)
    else:
        assert result.reason


@pytest.mark.asyncio
async def test_valid_partial_cancellation_after_one_attempt():
    broker = Broker(history("OPEN", 4, 100), after_cancel=history("CANCELLED", 6, 101))
    result = await resolve(broker, cancel=True)
    assert broker.cancelled == 1
    assert result.settled and result.terminal
    assert (result.filled_quantity, result.average_price) == (6, 101)


@pytest.mark.asyncio
@pytest.mark.parametrize(("quantity", "price"), [(None, 0), (0, 0), (4, 99), (5, 75)])
async def test_post_cancel_missing_or_regressive_evidence_remains_unresolved(quantity, price):
    # An increase from 4 × 100 to 5 × 75 has negative incremental fill value.
    broker = Broker(history("OPEN", 4, 100), after_cancel=history("CANCELLED", quantity, price))
    result = await resolve(broker, cancel=True)
    assert broker.cancelled == 1
    assert not result.settled
    assert result.order_id == "EXIT-1"


@pytest.mark.asyncio
async def test_mismatched_order_history_stays_unresolved():
    evidence = history("COMPLETE", 10, 100)
    evidence["order_id"] = "OTHER"
    assert not (await resolve(Broker(evidence))).settled


@pytest.mark.asyncio
async def test_explicit_instant_paper_contract():
    class Paper:
        _is_paper = True

    result = await resolve(Paper())
    assert result.settled and (result.filled_quantity, result.average_price) == (10, 100)
    with pytest.raises(ValueError, match="expected_quantity_must_be_positive"):
        await resolve(Paper(), quantity=10.5)
    with pytest.raises(ValueError, match="reference_price_must_be_positive_finite"):
        await resolve(Paper(), reference_price=float("nan"))


@pytest.mark.asyncio
async def test_simulation_uses_broker_evidence_instead_of_instant_paper():
    class Simulation(Broker):
        _is_paper = True
        _is_simulated = True

    assert not (await resolve(Simulation(history("COMPLETE", None, 100)))).settled
