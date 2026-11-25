from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from app.services import db, live_minimum_gate, shared_risk
from app.services.kite_engine import order_journal as journal


@pytest.fixture(autouse=True)
def disposable_db(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "projection-test.db"))
    monkeypatch.setattr(db, "_available", False)
    assert db.init()


def reserve(signal_id, *, uid="owner", account_id="account", capital=60):
    return journal.reserve(
        uid=uid,
        account_id=account_id,
        strategy_id="intraday",
        generation_id="v1",
        signal_id=signal_id,
        exchange="NFO",
        symbol="OPT",
        side="BUY",
        quantity=10,
        capital_required=capital,
        available_capital=100,
    )


def observe(intent, status, quantity):
    return journal.observe_order(
        intent.intent_key,
        status=status,
        order_id="broker-1",
        filled_quantity=quantity,
        average_price=6 if quantity else 0,
    ).intent


@pytest.mark.parametrize("status, quantity", [("COMPLETE", 10), ("CANCELLED", 4)])
def test_terminal_fill_holds_account_capital_until_latest_projection_ack(status, quantity):
    order = reserve("first")
    assert journal.claim_submission(order.intent_key)
    earlier = observe(order, "OPEN", 2)
    terminal = observe(order, status, quantity)
    assert terminal.projection_pending
    assert not journal.mark_projected(order.intent_key, earlier.projection_version)

    def competing_worker(number):
        with pytest.raises(ValueError, match="insufficient_unreserved_capital"):
            reserve(f"competing-{number}", uid="another-owner")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(competing_worker, range(8)))

    assert reserve("other-account", account_id="separate-account")
    assert journal.mark_projected(order.intent_key, terminal.projection_version)
    assert reserve("next")


def test_cancellation_without_fills_releases_capital():
    order = reserve("first")
    assert journal.claim_submission(order.intent_key)
    terminal = observe(order, "CANCELLED", 0)
    assert terminal.projection_pending
    assert reserve("next")


def test_shared_allocation_counts_fill_across_projection_handoff(monkeypatch):
    order = reserve("first")
    assert journal.claim_submission(order.intent_key)
    terminal = observe(order, "COMPLETE", 10)

    cfg = shared_risk.SharedRiskConfig(
        enabled=True, strategies=["supertrend"], allocation_inr=100
    )
    shared_risk.save_config("owner", cfg)
    request = SimpleNamespace(
        uid="owner",
        account_id="account",
        strategy_id="supertrend",
        symbol="OTHER",
        price=6,
        quantity=10,
    )
    monkeypatch.setattr(live_minimum_gate, "_is_replay_of_placed_intent", lambda _: False)
    monkeypatch.setattr(live_minimum_gate, "open_gross_exposure", lambda gross: gross)

    def inventory_snapshot(_):
        # This reader captures pre-projection gross while projection and its
        # exact-version acknowledgement complete before the guard continues.
        assert journal.mark_projected(order.intent_key, terminal.projection_version)
        return 0.0

    monkeypatch.setattr(live_minimum_gate, "_read_inventory", inventory_snapshot)
    assert shared_risk.entry_refusal(request, 60) == "Shared allocation cap exceeded"

    monkeypatch.setattr(live_minimum_gate, "_read_inventory", lambda _: 60.0)
    assert shared_risk.entry_refusal(request, 60) == "Shared allocation cap exceeded"
