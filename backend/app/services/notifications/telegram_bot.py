"""Private administrator-only Telegram bot: platform diagnostics, no broker actions."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import httpx

from app.services.notifications import telegram as _tg

log = logging.getLogger(__name__)
_API = "https://api.telegram.org"
COMMANDS = [
    {'command': command, 'description': description}
    for command, description in (
        ('menu', 'SterlingHQ administration menu'),
        ('health', 'Platform health summary'),
        ('deployments', 'Release versions and announcement status'),
        ('approvals', 'Telegram enrollment review count'),
        ('help', 'Administrator bot instructions'),
    )
]
_poll_status = {"state": "starting", "error_code": "", "last_poll_at_ms": None,
                "last_update_at_ms": None, "commands_registered": False}


def poll_status() -> dict:
    status = dict(_poll_status)
    if status["state"] == "polling" and time.time() * 1000 - (status["last_poll_at_ms"] or 0) > 90_000:
        status["state"] = "stalled"
    return status


def failure_code(response: dict) -> str:
    status = response.get("status")
    return {401: "INVALID_TOKEN", 403: "ACCESS_DENIED", 409: "POLL_CONFLICT",
            429: "RATE_LIMITED"}.get(status, "NETWORK_ERROR" if not status else "TELEGRAM_ERROR")


async def _api(method: str, payload: dict, timeout: float = 35.0) -> dict:
    if not _tg.TELEGRAM_TOKEN:
        return {}
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.post(
                f"{_API}/bot{_tg.TELEGRAM_TOKEN}/{method}",
                json=payload,
            )
        try:
            body = response.json()
        except Exception:  # noqa: BLE001
            body = {}
        if response.status_code != 200 or not bool(body.get("ok")):
            description = str(body.get("description") or "")[:160]
            log.warning(
                "telegram API %s failed status=%s description=%s",
                method,
                response.status_code,
                description,
            )
            return {
                "ok": False,
                "status": response.status_code,
                "description": description,
                "parameters": body.get("parameters") or {},
            }
        return body
    except Exception as exc:
        # Never log ``exc`` verbatim: transport errors can embed the request URL,
        # and the URL carries the bot token.
        log.debug("telegram API %s error: %s", method, type(exc).__name__)
        return {}


_PARSE_ERROR_MARKERS = (
    "can't parse entities",
    "can't find end of the entity",
    "unsupported start tag",
    "unexpected end tag",
    "can't parse message text",
    "too long",
)


def _is_format_rejection(response: dict) -> bool:
    if not isinstance(response, dict) or response.get("ok") or response.get("status") != 400:
        return False
    lowered = str(response.get("description") or "").lower()
    return any(marker in lowered for marker in _PARSE_ERROR_MARKERS)


def _plain_payload(payload: dict) -> dict:
    """Same message as unformatted text, clipped to Telegram's limit."""
    from app.services.notifications import lifecycle_format as fmt

    plain = dict(payload)
    plain.pop("parse_mode", None)
    plain["text"] = fmt.to_plain(str(payload.get("text") or ""))[: fmt.TELEGRAM_MAX_CHARS - 1]
    return plain


async def _send(text: str, chat_id: str, reply_markup: Optional[dict] = None) -> dict:
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    response = await _api("sendMessage", payload)
    if _is_format_rejection(response):
        # A formatting defect may degrade an alert's look, never suppress it.
        response = await _api("sendMessage", _plain_payload(payload))
    return response


async def _edit(
    chat_id: str,
    message_id: int,
    text: str,
    reply_markup: Optional[dict] = None,
) -> dict:
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    response = await _api("editMessageText", payload)
    if _is_format_rejection(response):
        response = await _api("editMessageText", _plain_payload(payload))
    return response


async def _delete(chat_id: str, message_id: int) -> dict:
    return await _api("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


async def _answer_cb(callback_id: str, text: str = "") -> None:
    await _api("answerCallbackQuery", {
        "callback_query_id": callback_id,
        "text": text,
    })


def _btn(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


def _authorized_controller(chat_id: str, sender_id: str) -> bool:
    """The control bot is private-chat only.

    Telegram group chat IDs identify the room, not the person pressing an order
    button. Requiring both chat and sender to equal the configured private-chat
    ID prevents every group member from inheriting trading authority.
    """
    configured = str(_tg.TELEGRAM_CHAT_ID or "").strip()
    return bool(
        configured
        and str(chat_id or "").strip() == configured
        and str(sender_id or "").strip() == configured
    )


def _admin_navigation(section: str = 'menu') -> dict:
    if section == 'menu':
        rows = [[_btn('🚀 Deployments', 'admin:deployments'), _btn('🩺 Platform health', 'admin:health')],
                [_btn('👥 Access reviews', 'admin:approvals'), _btn('❓ Help', 'admin:help')]]
    else:
        rows = [[_btn('↻ Refresh', 'admin:' + section), _btn('🏠 Main menu', 'admin:menu')]]
    from app.services.notifications.telegram_navigation import web_url
    url=web_url('admin')
    if url:rows.append([{'text':'🌐 Open Administration','url':url}])
    return {'inline_keyboard': rows}


async def _admin_reply(chat_id: str, action: str) -> None:
    """No Kite broker, trading, credential or cross-tenant command path."""
    section = action.removeprefix('/').removeprefix('admin:').split('@', 1)[0]
    if section in ('start', 'menu', 'home'):
        text = ('🏠 SterlingHQ administration\n\n'
                'Deployments, platform health and Telegram access reviews. Choose a section below.\n'
                'Manage users and approvals in the SterlingHQ web console. No broker actions are available here.')
        section = 'menu'
    elif section == 'health':
        from app.services import db
        text = ('🩺 Platform health\nControl-plane storage: ' + ('Available' if db.is_available() else 'Unavailable') +
                '\nAdmin bot: ' + poll_status()['state'].replace('_', ' ') +
                '\nThis is platform health, not evidence of broker connectivity or protected positions.')
    elif section in ('deployments', 'approvals'):
        try:
            from app.services.notifications import telegram_admin_desk as desk
            text = desk.deployments() if section == 'deployments' else desk.approvals()
        except Exception:
            text = 'This status could not be verified. Open SterlingHQ Administration and try Refresh later.'
    else:
        section = 'help'
        text = ('❓ Administrator help\n'
                '/deployments — frontend/backend versions and announcement delivery\n'
                '/approvals — verified enrollment and dashboard request counts\n'
                '/health — platform storage and bot polling\n'
                '/menu — return home\n\n'
                'This admin bot does not manage Kite trading or customer logins. '
                'Customer account data, credentials, orders and trading/risk controls are not exposed. '
                'Approve users only in Administration → Telegram → User access.')
    await _send(text, chat_id, _admin_navigation(section))


async def _handle_update(update: dict) -> None:
    """Strictly private administrator sender and chat; never respond to other users."""
    configured_chat = str(_tg.TELEGRAM_CHAT_ID or '').strip()
    if not configured_chat:
        return
    if 'message' in update:
        message = update['message']
        if not isinstance(message, dict):
            return
        chat_id = str(message.get('chat', {}).get('id', ''))
        sender_id = str(message.get('from', {}).get('id', ''))
        if not _authorized_controller(chat_id, sender_id):
            return
        raw = str(message.get('text') or '').strip().split(' ',1)[0].lower()
        await _admin_reply(chat_id, raw)
        return
    if 'callback_query' in update:
        callback = update['callback_query']
        if not isinstance(callback, dict):
            return
        message = callback.get('message') or {}
        chat_id = str(message.get('chat', {}).get('id', ''))
        sender_id = str(callback.get('from', {}).get('id', ''))
        callback_id = str(callback.get('id') or '')
        if not _authorized_controller(chat_id, sender_id):
            return
        if callback_id:
            await _answer_cb(callback_id)
        action = str(callback.get('data') or '')
        await _admin_reply(chat_id, action if action.startswith('admin:') else '')


async def _poll_failure_code(response: dict) -> str:
    """Explain Telegram 409 without mutating ownership of the bot.

    A previous deployment's webhook and a second getUpdates worker both
    produce 409. The fixes differ: do not blindly delete an external webhook
    or stop another worker, and never consume update backlog in diagnostics.
    """
    code = failure_code(response)
    if code != "POLL_CONFLICT":
        return code
    probe = await _api("getWebhookInfo", {}, timeout=8)
    if probe.get("ok") and str((probe.get("result") or {}).get("url") or ""):
        return "WEBHOOK_ACTIVE"
    return code


#: A rejected token stays rejected until someone replaces it; retrying every
#: few seconds only floods the log (2026-11-01: 7 hours of 401s, nobody told).
_INVALID_TOKEN_RETRY_S = 60.0
_invalid_token_alerted: set[str] = set()


def _alert_invalid_token(token: str) -> None:
    """Tell the operator once per token that Telegram rejected it (HTTP 401)."""
    import hashlib

    fingerprint = hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()[:12]
    if fingerprint in _invalid_token_alerted:
        return
    _invalid_token_alerted.add(fingerprint)
    log.error("Telegram rejected the system bot token (401): alerts and /menu are down until it is "
              "replaced in Administration → Telegram → System bot")
    try:
        from app.core.auth import DEFAULT_USER_ID
        from app.services.notifications.notification_router import notification_router

        notification_router.emit(
            DEFAULT_USER_ID,
            severity="CRITICAL",
            category="system",
            title="Telegram bot token rejected",
            what_happened=("Telegram returned 401 Unauthorized for the SterlingHQ bot token, usually because it "
                           "was revoked or regenerated in @BotFather. Telegram alerts and the /menu desk "
                           "are not working."),
            next_action=("Open Administration → Telegram → System bot, paste the current token from "
                         "@BotFather and press Test and save."),
            affected=("Telegram alerts", "Telegram desk"),
            dedupe_key=f"telegram:invalid_token:{fingerprint}",
            source="telegram",
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("Telegram invalid-token alert not routed: %s", type(exc).__name__)


def _backoff_delay(response: dict) -> float:
    if response.get("status") == 401:
        return _INVALID_TOKEN_RETRY_S
    retry_after = (response.get("parameters") or {}).get("retry_after")
    try:
        delay = float(retry_after or 5.0)
    except (TypeError, ValueError):
        delay = 5.0
    return max(1.0, min(delay, 30.0))


async def _skip_backlog() -> tuple[Optional[int], dict]:
    """Next offset past every update queued while the process was down.

    Telegram re-delivers unconfirmed updates for ~24 h.  Replaying them after a
    restart would re-run stale button presses (toggle alerts, re-open a confirm
    screen for a position that no longer exists).  Commands issued while the bot
    was offline are intentionally dropped; the operator simply presses again.
    Returns ``(None, response)`` when the backlog could not be read.
    """
    response = await _api("getUpdates", {"offset": -1, "timeout": 0}, timeout=15)
    if not response.get("ok"):
        return None, response
    result = response.get("result") or []
    if not result:
        return 0, response
    return max(int(u.get("update_id", 0)) for u in result) + 1, response


async def poll_loop() -> None:
    """Long-poll Telegram and dispatch every authorized update to the Kite desk."""
    offset: Optional[int] = None
    configuration = None
    next_registration = 0.0
    menu_url = None
    next_menu_registration = 0.0
    next_menu_refresh = 0.0
    log.info('Administrator Telegram poll loop started')
    from app.services.notifications import telegram_poll_ownership as _ownership
    while True:
        if not _tg.TELEGRAM_TOKEN or not str(_tg.TELEGRAM_CHAT_ID or "").strip():
            _poll_status.update(state="waiting_configuration", error_code="MISSING_CONFIGURATION")
            await asyncio.sleep(15)
            continue
        current = (_tg.TELEGRAM_TOKEN, str(_tg.TELEGRAM_CHAT_ID).strip())
        if current != configuration:
            configuration, offset, next_registration = current, None, 0.0
            menu_url, next_menu_registration = None, 0.0
            next_menu_refresh = 0.0
            _poll_status.update(commands_registered=False, last_poll_at_ms=None, last_update_at_ms=None)
        try:
            await _ownership.require_current()
            if not _poll_status["commands_registered"] and time.monotonic() >= next_registration:
                registration = await _api("setMyCommands", {"commands": COMMANDS}, timeout=10)
                _poll_status["commands_registered"] = bool(registration.get("ok"))
                next_registration = time.monotonic() + 60
            from app.services.notifications import telegram_kite
            current_menu_url = telegram_kite._get_tma_url()
            if (current_menu_url != menu_url or time.monotonic() >= next_menu_refresh) and time.monotonic() >= next_menu_registration:
                button = ({"type":"web_app", "text":"SterlingHQ desk", "web_app":{"url":current_menu_url}}
                          if current_menu_url else {"type":"commands"})
                changed = await _api("setChatMenuButton", {"menu_button":button}, timeout=10)
                if changed.get("ok"):
                    menu_url = current_menu_url
                    next_menu_refresh = time.monotonic() + 300
                    _poll_status["mini_app_menu_registered"] = bool(current_menu_url)
                next_menu_registration = time.monotonic() + (0 if changed.get("ok") else 60)
            if offset is None:
                await _ownership.require_current()
                offset, backlog = await _skip_backlog()
                await _ownership.require_current()
                if offset is None:
                    _poll_status.update(state="error", error_code=await _poll_failure_code(backlog))
                    if backlog.get("status") == 401:
                        _alert_invalid_token(configuration[0])
                    await asyncio.sleep(30 if backlog.get("status") == 409 else _backoff_delay(backlog))
                    continue
            await _ownership.require_current()
            response = await _api(
                "getUpdates",
                {"offset": offset, "timeout": 30, "allowed_updates": ["message", "callback_query"]},
                timeout=40,
            )
            if not response.get("ok"):
                _poll_status.update(state="error", error_code=await _poll_failure_code(response))
                if response.get("status") == 401:
                    _alert_invalid_token(configuration[0])
                await asyncio.sleep(30 if response.get("status") == 409 else _backoff_delay(response))
                continue
            await _ownership.require_current()
            if configuration[0] != _tg.TELEGRAM_TOKEN:
                raise _ownership.PollOwnershipLost('Admin bot token rotated during polling')
            _poll_status.update(state='polling', error_code='', last_poll_at_ms=int(time.time() * 1000))
            for update in response.get('result', []):
                await _ownership.require_current()  # fence each update after await
                if configuration[0] != _tg.TELEGRAM_TOKEN:
                    raise _ownership.PollOwnershipLost('Admin bot token changed before dispatch')
                offset = max(offset, update.get("update_id", 0) + 1)
                _poll_status["last_update_at_ms"] = int(time.time() * 1000)
                try:
                    await _handle_update(update)
                except Exception as exc:
                    log.warning("Telegram update handler error: %s", type(exc).__name__)
        except _ownership.PollOwnershipLost:
            raise  # outer fenced supervisor cancels/re-acquires; never dispatch stale owner
        except Exception as exc:
            _poll_status.update(state='error', error_code='HANDLER_ERROR')
            log.debug("Telegram getUpdates error: %s", type(exc).__name__)
            await asyncio.sleep(5)

