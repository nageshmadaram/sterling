"""Fail-closed API access control for the retired/standalone Syndicate server.

This is NOT the Sterling user login/TOTP implementation. It deliberately refuses
credential and order endpoints unless a separately provisioned high-entropy
operator token is presented. Do not expose the legacy server publicly.
"""
from __future__ import annotations

import hmac
import os
from urllib.parse import urlsplit
from typing import Any


def require_paper_only(*, configured_at_import: bool, runtime_setting: str) -> None:
    """Refuse a second, independent live-order pipeline regardless of API auth.

    Check both the snapshotted startup configuration and the current environment;
    changing PAPER_MODE after module import must never turn paper mode into live.
    """
    if not configured_at_import or runtime_setting.strip().lower() != "true":
        raise RuntimeError(
            "Standalone Syndicate execution is restricted to PAPER_MODE=true. "
            "Live orders require the canonical Sterling broker safety pipeline."
        )


def trusted_cors_origins() -> list[str]:
    """Explicit allowed origins only; same-origin needs no CORS authorization."""
    configured = os.environ.get("SYNDICATE_CORS_ORIGINS", "")
    if not configured.strip():
        return []
    origins: list[str] = []
    for item in configured.split(","):
        origin = item.strip()
        parsed = urlsplit(origin)
        host = (parsed.hostname or "").lower()
        local = host in {"localhost", "127.0.0.1", "::1"}
        if (
            not origin
            or "*" in origin
            or parsed.scheme not in {"https", "http"}
            or (parsed.scheme == "http" and not local)
            or not host
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or origin.endswith("/")
        ):
            raise RuntimeError("Invalid SYNDICATE_CORS_ORIGINS: explicit HTTPS origins required")
        if origin not in origins:
            origins.append(origin)
    return origins


def _operator_secret() -> bytes | None:
    raw = os.environ.get("SYNDICATE_OPERATOR_TOKEN", "")
    # Empty, short, or line-breaking credentials cannot authorize API requests.
    if len(raw) < 32 or any(char.isspace() for char in raw):
        return None
    try:
        return raw.encode("ascii")
    except UnicodeEncodeError:
        return None


class LegacyOperatorGuard:
    """Protect every operational legacy HTTP route before execution.

    The root HTML may still load; its AJAX calls intentionally fail until a
    reviewed token-handling or first-party session adapter is implemented.
    This middleware is not a replacement for multi-user RBAC or TOTP.
    """

    def __init__(self, app: Any):
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        kind = scope.get("type")
        if kind == "lifespan":
            await self.app(scope, receive, send)
            return
        if kind == "websocket":
            # The legacy service has no authenticated WebSocket contract.
            await send({"type": "websocket.close", "code": 4403})
            return
        if kind != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        method = str(scope.get("method", "GET")).upper()

        async def secured_send(message: dict) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {name.lower() for name, _ in headers}
                for name, value in (
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                ):
                    if name not in existing:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        # Every operational route is protected, including /kill-switch and
        # /health. Only the non-sensitive static root can be unauthenticated.
        if path == "/" and method in {"GET", "HEAD"}:
            await self.app(scope, receive, secured_send)
            return

        secret = _operator_secret()
        if secret is None:
            await self._deny(send, 503, b'{"detail":"Legacy API disabled: operator authentication unconfigured"}')
            return

        auth_values = [
            value for name, value in scope.get("headers", [])
            if name.lower() == b"authorization"
        ]
        expected = b"Bearer " + secret
        if len(auth_values) != 1 or not hmac.compare_digest(auth_values[0], expected):
            await self._deny(send, 401, b'{"detail":"Unauthorized"}')
            return
        await self.app(scope, receive, secured_send)

    @staticmethod
    async def _deny(send: Any, status: int, body: bytes) -> None:
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
            (b"referrer-policy", b"no-referrer"),
            (b"x-frame-options", b"DENY"),
        ]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
