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


def reserve_timestamped(signal, now_ms, *, amount=60, available=100):
    return journal.reserve(
        uid="owner", account_id="physical-account", strategy_id="sterling-kite",
        generation_id="g1", signal_id=signal, exchange="NFO", symbol="OPT",
        side="BUY", quantity=10, capital_required=amount,
        available_capital=available, capital_evidence_ms=now_ms,
    )


@pytest.mark.parametrize("elapsed", [60_001, -1])
def test_claim_refuses_expired_or_future_capital_evidence(monkeypatch, elapsed):
    clock = [1_800_000_000_000]
    monkeypatch.setattr(journal.time, "time", lambda: clock[0] / 1000)
    first = reserve_timestamped("first", clock[0])
    clock[0] += elapsed
    assert not journal.claim_submission(first.intent_key)
    persisted = journal.get(first.intent_key)
    assert persisted.state == "RESERVED"
    assert persisted.capital_required == 60


def test_fresh_claim_succeeds_exactly_once(monkeypatch):
    clock = [1_800_000_000_000]
    monkeypatch.setattr(journal.time, "time", lambda: clock[0] / 1000)
    first = reserve_timestamped("first", clock[0])
    clock[0] += 1_000
    assert journal.claim_submission(first.intent_key)
    assert not journal.claim_submission(first.intent_key)


def test_claim_rechecks_older_snapshot_against_newer_reservation(monkeypatch):
    clock = [1_800_000_000_000]
    monkeypatch.setattr(journal.time, "time", lambda: clock[0] / 1000)
    first = reserve_timestamped("first", clock[0], amount=60, available=100)
    clock[0] += 1_000
    second = reserve_timestamped("second", clock[0], amount=60, available=200)
    assert not journal.claim_submission(first.intent_key)
    assert journal.get(first.intent_key).state == "RESERVED"
    assert journal.claim_submission(second.intent_key)


def test_claim_includes_fill_projected_after_original_snapshot(monkeypatch):
    clock = [1_800_000_000_000]
    monkeypatch.setattr(journal.time, "time", lambda: clock[0] / 1000)
    first = reserve_timestamped("first", clock[0], amount=60, available=100)
    clock[0] += 1_000
    second = reserve_timestamped("second", clock[0], amount=60, available=200)
    assert journal.claim_submission(second.intent_key)
    terminal = journal.observe_order(
        second.intent_key, status="COMPLETE", order_id="second-order",
        filled_quantity=10, average_price=6,
    )
    assert terminal.accepted
    assert journal.mark_projected(second.intent_key, terminal.intent.projection_version)
    assert not journal.claim_submission(first.intent_key)
    assert journal.get(first.intent_key).state == "RESERVED"
