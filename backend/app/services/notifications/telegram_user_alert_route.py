"""Fail-closed, per-tenant handoff from preserved legacy Telegram recipients.

Never use a missing/revoked user bot grant as a reason to silently send its
broker lifecycle messages via the administrator's historic bot. Routing state
lives in the same SQLite store as the lifecycle outbox and is separate from the
feature grant and from customer broker-account ownership.
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

from app.services.auth import telegram_user_policy as policy
from app.services.notifications import telegram_user_bot as user_bot


def effective_targets(user_id: str, legacy_store) -> tuple[list, bool, int]:
    """Return (targets, is_user_bot_cutover, cutover_ms).

    The caller MUST NOT fall back to the legacy bot on authorization or storage
    failures after cutover. If DB state is unreadable, this raises; caller may
    retain durable events in the outbox but must not send to an unproven chat.
    """
    from app.services.simulation import identity as sim_identity
    user_id = sim_identity.owner_uid(user_id)  # mandatory owner resolution for any caller
    route = policy.alert_route_status(user_id)
    if route['mode'] != 'user_bot':
        return legacy_store.enabled_targets(user_id), False, 0
    token, username, _ = user_bot.config()
    from app.services.notifications import telegram as admin_bot
    grant = policy.for_user(user_id)
    # Even a misconfigured environment or manually restored DB token must not
    # let customer alerts reuse the administrator's control-bot credential.
    if token and token == str(admin_bot.TELEGRAM_TOKEN or ''):
        return [], True, int(route['activated_ms'] or 0)
    with policy.db._conn() as c:
        saved = policy._alert_route(c, user_id)
        if not saved or saved['mode'] != 'user_bot':
            return [], True, int(route['activated_ms'] or 0)
        bound_fingerprint = str(saved['confirmed_bot_fingerprint'] or '')
    if (not token or not username or grant is None or grant.status != 'approved'
            or 'alerts' not in grant.features or not bound_fingerprint
            or hashlib.sha256(token.encode()).hexdigest() != bound_fingerprint):
        return [], True, int(route['activated_ms'] or 0)
    target = SimpleNamespace(
        id='sterling-user-bot', bot_token=token,
        bot_token_enc='userbot-sha256:'+bound_fingerprint,
        chat_id=grant.telegram_id, reachable=True, system_bot=False,
        user_bot_route=True, owner_uid=user_id,
    )
    return [target], True, int(route['activated_ms'] or 0)
