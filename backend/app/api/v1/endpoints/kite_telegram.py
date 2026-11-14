"""
Kite-specific Telegram alert targets — per-user CRUD + test.

Kite supports dedicated Telegram bot and chat configurations. Each
user can register multiple alert *targets* (``{bot_token, chat_id}``); enabled
targets receive the Kite engine's outbound signal alerts (see
``services/notifications/telegram_kite.py::push_kite_alerts``).

Every route is scoped to the calling user (``get_current_user``), mirroring
``kite.py``. Bot tokens are encrypted at rest (reusing the Kite-account credential
encryption) and NEVER returned raw — responses expose only a 6-char hint.

This part is OUTBOUND alerts + test + management only; the interactive ``/kite``
control bot remains isolated from execution alert bots.
"""
from __future__ import annotations

import asyncio
import html
import os
import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool, ConfigDict

from app.core.configuration_access import require_configuration
from app.core.auth import UserContext, get_current_user
from app.core.logging import get_logger
from app.services.notifications import kite_telegram_store as store

log = get_logger(__name__)
router = APIRouter(prefix="/kite/telegram", tags=["kite"])


# ─── Schemas ──────────────────────────────────────────────────────────────────
class TargetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    bot_token: str
    chat_id: str
    enabled: bool = True


class TargetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Optional[str] = None
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None
    enabled: Optional[bool] = None


class TargetOut(BaseModel):
    id: str
    label: str
    chat_id: str
    bot_token_hint: str
    bot_token_set: bool
    enabled: bool
    reachable: bool
    credential_error: str = ""
    #: Delivered by the shared Sterling bot (only a chat ID is stored).
    system_bot: bool = False


class TargetListResponse(BaseModel):
    targets: List[TargetOut]


class OkResponse(BaseModel):
    ok: bool = True


class AlertPreferences(BaseModel):
    signal_alerts_enabled: StrictBool


@router.put("/preferences")
async def update_preferences(body: AlertPreferences, user: UserContext = Depends(get_current_user)) -> AlertPreferences:
    from app.services.notifications import telegram_kite
    from app.services import db

    db.set_config_strict(f"kite_tg_alerts_enabled:{user.user_id}", "1" if body.signal_alerts_enabled else "0")
    return body


@router.get("/status")
async def telegram_status(user: UserContext = Depends(get_current_user)) -> dict:
    from app.services.notifications import telegram as transport, telegram_bot, telegram_kite, telegram_lifecycle

    targets = store.list_targets(user.user_id)
    owner = user.user_id == telegram_kite.UID and user.role == "admin"
    control = telegram_bot.poll_status() if owner else {"state": "not_available_this_user"}
    if owner:
        control["configured"] = bool(transport.TELEGRAM_TOKEN and transport.TELEGRAM_CHAT_ID)
        control["private_chat"] = str(transport.TELEGRAM_CHAT_ID or "").isdigit()
    summary = await asyncio.to_thread(telegram_lifecycle.pending_summary, user.user_id)
    from app.services import public_access
    return {
        "public_access": public_access.status(),
        "control": control,
        "alert_targets": len(targets),
        "enabled_alert_targets": sum(t.enabled for t in targets),
        "unreadable_alert_targets": sum(bool(t.credential_error) for t in targets),
        "queued_lifecycle_alerts": int(summary.get("pending") or 0),
        "signal_alerts_enabled": telegram_kite.alerts_enabled(user.user_id),
    }


@router.post("/control/check")
async def check_control(user: UserContext = Depends(get_current_user)) -> dict:
    """Read-only Telegram probes; never poll, send messages or change trading mode."""
    from app.services.notifications import telegram as transport, telegram_bot, telegram_kite

    if user.user_id != telegram_kite.UID or user.role != "admin":
        raise HTTPException(403, "Control bot diagnostics belong to its configured operator.")
    if not transport.TELEGRAM_TOKEN or not transport.TELEGRAM_CHAT_ID:
        return {"ok": False, "error_code": "MISSING_CONFIGURATION", "message": "Configure the control bot token and private chat on the server."}
    for method, payload in (
        ("getMe", {}), ("getChat", {"chat_id": transport.TELEGRAM_CHAT_ID}),
        ("getWebhookInfo", {}), ("getMyCommands", {}),
    ):
        response = await telegram_bot._api(method, payload, timeout=10)
        if not response.get("ok"):
            code = telegram_bot.failure_code(response)
            messages = {"INVALID_TOKEN": "Bot token is invalid or revoked.", "ACCESS_DENIED": "The bot cannot access its configured chat.",
                        "NETWORK_ERROR": "Telegram could not be reached.", "POLL_CONFLICT": "Another bot process or webhook owns Telegram updates."}
            return {"ok": False, "error_code": code, "message": messages.get(code, "Telegram rejected the configuration check.")}
        result = response.get("result") or {}
        if method == "getChat" and result.get("type") != "private":
            return {"ok": False, "error_code": "PRIVATE_CHAT_REQUIRED", "message": "Trading controls require the operator's private chat. Groups can receive alerts."}
        if method == "getWebhookInfo" and result.get("url"):
            return {"ok": False, "error_code": "WEBHOOK_ACTIVE", "message": "A webhook is active for this bot. Use a dedicated bot for Sterling polling."}
        if method == "getMyCommands":
            installed = {row.get("command") for row in result}
            expected = {row["command"] for row in telegram_bot.COMMANDS}
            if installed != expected:
                return {"ok": False, "error_code": "STALE_COMMANDS", "message": "The Telegram command menu is out of date. The Sterling worker will refresh it; use /menu."}
    polling = telegram_bot.poll_status()
    # getMe/getChat/getMyCommands prove credentials and settings, not that a
    # Telegram worker is actually receiving updates. Report a 409 poll
    # conflict, stalled worker or missing worker as an actionable failure.
    if polling.get("state") != "polling" or not polling.get("commands_registered"):
        state = polling.get("state")
        code = polling.get("error_code") or (
            "POLL_STALLED" if state == "stalled" else
            "WORKER_STARTING" if state == "starting" else
            "MISSING_CONFIGURATION" if state == "waiting_configuration" else
            "POLLING_UNAVAILABLE"
        )
        messages = {
            "POLL_CONFLICT": "Another process is polling this bot token. Stop the duplicate poller; do not reset the bot token.",
            "WEBHOOK_ACTIVE": "A webhook is handling updates for this bot, so Sterling long-polling cannot receive commands. Reconfigure the old webhook owner or explicitly migrate the bot to Sterling polling.",
            "POLL_STALLED": "Telegram polling has stalled. Check the backend and Telegram worker logs.",
            "RATE_LIMITED": "Telegram rate-limited this bot; polling will retry.",
            "NETWORK_ERROR": "The backend cannot reach Telegram; polling will retry.",
            "WORKER_STARTING": "Telegram worker is still starting. Check again after it begins polling.",
            "MISSING_CONFIGURATION": "Configure the control bot token and private chat on the backend.",
            "POLLING_UNAVAILABLE": "Telegram worker is not receiving updates; check backend logs and webhook/poll conflicts.",
        }
        return {"ok": False, "error_code": code,
                "message": messages.get(code, "Telegram polling is not healthy."),
                "polling": polling}
    return {"ok": True, "error_code": "",
            "message": "Bot credentials and live polling verified. Use /menu in Telegram.",
            "polling": polling}


# ─── System bot (the operator's primary bot: system alerts and /menu control) ──
_TOKEN_SHAPE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$")


class SystemBotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: Blank or omitted keeps the current value.
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None


def _require_operator(user: UserContext) -> None:
    from app.services.notifications import telegram_kite

    if user.user_id != telegram_kite.UID or user.role != "admin":
        raise HTTPException(403, "The system Telegram bot belongs to the administrator.")


def _env_overrides() -> dict:
    return {
        "bot_token": bool((os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or "").strip()),
        "chat_id": bool((os.getenv("TELEGRAM_CHAT_ID") or "").strip()),
    }


def _system_view() -> dict:
    from app.services import db
    from app.services.notifications import telegram as transport

    token = str(transport.TELEGRAM_TOKEN or "")
    env = _env_overrides()
    return {
        "configured": bool(token and str(transport.TELEGRAM_CHAT_ID or "").strip()),
        "token_hint": token[-6:] if token else "",
        "chat_id": str(transport.TELEGRAM_CHAT_ID or ""),
        "source": "environment" if env["bot_token"] else ("database" if token else "none"),
        "env_overrides": env,
        "verified": db.get_config("telegram_verified") == "1",
    }


@router.get("/system")
async def get_system_bot(user: UserContext = Depends(get_current_user)) -> dict:
    """The primary bot's token (hint only) and chat, and where they come from."""
    _require_operator(user)
    return {**_system_view(), **(await bot_link())}


@router.post("/system/test")
async def test_system_bot(user: UserContext = Depends(get_current_user)) -> dict:
    """Explicitly test outbound delivery. Does not change bot configuration.

    An accepted test message is NOT proof that the /menu poller is healthy.
    """
    from app.services.notifications import telegram as transport

    _require_operator(user)
    token = str(transport.TELEGRAM_TOKEN or "").strip()
    chat = str(transport.TELEGRAM_CHAT_ID or "").strip()
    if not token or not chat:
        return {"ok": False, "error_code": "MISSING_CONFIGURATION",
                "message": "System bot token or chat is not configured."}
    accepted = await store.send_via(
        token, chat,
        "✅ <b>Sterling system bot delivery test.</b> "
        "This confirms sending only. Check bot connection to verify /menu polling.",
    )
    return {"ok": bool(accepted),
            "error_code": "" if accepted else "SEND_FAILED",
            "message": (
                "Telegram accepted the test message. Confirm it arrived on your phone."
                if accepted else
                "Telegram did not accept a test message for the configured bot/chat. "
                "Check credentials, chat permissions and backend connectivity."
            )}


@router.put("/system")
async def update_system_bot(body: SystemBotIn, user: UserContext = Depends(get_current_user)) -> dict:
    """Replace the primary bot token and/or chat, e.g. after a /revoke in BotFather.

    Nothing is saved unless Telegram accepts a confirmation message with the new
    pair, so a typo cannot silently cut off CRITICAL alerts. Values set in
    backend/.env override the stored ones and cannot be changed here.
    """
    from app.core.security import encrypt
    from app.services import db
    from app.services.notifications import telegram as transport

    _require_operator(user)
    new_token = (body.bot_token or "").strip()
    new_chat = (body.chat_id or "").strip()
    if not new_token and not new_chat:
        raise HTTPException(400, "Enter a new bot token, a new chat ID, or both.")
    env = _env_overrides()
    for field, given in (("bot_token", new_token), ("chat_id", new_chat)):
        if given and env[field]:
            name = "TELEGRAM_BOT_TOKEN/TELEGRAM_TOKEN" if field == "bot_token" else "TELEGRAM_CHAT_ID"
            raise HTTPException(409, f"{name} is set in the server environment (backend/.env) and overrides "
                                     "this setting. Remove it there and restart, then update it here.")
    if new_token and not _TOKEN_SHAPE.match(new_token):
        raise HTTPException(400, "That is not a bot token. BotFather gives one like 123456789:ABC-DEF…")
    token = new_token or str(transport.TELEGRAM_TOKEN or "")
    chat = new_chat or str(transport.TELEGRAM_CHAT_ID or "").strip()
    if not token or not chat:
        raise HTTPException(400, "Both a bot token and a chat ID are needed.")
    ok = await store.send_via(token, chat, "✅ <b>Sterling system bot updated.</b> System alerts and /menu now use this bot.")
    if not ok:
        raise HTTPException(400, "Telegram did not accept a message with these details. Check the token and chat ID, "
                                 "and press Start in the chat with the bot. Nothing was changed.")
    if new_token:
        db.set_config_strict("telegram_bot_token", encrypt(token))
    if new_chat:
        db.set_config_strict("telegram_chat_id", chat)
    db.set_config_strict("telegram_verified", "1")
    transport.restore_legacy_config_from_store()   # the control-bot poller picks up the change itself
    if new_token:
        store.rotate_bot_token(new_token)          # user destinations on the same bot
    log.warning("System Telegram bot updated by %s (token %s, chat %s)", user.user_id,
                "replaced" if new_token else "unchanged", "replaced" if new_chat else "unchanged")
    return _system_view()


def _to_out(t: "store.Target") -> TargetOut:
    return TargetOut(
        id=t.id,
        label=t.label,
        chat_id=t.chat_id,
        bot_token_hint=t.token_hint(),
        bot_token_set=t.bot_token_set,
        enabled=t.enabled,
        reachable=t.reachable and not getattr(t, "credential_error", ""),
        credential_error=getattr(t, "credential_error", ""),
        system_bot=bool(getattr(t, "system_bot", False)),
    )


# ─── Sterling-bot recipients: the admin links each user's chat ID ─────────────
_CHAT_SHAPE = re.compile(r"^-?\d{4,20}$")
_bot_username_cache: dict = {}


async def _bot_username(token: str) -> str:
    """@username of the system bot, for the link users open to press Start."""
    if not token:
        return ""
    if token not in _bot_username_cache:
        from app.services.notifications import telegram_bot

        result = (await telegram_bot._api("getMe", {}, timeout=8)).get("result") or {}
        if not result.get("username"):
            return ""
        _bot_username_cache.clear()
        _bot_username_cache[token] = str(result["username"])
    return _bot_username_cache[token]


async def bot_link() -> dict:
    from app.services.notifications import telegram as transport

    username = await _bot_username(str(transport.TELEGRAM_TOKEN or ""))
    return {"bot_username": username, "bot_link": f"https://t.me/{username}" if username else ""}


def mask_chat(chat_id: str) -> str:
    chat = str(chat_id or "")
    return "••••" + chat[-4:] if len(chat) > 4 else chat


@router.get("/me")
async def get_own_chat(user: UserContext = Depends(get_current_user)) -> dict:
    """Read-only: whether the administrator linked the caller's Telegram chat.

    Users cannot add or change it; only the administrator manages recipients.
    """
    if getattr(user, "view", "") or getattr(user, "owner_uid", ""):
        raise HTTPException(403, "Telegram alerts are set from the live view.")
    t = store.own_chat(user.user_id)
    return {
        "linked": t is not None,
        "chat_id_masked": mask_chat(t.chat_id) if t else "",
        "reachable": bool(t and t.reachable),
        #: Paused by the administrator; alerts are not sent until resumed.
        "paused": bool(t and not t.enabled),
        **(await bot_link()),
    }


def reject_migrated_legacy_target(user_id: str) -> None:
    """Historic bot targets are audit evidence after user-bot migration."""
    from app.services.auth import telegram_user_policy as policy
    try:
        mode = policy.alert_route_status(user_id)['mode']
    except Exception:
        raise HTTPException(503, 'Telegram route policy unavailable; target changes denied.') from None
    if mode == 'user_bot':
        raise HTTPException(409, 'This Sterling user is migrated to the verified user bot. Legacy Telegram destinations are read-only.')


# ─── Routes ───────────────────────────────────────────────────────────────────
@router.get("")
async def list_targets(user: UserContext = Depends(get_current_user)) -> TargetListResponse:
    require_configuration(user, 'telegram')
    return TargetListResponse(targets=[_to_out(t) for t in store.list_targets(user.user_id)])


@router.post("")
async def create_target(body: TargetIn, user: UserContext = Depends(get_current_user)) -> TargetOut:
    require_configuration(user, 'telegram', 'create', administrator_only=True)
    reject_migrated_legacy_target(user.user_id)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user.user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration has activated; legacy target remains read-only.')
        t = store.add(user.user_id,label=body.label,bot_token=body.bot_token,
                      chat_id=body.chat_id,enabled=body.enabled)
    return _to_out(t)


@router.put("/{target_id}")
async def update_target(target_id: str, body: TargetPatch,
                        user: UserContext = Depends(get_current_user)) -> TargetOut:
    require_configuration(user, 'telegram', 'recipients', target_id)
    if body.bot_token is not None:
        require_configuration(user, 'telegram', 'update', target_id, administrator_only=True)
    reject_migrated_legacy_target(user.user_id)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user.user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration has activated; legacy target remains read-only.')
        t = store.update(user.user_id,target_id,label=body.label,
                         bot_token=body.bot_token,chat_id=body.chat_id,
                         enabled=body.enabled)
    if t is None:
        raise HTTPException(404, "Kite telegram target not found")
    return _to_out(t)


@router.delete("/{target_id}")
async def delete_target(target_id: str, user: UserContext = Depends(get_current_user)) -> OkResponse:
    require_configuration(user, 'telegram', 'update', target_id, administrator_only=True)
    reject_migrated_legacy_target(user.user_id)
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user.user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram migration has activated; legacy target remains read-only.')
        deleted = store.delete(user.user_id,target_id)
    if not deleted:
        raise HTTPException(404, 'Kite telegram target not found')
    return OkResponse(ok=True)


@router.post("/{target_id}/test")
async def test_target(target_id: str, user: UserContext = Depends(get_current_user)) -> TargetOut:
    require_configuration(user, 'telegram', 'test', target_id)
    reject_migrated_legacy_target(user.user_id)
    t = store.get(user.user_id, target_id)
    if t is None:
        raise HTTPException(404, "Kite telegram target not found")
    if not (t.bot_token_set and t.chat_id):
        raise HTTPException(400, "Target is missing a bot token or chat id.")
    if getattr(t, "credential_error", ""):
        raise HTTPException(409, t.credential_error)
    label = t.label or "Kite alerts"
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    async with guard.legacy_send(user.user_id) as permitted:
        if not permitted:
            raise HTTPException(409, 'Telegram legacy route changed while testing.')
        ok = await store.send_via(
            t.bot_token, t.chat_id,
            f'✅ Kite alerts connected — <b>{html.escape(label)}</b>',
        )
    updated = store.set_reachable(user.user_id, target_id, ok) or t
    return _to_out(updated)
