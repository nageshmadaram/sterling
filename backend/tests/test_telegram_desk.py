"""The redesigned Telegram desk: one message that navigation edits in place."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.notifications import telegram_bot as bot, telegram_kite as desk


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    desk._desk_messages.clear()
    monkeypatch.setattr(desk, "_answer_cb", AsyncMock())
    monkeypatch.setattr(desk, "_active_account", lambda uid=desk.UID: None)
    monkeypatch.setattr(desk, "_active_rows", lambda uid=desk.UID: [])
    monkeypatch.setattr(desk, "_ready_rows", lambda uid=desk.UID: [])
    monkeypatch.setattr(desk, "alerts_enabled", lambda uid=desk.UID: True)
    monkeypatch.setattr(desk, "set_alerts_enabled", lambda *a: None)
    monkeypatch.setattr(desk, "_get_tma_url", lambda: "")
    monkeypatch.setattr("app.services.public_access.status", lambda: {"app_url": "https://app.example.test"})
    monkeypatch.setattr("app.services.kite_engine.state.get_config", lambda uid: SimpleNamespace(auto_execute=False))
    yield
    desk._desk_messages.clear()


def _labels(kb):
    return [b["text"] for row in kb["inline_keyboard"] for b in row]


def test_home_is_six_doors_refresh_and_the_app():
    kb = desk.kite_menu_kb()
    assert _labels(kb) == ["📡 Signals", "📊 Positions", "💰 P&L", "📜 Orders",
                           "📈 Markets", "⚙️ Controls", "↻ Refresh", "↗ Open Sterling"]


@pytest.mark.parametrize("kb", [desk.markets_kb, desk.controls_kb, desk.strategies_kb, desk.orders_kb,
                                lambda: desk.quick_order_card()[1], desk._back_kb])
def test_every_screen_ends_with_home(kb):
    assert kb()["inline_keyboard"][-1][0] == {"text": "← Home", "callback_data": "kmenu"}


@pytest.mark.asyncio
async def test_navigation_edits_the_desk_message_in_place(monkeypatch):
    send = AsyncMock(return_value={"ok": True, "result": {"message_id": 50}})
    edit = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(desk, "_send", send)
    monkeypatch.setattr(desk, "_edit", edit)
    await desk.handle_text_command("123", "/menu")             # posts the desk
    await desk.handle_kite_callback("123", 50, "cb", "kctl")   # edits it
    await desk.handle_kite_callback("123", 50, "cb", "kmk")
    await desk.handle_kite_callback("123", 50, "cb", "kmenu")
    assert send.await_count == 1 and edit.await_count == 3
    assert "CONTROLS" in edit.await_args_list[0].args[2]
    assert "MARKETS" in edit.await_args_list[1].args[2]


@pytest.mark.asyncio
async def test_buttons_under_a_trade_alert_never_overwrite_the_alert(monkeypatch):
    send = AsyncMock(return_value={"ok": True, "result": {"message_id": 51}})
    edit = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(desk, "_send", send)
    monkeypatch.setattr(desk, "_edit", edit)
    await desk.handle_kite_callback("123", 7, "cb", "kctl")    # 7 = an alert message
    edit.assert_not_awaited()
    send.assert_awaited_once()
    assert 51 in desk._desk_messages["123"]


@pytest.mark.asyncio
async def test_refresh_with_no_change_does_not_post_a_new_message(monkeypatch):
    desk._remember_desk("123", {"result": {"message_id": 50}})
    send = AsyncMock()
    monkeypatch.setattr(desk, "_send", send)
    monkeypatch.setattr(desk, "_edit", AsyncMock(return_value={"ok": False, "description": "Bad Request: message is not modified"}))
    await desk.handle_kite_callback("123", 50, "cb", "kmenu")
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_edit_that_fails_falls_back_to_a_new_desk(monkeypatch):
    desk._remember_desk("123", {"result": {"message_id": 50}})
    send = AsyncMock(return_value={"ok": True, "result": {"message_id": 60}})
    monkeypatch.setattr(desk, "_send", send)
    monkeypatch.setattr(desk, "_edit", AsyncMock(return_value={"ok": False, "description": "message to edit not found"}))
    await desk.handle_kite_callback("123", 50, "cb", "kmenu")
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_muting_alerts_stays_on_controls_and_says_what_changed(monkeypatch):
    desk._remember_desk("123", {"result": {"message_id": 50}})
    edit = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(desk, "_edit", edit)
    monkeypatch.setattr(desk, "alerts_enabled", lambda uid=desk.UID: False)
    await desk.handle_kite_callback("123", 50, "cb", "kalert")
    text, kb = edit.await_args.args[2], edit.await_args.args[3]
    assert "CONTROLS" in text and "Trade alerts always arrive" in text
    assert "🔔 Unmute signal alerts" in _labels(kb)


@pytest.mark.asyncio
async def test_cancel_keeps_a_way_home(monkeypatch):
    edit = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(desk, "_edit", edit)
    await desk.handle_kite_callback("123", 50, "cb", "kno|nothing")
    assert "Nothing was sent" in edit.await_args.args[2]
    assert edit.await_args.args[3]["inline_keyboard"][-1][0]["callback_data"] == "kmenu"


@pytest.mark.asyncio
@pytest.mark.parametrize("command", [c["command"] for c in bot.COMMANDS])
async def test_every_advertised_command_has_a_screen(monkeypatch, command):
    sent = []
    async def capture(text, chat_id, kb=None):
        sent.append(text)
        return {"ok": True}
    monkeypatch.setattr(desk, "_send", capture)
    for name in ("build_kite_signals_text", "build_kite_positions_text", "build_kite_pnl_text", "build_kite_orders_text"):
        monkeypatch.setattr(desk, name, AsyncMock(return_value=name))
    for name in ("signals_kb", "positions_kb"):
        monkeypatch.setattr(desk, name, AsyncMock(return_value={"inline_keyboard": []}))
    monkeypatch.setattr(desk, "checked_broker_login_card", AsyncMock(return_value=("login", {})))
    monkeypatch.setattr(desk, "_request_scan", AsyncMock())
    monkeypatch.setattr(desk, "live_health_text", lambda: "health")
    await desk.handle_text_command("123", "/" + command)
    assert not any("don't know that one" in text for text in sent)


def test_the_command_list_is_short():
    assert len(bot.COMMANDS) <= 15
    assert {"menu", "signals", "positions", "pnl", "orders", "markets", "controls", "panic", "help"} <= {
        c["command"] for c in bot.COMMANDS}


def test_a_rejected_token_backs_off_and_alerts_the_operator_once(monkeypatch):
    emitted = []
    from app.services.notifications import notification_router as nr
    monkeypatch.setattr(nr.notification_router, "emit", lambda uid, **kw: emitted.append((uid, kw)))
    bot._invalid_token_alerted.clear()
    assert bot._backoff_delay({"status": 401}) == 60.0
    assert bot._backoff_delay({"status": 500}) == 5.0
    bot._alert_invalid_token("123:revoked")
    bot._alert_invalid_token("123:revoked")
    assert len(emitted) == 1
    uid, kw = emitted[0]
    assert kw["severity"] == "CRITICAL" and "System bot" in kw["next_action"] and "123:revoked" not in str(kw)
    bot._alert_invalid_token("123:replaced-but-also-bad")
    assert len(emitted) == 2
    bot._invalid_token_alerted.clear()


@pytest.mark.asyncio
async def test_poll_loop_raises_the_alert_on_401(monkeypatch):
    import asyncio
    monkeypatch.setattr(bot._tg, "TELEGRAM_TOKEN", "123:revoked")
    monkeypatch.setattr(bot._tg, "TELEGRAM_CHAT_ID", "4242")
    alerted = []
    monkeypatch.setattr(bot, "_alert_invalid_token", lambda token: alerted.append(token))
    async def reply(method, payload, **kwargs):
        return {"ok": False, "status": 401, "description": "Unauthorized"}
    monkeypatch.setattr(bot, "_api", reply)
    async def stop(delay):
        assert delay == 60.0
        raise asyncio.CancelledError()
    monkeypatch.setattr(bot.asyncio, "sleep", stop)
    with pytest.raises(asyncio.CancelledError):
        await bot.poll_loop()
    assert alerted == ["123:revoked"]
