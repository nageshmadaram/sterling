"""
Simple sliding-window rate limiter for expensive endpoints.
Uses in-process deque — lightweight, no Redis needed.
Not for multi-worker deployments (use Redis-backed limiter there).
"""
import os
import time
from collections import deque, defaultdict
from typing import Dict, Deque

from fastapi import Request, HTTPException


class SlidingWindowRateLimiter:
    """
    Tracks call timestamps per key in a sliding time window.
    Thread-safe for asyncio (single-process uvicorn).
    """

    def __init__(self, max_calls: int, window_seconds: float) -> None:
        self._max = max_calls
        self._window = window_seconds
        self._store: Dict[str, Deque[float]] = defaultdict(deque)

    def is_allowed(self, key: str) -> bool:
        now = time.monotonic()
        window_start = now - self._window
        q = self._store[key]
        # Evict old timestamps
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self._max:
            return False
        q.append(now)
        return True

    def remaining(self, key: str) -> int:
        now = time.monotonic()
        window_start = now - self._window
        q = self._store[key]
        while q and q[0] < window_start:
            q.popleft()
        return max(0, self._max - len(q))


# Rate limiters for specific endpoint groups
_run_all_limiter = SlidingWindowRateLimiter(max_calls=6, window_seconds=60)      # 6/min
_run_once_limiter = SlidingWindowRateLimiter(max_calls=20, window_seconds=60)    # 20/min
_backtest_limiter = SlidingWindowRateLimiter(max_calls=10, window_seconds=60)    # 10/min
_login_limiter = SlidingWindowRateLimiter(max_calls=10, window_seconds=60)       # 10/min
_refresh_limiter = SlidingWindowRateLimiter(max_calls=30, window_seconds=60)
_mfa_limiter = SlidingWindowRateLimiter(max_calls=30, window_seconds=60)     # 30/min


def _is_production() -> bool:
    from app.core import runtime_env
    return runtime_env.is_production()


def _client_key(request: Request) -> str:
    """Identify client by IP. Falls back to 'unknown'.

    Forwarded headers are ignored unless the directly connected peer is an
    explicitly configured, trusted reverse proxy."""
    return limiter_client_key(request)


def check_run_all(request: Request) -> None:
    if not _is_production():
        return
    key = _client_key(request)
    if not _run_all_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: run-all max 6/min. Use /watchlist for passive monitoring.",
        )


def check_run_once(request: Request) -> None:
    if not _is_production():
        return
    key = _client_key(request)
    if not _run_once_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: run-once max 20/min.",
        )


def check_backtest(request: Request) -> None:
    if not _is_production():
        return
    key = _client_key(request)
    if not _backtest_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded: backtest max 10/min.",
        )


def _is_trusted_proxy(host: str) -> bool:
    """Trust only exact proxy IPs explicitly configured by the operator.

    A private or loopback peer is NOT proof of reverse-proxy identity: a client
    on the same LAN could otherwise rotate X-Forwarded-For to evade login limits.
    Configure STERLING_RATE_LIMIT_TRUSTED_PROXIES only for a proxy that strips or
    rewrites inbound forwarding headers and appends the real source address.
    """
    import ipaddress

    try:
        peer = ipaddress.ip_address((host or "").strip())
    except ValueError:
        return False
    configured = os.environ.get("STERLING_RATE_LIMIT_TRUSTED_PROXIES", "")
    for raw in configured.split(","):
        try:
            if peer == ipaddress.ip_address(raw.strip()):
                return True
        except ValueError:
            continue
    return False


def limiter_client_key(request: Request) -> str:
    """The address to rate-limit a login/refresh attempt against.

    Directly connected peer by default. Only an explicitly allow-listed reverse
    proxy may provide X-Forwarded-For. Use its LAST address, which the trusted
    proxy must append itself after validating the inbound request. All earlier
    addresses are client-supplied and ignored. Absent an explicit trusted-proxy
    configuration, no forwarded headers are used.
    """
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded and _is_trusted_proxy(peer):
        import ipaddress

        last = forwarded.split(",")[-1].strip()
        try:
            ipaddress.ip_address(last)
        except ValueError:
            return peer
        return str(ipaddress.ip_address(last))
    return peer


def check_login(request: Request) -> None:
    """Rate-limit password login in every environment.

    Keyed by :func:`limiter_client_key`: the directly connected peer, or the
    last forwarding hop appended by an explicitly trusted reverse proxy.
    An arbitrary client-supplied X-Forwarded-For is never trusted.
    """
    key = limiter_client_key(request)
    if not _login_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts. Try again later.",
        )


def check_mfa(request: Request) -> None:
    """Separate transport ceiling; durable per-user limits are in the MFA store."""
    if not _mfa_limiter.is_allowed(limiter_client_key(request)):
        raise HTTPException(status_code=429, detail='Too many authenticator requests. Try again later.')


def check_refresh(request: Request) -> None:
    """Rate-limit refresh-token exchange in every environment (token-guessing guard)."""
    key = limiter_client_key(request)
    if not _refresh_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Too many token refresh attempts. Try again later.",
        )
