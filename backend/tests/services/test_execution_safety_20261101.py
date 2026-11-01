"""Execution safety fixes from the 1 Nov 2026 go-live QA (H1, H4, H6, H8, M14)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services import live_safety


# ── H1: an incomplete Snapback entry halts Snapback, not every strategy ───────
def test_incomplete_entry_halts_snapback_only(monkeypatch):
    from app.services import snapback_family_ops, snapback_live_wiring as wiring

    calls = []
    monkeypatch.setattr(snapback_family_ops, "set_new_trades_halted",
                        lambda halted, reason="": calls.append(("snapback", halted, reason)))
    monkeypatch.setattr(wiring, "engage_kill_switch", lambda reason, uid="default": calls.append(("global", reason)))
    wiring.halt_snapback_entries("Snapback entry p1 incomplete: HEDGE_FAILED", "USR-A")
    assert calls == [("snapback", True, "Snapback entry p1 incomplete: HEDGE_FAILED")]


def test_unwritable_snapback_stop_falls_back_to_the_global_switch(monkeypatch):
    from app.services import snapback_family_ops, snapback_live_wiring as wiring

    def boom(halted, reason=""):
        raise OSError("read-only")

    calls = []
    monkeypatch.setattr(snapback_family_ops, "set_new_trades_halted", boom)
    monkeypatch.setattr(wiring, "engage_kill_switch", lambda reason, uid="default": calls.append(reason))
    wiring.halt_snapback_entries("why", "USR-A")
    assert calls == ["why"]


@pytest.mark.parametrize("status,expected", [
    ("HEDGE_FAILED", "snapback"), ("RECONCILING", "snapback"), ("PROTECTION_FAILED", "global"),
])
def test_dispatcher_scopes_the_halt_by_outcome(monkeypatch, status, expected):
    from app.services import snapback_dispatcher, snapback_live_wiring as wiring

    seen = []
    monkeypatch.setattr(wiring, "halt_snapback_entries", lambda reason, uid="default": seen.append("snapback"))
    monkeypatch.setattr(wiring, "engage_kill_switch", lambda reason, uid="default": seen.append("global"))
    monkeypatch.setattr(wiring, "alert", lambda *a, **k: None)
    d = snapback_dispatcher.SnapbackDispatcher.__new__(snapback_dispatcher.SnapbackDispatcher)
    d._plan_store = SimpleNamespace(get=lambda pid: {"option_symbol": "NIFTY26NOV23000CE", "option_quantity": 65})
    d._record = lambda *a, **k: None
    result = SimpleNamespace(status=status, reasons=["x"], stop_new_entries=True)
    d._after_execution("USR-A", "p1", result)
    assert seen == [expected]


# ── H4: a live limit entry resting unfilled is cancelled ──────────────────────
class _Client:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.cancelled = []

    async def cancel_order(self, oid, *a, **k):
        self.cancelled.append(oid)

    async def get_order_history(self, oid):
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return [{"order_id": oid, "status": status, "filled_quantity": 0}]


def _pending(opened_ms):
    from app.services.kite_engine import positions

    return SimpleNamespace(symbol="NIFTY26NOV23000CE", order_id="E1", exit_order_id="", status=positions.PENDING,
                           entry_pending=True, opened_ms=opened_ms, account_id="A", exit_tag="")


def _run_reconcile(monkeypatch, client, p, now_ms):
    from app.services.kite_engine import positions, service

    updates = AsyncMock()
    monkeypatch.setattr(service, "_live_like", lambda c: True)
    monkeypatch.setattr(service.positions, "open_positions", lambda uid: [p])
    monkeypatch.setattr(service.monitor, "on_order_update", updates)
    monkeypatch.setattr(service.state, "log", lambda *a, **k: None)

    import app.services.kite_engine.execution_lifecycle as lifecycle
    monkeypatch.setattr(lifecycle, "recover", AsyncMock())

    class _Now:
        @staticmethod
        def now(tz=None):
            from datetime import datetime, timezone
            return datetime.fromtimestamp(now_ms / 1000, timezone.utc)

    monkeypatch.setattr(service, "datetime", _Now)
    asyncio.run(service._reconcile_pending_positions(client, "USR-A"))
    return updates


def test_entry_resting_past_the_timeout_is_cancelled_and_settled(monkeypatch):
    from app.services.kite_engine import service

    client = _Client(["OPEN", "CANCELLED"])
    now = 10_000_000
    updates = _run_reconcile(monkeypatch, client, _pending(now - service._ENTRY_UNFILLED_CANCEL_MS - 1), now)
    assert client.cancelled == ["E1"]
    assert updates.await_args.args[1]["status"] == "CANCELLED"


def test_entry_inside_the_timeout_is_left_working(monkeypatch):
    from app.services.kite_engine import service

    client = _Client(["OPEN"])
    now = 10_000_000
    _run_reconcile(monkeypatch, client, _pending(now - service._PENDING_GRACE_MS - 1), now)
    assert client.cancelled == []


def test_unconfirmed_cancel_is_not_settled(monkeypatch):
    from app.services.kite_engine import service

    client = _Client(["OPEN", "OPEN"])
    now = 10_000_000
    updates = _run_reconcile(monkeypatch, client, _pending(now - service._ENTRY_UNFILLED_CANCEL_MS - 1), now)
    assert client.cancelled == ["E1"] and updates.await_count == 0


# ── H8: one order never exceeds the exchange freeze quantity ─────────────────
def test_freeze_refusal_names_the_limit():
    from app.services.kite_engine.sizing import freeze_refusal

    assert freeze_refusal("NIFTY", 1800) == ""
    assert "freeze quantity 1800" in freeze_refusal("NIFTY 50", 1820)
    assert freeze_refusal("RELIANCE", 10_000) == ""          # unknown limit: not guessed


# ── H6: automatic Snapback entries need a walk-forward promotion ─────────────
def test_auto_entries_blocked_without_promotion_unless_waived(monkeypatch):
    from app.services import snapback_dispatcher, snapback_validation

    monkeypatch.delenv("STERLING_SNAPBACK_EVIDENCE_WAIVED", raising=False)
    monkeypatch.setattr(snapback_validation, "is_promoted", lambda: False)
    assert snapback_dispatcher._evidence_allows_auto() is False
    monkeypatch.setenv("STERLING_SNAPBACK_EVIDENCE_WAIVED", "1")
    assert snapback_dispatcher._evidence_allows_auto() is True
    monkeypatch.delenv("STERLING_SNAPBACK_EVIDENCE_WAIVED")
    assert snapback_dispatcher._evidence_allows_auto("sim:USR-A") is True   # no real money
    monkeypatch.setattr(snapback_validation, "is_promoted", lambda: True)
    assert snapback_dispatcher._evidence_allows_auto() is True


def test_evidence_gate_blocks_auto_but_not_a_click():
    from app.services.snapback_readiness import LiveConditions

    c = LiveConditions(auto_blockers=["evidence_not_promoted"])
    assert c.manual_eligible_now is True and c.live_eligible is True
    assert c.auto_available is False


# ── M14: a rejected order may be retried at once ─────────────────────────────
@pytest.mark.parametrize("status,filled,dead", [
    ("REJECTED", 0, True), ("CANCELLED", 0, True), ("CANCELLED", 25, False), ("OPEN", 0, False),
])
def test_only_a_dead_unfilled_order_releases_the_duplicate_guard(monkeypatch, status, filled, dead):
    from app.api.v1.endpoints import kite as ep
    from app.core.auth import UserContext

    async def fake_run(user, fn):
        return [{"status": status, "filled_quantity": filled}]

    monkeypatch.setattr(ep, "_run", fake_run)
    assert asyncio.run(ep._order_died_unfilled(UserContext(user_id="U", username="u", role="user"), "O1")) is dead


def test_unreadable_history_keeps_the_duplicate_guard(monkeypatch):
    from app.api.v1.endpoints import kite as ep
    from app.core.auth import UserContext

    async def fake_run(user, fn):
        raise RuntimeError("broker down")

    monkeypatch.setattr(ep, "_run", fake_run)
    assert asyncio.run(ep._order_died_unfilled(UserContext(user_id="U", username="u", role="user"), "O1")) is False


def test_forget_idempotency_drops_the_record():
    live_safety.record_idempotency("k1", "O1")
    live_safety.forget_idempotency("k1")
    assert live_safety.check_idempotency("k1") is None
