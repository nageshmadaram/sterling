"""
JWT mint / verify — PyJWT, HS256.

Access + refresh tokens carry: ``sub`` (our user id), ``username``, ``role``,
``typ`` (access|refresh), ``ver`` (== ``users.token_version`` — bump it to
invalidate every outstanding token for a user, i.e. logout-all), ``iat``,
``exp``, ``iss`` ("sterling").

Decode always passes an explicit ``algorithms=[...]`` allowlist — this is the
mitigation for the classic JWT algorithm-confusion attack (a token forged with
``alg: none`` or an RS/HS swap is rejected). Signing key comes from
:func:`app.core.security.get_jwt_key`.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict

import jwt

from app.core.security import get_jwt_key

_ALG = "HS256"
_ISS = "sterling"


def _ttl(name: str, default: int) -> int:
    try:
        return int((os.environ.get(name, "") or "").strip() or default)
    except Exception:
        return default


ACCESS_TTL_S = _ttl("STERLING_ACCESS_TTL_S", 10 * 60)          # 10 minutes
REFRESH_TTL_S = _ttl("STERLING_REFRESH_TTL_S", 24 * 60 * 60)  # 24 hours
MAX_MFA_SESSION_S = 24 * 60 * 60  # absolute maximum; refresh cannot renew MFA


class TokenError(Exception):
    """Raised on any invalid/expired/malformed/wrong-type token."""


def _mint(sub: str, username: str, role: str, ver: int, typ: str, ttl: int, *, mfa: bool = False, jti: str = "", auth_time: int | None = None) -> str:
    now = int(time.time())
    payload = {
        "sub": sub,
        "username": username,
        "role": role,
        "typ": typ,
        "ver": int(ver),
        "iat": now,
        "exp": now + ttl,
        "iss": _ISS,
    }
    if mfa:
        stamp = now if auth_time is None else int(auth_time)
        if stamp > now + 30 or now >= stamp + MAX_MFA_SESSION_S:
            raise TokenError('MFA session expired')
        payload['mfa'] = True
        payload['auth_time'] = stamp
        payload['exp'] = min(payload['exp'], stamp + MAX_MFA_SESSION_S)
    if jti:
        payload["jti"] = jti
    return jwt.encode(payload, get_jwt_key(), algorithm=_ALG)


def mint_mfa_challenge(sub: str, username: str, role: str, ver: int, jti: str, ttl: int) -> str:
    return _mint(sub, username, role, ver, "mfa_challenge", ttl, jti=jti)


def mint_access(sub: str, username: str, role: str, ver: int, *, mfa_verified: bool = False, auth_time: int | None = None) -> str:
    return _mint(sub, username, role, ver, "access", ACCESS_TTL_S, mfa=mfa_verified, auth_time=auth_time)


def mint_refresh(sub: str, username: str, role: str, ver: int, *, remembered: bool = False, mfa_verified: bool = False, auth_time: int | None = None) -> str:
    if not remembered:
        return _mint(sub, username, role, ver, "refresh", REFRESH_TTL_S, mfa=mfa_verified, auth_time=auth_time)
    token = _mint(sub, username, role, ver, 'refresh', REFRESH_TTL_S, mfa=mfa_verified, auth_time=auth_time)
    # Decode/re-encode only server-created claims, preserving an explicit finite expiry.
    payload = jwt.decode(token, get_jwt_key(), algorithms=[_ALG], issuer=_ISS)
    payload['remembered'] = True
    return jwt.encode(payload, get_jwt_key(), algorithm=_ALG)


def decode(token: str, expected_typ: str) -> Dict[str, Any]:
    """Verify signature/expiry/issuer and that the token is of ``expected_typ``.

    Raises :class:`TokenError` on any failure. ``algorithms=[_ALG]`` is explicit
    on purpose — never trust the token's own ``alg`` header."""
    try:
        claims = jwt.decode(
            token,
            get_jwt_key(),
            algorithms=[_ALG],
            issuer=_ISS,
            options={"require": ["exp", "iat", "sub", "typ", "ver"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc
    if "exp" not in claims:
        raise TokenError("expiry required for non-remembered credentials")
    if claims.get("typ") != expected_typ:
        raise TokenError(f"expected {expected_typ} token, got {claims.get('typ')!r}")
    if claims.get('mfa') is True:
        auth_time = claims.get('auth_time')
        now = int(time.time())
        if (type(auth_time) is not int or auth_time > now + 30
                or now >= auth_time + MAX_MFA_SESSION_S
                or int(claims['exp']) > auth_time + MAX_MFA_SESSION_S):
            raise TokenError('MFA session expired or invalid')
    return claims
