"""Interactive Kite login admission, independent from workspace visibility.

No route or bot may authenticate a Kite broker session merely because the user
can view Kite. This capability is owned by the designated Sterling administrator.
"""
from __future__ import annotations

from fastapi import HTTPException

from app.core.auth import UserContext
from app.services.auth import account_policy


def require_login(user: UserContext, account_id: str = ''):
    if getattr(user, 'view', '') or getattr(user, 'owner_uid', ''):
        raise HTTPException(403, 'Kite login management is unavailable in simulation.')
    return require_user_login(user.user_id)


def require_user_login(user_id: str):
    if user_id.startswith('sim:'):
        raise HTTPException(403, 'Simulation tenants cannot manage Kite login.')
    try:
        return account_policy.require_kite_login(user_id)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


def require_credential_management(user: UserContext, action: str, account_id: str = 'own'):
    """One administrator switch governs a Sterling user's own Kite credentials.

    The per-user Kite login grant lets that user add, edit, update and remove
    their own broker credentials and log in. Without it they can do none of
    these. Credentials stay bound to the owning user; every route still looks
    the account up under ``user.user_id``. The designated administrator never
    holds Kite login and keeps its existing configuration-policy path.
    """
    if getattr(user, 'view', '') or getattr(user, 'owner_uid', ''):
        raise HTTPException(403, 'Kite login management is unavailable in simulation.')
    try:
        administrator = account_policy.read(user.user_id).administrator
    except account_policy.PolicyUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    if administrator:
        from app.core.configuration_access import require_configuration
        return require_configuration(user, 'brokers', action, account_id)
    return require_user_login(user.user_id)
