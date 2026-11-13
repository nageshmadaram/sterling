"""Fail-closed API access control for the retired/standalone Syndicate server.

This is NOT the Sterling user login/TOTP implementation. It deliberately refuses
credential and order endpoints unless a separately provisioned high-entropy
operator token is presented. Do not expose the legacy server publicly.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import re
import stat
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from typing import Any


@lru_cache(maxsize=1)
def _legacy_root_csp() -> str:
    """Hash only the static, audited inline CSS/JS distributed with this UI.

    No unsafe-inline, unsafe-eval, remote script sources, untrusted connect
    endpoints or inline handler allowances. If the HTML format changes, fail
    closed until the security policy is reviewed and tests are adjusted.
    """
    source = Path(__file__).resolve().parent / "syndicate_signal_terminal.html"
    content = source.read_text(encoding="utf-8")
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", content, re.I | re.S)
    styles = re.findall(r"<style\b[^>]*>(.*?)</style>", content, re.I | re.S)
    if len(scripts) != 1 or len(styles) != 2:
        raise RuntimeError("Legacy UI CSP cannot be verified")
    # Inline handlers are not covered by script-src hashes; prohibit them.
    from html.parser import HTMLParser

    class _ElementAudit(HTMLParser):
        events = False

        def handle_starttag(self, tag, attrs):
            if any(name.lower().startswith("on") for name, _ in attrs):
                self.events = True

    audit = _ElementAudit()
    audit.feed(content)
    if audit.events:
        raise RuntimeError("Legacy UI has inline event attributes; CSP not approved")

    def hash_source(text: str) -> str:
        value = hashlib.sha256(text.encode("utf-8")).digest()
        return "'sha256-" + base64.b64encode(value).decode("ascii") + "'"

    script_sources = " ".join(hash_source(part) for part in scripts)
    style_sources = " ".join(hash_source(part) for part in styles)
    return (
        "default-src 'none'; "
        "script-src " + script_sources + "; "
        "style-src " + style_sources + "; "
        "connect-src 'self'; img-src 'self' data:; font-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; worker-src 'none'"
    )


_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


def _local_only_request(scope: dict) -> bool:
    """Reject public/LAN/Cloudflare routes to the retired paper-only engine.

    The canonical Sterling API is the only approved remote entry point.
    Reverse proxies on loopback do not establish a trusted remote identity:
    refuse public Hosts and forwarded/proxy identity headers as well.
    """
    peer = scope.get("client")
    if not isinstance(peer, (tuple, list)) or not peer:
        return False
    try:
        address = ipaddress.ip_address(str(peer[0]))
        if getattr(address, "ipv4_mapped", None) is not None:
            address = address.ipv4_mapped
        if not address.is_loopback:
            return False
    except ValueError:
        return False

    headers: dict[bytes, list[bytes]] = {}
    for raw_name, value in scope.get("headers", ()):
        headers.setdefault(raw_name.lower(), []).append(value)
    if any(
        name.startswith(b"x-forwarded-")
        or name.startswith(b"cf-")
        or name in {
            b"forwarded", b"x-real-ip", b"true-client-ip",
            b"x-original-host", b"x-envoy-external-address",
        }
        for name in headers
    ):
        return False
    hosts = headers.get(b"host", [])
    if len(hosts) != 1:
        return False
    try:
        raw_host = hosts[0].decode("ascii")
        host_info = urlsplit("http://" + raw_host)
        host_name = (host_info.hostname or "").lower()
        host_port = host_info.port
    except (UnicodeError, ValueError):
        return False
    if (
        host_name not in {"localhost", "127.0.0.1", "::1"}
        or host_info.username
        or host_info.password
        or host_info.path
        or host_info.query
        or host_info.fragment
    ):
        return False

    origins = headers.get(b"origin", [])
    if len(origins) > 1:
        return False
    if origins:
        try:
            origin = urlsplit(origins[0].decode("ascii"))
            if (
                origin.scheme not in {"http", "https"}
                or (origin.hostname or "").lower() != host_name
                or origin.port != host_port
                or origin.username
                or origin.password
                or origin.path
                or origin.query
                or origin.fragment
            ):
                return False
        except (UnicodeError, ValueError):
            return False
    if b"cross-site" in [
        v.strip().lower() for v in headers.get(b"sec-fetch-site", [])
    ]:
        return False
    return True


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


_BROKER_ENV_KEYS = frozenset({
    "KITE_API_KEY", "KITE_API_SECRET", "KITE_ACCESS_TOKEN",
    "KITE_USER_ID", "KITE_AUTH_MODE",
})


def read_private_broker_env(path: str) -> dict[str, str]:
    """Read ONLY known broker fields from a private, regular non-symlink file.

    Never ingest PAPER_MODE, SYNDICATE_OPERATOR_TOKEN, or arbitrary environment
    variables from a data file. Explicit systemd/process environment wins.
    """
    if not os.path.lexists(path):
        return {}
    if not hasattr(os, "O_NOFOLLOW"):
        raise RuntimeError("Secure broker credential file loading unavailable")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "r", encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_mode & 0o077)
            or info.st_uid != os.geteuid()
        ):
            raise RuntimeError(
                "Legacy broker credential file requires a user-owned 0600 regular file"
            )
        data: dict[str, str] = {}
        for line in file:
            clean = line.strip()
            if not clean or clean.startswith("#") or "=" not in clean:
                continue
            key, _, value = clean.partition("=")
            key = key.strip()
            if key in _BROKER_ENV_KEYS:
                data[key] = value.strip()
        return data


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
    if not (32 <= len(raw) <= 256) or not raw.isascii() or not raw.isprintable():
        return None
    if any(char.isspace() for char in raw):
        return None
    return raw.encode("ascii")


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
        if not _local_only_request(scope):
            await self._deny(send, 403, b'{"detail":"Legacy engine requires local access"}')
            return

        async def secured_send(message: dict) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {name.lower() for name, _ in headers}
                for name, value in (
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-frame-options", b"DENY"),
                    (b"content-security-policy",
                     (_legacy_root_csp() if path == "/" and method in {"GET", "HEAD"}
                      else _API_CSP).encode("ascii")),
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
            (b"content-security-policy", _API_CSP.encode("ascii")),
        ]
        if status == 401:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})
