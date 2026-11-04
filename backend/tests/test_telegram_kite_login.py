"""Kite login from Telegram: one tap, then reply with the 6-digit code."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.exchanges.kite import assisted_login
from app.services.notifications import telegram_kite as desk, telegram_kite_login as kl

ACCT = SimpleNamespace(id="KITE-1", user_id="USR-F", label="Family Kite", kite_user_id="AB1234",
                       is_paper=False, has_credentials=True)


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    kl._pending.clear()
    assisted_login.attempts.clear()
    desk._desk_messages.clear()
    shown = []
    async def show(text, chat_id, kb=None, *, message_id=None):
        shown.append((text, kb, message_id))
        return {"ok": True, "result": {"message_id": message_id or 70}}
    monkeypatch.setattr(desk, "_show", show)
    monkeypatch.setattr(desk, "_delete", AsyncMock())
    monkeypatch.setattr(kl, "_POLL_S", 0)
    yield shown
    for task in list(kl._watchers):
        task.cancel()
    kl._pending.clear()
    assisted_login.attempts.clear()


def _labels(kb):
    return [b["text"] for row in kb["inline_keyboard"] for b in row]


@pytest.mark.asyncio
async def test_no_saved_login_points_to_the_browser(monkeypatch, fresh):
    monkeypatch.setattr(kl, "loginable_accounts", lambda: [])
    await kl.start("123", 5)
    text, kb, _ = fresh[-1]
    assert "No live Kite account has a saved user ID and password" in text
    assert "🌐 Log in in browser" in _labels(kb)


@pytest.mark.asyncio
async def test_one_tap_starts_assisted_login_with_the_saved_password(monkeypatch, fresh):
    monkeypatch.setattr(kl, "loginable_accounts", lambda: [ACCT])
    monkeypatch.setattr(kl, "saved_login", lambda uid, aid: ("AB1234", "s3cret", "fernet:v1"))
    started = {}
    def start(user_id, account_id, username, password, version, **kw):
        started.update(user_id=user_id, account_id=account_id, username=username, password=password, version=version)
        value = assisted_login.Attempt("att-1", user_id, account_id, username)
        assisted_login.attempts[value.id] = value
        return value
    monkeypatch.setattr(assisted_login, "start", start)
    await kl.start("123", 5)
    assert started == {"user_id": "USR-F", "account_id": "KITE-1", "username": "AB1234",
                       "password": "s3cret", "version": "fernet:v1"}
    assert "Signing in with your saved password" in fresh[-1][0]
    assert "s3cret" not in str(fresh)
    assert kl._pending["123"]["attempt"] == "att-1"


@pytest.mark.asyncio
async def test_several_accounts_offer_a_choice(monkeypatch, fresh):
    other = SimpleNamespace(**{**ACCT.__dict__, "id": "KITE-2", "label": "Second"})
    monkeypatch.setattr(kl, "loginable_accounts", lambda: [ACCT, other])
    await kl.start("123", 5)
    text, kb, _ = fresh[-1]
    assert "Which account?" in text
    assert [r[0]["callback_data"] for r in kb["inline_keyboard"][:2]] == ["kal|KITE-1", "kal|KITE-2"]


def _waiting(phase="awaiting_totp"):
    value = assisted_login.Attempt("att-1", "USR-F", "KITE-1", "AB1234", phase=phase)
    assisted_login.attempts[value.id] = value
    kl._pending["123"] = {"attempt": value.id, "message_id": 70, "user_id": "USR-F", "username": "AB1234"}
    return value


@pytest.mark.asyncio
async def test_the_code_reply_is_submitted_and_deleted_from_the_chat(fresh):
    value = _waiting()
    assert await kl.take_code("123", "123 456", 99) is True
    desk._delete.assert_awaited_once_with("123", 99)
    assert value.otp.get_nowait() == "123456"
    assert value.phase == "verifying_totp"
    assert "Verifying your code" in fresh[-1][0] and "123456" not in str(fresh)


@pytest.mark.asyncio
async def test_other_messages_are_not_mistaken_for_a_code(fresh):
    _waiting()
    assert await kl.take_code("123", "/menu", 99) is False
    assert await kl.take_code("123", "12345", 99) is False
    kl._pending.clear()
    assert await kl.take_code("123", "123456", 99) is False      # no login waiting


@pytest.mark.asyncio
async def test_a_code_before_the_prompt_is_not_submitted(fresh):
    value = _waiting(phase="submitting_password")
    assert await kl.take_code("123", "123456", 99) is True
    assert value.otp.empty() and "Not ready for a code yet" in fresh[-1][0]


@pytest.mark.asyncio
async def test_the_watcher_asks_for_the_code_reasks_after_a_rejection_and_reports_success(fresh):
    value = _waiting(phase="submitting_password")
    task = asyncio.create_task(kl._watch("123", "att-1"))
    async def until(predicate):
        for _ in range(200):
            await asyncio.sleep(0)
            if predicate():
                return
        raise AssertionError("watcher did not react")
    value.phase = "awaiting_totp"
    await until(lambda: any("Reply with the <b>6-digit code</b>" in t for t, *_ in fresh))
    kl._pending["123"]["submitted"] = True
    kl._pending["123"]["codes"] = 1
    value.phase = "verifying_totp"
    await asyncio.sleep(0); await asyncio.sleep(0)
    value.phase = "awaiting_totp"
    await until(lambda: any("did not accept that code" in t for t, *_ in fresh))
    value.phase = "done"
    await until(lambda: task.done())
    text, kb, mid = fresh[-1]
    assert "Kite connected" in text and mid == 70
    assert "123" not in kl._pending


@pytest.mark.asyncio
async def test_a_failed_login_offers_retry_and_the_browser(fresh):
    value = _waiting(phase="failed")
    value.message = "Kite rejected the saved user ID or password."
    await kl._watch("123", "att-1")
    text, kb, _ = fresh[-1]
    assert "did not finish" in text and "rejected the saved" in text
    assert {"🔑 Log in to Kite", "🌐 Log in in browser"} <= set(_labels(kb))


@pytest.mark.asyncio
async def test_cancel_stops_the_browser_login(fresh):
    value = _waiting()
    async def forever():
        await asyncio.sleep(3600)
    value.task = asyncio.create_task(forever())
    await kl.cancel("123", 70)
    assert value.task.cancelled() and value.phase == "cancelled"
    assert "cancelled" in fresh[-1][0] and "123" not in kl._pending


@pytest.mark.asyncio
async def test_desk_routes_the_buttons_and_the_code(monkeypatch):
    start, cancel, take = AsyncMock(), AsyncMock(), AsyncMock(return_value=True)
    monkeypatch.setattr(kl, "start", start)
    monkeypatch.setattr(kl, "cancel", cancel)
    monkeypatch.setattr(kl, "take_code", take)
    monkeypatch.setattr(desk, "_answer_cb", AsyncMock())
    await desk.handle_kite_callback("123", 70, "cb", "kal|KITE-1")
    start.assert_awaited_once_with("123", 70, "KITE-1")
    await desk.handle_kite_callback("123", 70, "cb", "kalx")
    cancel.assert_awaited_once_with("123", 70, "")
    await desk.handle_text_command("123", "654321", 99)
    take.assert_awaited_once_with("123", "654321", 99)


@pytest.mark.asyncio
async def test_morning_reminder_carries_the_login_button(monkeypatch):
    from datetime import datetime as real_datetime, timedelta, timezone
    from app.services.exchanges.kite import auth
    from app.services.notifications import telegram
    sent = {}
    async def send(text, parse_mode="HTML", reply_markup=None):
        sent.update(text=text, kb=reply_markup)
        return True
    monkeypatch.setattr(telegram, "send", send)
    monkeypatch.setattr(kl, "loginable_accounts", lambda: [ACCT])
    class Monday(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime(2026, 11, 2, 8, 45, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    monkeypatch.setattr("datetime.datetime", Monday)
    auth._login_reminded.clear()
    acct = SimpleNamespace(id="KITE-1", label="Family <Kite>", is_paper=False, access_token_enc="", token_expires_at=None)
    await auth._remind_daily_login(acct)
    assert sent["kb"] == {"inline_keyboard": [[{"text": "🔑 Log in to Kite", "callback_data": "kal|KITE-1"}]]}
    assert "reply with your 6-digit code" in sent["text"] and "Family &lt;Kite&gt;" in sent["text"]


@pytest.mark.asyncio
async def test_a_second_nudge_comes_at_nine_and_never_more(monkeypatch):
    from datetime import datetime as real_datetime, timedelta, timezone
    from app.services.exchanges.kite import auth
    from app.services.notifications import telegram
    sent = []
    async def send(text, parse_mode="HTML", reply_markup=None):
        sent.append(text)
        return True
    monkeypatch.setattr(telegram, "send", send)
    monkeypatch.setattr(kl, "loginable_accounts", lambda: [ACCT])
    clock = {"t": (8, 35)}
    class Clock(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime(2026, 11, 2, *clock["t"], tzinfo=timezone(timedelta(hours=5, minutes=30)))
    monkeypatch.setattr("datetime.datetime", Clock)
    auth._login_reminded.clear()
    acct = SimpleNamespace(id="KITE-1", label="Kite", is_paper=False, access_token_enc="", token_expires_at=None)
    for t in [(8, 35), (8, 45), (9, 2), (9, 20), (11, 0)]:
        clock["t"] = t
        await auth._remind_daily_login(acct)
    assert len(sent) == 2
    assert "before 09:15" in sent[0] and "before 09:15" in sent[1]


def test_offline_desk_leads_with_the_login_button(monkeypatch):
    monkeypatch.setattr(desk, "connection_state", lambda uid=None: "OFFLINE")
    monkeypatch.setattr(desk, "_get_tma_url", lambda: "")
    monkeypatch.setattr("app.services.public_access.status", lambda: {})
    assert desk.kite_menu_kb()["inline_keyboard"][0] == [{"text": "🔑 Log in to Kite", "callback_data": "kal"}]
    monkeypatch.setattr(desk, "connection_state", lambda uid=None: "CONNECTED")
    assert "kal" not in str(desk.kite_menu_kb())


async def _until(predicate):
    for _ in range(400):
        await asyncio.sleep(0)
        if predicate():
            return
    raise AssertionError("watcher did not react")


@pytest.mark.asyncio
async def test_a_rejection_between_two_polls_still_asks_again(fresh):
    value = _waiting(phase="awaiting_totp")
    task = asyncio.create_task(kl._watch("123", "att-1"))
    await _until(lambda: any("Reply with the <b>6-digit code</b>" in t for t, *_ in fresh))
    # Code sent and rejected without the watcher ever seeing verifying_totp.
    assert await kl.take_code("123", "123456", 99) is True
    value.otp.get_nowait()
    value.phase = "awaiting_totp"
    await _until(lambda: any("did not accept that code" in t for t, *_ in fresh))
    value.phase = "cancelled"
    await _until(lambda: task.done())


@pytest.mark.asyncio
async def test_a_prompt_lost_to_the_network_is_sent_again(fresh, monkeypatch):
    calls = []
    async def flaky(text, chat_id, kb=None, *, message_id=None):
        calls.append(text)
        if len(calls) == 1:
            return {}        # transport failure: _api swallowed a ConnectError
        fresh.append((text, kb, message_id))
        return {"ok": True, "result": {"message_id": 70}}
    monkeypatch.setattr(desk, "_show", flaky)
    value = _waiting(phase="awaiting_totp")
    task = asyncio.create_task(kl._watch("123", "att-1"))
    await _until(lambda: any("Reply with the <b>6-digit code</b>" in t for t, *_ in fresh))
    assert len(calls) >= 2
    value.phase = "cancelled"
    await _until(lambda: task.done())
