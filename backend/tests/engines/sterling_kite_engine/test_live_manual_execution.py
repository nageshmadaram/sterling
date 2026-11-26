from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest

from app.core import lane_registry

from app.engines.sterling_kite_engine.schemas import EngineConfigModel
from app.services.exchanges.kite import accounts
from app.services.kite_engine import service, state, positions, protection, execution_evidence
from app.services.kite_engine import order_journal


@pytest.fixture
def live_manual(monkeypatch):
    from datetime import datetime
    class SessionClock(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 10, 7, 10, 0, tzinfo=service._IST)
            return value.astimezone(tz) if tz else value.replace(tzinfo=None)
    monkeypatch.setattr(service, "datetime", SessionClock)
    # These tests exercise the live execution machinery under an explicitly
    # enabled test switch. Production keeps LIVE_EXECUTION_ENABLED=False.
    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", True)
    # A live manual entry is an exposure increase, so it goes through
    # CanonicalExecutionService — which sends with the generic `place_order`,
    # not the option wrapper the old bypass called.
    client = SimpleNamespace(_is_paper=False, _account_id="account",
                             place_order=AsyncMock(return_value={"order_id": "manual-1"}))
    plan = SimpleNamespace(live=True, protectable=True, exchange="NFO", lot_size=50,
        stop_premium=100, direction="long", signal_direction="long", underlying="NIFTY",
        token=0, entry_spot=25000, entry_delta=0.5, strike=25000, expiry="2026-09-10", target_premium=0)
    import time
    from app.engines.sterling_kite_engine.schemas import EngineSignalRow, AlignmentChip, OptionLeg
    from tests.supertrend_evidence import publish
    row = EngineSignalRow(underlying="NIFTY", token=1, exchange="NFO", regime="BULL",
        alignment=AlignmentChip(fast=1,mid=1,slow=1), source="derivatives",
        timestamp_ms=int(time.time()*1000), direction="long", option_type="CE",
        stop_loss=24900, spot=25000, score=85, is_active=True,
        legs=[OptionLeg(moneyness="ATM",option_symbol="OPT",option_type="CE",
            strike=25000,expiry="2026-12-31",lot_size=50,is_active=True)])
    publish("u", row)
    state.set_config("u", EngineConfigModel(risk_pct=2))
    monkeypatch.setattr(accounts, "client_is_current", lambda *a, **kw: True)
    monkeypatch.setattr(accounts, "get_active", lambda uid: SimpleNamespace(id="account"))
    monkeypatch.setattr(accounts, "acquire_client", AsyncMock(return_value=client))
    monkeypatch.setattr(protection, "plan_for_symbol", lambda *a, **kw: plan)
    monkeypatch.setattr(protection, "_rows_for", lambda uid: [row])
    monkeypatch.setattr(service, "entry_data_block_reason", lambda *a, **kw: "")
    monkeypatch.setattr(service, "available_fo_capital", AsyncMock(return_value=100000))
    monkeypatch.setattr(execution_evidence, "entry_evidence", AsyncMock(return_value=
        execution_evidence.EntryEvidence(120, 120.35, 119.65, 50, 0.05)))
    client.get_margins = AsyncMock(return_value={"available": {"live_balance": 100000.0}})
    client.get_positions_raw = AsyncMock(return_value={"net": []})
    return client, plan


@pytest.mark.kite_features('default', 'u')
@pytest.mark.asyncio
async def test_manual_entry_has_journal_and_zero_confirmed_qty(live_manual):
    client, _ = live_manual
    result = await service.place_manual_order("u", "OPT", "BUY", 50)
    assert result["status"] == "ok" and result["protected"] is False
    assert positions.get("u", "OPT").qty == 0
    intent = order_journal.find(uid="u", account_id="account", order_id="manual-1")
    assert result["intent_key"] == intent.intent_key
    assert result["protection_owner"] == "engine"
    assert result["execution_state"] == "ACKNOWLEDGED"
    assert intent.capital_required == 6017.5
    assert intent.payload["mode_policy"]["mode"] == "swing"
    assert intent.payload["mode_policy"]["hard_exit_ms"] > intent.payload["mode_policy"]["entry_ms"]
    assert client.place_order.await_args.kwargs["tag"] == intent.tag
    assert client.place_order.await_args.kwargs["limit_price"] == 120.35


@pytest.mark.asyncio
async def test_manual_signal_from_another_mode_cannot_execute(live_manual):
    client, _ = live_manual
    state.set_config("u", EngineConfigModel(horizon_mode="intraday"))
    result = await service.place_manual_order("u", "OPT", "BUY", 50)
    assert result == {"status": "blocked", "reason": "manual_signal_mode_or_timeframe_mismatch"}
    client.place_order.assert_not_awaited()


@pytest.mark.kite_features('default', 'u')
@pytest.mark.asyncio
async def test_manual_timeout_blocks_repeat_submission(live_manual):
    client, _ = live_manual
    client.place_order.side_effect = TimeoutError("response lost")
    assert (await service.place_manual_order("u", "OPT", "BUY", 50))["status"] == "error"
    assert (await service.place_manual_order("u", "OPT", "BUY", 50))["status"] == "blocked"
    assert client.place_order.await_count == 1


@pytest.mark.asyncio
async def test_untracked_manual_sell_cannot_open_short(live_manual):
    client, _ = live_manual
    result = await service.place_manual_order("u", "OPT", "SELL", 50)
    assert result["status"] == "blocked"
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_live_manual_buy_requires_broker_resting_stop_mode(live_manual):
    client, _ = live_manual
    state.set_config("u", EngineConfigModel(risk_pct=2, stop_mode="monitor"))

    result = await service.place_manual_order("u", "OPT", "BUY", 50)

    assert result["status"] == "blocked"
    assert result["reason"] == "live_manual_broker_stop_required"
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_manual_plan_must_be_active_before_send(live_manual):
    client, plan = live_manual
    plan.live = False
    assert (await service.place_manual_order("u", "OPT", "BUY", 50))["status"] == "blocked"
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_manual_limit_requires_exchange_tick(live_manual):
    client, _ = live_manual
    result = await service.place_manual_order("u", "OPT", "BUY", 50,
                                              order_type="LIMIT", limit_price=120.33)
    assert result["status"] == "blocked" and result["reason"] == "limit_price_not_on_exchange_tick"
    client.place_order.assert_not_awaited()

@pytest.mark.asyncio
async def test_manual_uses_contract_signal_time_not_merged_parent_time(live_manual, monkeypatch):
    client, _ = live_manual
    stale = SimpleNamespace(source="derivatives", timestamp_ms=200, direction="long",
        legs=[SimpleNamespace(option_symbol="OPT", signal_timestamp_ms=100)])
    monkeypatch.setattr(protection, "_rows_for", lambda uid: [stale])
    monkeypatch.setattr(service, "entry_data_block_reason",
                        lambda row, **kw: "stale" if row.timestamp_ms == 100 else "")
    result = await service.place_manual_order("u", "OPT", "BUY", 50)
    assert result["reason"] == "stale_or_closed_manual_signal"
    assert stale.timestamp_ms == 200
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_manual_retained_leg_cannot_inherit_verified_parent(live_manual, monkeypatch):
    client, _ = live_manual
    candidate = SimpleNamespace(source='derivatives', timestamp_ms=200, direction='long',
        scan_refresh_state=None, legs=[SimpleNamespace(option_symbol='OPT', signal_timestamp_ms=100,
                                                       scan_refresh_state='pending')])
    monkeypatch.setattr(protection, '_rows_for', lambda uid: [candidate])
    # Keep the fixture's session gate neutral; exercise exact-leg selection here.
    monkeypatch.setattr(service, 'entry_data_block_reason', lambda row, **kw:
                        'signal_refresh_pending' if row.scan_refresh_state else '')
    result = await service.place_manual_order('u', 'OPT', 'BUY', 50)
    assert result['reason'] == 'stale_or_closed_manual_signal'
    assert candidate.scan_refresh_state is None
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_live_limit_sell_is_refused_not_converted_to_market(live_manual, monkeypatch):
    """A live manual exit always goes out at market; a LIMIT must not be silently ignored."""
    from app.services.kite_engine import monitor
    client, _ = live_manual
    exit_spy = AsyncMock(return_value=True)
    monkeypatch.setattr(monitor, "_exit_position", exit_spy)
    result = await service.place_manual_order("u", "OPT", "SELL", 50,
                                              order_type="LIMIT", limit_price=105.05)
    assert result["status"] == "blocked"
    assert result["reason"] == "live_exit_market_only"
    assert "choose MARKET" in result["message"]
    exit_spy.assert_not_awaited()
    client.place_order.assert_not_awaited()


@pytest.mark.asyncio
async def test_manual_idempotency_is_reserved_before_send_and_released_on_failure(live_manual, monkeypatch):
    """A second identical click while the first is in flight is refused; a refusal frees the key."""
    import asyncio
    from app.services import live_safety
    gate = asyncio.Event()
    sends = []

    async def slow_body(*args, **kwargs):
        sends.append(args)
        await gate.wait()
        return {"status": "blocked", "reason": "broker_refused"}

    monkeypatch.setattr(service, "_place_manual_order_reserved", slow_body)
    first = asyncio.create_task(service.place_manual_order("u", "OPT", "BUY", 50))
    await asyncio.sleep(0)
    second = await service.place_manual_order("u", "OPT", "BUY", 50)
    assert second["status"] == "duplicate"
    assert "already being submitted" in second["message"]
    gate.set()
    assert (await first)["status"] == "blocked"
    assert len(sends) == 1
    # The refused order released its reservation: an immediate retry reaches the body.
    assert not any(v[1] == live_safety.IDEMPOTENCY_IN_FLIGHT
                   for v in live_safety._IDEMPOTENCY_CACHE.values())
    assert (await service.place_manual_order("u", "OPT", "BUY", 50))["status"] == "blocked"
    assert len(sends) == 2
