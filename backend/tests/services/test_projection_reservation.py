"""Capital remains reserved while terminal execution awaits inventory projection."""
from types import SimpleNamespace

import pytest

from app.services import db, live_minimum_gate, shared_risk
from app.services.kite_engine import order_journal as journal


@pytest.fixture
def owner():
    uid = "arc-pending-projection"
    db.init()
    journal.clear_for_tests(uid)
    try:
        yield uid
    finally:
        journal.clear_for_tests(uid)


def reserve(uid, signal, account="arc-projection-account"):
    return journal.reserve(
        uid=uid, account_id=account, strategy_id="gamma_move", generation_id="g1",
        signal_id=signal, exchange="NFO", symbol="OPT", side="BUY", quantity=10,
        capital_required=60, available_capital=100, payload={},
    )


@pytest.mark.parametrize(("status", "quantity"), [("COMPLETE", 10), ("CANCELLED", 4)])
def test_terminal_fill_holds_funding_and_allocation_until_projection(owner, status, quantity, monkeypatch):
    existing = reserve(owner, "first")
    assert journal.claim_submission(existing.intent_key)
    partial = journal.observe_order(
        existing.intent_key, status="OPEN", order_id="order-arc-projection", filled_quantity=2,
        average_price=6,
    )
    terminal = journal.observe_order(
        existing.intent_key, status=status, order_id="order-arc-projection",
        filled_quantity=quantity, average_price=6,
    )
    assert terminal.accepted and terminal.intent.projection_pending
    assert not journal.mark_projected(existing.intent_key, partial.intent.projection_version)
    with pytest.raises(ValueError, match="insufficient_unreserved_capital"):
        reserve(owner, "next")
    assert reserve(owner, "elsewhere", account="different-account").intent_key

    request = SimpleNamespace(
        uid=owner, account_id=existing.account_id, strategy_id="gamma_move", price=6,
        quantity=10, symbol="OPT",
    )
    cfg = shared_risk.SharedRiskConfig(enabled=True, strategies=["gamma_unwind"], allocation_inr=100)
    monkeypatch.setattr(shared_risk, "selected", lambda *_: cfg)
    monkeypatch.setattr(live_minimum_gate, "_is_replay_of_placed_intent", lambda _: False)
    inventory = []
    monkeypatch.setattr(live_minimum_gate, "_read_inventory", lambda _: inventory)
    assert shared_risk.entry_refusal(request, 60) == "Shared allocation cap exceeded"

    inventory.append({"net_quantity": quantity, "average_cost": 6})
    assert journal.mark_projected(existing.intent_key, terminal.intent.projection_version)
    expected = "Shared allocation cap exceeded" if quantity == 10 else None
    assert shared_risk.entry_refusal(request, 60) == expected
    assert reserve(owner, "next").intent_key


def test_cancelled_order_without_fill_releases_funding(owner):
    existing = reserve(owner, "first")
    assert journal.claim_submission(existing.intent_key)
    terminal = journal.observe_order(
        existing.intent_key, status="CANCELLED", order_id="order-arc-projection",
        filled_quantity=0, average_price=0,
    )
    assert terminal.accepted
    assert reserve(owner, "next").intent_key
