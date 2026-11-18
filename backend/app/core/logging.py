import logging
import re
import sys
from collections import deque
from itertools import count
from uuid import uuid4
from app.core.config import settings

# ── secret redaction ─────────────────────────────────────────────────────────
# httpx logs every request line at INFO ("HTTP Request: POST
# https://api.telegram.org/bot<TOKEN>/sendMessage"), and records reach stdout, the
# in-memory ring buffer the UI can read, and the websocket log stream.  A bot token
# or broker key must never be written to any of them.
_SECRET_PATTERNS: "list[tuple[re.Pattern[str], str]]" = [
    # Native OAuth redirects carry short-lived codes/state in query strings.
    (re.compile(r"(?i)([?&](?:auth_code|code|state)=)[^&#\s\"']+"), r"\1[redacted]"),
    # Mask Bearer before the field matcher consumes the word and leaves the token.
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [redacted]"),
    (re.compile(r"(?i)([\"']?(?:password|authorization|cookie|set-cookie|api[_-]?key|api[_-]?secret|access[_-]?token|request[_-]?token|refresh[_-]?token|secret|enctoken|checksum)[\"']?\s*[:=]\s*)(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,\"'&}]+)"), r"\1[redacted]"),
    (re.compile(r"bot\d{5,}:[A-Za-z0-9_-]{20,}"), "bot[redacted]"),
    (re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{30,}\b"), "[redacted]"),
    (
        re.compile(
            r"(?i)\b(access[_-]?token|request[_-]?token|refresh[_-]?token|api[_-]?secret|"
            r"api[_-]?key|enctoken|checksum|password|secret|authorization)"
            r"(\s*[=:]\s*)(?!\[redacted\])([A-Za-z0-9._~+/=-]{8,})"
        ),
        r"\1\2[redacted]",
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{10,}"), "bearer [redacted]"),
]


def redact_secrets(text: object) -> str:
    out = str(text if text is not None else "")
    for pattern, repl in _SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


class RedactSecretsFilter(logging.Filter):
    """Rewrite a record so no credential survives into any handler's output."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a broken format string must still be logged
            return True
        cleaned = redact_secrets(message)
        if cleaned != message:
            record.msg = cleaned
            record.args = ()
        if record.exc_info:
            record.exc_text = redact_secrets(logging.Formatter().formatException(record.exc_info))
        if record.stack_info:
            record.stack_info = redact_secrets(record.stack_info)
        return True


_REDACTOR = RedactSecretsFilter()
_NOISY_HTTP_LOGGERS = ("httpx", "httpcore")


# ── In-memory ring buffer of recent server logs ──────────────────────────────
# Lets the UI (Sterling Kite Terminal) interleave real backend logs with engine activity
# without writing/tailing a file. Bounded so it can never grow unbounded.
_LOG_RING: "deque[dict]" = deque(maxlen=1000)
_LOG_SEQUENCE = count(1)
_LOG_SESSION = uuid4().hex[:12]


class RingBufferLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            from app.core.observability import get_correlation_id
            _LOG_RING.append({
                "id": f"{_LOG_SESSION}:{next(_LOG_SEQUENCE)}",
                "ts_ms": int(record.created * 1000),
                "level": record.levelname,
                "name": record.name,
                "message": redact_secrets(self.format(record))[:8000],
                "correlation_id": getattr(record, "correlation_id", None) or get_correlation_id(),
                **{key: getattr(record, key) for key in ("method", "path", "status", "duration_ms") if hasattr(record, key)},
            })
        except Exception:
            pass


def attach_ring_logger() -> None:
    root = logging.getLogger()
    existing = [h for h in root.handlers if isinstance(h, RingBufferLogHandler)]
    if existing:
        for h in existing:
            if _REDACTOR not in h.filters:
                h.addFilter(_REDACTOR)
        return
    handler = RingBufferLogHandler()
    handler.addFilter(_REDACTOR)
    root.addHandler(handler)


def recent_logs(limit: int = 300) -> list[dict]:
    items = list(_LOG_RING)
    return items[-min(1000, max(1, limit)):]


def setup_logging() -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    for handler in logging.getLogger().handlers:
        if _REDACTOR not in handler.filters:
            handler.addFilter(_REDACTOR)
    # Request lines carry the full URL (bot tokens live in the path); the transport
    # libraries have nothing operators need at INFO.
    for name in _NOISY_HTTP_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    quiet_access_log()
    attach_ring_logger()

import asyncio
log_queue = None

class WsLogHandler(logging.Handler):
    def emit(self, record):
        global log_queue
        if log_queue is None:
            return
        try:
            msg = self.format(record)
            # Try to push to queue from threadsafe mechanism if possible, but put_nowait is ok for same thread
            # Or better, just get the running loop
            loop = asyncio.get_running_loop()
            payload = {"type": "log", "message": redact_secrets(msg), "level": record.levelname, "name": record.name}
            def enqueue():
                if log_queue.full():
                    log_queue.get_nowait()
                log_queue.put_nowait(payload)
            loop.call_soon_threadsafe(enqueue)
        except Exception:
            pass

def attach_ws_logger():
    global log_queue
    if log_queue is None:
        log_queue = asyncio.Queue(maxsize=1000)
    root = logging.getLogger()
    handler = WsLogHandler()
    handler.addFilter(_REDACTOR)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S")
    handler.setFormatter(formatter)
    root.addHandler(handler)

def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


# ── repeated-message throttling ──────────────────────────────────────────────
# Loops that run every few seconds (schedulers, health probes, delivery retries)
# repeat the same failure thousands of times a day while, say, the broker is
# logged out. The first occurrence is what an operator needs; after that, one
# line every few minutes with a count says "still happening" without burying
# every other warning.

import threading as _threading
import time as _time

_THROTTLE_LOCK = _threading.Lock()
#: key -> [last_emitted_monotonic, suppressed_since_then]
_THROTTLE_STATE: "dict[object, list]" = {}
_THROTTLE_MAX_KEYS = 4096


def log_throttled(logger: logging.Logger, level: int, key: object, msg: str, *args,
                  interval_s: float = 600.0, now: "float | None" = None) -> bool:
    """Log ``msg`` the first time ``key`` is seen, then at most once per ``interval_s``.

    A repeat inside the window is counted, not logged; the next emitted line says
    how many were suppressed. Returns whether this call emitted. Never raises.
    """
    try:
        t = _time.monotonic() if now is None else now
        with _THROTTLE_LOCK:
            state = _THROTTLE_STATE.get(key)
            if state is not None and t - state[0] < interval_s:
                state[1] += 1
                return False
            suppressed = state[1] if state is not None else 0
            if state is None and len(_THROTTLE_STATE) >= _THROTTLE_MAX_KEYS:
                _THROTTLE_STATE.clear()  # bounded: forgetting only re-logs once
            _THROTTLE_STATE[key] = [t, 0]
        if suppressed:
            msg = f"{msg} (repeated {suppressed}x in the last {int(interval_s // 60) or 1} min)"
        logger.log(level, msg, *args)
        return True
    except Exception:  # noqa: BLE001 - logging must never break the caller
        return False


def reset_log_throttle(key: object = None) -> None:
    """Forget one key (or all): the next occurrence logs immediately."""
    with _THROTTLE_LOCK:
        if key is None:
            _THROTTLE_STATE.clear()
        else:
            _THROTTLE_STATE.pop(key, None)


class QuietAccessLogFilter(logging.Filter):
    """Drop uvicorn access lines for successful read-only requests.

    The UI polls dozens of GET endpoints every few seconds; their 200s were ~95%
    of backend.log. Errors (>= 400), redirects and every mutating method are kept,
    and mutating requests are separately audited by the HTTP hardening layer.
    ``STERLING_ACCESS_LOG_ALL=1`` restores every line.
    """

    _QUIET_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            import os as _os

            if (_os.environ.get("STERLING_ACCESS_LOG_ALL") or "").strip() in {"1", "true", "yes"}:
                return True
            args = record.args
            # uvicorn: (client_addr, method, full_path, http_version, status_code)
            if not isinstance(args, tuple) or len(args) < 5:
                return True
            method, status = str(args[1]).upper(), int(args[4])
            return not (method in self._QUIET_METHODS and status < 300)
        except Exception:  # noqa: BLE001
            return True


_QUIET_ACCESS = QuietAccessLogFilter()


def quiet_access_log() -> None:
    """Install :class:`QuietAccessLogFilter` on uvicorn's access logger (idempotent)."""
    access = logging.getLogger("uvicorn.access")
    if _QUIET_ACCESS not in access.filters:
        access.addFilter(_QUIET_ACCESS)
    if _REDACTOR not in access.filters:
        access.addFilter(_REDACTOR)

