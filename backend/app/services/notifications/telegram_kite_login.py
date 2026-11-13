"""Kite login from the Telegram desk: one tap, then reply with the 6-digit code.

Runs the existing assisted login (saved Kite user ID + password, typed into
Kite's own page by a headless browser) and asks the operator for the
authenticator code in the chat. The human still supplies the second factor:
no TOTP seed is stored and no code is generated here. The code message is
deleted from the chat once read.
"""
from __future__ import annotations

import asyncio
import html
import json
import re
from typing import Optional

from app.core.logging import get_logger

log = get_logger(__name__)

_CODE = re.compile(r"^\s*(\d{3})\s?(\d{3})\s*$")
_POLL_S = 1.0
#: chat_id -> {"attempt": id, "message_id": int, "user_id": str, "username": str}
_pending: dict[str, dict] = {}
_watchers: set[asyncio.Task] = set()


def _btn(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


def _kb(*rows: list) -> dict:
    return {"inline_keyboard": [*rows, [_btn("← Home", "kmenu")]]}


def saved_login(user_id: str, account_id: str) -> tuple[str, str, str]:
    """(username, password, version) saved for the account; blanks when none."""
    from app.core.security import decrypt
    from app.services import db

    raw = db.get_config_strict(f"kite_login_credentials:{user_id}:{account_id}", "")
    if not raw or not raw.startswith("fernet:"):
        return "", "", raw or ""
    value = json.loads(decrypt(raw))
    return str(value.get("username") or ""), str(value.get("password") or ""), raw


def loginable_accounts(user_id: str = "") -> list:
    """Only show explicitly permitted owner accounts in Telegram.

    The admin controller has no broker-login authority and must NEVER list
    every tenant's Kite accounts or saved broker usernames.
    """
    if not user_id:
        return []
    from app.services.auth import account_policy
    from app.services.exchanges.kite import accounts
    try:
        account_policy.require_kite_login(user_id)
    except (PermissionError, account_policy.PolicyUnavailable):
        return []
    out = []
    for acct in accounts.list_accounts(user_id):
        if acct.user_id != user_id or acct.is_paper or not acct.has_credentials:
            continue
        try:
            username, password, _ = saved_login(acct.user_id, acct.id)
        except Exception:  # noqa: BLE001
            continue
        if username and password:
            out.append(acct)
    return out


def login_button(account_id: str = "") -> dict:
    return _btn("🔑 Log in to Kite", f"kal|{account_id}" if account_id else "kal")


async def _send(chat_id: str, message_id: Optional[int], text: str, kb: dict) -> tuple[Optional[int], bool]:
    """(message id, delivered). A transport failure is reported, not raised."""
    from app.services.notifications import telegram_kite as desk

    response = await desk._show(text, chat_id, kb, message_id=message_id)
    result = response.get("result") if isinstance(response, dict) else None
    mid = result.get("message_id") if isinstance(result, dict) else None
    delivered = isinstance(response, dict) and response.get("ok") is not False and bool(response)
    return (mid if isinstance(mid, int) else message_id), delivered


async def _render(chat_id: str, message_id: Optional[int], text: str, kb: dict) -> Optional[int]:
    return (await _send(chat_id, message_id, text, kb))[0]


async def start(chat_id: str, message_id: Optional[int], account_id: str = "") -> None:
    """Begin a login for one account (or offer a choice when several qualify)."""
    from app.services.exchanges.kite import assisted_login
    from app.services.execution_identity_lock import account_lock

    from app.services.notifications.telegram_kite import desk_uid
    candidates = loginable_accounts(desk_uid())
    if account_id:
        candidates = [a for a in candidates if a.id == account_id]
    if not candidates:
        await _render(chat_id, message_id,
                      "🔑 <b>KITE LOGIN</b>\n\nNo live Kite account has a saved user ID and password. "
                      "Save them in Sterling → Connect → Users &amp; Broker Logins, or log in in the browser.",
                      _kb([_btn("🌐 Log in in browser", "klogin")]))
        return
    if len(candidates) > 1:
        rows = [[_btn(f"🔑 {a.label or a.kite_user_id or a.id}", f"kal|{a.id}")] for a in candidates[:6]]
        await _render(chat_id, message_id, "🔑 <b>KITE LOGIN</b>\n\nWhich account?", _kb(*rows))
        return
    acct = candidates[0]
    username, password, version = saved_login(acct.user_id, acct.id)
    async with account_lock(acct.user_id):
        try:
            attempt = assisted_login.start(acct.user_id, acct.id, username, password, version)
        except ValueError as exc:
            await _render(chat_id, message_id, f"🔑 <b>KITE LOGIN</b>\n\n{html.escape(str(exc))}",
                          _kb([_btn("✕ Cancel the running login", f"kalx|{acct.id}")]))
            return
    password = ""
    who = html.escape(username)
    mid = await _render(chat_id, message_id,
                        f"🔑 <b>KITE LOGIN</b>  ·  <code>{who}</code>\n\nSigning in with your saved password…",
                        _kb([_btn("✕ Cancel", "kalx")]))
    _pending[str(chat_id)] = {"attempt": attempt.id, "message_id": mid, "user_id": acct.user_id, "username": username}
    task = asyncio.create_task(_watch(str(chat_id), attempt.id))
    _watchers.add(task)
    task.add_done_callback(_watchers.discard)


async def _watch(chat_id: str, attempt_id: str) -> None:
    """Mirror the attempt's progress into the chat until it finishes."""
    from app.services.exchanges.kite import assisted_login

    # The prompt is keyed to how many codes have been sent, not to a phase
    # seen at a poll: a rejection can go verifying -> awaiting between two
    # polls, and a prompt lost to a network error must be sent again.
    asked_for: Optional[int] = None
    try:
        while True:
            await asyncio.sleep(_POLL_S)
            pending = _pending.get(chat_id)
            attempt = assisted_login.attempts.get(attempt_id)
            if pending is None or pending["attempt"] != attempt_id or attempt is None:
                return
            who = html.escape(pending["username"])
            codes = int(pending.get("codes", 0))
            if attempt.phase == "awaiting_totp" and asked_for != codes:
                _, delivered = await _send(chat_id, pending["message_id"],
                              f"🔑 <b>KITE LOGIN</b>  ·  <code>{who}</code>\n\n"
                              + ("⚠️ Kite did not accept that code. Send a fresh one.\n" if codes
                                 else "Kite accepted your password.\n")
                              + "Reply with the <b>6-digit code</b> from your authenticator app.",
                              _kb([_btn("✕ Cancel", "kalx")]))
                if delivered:
                    asked_for = codes
            elif attempt.phase in assisted_login.TERMINAL:
                _pending.pop(chat_id, None)
                if attempt.phase == "done":
                    text = f"✅ <b>Kite connected</b>  ·  <code>{who}</code>\n\nBroker session saved. Prices and orders are live."
                    kb = _kb([_btn("📊 Positions", "kpos"), _btn("📡 Signals", "ksig")])
                elif attempt.phase == "cancelled":
                    text, kb = "✕ <b>Kite login cancelled.</b>", _kb([login_button(attempt.account_id)])
                else:
                    text = f"⚠️ <b>Kite login did not finish</b>\n\n{html.escape(attempt.message)}"
                    kb = _kb([login_button(attempt.account_id), _btn("🌐 Log in in browser", "klogin")])
                await _render(chat_id, pending["message_id"], text, kb)
                return
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 — the login itself keeps running
        log.warning("Telegram Kite login watcher stopped: %s", type(exc).__name__)


async def take_code(chat_id: str, text: str, message_id: Optional[int]) -> bool:
    """Consume a 6-digit reply while a login waits for it. True when handled."""
    from app.services.exchanges.kite import assisted_login
    from app.services.notifications import telegram_kite as desk

    pending = _pending.get(str(chat_id))
    match = _CODE.match(text or "")
    if pending is None or match is None:
        return False
    code = match.group(1) + match.group(2)
    if message_id is not None:
        try:   # keep the code out of the chat history
            await desk._delete(chat_id, message_id)
        except Exception:  # noqa: BLE001
            pass
    attempt = assisted_login.attempts.get(pending["attempt"])
    if attempt is None or attempt.phase != "awaiting_totp" or not attempt.otp.empty():
        await _render(chat_id, pending["message_id"],
                      "🔑 <b>KITE LOGIN</b>\n\nNot ready for a code yet. Wait for the prompt, then send it.",
                      _kb([_btn("✕ Cancel", "kalx")]))
        return True
    attempt.phase, attempt.message = "verifying_totp", "Submitting your TOTP to Kite…"
    attempt.otp.put_nowait(code)
    pending["submitted"] = True
    pending["codes"] = int(pending.get("codes", 0)) + 1
    code = ""
    await _render(chat_id, pending["message_id"],
                  f"🔑 <b>KITE LOGIN</b>  ·  <code>{html.escape(pending['username'])}</code>\n\nVerifying your code with Kite…",
                  _kb([_btn("✕ Cancel", "kalx")]))
    return True


async def cancel(chat_id: str, message_id: Optional[int], account_id: str = "") -> None:
    from app.services.exchanges.kite import assisted_login

    pending = _pending.pop(str(chat_id), None)
    ids = {pending["attempt"]} if pending else set()
    if account_id:
        ids |= {a.id for a in assisted_login.attempts.values() if a.account_id == account_id}
    for attempt_id in ids:
        attempt = assisted_login.attempts.get(attempt_id)
        if attempt and attempt.task and not attempt.task.done() and attempt.phase not in assisted_login.TERMINAL:
            attempt.task.cancel()
            try:
                await attempt.task
            except asyncio.CancelledError:
                pass
            attempt.phase, attempt.message = "cancelled", "Broker login cancelled."
    await _render(chat_id, message_id, "✕ <b>Kite login cancelled.</b>", _kb([login_button(account_id)]))
