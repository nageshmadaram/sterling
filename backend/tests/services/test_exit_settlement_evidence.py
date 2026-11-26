"""Contract tests for settlement of an acknowledged strategy reduction."""
import pytest

from app.services import canonical_fill_reconciliation as fills


_MISSING = object()


def snapshot(status, quantity=_MISSING, price=100, **fields):
    row = {"status": status, "average_price": price, "order_id": "exit-17", **fields}
    if quantity is not _MISSING:
        row["filled_quantity"] = quantity
    return row


def trade(identity="trade-1", quantity=10, price=100, order_id="exit-17"):
    return {"trade_id": identity, "order_id": order_id, "quantity": quantity, "average_price": price}


class Broker:
    _is_paper = False

    def __init__(self, row, trades=(), after_cancel=None):
        self.row = row
        self.trades = list(trades)
        self.after_cancel = after_cancel
        self.cancels = 0

    async def get_order_history(self, order_id):
        assert order_id == "exit-17"
        return [self.row]

    async def get_order_trades(self, order_id):
        assert order_id == "exit-17"
        return self.trades

    async def cancel_order(self, order_id):
        assert order_id == "exit-17"
        assert self.after_cancel is not None
        self.cancels += 1
        self.row = self.after_cancel


async def resolve(client, *, cancel_unfilled=False, expected=10, reference=500):
    return await fills.resolve_acknowledged_order(
        client=client,
        order_id="exit-17",
        expected_quantity=expected,
        reference_price=reference,
        timeout_s=0,
        cancel_unfilled=cancel_unfilled,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("row", "trades", "settled_qty"),
    [
        (snapshot("COMPLETE", 10), [], 10),
        (snapshot("COMPLETE", "10.0"), [], 10),
        (snapshot("CANCELLED", 4), [], 4),
        (snapshot("CANCELLED", 0, 0), [], 0),
        (snapshot("CANCELLED", 0, 100), [], None),
        (snapshot("CANCELLED", 0, float("nan")), [], None),
        (snapshot("REJECTED", 0, 0), [], 0),
        (snapshot("EXPIRED", 0, 0), [], 0),
        (snapshot("COMPLETE", 4), [], None),
        (snapshot("OPEN", 4), [], None),
        (snapshot("COMPLETE"), [], None),
        (snapshot("COMPLETE", 0), [], None),
        (snapshot("COMPLETE", 0, 0), [], None),
        (snapshot("COMPLETE", 11), [], None),
        (snapshot("OPEN", 11), [], None),
        (snapshot("OPEN", 10), [], None),
        (snapshot("CANCELLED", 11), [], None),
        (snapshot("REJECTED", 4), [], None),
        (snapshot("COMPLETE", 10.9), [], None),
        (snapshot("COMPLETE", "10.00000000000000001"), [], None),
        (snapshot("COMPLETE", float("inf")), [], None),
        (snapshot("CANCELLED", False, 0), [], None),
        (snapshot("CANCELLED", -1, 0), [], None),
        (snapshot("CANCELLED", price=0), [], None),
        (snapshot("COMPLETE", 10, 0), [], None),
        (snapshot("COMPLETE", 10, None), [], None),
        (snapshot("COMPLETE", 10, float("inf")), [], None),
        (snapshot("COMPLETE", 10, float("nan")), [], None),
        (snapshot("COMPLETE", 10, True), [], None),
        (dict(snapshot("COMPLETE", 10), quantity=11), [], None),
        (dict(snapshot("COMPLETE", 10), order_id="different-order"), [], None),
        (snapshot("COMPLETE", 5), [trade(quantity=5)] * 2, None),
        (snapshot("COMPLETE", 10), [trade()] * 2, 10),
        (snapshot("COMPLETE", 10), [trade()], 10),
        (snapshot("COMPLETE", 10), [trade("a", 4, 97), trade("b", 6, 102)], 10),
        (snapshot("COMPLETE", 10), [trade("a", 5), trade("a", 5, 101)], None),
        (snapshot("COMPLETE", 10), [trade(identity=None)], None),
        (snapshot("COMPLETE", 10), [trade(order_id="different-order")], None),
        (snapshot("COMPLETE", 10), [trade(quantity=11)], None),
        (snapshot("COMPLETE", 10), [trade(quantity=9)], None),
        (snapshot("COMPLETE", 10), [trade(price=125)], None),
        (snapshot("COMPLETE", 10, None), [trade()], 10),
        (snapshot("COMPLETE", 10, 0), [trade()], 10),
        (snapshot("COMPLETE", 10, float("inf")), [trade()], None),
        (snapshot("CANCELLED", 0, 0), [trade(quantity=4)], None),
    ],
)
async def test_live_like_exit_evidence(row, trades, settled_qty):
    resolution = await resolve(Broker(row, trades))
    assert resolution.order_id == "exit-17"
    assert resolution.settled is (settled_qty is not None)
    if settled_qty is not None:
        assert resolution.filled_quantity == settled_qty
        assert resolution.average_price == (100 if settled_qty else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("after_cancel", "settled", "quantity"),
    [
        (snapshot("CANCELLED", 4), True, 4),
        (snapshot("COMPLETE", 10), True, 10),
        (snapshot("CANCELLED", 0, 0), False, 4),
        (snapshot("CANCELLED", 3), False, 4),
        (snapshot("CANCELLED", price=0), False, 4),
        (snapshot("COMPLETE", 10, 0), False, 4),
        (snapshot("COMPLETE", 10, 40), False, 4),
        (snapshot("COMPLETE", 10, 39), False, 4),
        (snapshot("CANCELLED", 4, 101), False, 4),
    ],
)
async def test_post_cancel_settlement(after_cancel, settled, quantity, monkeypatch):
    async def cancel(client, order_id):
        await client.cancel_order(order_id)
        return True

    monkeypatch.setattr(fills, "_cancel_remaining", cancel)
    client = Broker(snapshot("OPEN", 4), after_cancel=after_cancel)
    resolution = await resolve(client, cancel_unfilled=True)
    assert client.cancels == 1
    assert resolution.settled is settled
    assert resolution.filled_quantity == quantity


@pytest.mark.asyncio
async def test_malformed_terminal_evidence_is_not_a_cancellation_target(monkeypatch):
    async def cancel(*_args):
        pytest.fail("terminal broker status must be reconciled without another cancel")

    monkeypatch.setattr(fills, "_cancel_remaining", cancel)
    resolution = await resolve(Broker(snapshot("CANCELLED", price=0)), cancel_unfilled=True)
    assert not resolution.settled


@pytest.mark.asyncio
async def test_simulation_with_postbacks_requires_broker_evidence():
    client = Broker(snapshot("COMPLETE", price=100))
    client._is_paper = True
    client._is_simulated = True
    assert not (await resolve(client)).settled


@pytest.mark.asyncio
async def test_instant_paper_preserves_explicit_simulated_fill():
    class Paper:
        _is_paper = True

    resolution = await resolve(Paper(), reference=123.50)
    assert resolution.settled
    assert resolution.filled_quantity == 10
    assert resolution.average_price == 123.50


@pytest.mark.asyncio
@pytest.mark.parametrize("expected", [True, 10.9, "10.00000000000000001"])
async def test_invalid_expected_quantity_is_refused(expected):
    with pytest.raises(ValueError, match="expected_quantity_must_be_positive"):
        await resolve(Broker(snapshot("COMPLETE", 10)), expected=expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("row,trades,reason", [
    (snapshot("COMPLETE", 10, filled_qty=9), [], "conflicting_cumulative_fill_fields"),
    (snapshot("COMPLETE", 10, filled_qty=True), [], "conflicting_cumulative_fill_fields"),
    (snapshot("COMPLETE", 10, average_price_filled=101), [], "conflicting_order_price_fields"),
    (snapshot("COMPLETE", 10), [dict(trade(), price=101)], "conflicting_trade_price_fields"),
    (snapshot("OPEN", 0, 100), [], "zero_fill_has_execution_price"),
    (snapshot("OPEN", 4, filled_qty=5), [], "conflicting_cumulative_fill_fields"),
])
async def test_contradictory_aliases_and_zero_fill_price_fail_closed(row, trades, reason, monkeypatch):
    async def cancel(*_args):
        pytest.fail("contradictory evidence cannot authorize cancellation")

    monkeypatch.setattr(fills, "_cancel_remaining", cancel)
    resolution = await resolve(Broker(row, trades), cancel_unfilled=True)
    assert not resolution.settled
    assert resolution.filled_quantity == 0
    assert resolution.reason == reason


@pytest.mark.asyncio
async def test_consistent_legacy_aliases_are_accepted():
    row = snapshot("COMPLETE", 10, filled_qty="10.0", average_price_filled="100")
    result = await resolve(Broker(row, [dict(trade(), price=100)]))
    assert result.settled and result.filled_quantity == 10
