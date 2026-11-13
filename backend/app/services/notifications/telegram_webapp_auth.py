"""Validate Telegram Mini App signatures and map the Telegram account to a Sterling user.

The controller chat (``TELEGRAM_CHAT_ID``) is the operator and maps to the
default administrator. Any other Telegram account is accepted only when an
administrator has linked that chat to an active Sterling user (the user's
system-bot destination in ``kite_telegram_store``); it then acts as that user,
exactly as if they had signed in with their password.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import time
from typing import Any, Optional
from urllib.parse import parse_qsl
from fastapi import HTTPException, Request
from app.core.auth import DEFAULT_USER_ID, UserContext, get_current_user

_INVALID = 'Mini App authorization expired or invalid. Reopen it from your Sterling bot.'


def telegram_user_id(raw: str, token: str, *, now: float | None = None) -> int:
    """The Telegram user id from signed initData; 401 when unsigned, stale or malformed."""
    try:
        if not raw or len(raw) > 8192 or not token:
            raise ValueError()
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True)
        fields = dict(pairs)
        if len(fields) != len(pairs): raise ValueError()
        supplied = fields.pop('hash')
        check = '\n'.join(f'{key}={value}' for key, value in sorted(fields.items()))
        secret = hmac.new(b'WebAppData', token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, supplied): raise ValueError()
        age = (time.time() if now is None else now) - int(fields['auth_date'])
        if not -30 <= age <= 3600: raise ValueError()
        user = json.loads(fields['user'])
        ident = user.get('id')
        if type(ident) is not int or ident <= 0:
            raise ValueError()
        return ident
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(401, _INVALID) from None


def verify_init_data(raw: str, token: str, controller: str, *, now: float | None = None) -> None:
    """Signed initData from the controller chat only."""
    if not controller.isdigit() or str(telegram_user_id(raw, token, now=now)) != controller:
        raise HTTPException(401, _INVALID)


def linked_user(telegram_id: int) -> Optional[Any]:
    """The active Sterling user whose enabled Telegram link is this chat, if exactly one."""
    from app.services.auth import user_store
    from app.services.notifications import kite_telegram_store as store

    chat = str(telegram_id)
    matches = []
    for user in user_store.all_users():
        if not user.is_active:
            continue
        target = store.own_chat(user.id)
        if target is not None and target.enabled and target.chat_id == chat:
            matches.append(user)
    # The same chat linked to two users is ambiguous: refuse rather than guess.
    return matches[0] if len(matches) == 1 else None


def resolve_user(raw: str) -> Any:
    """Verify initData and return the Sterling user record it stands for."""
    from app.services.auth import user_store
    from app.services.notifications import telegram

    ident = telegram_user_id(raw, telegram.TELEGRAM_TOKEN)
    user_store.bootstrap()
    controller = str(telegram.TELEGRAM_CHAT_ID or '')
    if controller.isdigit() and str(ident) == controller:
        user = user_store.get_by_id(DEFAULT_USER_ID)
        if user is None or not user.is_active or user.role != 'admin':
            raise HTTPException(403, 'Sterling operator account is unavailable.')
        return user
    user = linked_user(ident)
    if user is None:
        raise HTTPException(403, f'This Telegram account is not linked to a Sterling user. '
                                 f'Ask your administrator to link Telegram chat ID {ident}.')
    return user


async def tma_user(request: Request) -> UserContext:
    if request.headers.get('X-Sterling-View', '').lower() == 'simulation':
        raise HTTPException(403, 'Mini App broker controls are available in Live view only.')
    raw = request.headers.get('X-Telegram-Init-Data', '')
    # Signed Telegram launch data proves Telegram identity, not completed Sterling MFA.
    # Never give direct API authority on initData alone, even for controller chat.
    if not request.headers.get('Authorization', '').startswith('Bearer '):
        raise HTTPException(401, 'Complete Sterling authenticator verification first.')
    context = await get_current_user(request)
    if raw:
        linked = resolve_user(raw)
        if linked.id != context.user_id:
            raise HTTPException(403, 'Telegram account does not match verified session.')
    return context
