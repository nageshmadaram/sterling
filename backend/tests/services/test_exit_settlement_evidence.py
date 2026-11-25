from __future__ import annotations

import pytest

from app.services.canonical_fill_reconciliation import resolve_acknowledged_order


class Broker:
    _is_paper = False

    def __init__(self, snapshot, trades=(), *, after_cancel=None):
        self.snapshot = snapshot
        self.trades = list(trades)
        self.after_cancel = after_cancel
        self.cancel_calls = []

    async def get_order_history(self, order_id):
        assert order_id == "exit-1"
        return [self.snapshot]

    async def get_order_trades(self, order_id):
        assert order_id == "exit-1"
        return self.trades

    async def cancel_order(self, order_id):
        self.cancel_calls.append(order_id)
        self.snapshot = self.after_cancel
        return {"order_id": order_id}


def history(status, quantity, price):
    row = {"order_id": "exit-1", "status": status, "average_price": price}
    if quantity is not None:
        row["filled_quantity"] = quantity
    return row


def trade(execution_id, quantity, price, *, order_id="exit-1"):
    return {
        "order_id": order_id,
        "trade_id": execution_id,
        "quantity": quantity,
        "average_price": price,
    }


async def resolve(client, *, expected=10, cancel=False, price=100):
    return await resolve_acknowledged_order(
        client=client,
        order_id="exit-1",
        expected_quantity=expected,
        reference_price=price,
        timeout_s=0,
        cancel_unfilled=cancel,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status, quantity, price, trades, settled",
    [
        ("COMPLETE", 10, 100, [], True),
        ("CANCELLED", 4, 100, [], True),
        ("CANCELLED", 0, 0, [], True),
        ("COMPLETE", 4, 100, [], False),
        ("OPEN", 4, 100, [], False),
        ("COMPLETE", None, 100, [], False),
        ("COMPLETE", 0, 100, [], False),
        ("COMPLETE", 0, 0, [], False),
        ("COMPLETE", 11, 100, [], False),
        ("OPEN", 11, 100, [], False),
        ("COMPLETE", 10.9, 100, [], False),
        ("COMPLETE", 10, 0, [], False),
        ("CANCELLED", None, 0, [], False),
        ("COMPLETE", 5, 100, [trade("t1", 5, 100)] * 2, False),
        ("COMPLETE", 10, 100, [trade("t1", 10, 100)], True),
        ("COMPLETE", 10, None, [], False),
        ("COMPLETE", 10, float("inf"), [], False),
        ("COMPLETE", True, 100, [], False),
        ("COMPLETE", 10, 100, [trade("", 10, 100)], False),
        ("COMPLETE", 10, 100, [trade("t1", 10, 100, order_id="different")], False),
        ("COMPLETE", 10, 100, [trade("t1", 5, 99), trade("t2", 5, 101)], True),
        ("COMPLETE", 10, 100, [trade("t1", 10, 101)], False),
        ("COMPLETE", 10, 100, [trade("t1", 10, 0)], False),
        ("COMPLETE", 10, 100, [trade("t1", 9, 100)], False),
        ("OPEN", 10, 100, [], False),
        ("REJECTED", 1, 100, [], False),
    ],
)
async def test_terminal_settlement_requires_consistent_evidence(
    status, quantity, price, trades, settled
):
    result = await resolve(Broker(history(status, quantity, price), trades))
    assert result.order_id == "exit-1"
    assert result.settled is settled
    if settled:
        assert result.filled_quantity == quantity
        assert result.average_price == price


@pytest.mark.asyncio
async def test_wrong_order_history_remains_unresolved():
    row = {**history("COMPLETE", 10, 100), "order_id": "different"}
    assert not (await resolve(Broker(row))).settled


@pytest.mark.asyncio
@pytest.mark.parametrize("cancelled_quantity, settled", [(None, False), (2, False), (6, True)])
async def test_cancel_reconciliation_preserves_fills_and_does_not_infer_missing_quantity(
    cancelled_quantity, settled
):
    client = Broker(
        history("OPEN", 4, 99),
        after_cancel=history("CANCELLED", cancelled_quantity, 100),
    )
    result = await resolve(client, cancel=True)
    assert client.cancel_calls == ["exit-1"]
    assert result.order_id == "exit-1"
    assert result.settled is settled
    if settled:
        assert result.filled_quantity == cancelled_quantity


@pytest.mark.asyncio
async def test_instant_paper_retains_simulated_fill_contract():
    client = type("Paper", (), {"_is_paper": True})()
    result = await resolve(client)
    assert result.settled and result.filled_quantity == 10 and result.average_price == 100


@pytest.mark.asyncio
async def test_simulation_uses_confirmed_execution_evidence():
    client = Broker(history("COMPLETE", 10, 100), [trade("t1", 10, 100)])
    client._is_paper = True
    client._is_simulated = True
    result = await resolve(client, price=200)
    assert result.settled and result.average_price == 100


@pytest.mark.asyncio
@pytest.mark.parametrize("expected", [True, 10.1, float("inf")])
async def test_invalid_expected_quantity_is_rejected(expected):
    client = Broker(history("COMPLETE", 10, 100))
    with pytest.raises(ValueError, match="expected_quantity_must_be_positive"):
        await resolve(client, expected=expected)
