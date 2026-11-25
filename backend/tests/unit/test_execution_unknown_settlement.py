"""A submit that provably never left the process is REJECTED, not UNKNOWN; an
UNKNOWN with no broker evidence settles from the day order book; a refused
reduction proof leaves no SUBMITTING row; a lost journal acknowledgement fences
the account instead of escaping."""
import asyncio
import time
from unittest.mock import AsyncMock

import httpx
import pytest

from app.services import db, live_safety
from app.services.execution_service import (
    CanonicalExecutionService,
    ExecutionRequest,
    ExposureEffect,
    RiskApproval,
)
from app.services.kite_engine import execution_lifecycle as life
from app.services.kite_engine import order_journal


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        "app.services.execution_service.snapback_live_gate_decision",
        lambda **kw: SimpleNamespace(allowed=True, protective=False, reasons=[]),
        raising=False,
    )
    monkeypatch.setattr("app.core.lane_registry.entry_transport_allowed", lambda _c: True)
    db_file = str(tmp_path / "unknown_settlement.db")
    monkeypatch.setattr(db, "_DB_PATH", db_file)
    monkeypatch.setattr(db, "_available", True)
    live_safety.reset_all_for_tests()
    db.init()
    from app.services.kite_engine import positions
    from app.services import gamma_move_positions
    positions._positions.clear()
    gamma_move_positions.reset()
    with db._conn() as conn:
        conn.execute("DELETE FROM execution_control")
        conn.execute("DELETE FROM kite_order_intents")
    db.set_recovery_state(recovery_state="CLEAN", reason_code="RECONCILIATION_CLEAN",
                          reason="test baseline", uid="u1", account_id="acc1")
    yield
    live_safety.reset_all_for_tests()


class Broker:
    _account_id = "acc1"

    def __init__(self, error=None, rows=None):
        self.error = error
        self.rows = rows
        self.sent = 0
        # Entries use an unspecified transport so the day-one envelope (which
        # has its own tests) does not decide; reductions must prove live
        # inventory, so a broker with rows is a live one.
        self._is_paper = False if rows is not None else None

    async def get_positions_raw(self):
        return {"net": list(self.rows or []), "day": []}

    async def place_order(self, **kwargs):
        self.sent += 1
        if self.error is not None:
            raise self.error
        return {"order_id": "ORD-1"}


def _entry(signal="sig-entry"):
    req = ExecutionRequest(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="gen1",
        signal_id=signal, exchange="NSE", symbol="INFY", side="BUY", quantity=5,
    )
    approval = RiskApproval(
        approval_id="ap-" + signal, uid="u1", account_id="acc1", strategy_id="sterling-kite",
        signal_id=signal, symbol="INFY", side="BUY", quantity=5, generation_id="gen1",
        available_capital=100000.0,
    )
    return req, approval


def _exit(signal="sig-exit", qty=10):
    return ExecutionRequest(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="gen1",
        signal_id=signal, exchange="NSE", symbol="SBIN", side="SELL", quantity=qty,
        exposure_effect=ExposureEffect.CLOSE_POSITION, payload={"product": "NRML"},
    )


def _intent(req):
    keys = [i for i in _all_intents() if i.signal_id == req.signal_id]
    assert len(keys) == 1
    return keys[0]


def _all_intents():
    out = []
    with db._conn() as conn:
        for row in conn.execute("SELECT intent_key FROM kite_order_intents").fetchall():
            out.append(order_journal.get(row["intent_key"]))
    return out


@pytest.mark.kite_features('default', 'u1')
@pytest.mark.asyncio
@pytest.mark.parametrize("error", [
    httpx.ConnectError("name resolution failed"),
    httpx.ConnectTimeout("connect timed out"),
    httpx.PoolTimeout("no free connection"),
])
async def test_pre_write_transport_failure_is_a_definitive_rejection(error):
    req, approval = _entry()
    res = await CanonicalExecutionService().submit_order(
        req, broker_client=Broker(error=error), risk_approval=approval)

    assert res.success is False and res.status == "REJECTED"
    assert _intent(req).state == "REJECTED"
    # Nothing was sent, so nothing needs reconciling and no later order is fenced.
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "CLEAN"


@pytest.mark.kite_features('default', 'u1')
@pytest.mark.asyncio
async def test_a_read_timeout_stays_unknown_and_fences_the_account():
    req, approval = _entry()
    res = await CanonicalExecutionService().submit_order(
        req, broker_client=Broker(error=httpx.ReadTimeout("no answer")), risk_approval=approval)

    assert res.status == "UNKNOWN"
    assert _intent(req).state == "UNKNOWN"
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.kite_features('default', 'u1')
@pytest.mark.asyncio
async def test_a_cancelled_send_is_recorded_as_uncertain_not_left_submitting():
    req, approval = _entry()
    with pytest.raises(asyncio.CancelledError):
        await CanonicalExecutionService().submit_order(
            req, broker_client=Broker(error=asyncio.CancelledError()), risk_approval=approval)

    assert _intent(req).state == "UNKNOWN"
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.asyncio
async def test_a_refused_reduction_proof_leaves_a_reserved_row_not_a_submitting_one():
    # The durable ledger still shows the holding but the broker holds nothing, so
    # the fresh-inventory proof refuses before any claim is taken.
    db.set_inventory(account_id="acc1", uid="u1", symbol="SBIN", net_quantity=10, exchange="NSE")
    broker = Broker(rows=[])
    res = await CanonicalExecutionService().submit_order(_exit(), broker_client=broker)

    assert res.success is False and res.status == "REJECTED"
    assert broker.sent == 0
    assert _intent(_exit()).state == "RESERVED"

    # With inventory visible, the same intent key goes through on the retry.
    broker.rows = [{"tradingsymbol": "SBIN", "exchange": "NSE", "product": "NRML", "quantity": 10}]
    again = await CanonicalExecutionService().submit_order(_exit(), broker_client=broker)
    assert again.success is True and again.order_id == "ORD-1"
    assert broker.sent == 1


@pytest.mark.kite_features('default', 'u1')
@pytest.mark.asyncio
async def test_a_lost_journal_acknowledgement_fences_the_account(monkeypatch):
    req, approval = _entry()

    def boom(*_a, **_k):
        raise RuntimeError("disk I/O error")

    monkeypatch.setattr(order_journal, "acknowledge", boom)
    broker = Broker()
    res = await CanonicalExecutionService().submit_order(
        req, broker_client=broker, risk_approval=approval)

    assert broker.sent == 1
    assert res.success is False and res.status == "UNKNOWN"
    assert res.order_id == "ORD-1"
    assert _intent(req).state == "UNKNOWN"
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


# -- recover(): the day order book settles an intent that has no broker evidence --

def _unknown_intent(*, age_s, signal="sig-lost", created_ms=None):
    intent = order_journal.reserve(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="gen1",
        signal_id=signal, exchange="NFO", symbol="OPT", side="BUY", quantity=75,
        payload={"product": "NRML"})
    assert order_journal.claim_submission(intent.intent_key)
    order_journal.submission_uncertain(intent.intent_key, "ReadTimeout")
    stamp = created_ms if created_ms is not None else int((time.time() - age_s) * 1000)
    with db._conn() as conn:
        conn.execute("UPDATE kite_order_intents SET created_ms=?, updated_ms=? WHERE intent_key=?",
                     (stamp, stamp, intent.intent_key))
    return intent


class BookClient:
    _is_paper = False
    _account_id = "acc1"

    def __init__(self, book):
        self.get_orders = AsyncMock(return_value=book)
        self.get_order_history = AsyncMock(return_value=[])


@pytest.mark.asyncio
async def test_real_unknown_remains_fenced_without_broker_completeness_proof():
    intent = _unknown_intent(age_s=600)
    await life.recover(BookClient([]), "u1")
    settled = order_journal.get(intent.intent_key)
    assert settled.state == "UNKNOWN"


@pytest.mark.asyncio
async def test_recover_leaves_a_fresh_unknown_alone():
    intent = _unknown_intent(age_s=30)
    await life.recover(BookClient([]), "u1")
    assert order_journal.get(intent.intent_key).state == "UNKNOWN"


@pytest.mark.asyncio
async def test_recover_leaves_a_previous_day_unknown_to_the_operator():
    intent = _unknown_intent(age_s=0, created_ms=int((time.time() - 3 * 86400) * 1000))
    await life.recover(BookClient([]), "u1")
    assert order_journal.get(intent.intent_key).state == "UNKNOWN"


@pytest.mark.asyncio
async def test_recover_does_not_settle_when_a_foreign_order_has_the_tag_ambiguously():
    intent = _unknown_intent(age_s=600)
    twin = {"order_id": "A", "tag": intent.tag, "tradingsymbol": "OPT", "exchange": "NFO",
            "status": "OPEN", "quantity": 75, "filled_quantity": 0}
    book = [twin, {**twin, "order_id": "B"}]
    await life.recover(BookClient(book), "u1")
    assert order_journal.get(intent.intent_key).state == "UNKNOWN"


def test_the_periodic_pass_sees_a_mid_flight_intent_under_a_clean_control_row():
    from app.services import live_runtime

    assert live_runtime._journal_unsettled("u1", "acc1") is False
    intent = order_journal.reserve(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="gen1",
        signal_id="sig-mid-flight", exchange="NFO", symbol="OPT", side="BUY", quantity=75,
        payload={"product": "NRML"})
    assert order_journal.claim_submission(intent.intent_key)
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "CLEAN"
    assert live_runtime._journal_unsettled("u1", "acc1") is True


@pytest.mark.kite_features('default', 'u1')
@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [None, False, 123, [], {}, {"order_id": None},
                                  {"order_id": True}, {"order_id": []}, {"order_id": "   "},
                                  {"order_id": " ORD-1 "}])
async def test_malformed_submit_ack_never_manufactures_order_identity(reply):
    req, approval = _entry()
    broker = Broker()
    broker.place_order = AsyncMock(return_value=reply)
    result = await CanonicalExecutionService().submit_order(
        req, broker_client=broker, risk_approval=approval)
    assert not result.success and result.status == "UNKNOWN"
    assert not _intent(req).order_id
    assert _intent(req).state == "UNKNOWN"
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"
    broker.place_order.assert_awaited_once()


@pytest.mark.asyncio
async def test_recovery_rejects_wrong_broker_account_before_replay(monkeypatch):
    replay = AsyncMock()
    monkeypatch.setattr("app.services.execution_service.recover", replay)
    client = BookClient([])
    client._account_id = "foreign-account"
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", client)
    assert result["status"] == "error"
    assert result["recovery_state"] == "RECOVERY_REQUIRED"
    replay.assert_not_awaited()
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.asyncio
async def test_failed_broker_recovery_durably_fences_previously_clean_account(monkeypatch):
    replay = AsyncMock(side_effect=RuntimeError("broker unavailable"))
    monkeypatch.setattr("app.services.execution_service.recover", replay)
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", BookClient([]))
    assert result["recovery_state"] == "RECOVERY_REQUIRED"
    assert "broker unavailable" in result["broker_recovery_error"]
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.asyncio
async def test_cancelled_recovery_durably_fences_previously_clean_account(monkeypatch):
    replay = AsyncMock(side_effect=asyncio.CancelledError())
    monkeypatch.setattr("app.services.execution_service.recover", replay)
    with pytest.raises(asyncio.CancelledError):
        await CanonicalExecutionService().startup_recovery("u1", "acc1", BookClient([]))
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.asyncio
@pytest.mark.parametrize("row_updates", [
    {"quantity": 0, "net_quantity": 10}, {"quantity": True},
    {"quantity": 10.5}, {"quantity": "10.00000000000000001"},
    {"quantity": None}, {"quantity": float("inf")},
])
async def test_reduction_rejects_malformed_or_conflicting_broker_quantity(row_updates):
    row = {"tradingsymbol": "SBIN", "exchange": "NSE", "product": "NRML", **row_updates}
    ok, _ = await CanonicalExecutionService().verify_broker_reduction(Broker(rows=[row]), _exit(qty=1))
    assert not ok


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", [None, "bad", {"tradingsymbol": "SBIN", "exchange": "NSE",
                                                 "product": "NRML", "quantity": 10}])
async def test_reduction_rejects_malformed_book_or_duplicate_bucket(extra):
    row = {"tradingsymbol": "SBIN", "exchange": "NSE", "product": "NRML", "quantity": 10}
    ok, _ = await CanonicalExecutionService().verify_broker_reduction(Broker(rows=[row, extra]), _exit())
    assert not ok


@pytest.mark.asyncio
async def test_reduction_accepts_matching_exact_aliases():
    row = {"tradingsymbol": "SBIN", "exchange": "NSE", "product": "NRML",
           "quantity": 10, "net_quantity": "10.0"}
    ok, _ = await CanonicalExecutionService().verify_broker_reduction(Broker(rows=[row]), _exit())
    assert ok


@pytest.mark.asyncio
async def test_simulated_reduction_requires_actual_virtual_inventory():
    broker = Broker(rows=[])
    broker._is_paper = True
    broker._is_simulated = True
    ok, _ = await CanonicalExecutionService().verify_broker_reduction(broker, _exit())
    assert not ok


@pytest.mark.asyncio
@pytest.mark.parametrize("book", [[None], [{"status": "OPEN"}],
                                  [{"order_id": "OTHER", "tags": "not-a-list"}],
                                  [{"order_id": True}], [{"order_id": "OTHER", "tags": [1]}]])
async def test_malformed_virtual_book_never_settles_unknown_as_absent(book):
    intent = _unknown_intent(age_s=600)
    client = BookClient(book)
    client._is_paper = True
    client._is_simulated = True
    with pytest.raises(ValueError):
        await life.recover(client, "u1")
    assert order_journal.get(intent.intent_key).state == "UNKNOWN"


@pytest.mark.asyncio
@pytest.mark.parametrize("history", [
    [{"order_id": "FOREIGN"}],
    [{"order_id": "FOREIGN"}, {"order_id": "KNOWN"}],
    {"order_id": "KNOWN"},
    [None],
])
async def test_order_scoped_recovery_refuses_foreign_or_malformed_history(history, monkeypatch):
    intent = _unknown_intent(age_s=600)
    order_journal.acknowledge(intent.intent_key, "KNOWN")
    client = BookClient([])
    client.get_order_history.return_value = history
    consume = AsyncMock()
    monkeypatch.setattr(life, "consume_order", consume)
    with pytest.raises(ValueError):
        await life.recover(client, "u1")
    consume.assert_not_awaited()
    assert order_journal.get(intent.intent_key).state == "SUBMITTED"


@pytest.mark.asyncio
async def test_recovery_adapts_exact_tag_array_for_lost_ack(monkeypatch):
    intent = _unknown_intent(age_s=30)
    row = {"order_id": "KNOWN", "tags": [intent.tag]}
    consume = AsyncMock(return_value=True)
    monkeypatch.setattr(life, "consume_order", consume)
    await life.recover(BookClient([row]), "u1")
    consume.assert_awaited_once_with(
        consume.call_args.args[0], "u1", {**row, "tag": intent.tag}, recovering=True)


@pytest.mark.asyncio
async def test_recovery_rejects_tag_match_with_conflicting_known_order_id(monkeypatch):
    intent = _unknown_intent(age_s=30)
    order_journal.acknowledge(intent.intent_key, "KNOWN")
    consume = AsyncMock()
    monkeypatch.setattr(life, "consume_order", consume)
    with pytest.raises(ValueError, match="recovery_order_identity_mismatch"):
        await life.recover(BookClient([{"order_id": "FOREIGN", "tag": intent.tag}]), "u1")
    consume.assert_not_awaited()


@pytest.mark.asyncio
async def test_virtual_absence_cannot_overwrite_concurrent_ack(monkeypatch):
    # Use a fixed local time, away from the IST day boundary.
    from datetime import datetime, timezone

    now = datetime(2026, 11, 25, 7, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(life.time, "time", lambda: now)
    intent = _unknown_intent(age_s=600)
    client = BookClient([])
    client._is_paper = True
    client._is_simulated = True

    async def book_after_ack():
        order_journal.acknowledge(intent.intent_key, "CONCURRENT-ACK")
        return []

    client.get_orders = book_after_ack
    await life.recover(client, "u1")
    current = order_journal.get(intent.intent_key)
    assert current.state == "SUBMITTED" and current.order_id == "CONCURRENT-ACK"


@pytest.mark.asyncio
async def test_complete_virtual_book_can_settle_unchanged_aged_unknown(monkeypatch):
    from datetime import datetime, timezone

    now = datetime(2026, 11, 25, 7, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(life.time, "time", lambda: now)
    intent = _unknown_intent(age_s=600)
    client = BookClient([])
    client._is_paper = True
    client._is_simulated = True
    await life.recover(client, "u1")
    assert order_journal.get(intent.intent_key).state == "REJECTED"


@pytest.mark.asyncio
async def test_virtual_book_cannot_settle_old_submitting_claim(monkeypatch):
    from datetime import datetime, timezone

    now = datetime(2026, 11, 25, 7, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(life.time, "time", lambda: now)
    intent = order_journal.reserve(
        uid="u1", account_id="acc1", strategy_id="sterling-kite", generation_id="gen1",
        signal_id="sig-submitting", exchange="NFO", symbol="OPT", side="BUY",
        quantity=75, payload={"product": "NRML"})
    assert order_journal.claim_submission(intent.intent_key)
    with db._conn() as conn:
        conn.execute("UPDATE kite_order_intents SET created_ms=?, updated_ms=? WHERE intent_key=?",
                     (int((now - 600) * 1000), int((now - 600) * 1000), intent.intent_key))
    client = BookClient([])
    client._is_paper = True
    client._is_simulated = True
    await life.recover(client, "u1")
    assert order_journal.get(intent.intent_key).state == "SUBMITTING"


def test_virtual_absence_age_is_measured_from_uncertainty_not_reservation(monkeypatch):
    from dataclasses import replace
    from datetime import datetime, timezone

    now = datetime(2026, 11, 25, 7, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(life.time, "time", lambda: now)
    intent = _unknown_intent(age_s=600)
    snapshot = order_journal.get(intent.intent_key)
    assert life._settles_without_broker_evidence(snapshot)
    assert not life._settles_without_broker_evidence(replace(snapshot, updated_ms=int((now - 30) * 1000)))


def test_virtual_absence_cas_refuses_newer_quarantine():
    intent = _unknown_intent(age_s=600)
    snapshot = order_journal.get(intent.intent_key)
    order_journal.acknowledge(intent.intent_key, "KNOWN")
    order_journal.quarantine_evidence(intent.intent_key, order_id="KNOWN", reason="test-conflict")
    assert not order_journal.settle_virtual_absence(snapshot)
    current = order_journal.get(intent.intent_key)
    assert current.reconciliation_required and current.order_id == "KNOWN"


@pytest.mark.asyncio
async def test_flat_live_recovery_observes_broker_before_clean():
    client = BookClient([])
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", client)
    client.get_orders.assert_awaited_once()
    assert result["recovery_state"] == "CLEAN"


@pytest.mark.asyncio
@pytest.mark.parametrize("book", [None, {}, [None]])
async def test_flat_live_recovery_cannot_certify_malformed_book(book):
    client = BookClient(book)
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", client)
    assert result["recovery_state"] == "RECOVERY_REQUIRED"
    assert "malformed_broker_order_book" in result["broker_recovery_error"]
    assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"


@pytest.mark.asyncio
async def test_recovery_fence_exists_before_broker_replay(monkeypatch):
    async def inspect_fence(*args, **kwargs):
        assert db.get_execution_control(uid="u1", account_id="acc1")["recovery_state"] == "RECOVERY_REQUIRED"

    monkeypatch.setattr("app.services.execution_service.recover", inspect_fence)
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", BookClient([]))
    assert result["recovery_state"] == "CLEAN"


@pytest.mark.asyncio
async def test_recovery_cannot_certify_changed_session(monkeypatch):
    client = BookClient([])
    client._account_generation = "old"

    async def change_session(*args, **kwargs):
        client._account_generation = "new"

    monkeypatch.setattr("app.services.execution_service.recover", change_session)
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", client)
    assert result["recovery_state"] == "RECOVERY_REQUIRED"
    assert "session changed" in result["broker_recovery_error"]


@pytest.mark.asyncio
async def test_recovery_requests_strict_order_book_when_adapter_supports_it():
    class StrictBookClient(BookClient):
        def __init__(self):
            self.get_order_history = AsyncMock(return_value=[])
            self.strict_reads = []

        async def get_orders(self, *, strict=False):
            self.strict_reads.append(strict)
            if strict:
                raise ValueError("A current Kite session is required")
            return []

    client = StrictBookClient()
    result = await CanonicalExecutionService().startup_recovery("u1", "acc1", client)
    assert client.strict_reads == [True]
    assert result["recovery_state"] == "RECOVERY_REQUIRED"
    assert "current Kite session" in result["broker_recovery_error"]


@pytest.mark.asyncio
async def test_reduction_requests_strict_positions_when_adapter_supports_it():
    class StrictPositionClient(Broker):
        def __init__(self):
            super().__init__(rows=[])
            self.strict_reads = []

        async def get_positions_raw(self, *, strict=False):
            self.strict_reads.append(strict)
            if strict:
                raise ValueError("A current Kite session is required")
            return {"net": [{"tradingsymbol": "SBIN", "exchange": "NSE",
                             "product": "NRML", "quantity": 10}]}

    broker = StrictPositionClient()
    ok, reason = await CanonicalExecutionService().verify_broker_reduction(broker, _exit())
    assert not ok and "current Kite session" in reason
    assert broker.strict_reads == [True]
