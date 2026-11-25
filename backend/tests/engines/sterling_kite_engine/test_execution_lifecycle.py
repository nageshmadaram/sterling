"""Broker protocol fixtures test safety; these are not market-performance data."""
from unittest.mock import AsyncMock, Mock
import pytest

from app.services.kite_engine import execution_lifecycle as life
from app.services.kite_engine import order_journal as journal, positions, monitor, protective_stop


class Client:
    _is_paper = False
    _account_id = "account"

    async def get_orders(self, *, strict=False):
        assert strict is True
        return []  # Explicit broker fixture observation, not unavailable-session fallback.


@pytest.fixture
def setup(monkeypatch):
    life._locks.clear()
    place = AsyncMock(return_value=42)
    async def submitted(_client, **kwargs):
        kwargs["before_submit"]()
        return place.return_value
    place.side_effect = submitted
    monkeypatch.setattr(protective_stop, "place_stop", place)
    monkeypatch.setattr(protective_stop, "move_stop", AsyncMock(return_value=True))
    intent = journal.reserve(uid="u", account_id="account", strategy_id="sterling-kite",
        generation_id="v1", signal_id="signal", exchange="NFO", symbol="OPT", side="BUY",
        quantity=100, capital_required=12000, available_capital=100000,
        payload=dict(lot_size=50, entry_premium=120, stop_premium=100, stop_mode="both"))
    assert journal.claim_submission(intent.intent_key)
    order = dict(order_id="O1", tag=intent.tag, tradingsymbol="OPT", exchange="NFO",
                 product="NRML", quantity=100, transaction_type="BUY", status="COMPLETE",
                 filled_quantity=100, average_price=121)
    return intent, order, Client(), place


@pytest.mark.asyncio
async def test_non_supertrend_intent_is_not_projected_into_kite_registry(setup):
    _intent, order, client, place = setup
    foreign = journal.reserve(
        uid="u",
        account_id="account",
        strategy_id="intraday",
        generation_id="v1",
        signal_id="foreign-signal",
        exchange="NFO",
        symbol="OTHEROPT",
        side="BUY",
        quantity=50,
        capital_required=5000,
        available_capital=100000,
        payload={"product": "MIS"},
    )
    assert journal.claim_submission(foreign.intent_key)
    journal.transition(foreign.intent_key, "SUBMITTED", order_id="OTHER-1")

    handled = await life.consume_order(
        client,
        "u",
        {
            **order,
            "order_id": "OTHER-1",
            "tag": foreign.tag,
            "tradingsymbol": "OTHEROPT",
            "product": "MIS",
            "quantity": 50,
            "filled_quantity": 50,
        },
    )

    # The foreign strategy's broker evidence is journaled (so recovery can settle
    # its intent) but never projected into the SuperTrend registry or protected.
    assert handled is True
    assert positions.get("u", "OTHEROPT") is None
    current = journal.find(uid="u", account_id="account", order_id="OTHER-1")
    assert current.state == "FILLED" and current.filled_quantity == 50
    place.assert_not_awaited()


@pytest.mark.asyncio
async def test_snapback_postback_updates_canonical_journal_without_kite_position(setup):
    _intent, order, client, place = setup
    snap = journal.reserve(
        uid="u",
        account_id="account",
        strategy_id="snapback",
        generation_id="pol-1",
        signal_id="OPP-SNAP",
        exchange="NFO",
        symbol="SNAPOPT",
        side="BUY",
        quantity=75,
        capital_required=5000,
        available_capital=100000,
        payload={"product": "NRML"},
    )
    assert journal.claim_submission(snap.intent_key)
    journal.transition(snap.intent_key, "SUBMITTED", order_id="SNAP-1")

    handled = await life.consume_order(
        client,
        "u",
        {
            **order,
            "order_id": "SNAP-1",
            "tag": snap.tag,
            "tradingsymbol": "SNAPOPT",
            "quantity": 75,
            "filled_quantity": 75,
            "average_price": 110.0,
        },
    )

    assert handled is True
    current = journal.get(snap.intent_key)
    assert current is not None
    assert current.state == "FILLED"
    assert current.filled_quantity == 75
    assert positions.get("u", "SNAPOPT") is None
    place.assert_not_awaited()


@pytest.mark.asyncio
async def test_ack_registers_zero_quantity_and_no_stop(setup):
    intent, _, client, place = setup
    journal.transition(intent.intent_key, "SUBMITTED", order_id="O1")
    p = life.register_pending(intent, "O1")
    assert p.qty == 0 and p.entry_pending and p.entry_requested_qty == 100
    place.assert_not_awaited()


@pytest.mark.asyncio
async def test_unknown_entry_recovers_without_registry_or_resubmission(setup):
    intent, order, client, place = setup
    journal.transition(intent.intent_key, "UNKNOWN")
    client.get_orders = AsyncMock(return_value=[order])
    await life.recover(client, "u")
    p = positions.get("u", "OPT")
    assert p.qty == 100 and p.fill_price == 121 and not p.entry_pending
    assert p.gtt_id == 42 and p.account_id == "account"
    assert place.await_args.kwargs["qty"] == 100
    assert journal.find(uid="u", account_id="account", order_id="O1").state == "FILLED"


@pytest.mark.asyncio
async def test_partial_open_and_cancel_protect_only_confirmed_quantity(setup):
    intent, order, client, place = setup
    await monitor.on_order_update("u", {**order, "status": "OPEN", "filled_quantity": 50}, client=client)
    p = positions.get("u", "OPT")
    assert p.qty == 50 and p.entry_pending
    assert place.await_args.kwargs["qty"] == 50
    await monitor.on_order_update("u", {**order, "status": "CANCELLED", "filled_quantity": 50}, client=client)
    assert p.qty == 50 and not p.entry_pending and p.status == positions.OPEN
    assert journal.find(uid="u", account_id="account", order_id="O1").state == "CANCELLED"


@pytest.mark.asyncio
async def test_duplicate_entry_event_does_not_restore_exited_quantity(setup):
    _, order, client, place = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.qty = 50  # confirmed partial exit after the entry was already projected
    positions.persist_strict("u")
    await life.consume_order(client, "u", order)
    assert p.qty == 50 and place.await_count == 1


@pytest.mark.asyncio
async def test_committed_fill_recovers_after_projection_crash(setup, monkeypatch):
    intent, order, client, place = setup
    original = life.register_pending
    def crash(*args):
        raise RuntimeError("simulated process failure before registry projection")
    monkeypatch.setattr(life, "register_pending", crash)
    with pytest.raises(RuntimeError):
        await life.consume_order(client, "u", order)
    assert journal.pending_projection("u", "account")
    monkeypatch.setattr(life, "register_pending", original)
    client.get_orders = AsyncMock(return_value=[order])
    await life.recover(client, "u")
    assert positions.get("u", "OPT").qty == 100
    assert not journal.pending_projection("u", "account")


@pytest.mark.asyncio
async def test_unknown_gtt_outcome_is_not_retried(setup):
    _, order, client, place = setup
    place.return_value = None
    await life.consume_order(client, "u", order)
    await life.consume_order(client, "u", order)
    assert positions.get("u", "OPT").protection_pending
    assert place.await_count == 1
    p = positions.get("u", "OPT")
    client.cancel_gtt = AsyncMock()
    client.place_order_option = AsyncMock()
    assert not await monitor._exit_position(client, "u", p, 99, reason="manual")
    client.place_order_option.assert_not_awaited()


@pytest.mark.asyncio
async def test_recover_restores_tick_subscription_for_existing_protected_position(
    setup, monkeypatch
):
    _, order, client, place = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p is not None and p.gtt_id == 42 and p.token == 0

    p.token = 987
    positions.persist_strict("u")

    from app.services.exchanges.kite import ticker_manager
    subscribe = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(ticker_manager, "subscribe", subscribe)

    client.get_orders = AsyncMock(return_value=[])
    await life.recover(client, "u")

    subscribe.assert_awaited_once()
    assert subscribe.await_args.kwargs["owner"] == ticker_manager.protection_owner("OPT")
    assert subscribe.await_args.args[1] == [987]
    assert place.await_count == 1


@pytest.mark.asyncio
async def test_active_gtt_resync_keeps_pending_fence_until_modify_confirms(setup, monkeypatch):
    _, order, client, _place = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p is not None
    p.gtt_id = 42
    p.protection_pending = True
    positions.persist_strict("u")

    monkeypatch.setattr(
        protective_stop,
        "stop_status",
        AsyncMock(return_value=protective_stop.STOP_ACTIVE),
    )

    async def crash_before_confirm(_client, held, *, lease_token=None):
        assert held.protection_pending is True
        raise RuntimeError("simulated crash before GTT modify confirmation")

    monkeypatch.setattr(life, "_place_protection", crash_before_confirm)

    with pytest.raises(RuntimeError, match="before GTT modify confirmation"):
        await life._reconcile_pending_protection(client, p)

    current = positions.get("u", "OPT")
    assert current is not None
    assert current.gtt_id == 42
    assert current.protection_pending is True


@pytest.mark.asyncio
async def test_unknown_gtt_ack_never_adopts_field_identical_unowned_trigger(setup, monkeypatch):
    _, order, client, place = setup
    place.return_value = None

    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p is not None and p.protection_pending and p.gtt_id == 0

    client.get_positions_raw = AsyncMock(return_value={
        "net": [{
            "tradingsymbol": "OPT",
            "exchange": "NFO",
            "product": "NRML",
            "quantity": 100,
        }],
    })
    client.get_gtts = AsyncMock(return_value=[{
        "id": 77,
        "status": "active",
        "condition": {
            "tradingsymbol": "OPT",
            "exchange": "NFO",
            "trigger_values": [100.0],
        },
        "orders": [{
            "tradingsymbol": "OPT",
            "exchange": "NFO",
            "transaction_type": "SELL",
            "quantity": 100,
            "order_type": "MARKET",
            "product": "NRML",
        }],
    }])
    halts = []
    from app.services import live_safety
    monkeypatch.setattr(
        live_safety,
        "set_kill_switch",
        lambda enabled, reason="": halts.append((enabled, reason)),
    )

    await life.recover(client, "u")

    current = positions.get("u", "OPT")
    assert current is not None
    assert current.gtt_id == 0
    assert current.protection_pending is True
    assert place.await_count == 1
    assert halts and halts[-1][0] is True
    assert "ownership is unknown" in halts[-1][1]


@pytest.mark.asyncio
async def test_unknown_gtt_ack_does_not_retry_when_broker_has_no_exact_match(setup):
    _, order, client, place = setup
    place.return_value = None

    await life.consume_order(client, "u", order)
    client.get_positions_raw = AsyncMock(return_value={
        "net": [{
            "tradingsymbol": "OPT",
            "exchange": "NFO",
            "product": "NRML",
            "quantity": 100,
        }],
    })
    client.get_gtts = AsyncMock(return_value=[])

    await life.recover(client, "u")

    current = positions.get("u", "OPT")
    assert current is not None
    assert current.gtt_id == 0
    assert current.protection_pending is True
    assert place.await_count == 1


@pytest.mark.asyncio
async def test_wrong_venue_never_projects_or_arms(setup):
    intent, order, client, place = setup
    await life.consume_order(client, "u", {**order, "exchange": "BFO"})
    assert positions.get("u", "OPT") is None
    assert journal.unresolved("u")
    place.assert_not_awaited()


@pytest.mark.asyncio
async def test_initial_live_protection_failure_halts_new_entries_globally(setup, monkeypatch):
    """A filled SuperTrend holding without its broker stop blocks every strategy."""
    _intent, order, client, place = setup
    from app.services import live_safety

    halt = Mock()
    monkeypatch.setattr(live_safety, "set_kill_switch", halt)

    # Broker definitively returns no trigger id. This is not submission
    # uncertainty, but the confirmed holding is still unprotected.
    place.side_effect = None
    place.return_value = 0

    assert await life.consume_order(client, "u", order) is True

    held = positions.get("u", "OPT")
    assert held is not None and held.status == positions.OPEN and held.qty == 100
    assert held.gtt_id == 0
    halt.assert_called_once()
    assert "SuperTrend broker protection unavailable" in halt.call_args.args[1]


def test_paper_protection_failure_does_not_engage_real_money_global_halt(monkeypatch):
    from app.services import live_safety
    from types import SimpleNamespace

    halt = Mock()
    monkeypatch.setattr(live_safety, "set_kill_switch", halt)
    paper = SimpleNamespace(_is_paper=True)
    held = SimpleNamespace(uid="u", symbol="SIMOPT")

    life._halt_new_entries_after_protection_failure(paper, held, "simulated refusal")

    halt.assert_not_called()


class _CalibrationRecorder:
    def __init__(self):
        self.trades = []

    def record_trade(self, pnl_pct, regime):
        self.trades.append((pnl_pct, regime))

    def record_trade_once(self, event_key, pnl_pct, regime):
        if not hasattr(self, "events"):
            self.events = set()
        if event_key not in self.events:
            self.events.add(event_key)
            self.record_trade(pnl_pct, regime)
        return True


@pytest.mark.asyncio
async def test_journal_owned_exit_records_calibration_exactly_once(setup):
    """CLAUDE.md invariant: record_trade() on EVERY SuperTrend close, including the
    broker exit that the canonical journal settles without positions.close()."""
    _, order, client, _ = setup
    recorder = _CalibrationRecorder()
    positions.set_calibration_provider(lambda: recorder)
    try:
        await life.consume_order(client, "u", order)              # entry fills at 121
        assert positions.get("u", "OPT").status == positions.OPEN
        exit_intent = journal.reserve(
            uid="u", account_id="account", strategy_id="sterling-kite",
            generation_id="v1", signal_id="signal-exit", exchange="NFO", symbol="OPT",
            side="SELL", quantity=100, capital_required=0, available_capital=100000,
            payload=dict(intent_type="EXIT", exposure_effect="CLOSE_POSITION"))
        assert journal.claim_submission(exit_intent.intent_key)
        exit_order = dict(order_id="O2", tag=exit_intent.tag, tradingsymbol="OPT",
                          exchange="NFO", product="NRML", quantity=100,
                          transaction_type="SELL", status="COMPLETE",
                          filled_quantity=100, average_price=96.8)
        await life.consume_order(client, "u", exit_order)
        assert positions.get("u", "OPT").status == positions.CLOSED
        await life.consume_order(client, "u", exit_order)          # duplicate broker event
        positions.close("u", "OPT", "broker exit", exit_price=96.8)  # late fallback close
        assert recorder.trades == [(pytest.approx(-20.0), "otm_options")]
    finally:
        positions.set_calibration_provider(None)


def _exit_intent_order(quantity=100):
    intent = journal.reserve(
        uid="u", account_id="account", strategy_id="sterling-kite",
        generation_id="v1", signal_id="signal-exit-projection", exchange="NFO", symbol="OPT",
        side="SELL", quantity=quantity, capital_required=0, available_capital=100000,
        payload=dict(intent_type="EXIT", exposure_effect="CLOSE_POSITION"))
    assert journal.claim_submission(intent.intent_key)
    order = dict(order_id="X1", tag=intent.tag, tradingsymbol="OPT", exchange="NFO",
                 product="NRML", quantity=quantity, transaction_type="SELL",
                 status="OPEN", filled_quantity=40, average_price=110)
    return intent, order


@pytest.mark.asyncio
async def test_failed_signed_exit_booking_retains_projection_hold(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    intent, order = _exit_intent_order()
    monkeypatch.setattr(life, "_book_exit", lambda *args: False)
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p.qty == 100 and p.pnl_reconciliation_required
    assert journal.get(intent.intent_key).projection_pending


@pytest.mark.asyncio
async def test_signed_exit_projection_replay_does_not_subtract_twice(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    intent, order = _exit_intent_order()
    original = positions.persist_strict

    def crash(uid):
        raise RuntimeError("projection interrupted")

    monkeypatch.setattr(positions, "persist_strict", crash)
    with pytest.raises(RuntimeError, match="projection interrupted"):
        await life.consume_order(client, "u", order)
    assert journal.get(intent.intent_key).projection_pending
    assert life.fill_ledger.inventory("account", "u", "OPT").net_quantity == 60
    monkeypatch.setattr(positions, "persist_strict", original)
    await life.consume_order(client, "u", order)
    await life.consume_order(client, "u", order)
    assert positions.get("u", "OPT").qty == 60
    assert not journal.get(intent.intent_key).projection_pending
    assert life.fill_ledger.inventory("account", "u", "OPT").net_quantity == 60


@pytest.mark.asyncio
async def test_exit_over_signed_inventory_does_not_open_short(setup):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    intent, order = _exit_intent_order(quantity=150)
    order.update(status="COMPLETE", filled_quantity=150)
    await life.consume_order(client, "u", order)
    inv = life.fill_ledger.inventory("account", "u", "OPT")
    assert inv.net_quantity == 100 and inv.reconciliation_required
    assert positions.get("u", "OPT").qty == 100
    assert journal.get(intent.intent_key).projection_pending


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", [protective_stop.UNKNOWN, protective_stop.GONE])
async def test_terminal_cleanup_keeps_unknown_trigger_and_blocks_replacement(setup, monkeypatch, outcome):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    p = positions.get("u", "OPT")
    p.status = positions.CLOSED
    p.gtt_id = 42
    monkeypatch.setattr(protective_stop, "cancel_stop_result", AsyncMock(return_value=outcome))
    assert not await life.cleanup_terminal_protection(client, p)
    assert p.gtt_id == 42 and p.protection_pending
    replacement = journal.reserve(uid="u", account_id="account", strategy_id="sterling-kite",
        generation_id="v2", signal_id="replacement", exchange="NFO", symbol="OPT", side="BUY",
        quantity=100, capital_required=12000, available_capital=100000, payload={})
    with pytest.raises(ValueError, match="previous_position_protection_unresolved"):
        life.register_pending(replacement, "NEXT")


@pytest.mark.asyncio
async def test_terminal_cleanup_requires_matching_account(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    p = positions.get("u", "OPT")
    p.status = positions.CLOSED
    p.gtt_id = 42
    cancel = AsyncMock(return_value=protective_stop.CANCELLED)
    monkeypatch.setattr(protective_stop, "cancel_stop_result", cancel)
    client._account_id = "different"
    assert not await life.cleanup_terminal_protection(client, p)
    cancel.assert_not_awaited()
    assert p.protection_pending and p.gtt_id == 42


@pytest.mark.asyncio
async def test_terminal_cleanup_clears_only_confirmed_cancel(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    p = positions.get("u", "OPT")
    p.status = positions.CLOSED
    p.gtt_id = 42
    monkeypatch.setattr(protective_stop, "cancel_stop_result",
                        AsyncMock(return_value=protective_stop.CANCELLED))
    assert await life.cleanup_terminal_protection(client, p)
    assert p.gtt_id == 0 and not p.protection_pending


@pytest.mark.asyncio
async def test_terminal_cleanup_does_not_cancel_when_protection_lease_held(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    p = positions.get("u", "OPT")
    p.status = positions.CLOSED
    p.gtt_id = 42
    cancel = AsyncMock(return_value=protective_stop.CANCELLED)
    monkeypatch.setattr(protective_stop, "cancel_stop_result", cancel)
    lease = life.execution_lease
    with lease.guard(lease.PROTECTION, account_id="account", uid="u", symbol="OPT") as token:
        assert token
        assert not await life.cleanup_terminal_protection(client, p)
    cancel.assert_not_awaited()
    assert p.gtt_id == 42 and p.protection_pending


@pytest.mark.asyncio
async def test_recovery_does_not_rearm_over_unresolved_canonical_exit(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    p = positions.get("u", "OPT")
    p.gtt_id = 0
    p.protection_pending = False
    positions.persist_strict("u")
    intent, _ = _exit_intent_order()
    assert journal.get(intent.intent_key).state == "SUBMITTING"
    client.get_orders = AsyncMock(return_value=[])
    protect = AsyncMock()
    monkeypatch.setattr(life, "_protect", protect)
    await life.recover(client, "u")
    protect.assert_not_awaited()
    assert journal.get(intent.intent_key).state == "SUBMITTING"


@pytest.mark.asyncio
async def test_recovery_refuses_stale_registry_before_broker_reads(setup, monkeypatch):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    from app.services import db
    raw = db.get_config_strict("kite_engine_positions_u")
    db.set_config_strict("kite_engine_positions_u", raw)
    client.get_orders = AsyncMock(return_value=[])
    with pytest.raises(positions.RegistryUnreadable):
        await life.recover(client, "u")
    client.get_orders.assert_not_awaited()


@pytest.mark.asyncio
async def test_entry_ledger_failure_retains_replayable_projection(setup, monkeypatch):
    intent, order, client, _ = setup
    original = life._book_entry
    monkeypatch.setattr(life, "_book_entry", lambda *args: False)
    assert await life.consume_order(client, "u", order)
    assert journal.get(intent.intent_key).projection_pending
    assert positions.get("u", "OPT").pnl_reconciliation_required
    monkeypatch.setattr(life, "_book_entry", original)
    assert await life.consume_order(client, "u", order)
    assert not journal.get(intent.intent_key).projection_pending
    assert life.fill_ledger.inventory("account", "u", "OPT").net_quantity == 100


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [
    ("quantity", 100.5), ("quantity", True),
    ("filled_quantity", None), ("filled_quantity", 100.5),
    ("average_price", None), ("average_price", True),
])
async def test_malformed_postback_cannot_project_or_arm(setup, field, value):
    intent, order, client, place = setup
    assert await life.consume_order(client, "u", {**order, field: value})
    assert positions.get("u", "OPT") is None
    assert journal.get(intent.intent_key).state == "SUBMITTING"
    place.assert_not_awaited()


@pytest.mark.asyncio
async def test_canonical_partial_exit_fences_stale_protection_quantity(setup):
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    intent, order = _exit_intent_order()
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p.qty == 60
    assert p.gtt_id == 42 and p.protection_pending
    assert journal.get(intent.intent_key).state == "PARTIAL"


@pytest.mark.asyncio
async def test_stale_placement_ack_retains_trigger_and_pending_fence(setup):
    _, order, client, place = setup
    async def late(_client, **kwargs):
        kwargs["before_submit"]()
        p = positions.get("u", "OPT")
        p.qty = 60
        positions.persist_strict("u")
        return 42
    place.side_effect = late
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert p.qty == 60 and p.gtt_id == 42 and p.protection_pending


@pytest.mark.asyncio
async def test_recovery_does_not_probe_while_other_protection_owner_holds_lease(setup, monkeypatch):
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.protection_pending = True
    positions.persist_strict("u")
    probe = AsyncMock(return_value=protective_stop.STOP_ABSENT)
    monkeypatch.setattr(protective_stop, "stop_status", probe)
    with life.execution_lease.guard(life.execution_lease.PROTECTION,
            account_id="account", uid="u", symbol="OPT") as token:
        assert token
        await life._reconcile_pending_protection(client, p)
    probe.assert_not_awaited()
    assert p.gtt_id == 42 and p.protection_pending


@pytest.mark.asyncio
async def test_recovery_rejects_stale_absence_after_quantity_change(setup, monkeypatch):
    _, order, client, place = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.protection_pending = True
    positions.persist_strict("u")
    async def stale_probe(*args, **kwargs):
        p.qty = 60
        positions.persist_strict("u")
        return protective_stop.STOP_ABSENT
    monkeypatch.setattr(protective_stop, "stop_status", stale_probe)
    await life._reconcile_pending_protection(client, p)
    assert p.gtt_id == 42 and p.protection_pending
    assert place.await_count == 1


@pytest.mark.asyncio
async def test_recovery_rejects_wrong_account_before_probe(setup, monkeypatch):
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.protection_pending = True
    positions.persist_strict("u")
    probe = AsyncMock(return_value=protective_stop.STOP_ABSENT)
    monkeypatch.setattr(protective_stop, "stop_status", probe)
    client._account_id = "other"
    await life._reconcile_pending_protection(client, p)
    probe.assert_not_awaited()
    assert p.gtt_id == 42 and p.protection_pending


@pytest.mark.asyncio
async def test_trail_refuses_while_exit_owns_contract(setup, monkeypatch):
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    move = AsyncMock(return_value=True)
    monkeypatch.setattr(protective_stop, "move_stop", move)
    with life.execution_lease.guard(life.execution_lease.EXIT,
            account_id="account", uid="u", symbol="OPT") as token:
        assert token
        assert not await life.tighten_protection(client, p, 105)
    move.assert_not_awaited()
    assert p.stop_premium == 100 and not p.protection_pending


@pytest.mark.asyncio
async def test_unconfirmed_trail_keeps_durable_pending_fence(setup, monkeypatch):
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    async def refused(*args, **kwargs):
        kwargs["before_submit"]()
        assert p.protection_pending and p.stop_premium == 105
        return False
    monkeypatch.setattr(protective_stop, "move_stop", refused)
    assert not await life.tighten_protection(client, p, 105)
    assert p.protection_pending and p.stop_premium == 105
    positions.reset("u")
    loaded = positions.get("u", "OPT")
    assert loaded.protection_pending and loaded.stop_premium == 105 and loaded.gtt_id == 42


@pytest.mark.asyncio
async def test_trail_checks_snapshot_at_actual_modify_boundary(setup, monkeypatch):
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    writes = []
    async def changed(*args, **kwargs):
        p.qty = 60
        positions.persist_strict("u")
        kwargs["before_submit"]()
        writes.append(True)
        return True
    monkeypatch.setattr(protective_stop, "move_stop", changed)
    assert not await life.tighten_protection(client, p, 105)
    assert not writes and p.protection_pending and p.qty == 60


@pytest.mark.asyncio
async def test_standalone_disarm_never_cancels_tracked_broker_protection(setup, monkeypatch):
    from app.services.kite_engine import service
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    cancel = AsyncMock(return_value=protective_stop.CANCELLED)
    monkeypatch.setattr(protective_stop, "cancel_stop_result", cancel)
    assert await service.disarm_for_manual_exit(client, "u", "OPT")
    cancel.assert_not_awaited()
    p = positions.get("u", "OPT")
    assert p.gtt_id == 42 and not p.protection_pending


@pytest.mark.asyncio
async def test_standalone_admission_refuses_unknown_trigger_without_id(setup):
    from app.services.kite_engine import service
    _, order, client, _ = setup
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.gtt_id = 0
    p.protection_pending = True
    positions.persist_strict("u")
    assert await service.disarm_for_manual_exit(client, "u", "OPT")
    assert await service.disarm_for_manual_exit(client, "u", "UNTRACKED") == ""


@pytest.mark.asyncio
async def test_pending_entry_projection_does_not_restore_exited_quantity(setup, monkeypatch):
    intent, order, client, _ = setup
    mark = journal.mark_projected
    monkeypatch.setattr(journal, "mark_projected", lambda *args: False)
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    assert journal.get(intent.intent_key).projection_pending
    life.fill_ledger.record(account_id="account", uid="u", symbol="OPT", exchange="NFO",
                            side="SELL", order_id="other-exit", cumulative_quantity=40,
                            cumulative_value=4400., source="exit", reduce_only=True)
    p.qty = 60
    positions.persist_strict("u")
    positions.reset("u")
    monkeypatch.setattr(journal, "mark_projected", mark)
    await life.consume_order(client, "u", order)
    assert positions.get("u", "OPT").qty == 60
    assert not journal.get(intent.intent_key).projection_pending
    assert life.fill_ledger.inventory("account", "u", "OPT").net_quantity == 60


@pytest.mark.asyncio
async def test_terminal_entry_pending_cannot_be_silently_acknowledged(setup, monkeypatch):
    intent, order, client, _ = setup
    mark = journal.mark_projected
    monkeypatch.setattr(journal, "mark_projected", lambda *args: False)
    await life.consume_order(client, "u", order)
    p = positions.get("u", "OPT")
    p.status = positions.CLOSED
    p.qty = 0
    positions.persist_strict("u")
    monkeypatch.setattr(journal, "mark_projected", mark)
    await life.consume_order(client, "u", order)
    assert journal.get(intent.intent_key).projection_pending
    assert p.status == positions.CLOSED and p.pnl_reconciliation_required


@pytest.mark.asyncio
async def test_terminal_observation_recovers_after_broker_day_book_rollover(setup, monkeypatch):
    intent, order, client, _ = setup
    original = life.register_pending
    def crash(*args):
        raise RuntimeError("projection interrupted")
    monkeypatch.setattr(life, "register_pending", crash)
    with pytest.raises(RuntimeError):
        await life.consume_order(client, "u", order)
    assert journal.durable_projection_evidence(intent.intent_key) == order
    monkeypatch.setattr(life, "register_pending", original)
    client.get_orders = AsyncMock(return_value=[])
    client.get_order_history = AsyncMock(return_value=[])
    await life.recover(client, "u")
    assert positions.get("u", "OPT").qty == 100
    assert not journal.get(intent.intent_key).projection_pending


@pytest.mark.asyncio
async def test_missing_terminal_fee_quote_recovered_after_projection(setup):
    intent, order, client, _ = setup
    client.order_charges = AsyncMock(side_effect=RuntimeError("temporary quote failure"))
    await life.consume_order(client, "u", order)
    assert not journal.get(intent.intent_key).projection_pending
    assert life.fill_ledger.inventory("account", "u", "OPT").realized_is_gross
    client.order_charges = AsyncMock(return_value=[{"charges": {"total": 21.5}}])
    await life.recover(client, "u")
    inv = life.fill_ledger.inventory("account", "u", "OPT")
    assert inv.fees == pytest.approx(21.5) and inv.fees_complete
    await life.recover(client, "u")
    assert client.order_charges.await_count == 1


@pytest.mark.asyncio
async def test_canonical_close_calibration_retry_after_persisted_close(setup, monkeypatch, tmp_path):
    from app.services.calibration import CalibrationService
    _, entry, client, _ = setup
    await life.consume_order(client, "u", entry)
    intent, order = _exit_intent_order()
    order = {**order, "status": "COMPLETE", "filled_quantity": 100}
    recorder = CalibrationService(str(tmp_path / "calibration.db"))
    original = recorder.record_trade_once
    def unavailable(*args):
        raise RuntimeError("calibration store unavailable")
    monkeypatch.setattr(recorder, "record_trade_once", unavailable)
    positions.set_calibration_provider(lambda: recorder)
    try:
        await life.consume_order(client, "u", order)
        assert positions.get("u", "OPT").status == positions.CLOSED
        assert journal.get(intent.intent_key).projection_pending
        positions.reset("u")
        monkeypatch.setattr(recorder, "record_trade_once", original)
        await life.consume_order(client, "u", order)
        assert not journal.get(intent.intent_key).projection_pending
        assert recorder.trade_count() == 1
        await life.consume_order(client, "u", order)
        assert recorder.trade_count() == 1
    finally:
        positions.set_calibration_provider(None)


@pytest.mark.asyncio
@pytest.mark.parametrize('defect', [None, 'active', 'wrong_trigger', 'wrong_product',
                                   'unknown_child', 'partial', 'wrong_order', 'unreadable',
                                   'account_changed', 'generation_changed', 'attribution_changed'])
async def test_terminal_trigger_consumption_requires_attributed_complete_child(setup, monkeypatch, defect):
    from copy import deepcopy
    _, entry, client, _ = setup
    await life.consume_order(client, 'u', entry)
    p = positions.get('u', 'OPT')
    p.status = positions.CLOSED
    p.gtt_id = 42
    p.exit_fills = {'CHILD': 100}
    trigger = {'id': 42, 'status': 'triggered',
               'condition': {'exchange': 'NFO', 'tradingsymbol': 'OPT'},
               'orders': [{'exchange': 'NFO', 'tradingsymbol': 'OPT', 'product': 'NRML',
                           'transaction_type': 'SELL', 'quantity': 100,
                           'result': {'order_result': {'order_id': 'CHILD'}}}]}
    order = {'order_id': 'CHILD', 'exchange': 'NFO', 'tradingsymbol': 'OPT',
             'product': 'NRML', 'transaction_type': 'SELL', 'quantity': 100,
             'filled_quantity': 100, 'status': 'COMPLETE'}
    if defect == 'active': trigger['status'] = 'active'
    if defect == 'wrong_trigger': trigger['id'] = 99
    if defect == 'wrong_product': order['product'] = 'MIS'
    if defect == 'unknown_child': p.exit_fills = {}
    if defect == 'partial': order['filled_quantity'] = 50
    if defect == 'wrong_order': order['order_id'] = 'OTHER'
    client.get_gtt = AsyncMock(return_value=deepcopy(trigger))
    client.get_order_history = AsyncMock(return_value=[order])
    if defect == 'unreadable': client.get_gtt.side_effect = RuntimeError('offline')
    if defect in {'account_changed', 'generation_changed', 'attribution_changed'}:
        async def changed_history(_oid):
            if defect == 'account_changed': client._account_id = 'other'
            if defect == 'generation_changed': client._account_generation = 'new-session'
            if defect == 'attribution_changed': p.exit_fills = {}
            return [order]
        client.get_order_history.side_effect = changed_history

    monkeypatch.setattr(protective_stop, 'cancel_stop_result',
                        AsyncMock(return_value=protective_stop.GONE))
    accepted = await life.cleanup_terminal_protection(client, p)
    assert accepted is (defect is None)
    assert p.gtt_id == (0 if accepted else 42)
    assert p.protection_pending is not accepted
