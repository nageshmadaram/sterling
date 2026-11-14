"""Verification tests for Telegram single welcome message and debounced health status."""
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.services.notifications import telegram_kite as tk


@pytest.fixture(autouse=True)
def mock_legacy_send_for_rendering_only(monkeypatch):
    # This module tests card copy and formatting, not the durable routing
    # database; the real lease is integration-tested in the cutover suite.
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def allow(uid):
        yield True
    monkeypatch.setattr('app.services.notifications.telegram_legacy_delivery_guard.legacy_send',allow)


def test_welcome_card_contains_login_broker_and_only_enabled_strategies(monkeypatch):
    """Welcome card must show clean login info, correct broker icon, and ONLY enabled strategies."""
    monkeypatch.setattr(tk, "connection_state", lambda uid=tk.UID: "CONNECTED")
    mock_acct = MagicMock()
    mock_acct.user_name = "Nagesh Madaram"
    mock_acct.kite_user_id = "NM1234"
    monkeypatch.setattr(tk, "_active_account", lambda uid=tk.UID: mock_acct)
    monkeypatch.setattr(tk, "_get_tma_url", lambda: "https://test.trycloudflare.com/tma")
    monkeypatch.setattr(tk, "alerts_enabled", lambda uid=tk.UID: True)
    monkeypatch.setattr(tk, "_mode_label", lambda uid=tk.UID: "PAPER")

    # SuperTrend, Snapback, Gamma Unwind enabled; others disabled
    def _is_strat_enabled(uid, strat):
        return strat in {"snapback", "gamma_move"}
    monkeypatch.setattr(tk, "_strategy_enabled", _is_strat_enabled)

    monkeypatch.setattr(tk, "_active_rows", lambda uid=tk.UID: [1, 2, 3])
    monkeypatch.setattr(tk, "_ready_rows", lambda uid=tk.UID: [1])

    card = tk.build_welcome_text()

    # Calm home card: mode, broker, toggles, signals, enabled strategies only.
    assert "<b>STERLING</b>  ·  <code>PAPER</code>" in card
    assert "🟢 Kite connected" in card and "Nagesh Madaram <code>NM1234</code>" in card
    assert "🔴" not in card
    assert "🔔 Alerts on" in card and ("ALGO on" in card or "ALGO off" in card)
    assert "📡 3 SuperTrend signals  ·  1 fresh" in card
    assert "🎯 SuperTrend  ·  Snapback  ·  Gamma Unwind" in card
    for disabled in ("Adaptive Edge", "Intraday Pack", "Opening Vol Leaders", "Value-Flow Navigator"):
        assert disabled not in card
    # No noise: the old banner, URL dump and operator id are gone.
    assert "STERLING DESK" not in card and "trycloudflare" not in card and "(admin)" not in card
    assert len(card.splitlines()) <= 10


def test_offline_broker_points_to_controls(monkeypatch):
    monkeypatch.setattr(tk, "connection_state", lambda uid=tk.UID: "OFFLINE")
    monkeypatch.setattr(tk, "_active_account", lambda uid=tk.UID: None)
    monkeypatch.setattr(tk, "_active_rows", lambda uid=tk.UID: [])
    monkeypatch.setattr(tk, "_ready_rows", lambda uid=tk.UID: [])
    card = tk.build_welcome_text()
    assert "🔴 Kite offline" in card and "Log in to Kite" in card
    assert "No active SuperTrend signals" in card


def test_live_health_and_kite_status_use_welcome_card(monkeypatch):
    monkeypatch.setattr(tk, "build_welcome_text", lambda uid=tk.UID: "MOCK_WELCOME_TEXT")
    assert tk.build_kite_status_text() == "MOCK_WELCOME_TEXT"
    assert tk.live_health_text() == "MOCK_WELCOME_TEXT"


@pytest.mark.asyncio
async def test_lifecycle_delivery_attaches_menu_for_welcome_events(monkeypatch):
    """When a LIVE BOOT or LIVE STATUS event is delivered, it must attach kite_menu_kb()."""
    mock_event = MagicMock()
    mock_event.event_id = "EVT-100"
    mock_event.event_type = "LIVE STATUS"
    mock_event.severity = "INFO"
    mock_event.strategy = "Sterling"
    mock_event.delivered_to = []

    monkeypatch.setattr("app.services.notifications.telegram_lifecycle.due", lambda uid, **kw: [mock_event])
    marked = []
    monkeypatch.setattr("app.services.notifications.telegram_lifecycle.mark_delivered", lambda eid, dest: marked.append((eid, dest)))
    monkeypatch.setattr("app.services.notifications.telegram_lifecycle.complete_if_delivered", lambda *a: None)

    sent_messages = []
    async def _mock_send(text, chat_id, reply_markup=None):
        sent_messages.append({"text": text, "chat_id": chat_id, "reply_markup": reply_markup})
        return {"ok": True}

    monkeypatch.setattr(tk, "_send", _mock_send)
    monkeypatch.setattr(tk._tg, "TELEGRAM_TOKEN", "mock_tok")
    monkeypatch.setattr(tk._tg, "TELEGRAM_CHAT_ID", "12345")
    tk._last_welcome_sent_time.clear()

    # Drain lifecycle
    await tk._drain_lifecycle(tk.UID, [], use_legacy=True)

    assert len(sent_messages) == 1
    # Menu must be present
    assert sent_messages[0]["reply_markup"] is not None
    # Verify buttons in menu
    keyboard = sent_messages[0]["reply_markup"]["inline_keyboard"]
    all_btn_texts = [btn["text"] for row in keyboard for btn in row]
    assert "📡 Signals" in all_btn_texts
    for label in ("📡 Signals", "📊 Positions", "💰 P&L", "📜 Orders", "📈 Markets", "⚙️ Controls"):
        assert label in all_btn_texts

    # Second drain immediately afterwards must be debounced (no second send to chat)
    mock_event2 = MagicMock()
    mock_event2.event_id = "EVT-101"
    mock_event2.event_type = "LIVE READY"
    mock_event2.severity = "INFO"
    mock_event2.strategy = "Sterling"
    mock_event2.delivered_to = []
    monkeypatch.setattr("app.services.notifications.telegram_lifecycle.due", lambda uid, **kw: [mock_event2])

    await tk._drain_lifecycle(tk.UID, [], use_legacy=True)
    # Still 1 send! Duplicate suppressed.
    assert len(sent_messages) == 1
