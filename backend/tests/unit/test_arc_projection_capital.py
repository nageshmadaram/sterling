from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services import db
from app.services.kite_engine import order_journal as journal


@pytest.fixture(autouse=True)
def disposable_journal(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "arc-capital.db"))
    monkeypatch.setattr(db, "_available", False)
    assert db.init()


def reserve(signal, *, uid="owner", account="physical-account", amount=60):
    return journal.reserve(
        uid=uid, account_id=account, strategy_id="sterling-kite", generation_id="g1",
        signal_id=signal, exchange="NFO", symbol="OPT", side="BUY", quantity=10,
        capital_required=amount, available_capital=100,
    )


@pytest.mark.parametrize(("status", "quantity"), [("COMPLETE", 10), ("CANCELLED", 4)])
def test_terminal_fills_hold_physical_capital_until_exact_projection_ack(status, quantity):
    first = reserve("first")
    assert journal.claim_submission(first.intent_key)
    earlier = journal.observe_order(
        first.intent_key, status="OPEN", order_id="known", filled_quantity=2, average_price=5,
    )
    terminal = journal.observe_order(
        first.intent_key, status=status, order_id="known", filled_quantity=quantity, average_price=5,
    )
    assert terminal.accepted and terminal.intent.projection_pending
    assert not journal.mark_projected(first.intent_key, earlier.intent.projection_version)

    def try_reserve(index):
        with pytest.raises(ValueError, match="insufficient_unreserved_capital"):
            reserve(f"blocked-{index}", uid="other-owner")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(try_reserve, range(8)))
    assert reserve("other-account", account="different-account")

    assert journal.mark_projected(first.intent_key, terminal.intent.projection_version)
    assert reserve("projected", uid="other-owner")


def test_terminal_explicit_zero_fill_releases_capital():
    first = reserve("first")
    assert journal.claim_submission(first.intent_key)
    terminal = journal.observe_order(
        first.intent_key, status="CANCELLED", order_id="known", filled_quantity=0, average_price=0,
    )
    assert terminal.accepted and terminal.intent.projection_pending
    assert reserve("next")
