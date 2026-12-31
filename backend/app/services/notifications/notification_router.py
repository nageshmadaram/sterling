"""Universal notification router: one way in, every channel out.

Every alert source (platform alerts, the Telegram trade-lifecycle outbox,
Snapback operational alerts, storage/backup faults) emits one
:class:`Notification` here.  The router persists it in a durable outbox,
fans it out to every configured channel whose severity/category filter
accepts it, and records delivery state per channel with retries and backoff.

Channels (see :mod:`app.services.notifications.channels`):

* ``in_app``   - the live notification centre in the web UI (WebSocket)
* ``telegram`` - the existing bot / per-user Telegram targets
* ``web_push`` - VAPID Web Push: browsers, installed PWA, phone home screen
* ``apprise:*`` / ``env:*`` - any Apprise URL (email, Slack, Discord, ntfy,
  Gotify, Pushover, Signal, Matrix, Twilio SMS, ...)

The one rule this module exists to enforce: a CRITICAL alert is never
silently lost.  CRITICAL deliveries never run out of retries and never age
out.  When no channel has delivered a CRITICAL within the escalation window
every channel is retried again, the escalation is logged at ERROR, and the
alert stays unacknowledged in the UI until a human acknowledges it.  When the
database itself is down, alerts are held in memory and delivered from there
to the channels that need no database (in-app and environment Apprise URLs).

Nothing here may change a trading decision: ``emit`` never raises.
Secrets (Apprise URLs, bot tokens) are never logged.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from app.core.logging import log_throttled

log = logging.getLogger(__name__)

SEVERITIES = ("INFO", "WARNING", "CRITICAL")
_RANK = {name: i for i, name in enumerate(SEVERITIES)}
CATEGORIES = ("control", "risk", "broker", "order", "trade", "storage", "system", "test")

BUILTIN_CHANNELS = ("in_app", "telegram", "web_push")
CHANNEL_KINDS = BUILTIN_CHANNELS + ("apprise",)

_OUTBOX = "notification_outbox"
_DELIVERIES = "notification_deliveries"
_CHANNELS = "notification_channels"

#: Non-critical notifications stop retrying after this many failed attempts.
_MAX_ATTEMPTS = {"INFO": 3, "WARNING": 8, "CRITICAL": None}
#: Non-critical history older than this is closed. CRITICAL never ages out.
_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000
#: Emitters run on trading coroutines: never wait long for the database. On
#: contention the alert is held in memory and persisted by the next dispatch.
_FAST_TIMEOUT_S = 0.5
_DRAIN_TIMEOUT_S = 5.0
_SEND_TIMEOUT_S = 20.0
_SPOOL_MAX = 500
_DELEGATED_RECHECK_S = 30
_DISPATCH_INTERVAL_S = 5.0


def escalate_after_s() -> int:
    try:
        return max(30, int(os.environ.get("STERLING_NOTIFY_ESCALATE_AFTER_S", "300")))
    except ValueError:
        return 300


def normalize_severity(value: Any) -> str:
    text = str(value or "").strip().upper()
    if text in {"ERROR", "FATAL", "CRIT"}:
        return "CRITICAL"
    if text == "WARN":
        return "WARNING"
    return text if text in _RANK else "INFO"


def severity_rank(value: Any) -> int:
    return _RANK[normalize_severity(value)]


def _suppressed_for_tests() -> bool:
    """Unit tests must not enqueue into a database a live app drains (opt in to test)."""
    return bool(os.environ.get("PYTEST_CURRENT_TEST")) and not os.environ.get(
        "STERLING_ALERTS_IN_TESTS"
    )


def _now_ms() -> int:
    return int(time.time() * 1000)


def backoff_seconds(attempts: int, severity: str) -> int:
    """30 s doubling; CRITICAL caps at 2 minutes so it is never parked."""
    cap = 120 if normalize_severity(severity) == "CRITICAL" else 900
    return min(cap, max(30, 30 * (2 ** min(max(int(attempts), 1) - 1, 6))))


# ── data ─────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Notification:
    """One alert, carrying the four fields the operator runbook requires."""

    notification_id: str
    uid: str
    severity: str
    category: str
    title: str
    #: 1. What happened, in plain language.
    what_happened: str
    #: 2. Whether new trading is blocked. ``None`` = not known (said as such).
    trading_blocked: Optional[bool]
    #: 3. Affected positions. Empty = "none identified", which is not "none".
    affected: tuple[str, ...]
    #: 4. The next safe action.
    next_action: str
    dedupe_key: str
    source: str = "sterling"
    source_ref: str = ""
    #: Channels whose delivery is owned by the emitting pipeline (it already
    #: sends there); the router does not send a duplicate.
    delegated: tuple[str, ...] = ()
    created_at_ms: int = 0
    acknowledged_at_ms: int = 0
    acknowledged_by: str = ""
    escalated_at_ms: int = 0
    escalations: int = 0
    first_delivered_ms: int = 0

    @property
    def critical(self) -> bool:
        return self.severity == "CRITICAL"

    def blocked_text(self) -> str:
        if self.trading_blocked is True:
            return "BLOCKED"
        if self.trading_blocked is False:
            return "still allowed"
        return "unknown - check Sterling"

    def affected_text(self) -> str:
        return ", ".join(self.affected) if self.affected else "none identified"

    def headline(self) -> str:
        return f"[{self.severity}] {self.title}"

    def body_text(self) -> str:
        """The four required lines, in the order an operator reads them."""
        return "\n".join([
            self.what_happened,
            f"New trading: {self.blocked_text()}",
            f"Affected: {self.affected_text()}",
            f"Do this: {self.next_action}",
        ])

    def as_dict(self) -> dict:
        return {
            "id": self.notification_id,
            "uid": self.uid,
            "severity": self.severity,
            "category": self.category,
            "title": self.title,
            "what_happened": self.what_happened,
            "trading_blocked": self.trading_blocked,
            "affected": list(self.affected),
            "next_action": self.next_action,
            "dedupe_key": self.dedupe_key,
            "source": self.source,
            "created_at_ms": self.created_at_ms,
            "acknowledged_at_ms": self.acknowledged_at_ms,
            "acknowledged": bool(self.acknowledged_at_ms),
            "escalated_at_ms": self.escalated_at_ms,
            "escalations": self.escalations,
            "first_delivered_ms": self.first_delivered_ms,
        }


@dataclass(frozen=True)
class ChannelConfig:
    channel_id: str
    kind: str
    owner_uid: str = ""          # "" = per-user built-in (applies to every uid)
    label: str = ""
    enabled: bool = True
    min_severity: str = "INFO"
    categories: tuple[str, ...] = ()
    source: str = "builtin"      # builtin | env | settings
    url: str = field(default="", repr=False, compare=False)  # secret; never logged

    def accepts(self, n: Notification) -> bool:
        if self.owner_uid and self.owner_uid != n.uid:
            return False
        if self.kind == "in_app" and n.critical:
            return True  # the notification centre always shows a CRITICAL
        if not self.enabled:
            return False
        if severity_rank(n.severity) < severity_rank(self.min_severity):
            return False
        if self.categories and n.category not in self.categories and n.category != "test":
            return False
        return True


@dataclass(frozen=True)
class DeliveryResult:
    ok: bool
    error: str = ""
    #: The adapter chose not to deliver (e.g. operator switched it off) - terminal.
    skipped: bool = False
    #: Delivery is owned by another pipeline that has not finished yet.
    waiting: bool = False
    retry_after_s: Optional[float] = None


def mask_url(url: str) -> str:
    """Show the service, never the credential: ``discord://•••x9Qa``."""
    scheme, sep, rest = str(url or "").partition("://")
    if not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.\-]{0,31}", scheme):
        return "•••"
    hint = rest[-4:] if len(rest) >= 12 else ""
    return f"{scheme.lower()}://•••{hint}"


def split_urls(raw: str) -> list[str]:
    """Comma/space/semicolon separated Apprise URLs.

    A comma only separates when a new ``scheme://`` follows, so an Apprise URL
    whose query holds a comma list (``mailto://...?to=a@x,b@y``) survives.
    """
    parts = re.split(r"[\s;]+|,(?=\s*[A-Za-z][A-Za-z0-9+.\-]*://)", str(raw or ""))
    return [p.strip().strip(",") for p in parts if p and p.strip().strip(",")]


def validate_url(url: str) -> str:
    value = str(url or "").strip()
    if not value or len(value) > 2048 or any(ch.isspace() for ch in value):
        raise ValueError("Enter one notification URL without spaces.")
    scheme, sep, rest = value.partition("://")
    if not sep or not rest or not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.\-]{0,31}", scheme):
        raise ValueError("A notification URL looks like service://... (for example ntfy://topic).")
    return value


def _digest(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8", "replace")).hexdigest()[:10]


# ── lifecycle mapping (the four required fields) ────────────────────────────
_BLOCKING_EVENTS = {
    "KILL SWITCH ENGAGED", "TRADING HALTED", "RECOVERY REQUIRED", "SAFE MODE ENGAGED",
    "DAILY LOSS HALT", "BROKER LOGIN REQUIRED",
}
_ALLOWING_EVENTS = {
    "TRADING RESUMED", "RECOVERY CLEAN", "SAFE MODE RELEASED", "BROKER CONNECTED",
    "ENTRY SUBMITTED",
}
_NEXT_ACTION = {
    "KILL SWITCH ENGAGED": "Check open positions in the broker app. Release the halt only after the cause is fixed.",
    "TRADING HALTED": "Read the halt reason in Sterling. Clear the cause, not the halt.",
    "RECOVERY REQUIRED": "Open the broker app; the broker is the source of truth. Run `sterlingctl reconcile` and resolve every line.",
    "SAFE MODE ENGAGED": "Read the triggers in Sterling and fix them before releasing SAFE_MODE.",
    "DAILY LOSS HALT": "Leave the block in place for the session. Do not raise the limit.",
    "BROKER LOGIN REQUIRED": "Log in to Kite now. Nothing can be observed or protected until you do.",
    "ORDER OUTCOME UNKNOWN": "Query the broker for the order state. Do NOT resubmit.",
    "EXIT NOT PLACED": "Confirm in the broker whether the position is flat. If it is not, exit it there.",
    "BROKER EVIDENCE CONFLICT": "Open the broker app and compare positions with Sterling before anything else.",
    "ENTRY REJECTED": "Read the rejection reason. Nothing was opened.",
}
_CATEGORY = {
    "KILL SWITCH ENGAGED": "control", "TRADING HALTED": "control", "TRADING RESUMED": "control",
    "RECOVERY REQUIRED": "control", "RECOVERY CLEAN": "control",
    "SAFE MODE ENGAGED": "control", "SAFE MODE RELEASED": "control",
    "DAILY LOSS HALT": "risk",
    "BROKER LOGIN REQUIRED": "broker", "BROKER CONNECTED": "broker",
    "BROKER CONNECTION": "broker", "BROKER EVIDENCE CONFLICT": "broker",
    "ENTRY SUBMITTED": "order", "ENTRY REJECTED": "order", "EXIT NOT PLACED": "order",
    "ORDER OUTCOME UNKNOWN": "order",
}


def default_next_action(severity: str) -> str:
    severity = normalize_severity(severity)
    if severity == "CRITICAL":
        return "Open Sterling and the broker app now. Confirm every position is protected before anything else."
    if severity == "WARNING":
        return "Review it in Sterling today."
    return "Nothing required. It is in the notification centre."


def lifecycle_fields(row: dict) -> dict:
    event_type = str(row.get("event_type") or "UPDATE").upper()
    severity = normalize_severity(row.get("severity"))
    title = str(row.get("title") or "").strip()
    strategy = str(row.get("strategy") or "Sterling").strip()
    detail = str(row.get("detail") or "").strip()
    if event_type in _BLOCKING_EVENTS:
        blocked: Optional[bool] = True
    elif event_type in _ALLOWING_EVENTS:
        blocked = False
    else:
        blocked = None
    affected = (title,) if title and title.upper() != "ALL STRATEGIES" else ()
    if title.upper() == "ALL STRATEGIES":
        affected = ("all strategies",)
    what = f"{event_type.title()}" + (f" - {strategy}" if strategy and strategy != "Sterling" else "")
    if title and title.upper() != "ALL STRATEGIES":
        what += f" ({title})"
    if detail:
        what += f": {detail}"
    category = _CATEGORY.get(event_type)
    if category is None:
        category = "trade" if strategy and strategy != "Sterling" else "system"
    return {
        "severity": severity,
        "category": category,
        "title": f"{event_type.title()}" + (f" - {title}" if title else ""),
        "what_happened": what,
        "trading_blocked": blocked,
        "affected": affected,
        "next_action": _NEXT_ACTION.get(event_type) or default_next_action(severity),
    }


# ── persistence ──────────────────────────────────────────────────────────────
_init_lock = threading.Lock()
_initialised_paths: set[str] = set()


def _db_path() -> Path:
    from app.services import db

    return Path(db._DB_PATH).expanduser()


@contextmanager
def _conn(timeout_s: float = _FAST_TIMEOUT_S):
    """Short-timeout connection to an EXISTING database (never creates an empty one)."""
    path = _db_path()
    if not path.is_file():
        raise FileNotFoundError("notification outbox database missing")
    conn = sqlite3.connect(f"{path.resolve(strict=True).as_uri()}?mode=rw", uri=True, timeout=timeout_s)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f"PRAGMA busy_timeout={int(timeout_s * 1000)}")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_OUTBOX} (
            notification_id    TEXT PRIMARY KEY,
            uid                TEXT NOT NULL,
            dedupe_key         TEXT NOT NULL,
            severity           TEXT NOT NULL,
            category           TEXT NOT NULL,
            title              TEXT NOT NULL,
            what_happened      TEXT NOT NULL,
            trading_blocked    INTEGER,
            affected_json      TEXT NOT NULL DEFAULT '[]',
            next_action        TEXT NOT NULL,
            source             TEXT NOT NULL DEFAULT 'sterling',
            source_ref         TEXT NOT NULL DEFAULT '',
            delegated_json     TEXT NOT NULL DEFAULT '[]',
            created_at_ms      INTEGER NOT NULL,
            acknowledged_at_ms INTEGER NOT NULL DEFAULT 0,
            acknowledged_by    TEXT NOT NULL DEFAULT '',
            escalated_at_ms    INTEGER NOT NULL DEFAULT 0,
            escalations        INTEGER NOT NULL DEFAULT 0,
            first_delivered_ms INTEGER NOT NULL DEFAULT 0,
            completed          INTEGER NOT NULL DEFAULT 0,
            UNIQUE(uid, dedupe_key)
        )""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{_OUTBOX}_uid_created ON {_OUTBOX}(uid, created_at_ms)")
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_DELIVERIES} (
            notification_id TEXT NOT NULL,
            channel_id      TEXT NOT NULL,
            state           TEXT NOT NULL DEFAULT 'pending',
            attempts        INTEGER NOT NULL DEFAULT 0,
            next_attempt_ms INTEGER NOT NULL DEFAULT 0,
            last_error      TEXT NOT NULL DEFAULT '',
            delivered_ms    INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(notification_id, channel_id)
        )""")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{_DELIVERIES}_due ON {_DELIVERIES}(state, next_attempt_ms)")
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_CHANNELS} (
            owner_uid       TEXT NOT NULL,
            channel_id      TEXT NOT NULL,
            kind            TEXT NOT NULL,
            label           TEXT NOT NULL DEFAULT '',
            enabled         INTEGER NOT NULL DEFAULT 1,
            min_severity    TEXT NOT NULL DEFAULT 'INFO',
            categories_json TEXT NOT NULL DEFAULT '[]',
            url_enc         TEXT NOT NULL DEFAULT '',
            created_ms      INTEGER NOT NULL DEFAULT 0,
            last_success_ms INTEGER NOT NULL DEFAULT 0,
            last_failure_ms INTEGER NOT NULL DEFAULT 0,
            last_error      TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(owner_uid, channel_id)
        )""")


def _init() -> None:
    path = str(_db_path())
    if path in _initialised_paths and os.path.isfile(path):
        return
    with _init_lock:
        if path in _initialised_paths and os.path.isfile(path):
            return
        with _conn(_DRAIN_TIMEOUT_S) as conn:
            init_schema(conn)
        _initialised_paths.add(path)


def _row_to_notification(row) -> Notification:
    blocked = row["trading_blocked"]
    try:
        affected = tuple(str(v) for v in json.loads(row["affected_json"] or "[]"))
    except Exception:  # noqa: BLE001
        affected = ()
    try:
        delegated = tuple(str(v) for v in json.loads(row["delegated_json"] or "[]"))
    except Exception:  # noqa: BLE001
        delegated = ()
    return Notification(
        notification_id=row["notification_id"], uid=row["uid"], severity=row["severity"],
        category=row["category"], title=row["title"], what_happened=row["what_happened"],
        trading_blocked=None if blocked is None else bool(blocked), affected=affected,
        next_action=row["next_action"], dedupe_key=row["dedupe_key"], source=row["source"],
        source_ref=row["source_ref"], delegated=delegated,
        created_at_ms=int(row["created_at_ms"] or 0),
        acknowledged_at_ms=int(row["acknowledged_at_ms"] or 0),
        acknowledged_by=str(row["acknowledged_by"] or ""),
        escalated_at_ms=int(row["escalated_at_ms"] or 0),
        escalations=int(row["escalations"] or 0),
        first_delivered_ms=int(row["first_delivered_ms"] or 0),
    )


# ── channel configuration ────────────────────────────────────────────────────
_BUILTIN_DEFAULTS = {
    "in_app": ("In-app notification centre", "INFO"),
    "telegram": ("Telegram", "INFO"),
    "web_push": ("Web push (browser, phone, installed app)", "INFO"),
}


def env_owner_uid() -> str:
    from app.core.auth import DEFAULT_USER_ID

    return (os.environ.get("STERLING_NOTIFY_UID") or DEFAULT_USER_ID).strip() or DEFAULT_USER_ID


def env_channels() -> list[ChannelConfig]:
    """Apprise URLs from ``STERLING_NOTIFY_URLS``. Read-only; need no database."""
    urls = split_urls(os.environ.get("STERLING_NOTIFY_URLS", ""))
    min_sev = normalize_severity(os.environ.get("STERLING_NOTIFY_MIN_SEVERITY") or "INFO")
    cats = tuple(
        c for c in (s.strip().lower() for s in re.split(r"[\s,]+", os.environ.get("STERLING_NOTIFY_CATEGORIES", "")))
        if c in CATEGORIES
    )
    owner = env_owner_uid()
    result = []
    for index, url in enumerate(urls):
        result.append(ChannelConfig(
            channel_id=f"env:{index + 1}:{_digest(url)[:6]}", kind="apprise", owner_uid=owner,
            label=f"{mask_url(url)} (environment)", enabled=True, min_severity=min_sev,
            categories=cats, source="env", url=url,
        ))
    return result


def _settings_rows(conn, owner_uid: Optional[str]) -> list:
    if owner_uid is None:
        return conn.execute(f"SELECT * FROM {_CHANNELS}").fetchall()
    return conn.execute(f"SELECT * FROM {_CHANNELS} WHERE owner_uid = ?", (owner_uid,)).fetchall()


def _cats(raw: str) -> tuple[str, ...]:
    try:
        return tuple(c for c in json.loads(raw or "[]") if c in CATEGORIES)
    except Exception:  # noqa: BLE001
        return ()


def load_channels(uid: str) -> list[ChannelConfig]:
    """Every channel that may deliver to ``uid``. Falls back to env + defaults without a DB."""
    from app.core.security import decrypt

    rows: list = []
    try:
        _init()
        with _conn() as conn:
            rows = _settings_rows(conn, uid)
    except Exception as exc:  # noqa: BLE001
        log.warning("notification channel settings unreadable; using defaults: %s", type(exc).__name__)
    overrides = {r["channel_id"]: r for r in rows if r["channel_id"] in BUILTIN_CHANNELS}
    channels: list[ChannelConfig] = []
    for cid in BUILTIN_CHANNELS:
        label, min_sev = _BUILTIN_DEFAULTS[cid]
        row = overrides.get(cid)
        channels.append(ChannelConfig(
            channel_id=cid, kind=cid, owner_uid="", label=label,
            enabled=bool(row["enabled"]) if row is not None else True,
            min_severity=normalize_severity(row["min_severity"]) if row is not None else min_sev,
            categories=_cats(row["categories_json"]) if row is not None else (),
        ))
    for row in rows:
        if row["kind"] != "apprise":
            continue
        try:
            url = decrypt(row["url_enc"])
        except Exception:  # noqa: BLE001 - a corrupt secret disables only that channel
            url = ""
        channels.append(ChannelConfig(
            channel_id=row["channel_id"], kind="apprise", owner_uid=row["owner_uid"],
            label=row["label"] or mask_url(url), enabled=bool(row["enabled"]) and bool(url),
            min_severity=normalize_severity(row["min_severity"]),
            categories=_cats(row["categories_json"]), source="settings", url=url,
        ))
    channels.extend(c for c in env_channels() if c.owner_uid == uid)
    return channels


def save_channel(
    owner_uid: str, *, kind: str = "apprise", url: str = "", label: str = "",
    min_severity: str = "INFO", categories: Sequence[str] = (), enabled: bool = True,
    channel_id: Optional[str] = None,
) -> str:
    """Create an Apprise channel or update a channel's settings. Returns its id."""
    from app.core.security import encrypt

    if kind not in CHANNEL_KINDS:
        raise ValueError("Unknown channel type.")
    min_sev = normalize_severity(min_severity)
    cats = json.dumps([c for c in categories if c in CATEGORIES])
    _init()
    with _conn(_DRAIN_TIMEOUT_S) as conn:
        if kind in BUILTIN_CHANNELS:
            cid = kind
            conn.execute(
                f"""INSERT INTO {_CHANNELS}(owner_uid, channel_id, kind, label, enabled, min_severity,
                        categories_json, created_ms)
                    VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(owner_uid, channel_id) DO UPDATE SET enabled=excluded.enabled,
                        min_severity=excluded.min_severity, categories_json=excluded.categories_json""",
                (owner_uid, cid, kind, _BUILTIN_DEFAULTS[kind][0], int(bool(enabled)), min_sev, cats, _now_ms()),
            )
            return cid
        if channel_id:
            row = conn.execute(
                f"SELECT 1 FROM {_CHANNELS} WHERE owner_uid=? AND channel_id=? AND kind='apprise'",
                (owner_uid, channel_id),
            ).fetchone()
            if row is None:
                raise KeyError(channel_id)
            sets = ["enabled=?", "min_severity=?", "categories_json=?"]
            args: list = [int(bool(enabled)), min_sev, cats]
            if label:
                sets.append("label=?")
                args.append(label[:80])
            if url:
                clean = validate_url(url)
                sets += ["url_enc=?", "last_success_ms=0", "last_error=''"]
                args.append(encrypt(clean))
            conn.execute(
                f"UPDATE {_CHANNELS} SET {', '.join(sets)} WHERE owner_uid=? AND channel_id=?",
                (*args, owner_uid, channel_id),
            )
            return channel_id
        clean = validate_url(url)
        count = conn.execute(
            f"SELECT COUNT(*) FROM {_CHANNELS} WHERE owner_uid=? AND kind='apprise'", (owner_uid,)
        ).fetchone()[0]
        if count >= 32:
            raise ValueError("Channel limit reached. Remove an old channel first.")
        cid = "apprise:" + uuid.uuid4().hex[:12]
        conn.execute(
            f"""INSERT INTO {_CHANNELS}(owner_uid, channel_id, kind, label, enabled, min_severity,
                    categories_json, url_enc, created_ms) VALUES(?,?,?,?,?,?,?,?,?)""",
            (owner_uid, cid, "apprise", (label or mask_url(clean))[:80], int(bool(enabled)),
             min_sev, cats, encrypt(clean), _now_ms()),
        )
        return cid


def delete_channel(owner_uid: str, channel_id: str) -> bool:
    if channel_id in BUILTIN_CHANNELS or channel_id.startswith("env:"):
        raise ValueError("Built-in and environment channels cannot be removed here.")
    _init()
    with _conn(_DRAIN_TIMEOUT_S) as conn:
        return conn.execute(
            f"DELETE FROM {_CHANNELS} WHERE owner_uid=? AND channel_id=? AND kind='apprise'",
            (owner_uid, channel_id),
        ).rowcount > 0


def record_channel_health(owner_uid: str, channel: ChannelConfig, ok: bool, error: str = "") -> None:
    owner = channel.owner_uid or owner_uid
    now = _now_ms()
    try:
        _init()
        with _conn() as conn:
            conn.execute(
                f"""INSERT INTO {_CHANNELS}(owner_uid, channel_id, kind, label, enabled, min_severity,
                        created_ms, last_success_ms, last_failure_ms, last_error)
                    VALUES(?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(owner_uid, channel_id) DO UPDATE SET
                        last_success_ms = CASE WHEN ? THEN excluded.last_success_ms ELSE last_success_ms END,
                        last_failure_ms = CASE WHEN ? THEN last_failure_ms ELSE excluded.last_failure_ms END,
                        last_error = excluded.last_error""",
                (owner, channel.channel_id, channel.kind, channel.label[:80], int(channel.enabled),
                 channel.min_severity, now, now if ok else 0, 0 if ok else now,
                 "" if ok else str(error)[:300], int(ok), int(ok)),
            )
    except Exception as exc:  # noqa: BLE001
        log.debug("notification channel health not recorded: %s", type(exc).__name__)


def channel_health(owner_uid: Optional[str] = None) -> dict[tuple[str, str], dict]:
    try:
        _init()
        with _conn() as conn:
            rows = _settings_rows(conn, owner_uid)
    except Exception:  # noqa: BLE001
        return {}
    return {
        (r["owner_uid"], r["channel_id"]): {
            "last_success_ms": int(r["last_success_ms"] or 0),
            "last_failure_ms": int(r["last_failure_ms"] or 0),
            "last_error": str(r["last_error"] or ""),
        }
        for r in rows
    }


# ── router ───────────────────────────────────────────────────────────────────
class NotificationRouter:
    def __init__(self, adapters: Optional[dict] = None) -> None:
        self._adapters = adapters
        self._spool: "OrderedDict[str, tuple[Notification, set[str], int]]" = OrderedDict()
        self._spool_lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._wake: Optional[asyncio.Event] = None
        self._dispatch_lock: Optional[asyncio.Lock] = None

    # adapters are imported lazily: the router must load even if a channel cannot
    @property
    def adapters(self) -> dict:
        if self._adapters is None:
            from app.services.notifications import channels

            self._adapters = channels.default_adapters()
        return self._adapters

    def adapter_for(self, channel: ChannelConfig):
        return self.adapters.get(channel.kind)

    # ── emit ────────────────────────────────────────────────────────────────
    def emit(
        self,
        uid: str,
        *,
        severity: str,
        title: str,
        what_happened: str,
        dedupe_key: str,
        category: str = "system",
        trading_blocked: Optional[bool] = None,
        affected: Iterable[str] = (),
        next_action: str = "",
        source: str = "sterling",
        source_ref: str = "",
        delegated: Iterable[str] = (),
        created_at_ms: Optional[int] = None,
    ) -> Optional[str]:
        """Persist and schedule one notification. Duplicate keys return ``None``. Never raises."""
        if _suppressed_for_tests():
            return None
        try:
            severity = normalize_severity(severity)
            category = category if category in CATEGORIES else "system"
            owner = str(uid or "").strip()
            key = str(dedupe_key or "").strip()
            if not owner or not key:
                raise ValueError("notification uid and dedupe_key are required")
            n = Notification(
                notification_id="NTF-" + uuid.uuid4().hex,
                uid=owner, severity=severity, category=category,
                title=str(title or what_happened or "Sterling alert")[:200],
                what_happened=str(what_happened or title or "")[:2000],
                trading_blocked=trading_blocked,
                affected=tuple(str(a)[:120] for a in affected if str(a).strip())[:20],
                next_action=str(next_action or default_next_action(severity))[:600],
                dedupe_key=key[:300], source=str(source or "sterling")[:40],
                source_ref=str(source_ref or "")[:120],
                delegated=tuple(d for d in delegated if d in CHANNEL_KINDS),
                created_at_ms=int(created_at_ms or _now_ms()),
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("notification rejected: %s", type(exc).__name__)
            return None
        try:
            inserted = self._insert(n)
        except Exception as exc:  # noqa: BLE001
            # The database is the usual casualty of a storage failure, which is
            # exactly when the alert matters most: hold it in memory instead.
            self._spool_put(n)
            log.warning(
                "notification held in memory (outbox unavailable) [%s %s]: %s",
                n.severity, n.category, type(exc).__name__,
            )
            self.wake()
            return n.notification_id
        if inserted:
            self.wake()
            return n.notification_id
        return None

    def mirror_lifecycle(self, row: dict) -> Optional[str]:
        """Observe one Telegram lifecycle event; that outbox keeps owning Telegram."""
        fields = lifecycle_fields(row)
        return self.emit(
            str(row.get("uid") or ""),
            dedupe_key="tgl:" + str(row.get("dedupe_key") or row.get("event_id") or ""),
            source="telegram_lifecycle",
            source_ref=str(row.get("event_id") or ""),
            delegated=("telegram",),
            created_at_ms=int(row.get("created_at_ms") or 0) or None,
            **fields,
        )

    def _insert(self, n: Notification) -> bool:
        _init()
        channels = load_channels(n.uid)
        with _conn() as conn:
            cur = conn.execute(
                f"""INSERT OR IGNORE INTO {_OUTBOX}(notification_id, uid, dedupe_key, severity, category,
                        title, what_happened, trading_blocked, affected_json, next_action, source,
                        source_ref, delegated_json, created_at_ms)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (n.notification_id, n.uid, n.dedupe_key, n.severity, n.category, n.title,
                 n.what_happened, None if n.trading_blocked is None else int(n.trading_blocked),
                 json.dumps(list(n.affected)), n.next_action, n.source, n.source_ref,
                 json.dumps(list(n.delegated)), n.created_at_ms),
            )
            if cur.rowcount <= 0:
                return False
            self._ensure_deliveries(conn, n, channels, now_ms=_now_ms())
        return True

    @staticmethod
    def _ensure_deliveries(conn, n: Notification, channels: Sequence[ChannelConfig], *, now_ms: int) -> int:
        added = 0
        for ch in channels:
            if ch.accepts(n):
                added += conn.execute(
                    f"""INSERT OR IGNORE INTO {_DELIVERIES}(notification_id, channel_id, state, next_attempt_ms)
                        VALUES(?,?, 'pending', ?)""",
                    (n.notification_id, ch.channel_id, now_ms),
                ).rowcount
        return added

    # ── memory spool (database down) ────────────────────────────────────────
    def _spool_put(self, n: Notification) -> None:
        with self._spool_lock:
            if any(s[0].uid == n.uid and s[0].dedupe_key == n.dedupe_key for s in self._spool.values()):
                return
            while len(self._spool) >= _SPOOL_MAX:
                victim = next(
                    (k for k, v in self._spool.items() if not v[0].critical), next(iter(self._spool))
                )
                dropped = self._spool.pop(victim)[0]
                log.error("notification memory spool full; dropped %s %s", dropped.severity, dropped.category)
            self._spool[n.notification_id] = (n, set(), 0)

    def spooled(self) -> list[Notification]:
        with self._spool_lock:
            return [v[0] for v in self._spool.values()]

    def _flush_spool(self) -> None:
        with self._spool_lock:
            items = list(self._spool.items())
        for nid, (n, delivered, _last) in items:
            try:
                self._insert(n)
                if delivered:
                    with _conn() as conn:
                        for cid in delivered:
                            conn.execute(
                                f"""UPDATE {_DELIVERIES} SET state='delivered', delivered_ms=?, last_error=''
                                    WHERE notification_id=? AND channel_id=?""",
                                (_now_ms(), nid, cid),
                            )
                        conn.execute(
                            f"UPDATE {_OUTBOX} SET first_delivered_ms=? WHERE notification_id=? AND first_delivered_ms=0",
                            (_now_ms(), nid),
                        )
            except Exception:  # noqa: BLE001
                return  # still down; deliver from memory instead
            with self._spool_lock:
                self._spool.pop(nid, None)

    async def _deliver_spooled(self, now_ms: int) -> int:
        sent = 0
        with self._spool_lock:
            items = list(self._spool.items())
        for nid, (n, delivered, last) in items:
            if now_ms - last < backoff_seconds(1, n.severity) * 1000 and last:
                continue
            channels = [c for c in load_channels(n.uid) if c.accepts(n) and c.channel_id not in delivered]
            for ch in channels:
                result = await self._send(ch, n)
                if result.ok:
                    delivered.add(ch.channel_id)
                    sent += 1
            with self._spool_lock:
                if nid in self._spool:
                    self._spool[nid] = (n, delivered, now_ms)
        return sent

    # ── dispatch ────────────────────────────────────────────────────────────
    def wake(self) -> None:
        loop, event = self._loop, self._wake
        if loop is None or event is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:
            pass

    async def _send(self, channel: ChannelConfig, n: Notification) -> DeliveryResult:
        adapter = self.adapter_for(channel)
        if adapter is None:
            return DeliveryResult(False, f"{channel.kind} channel is unavailable")
        try:
            return await asyncio.wait_for(adapter.send(channel, n), timeout=_SEND_TIMEOUT_S)
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            return DeliveryResult(False, "timed out")
        except Exception as exc:  # noqa: BLE001 - never log the exception text (may hold a URL)
            return DeliveryResult(False, f"{channel.kind} delivery failed ({type(exc).__name__})")

    def _prepare(self, now_ms: int) -> list[tuple[Notification, str, int]]:
        """Expire, escalate and select due deliveries (blocking SQLite work)."""
        _init()
        self._flush_spool()
        window_ms = escalate_after_s() * 1000
        with _conn(_DRAIN_TIMEOUT_S) as conn:
            # Non-critical history ages out; CRITICAL never does.
            old = [r[0] for r in conn.execute(
                f"""SELECT notification_id FROM {_OUTBOX}
                    WHERE completed=0 AND severity != 'CRITICAL' AND created_at_ms < ?""",
                (now_ms - _MAX_AGE_MS,),
            ).fetchall()]
            for nid in old:
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET state='failed', last_error='expired undelivered'
                        WHERE notification_id=? AND state='pending'""", (nid,))
                conn.execute(f"UPDATE {_OUTBOX} SET completed=1 WHERE notification_id=?", (nid,))
            # CRITICAL nobody has received: escalate, every window, until a channel
            # delivers or a human acknowledges.
            stale = conn.execute(
                f"""SELECT * FROM {_OUTBOX}
                    WHERE severity='CRITICAL' AND acknowledged_at_ms=0 AND first_delivered_ms=0
                      AND created_at_ms <= ? AND (escalated_at_ms=0 OR escalated_at_ms <= ?)
                    ORDER BY created_at_ms ASC
                    LIMIT 100""",
                (now_ms - window_ms, now_ms - window_ms),
            ).fetchall()
            channel_cache: dict[str, list[ChannelConfig]] = {}
            for row in stale:
                n = _row_to_notification(row)
                channels = channel_cache.get(n.uid)
                if channels is None:
                    channels = load_channels(n.uid)
                    channel_cache[n.uid] = channels
                self._ensure_deliveries(conn, n, channels, now_ms=now_ms)
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET state='pending', next_attempt_ms=?
                        WHERE notification_id=? AND state != 'delivered'""",
                    (now_ms, n.notification_id),
                )
                conn.execute(
                    f"""UPDATE {_OUTBOX} SET escalated_at_ms=?, escalations=escalations+1, completed=0
                        WHERE notification_id=?""",
                    (now_ms, n.notification_id),
                )
            if stale:
                oldest_created_ms = min(int(row["created_at_ms"] or now_ms) for row in stale)
                # Preserve each critical notification and retry, but bound DB work
                # and log volume when a long outage leaves a large stale backlog.
                log.error(
                    "CRITICAL alert undelivered on every channel. CRITICAL notification escalation batch: count=%s oldest_age_s=%s; "
                    "remaining backlog is retained for subsequent passes",
                    len(stale), max(0, (now_ms - oldest_created_ms) // 1000),
                )
            rows = conn.execute(
                f"""SELECT o.*, d.channel_id AS d_channel, d.attempts AS d_attempts
                    FROM {_DELIVERIES} d JOIN {_OUTBOX} o ON o.notification_id = d.notification_id
                    WHERE d.state='pending' AND d.next_attempt_ms <= ? AND o.completed=0
                    ORDER BY CASE o.severity WHEN 'CRITICAL' THEN 0 WHEN 'WARNING' THEN 1 ELSE 2 END,
                             o.created_at_ms ASC
                    LIMIT 100""",
                (now_ms,),
            ).fetchall()
        return [(_row_to_notification(r), r["d_channel"], int(r["d_attempts"] or 0)) for r in rows]

    def _record(self, n: Notification, channel_id: str, attempts: int, result: DeliveryResult, now_ms: int) -> None:
        # Delivery has already happened. Give the background receipt a
        # storage-stall budget without repeating the network operation.
        with _conn(60.0) as conn:
            from app.services import sqlite_writer
            sqlite_writer.begin(conn, "notification")
            if result.ok:
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET state='delivered', delivered_ms=?, last_error='',
                            attempts=attempts+1 WHERE notification_id=? AND channel_id=?""",
                    (now_ms, n.notification_id, channel_id),
                )
                conn.execute(
                    f"UPDATE {_OUTBOX} SET first_delivered_ms=? WHERE notification_id=? AND first_delivered_ms=0",
                    (now_ms, n.notification_id),
                )
            elif result.skipped:
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET state='skipped', last_error=?
                        WHERE notification_id=? AND channel_id=?""",
                    (result.error[:300], n.notification_id, channel_id),
                )
            elif result.waiting:
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET next_attempt_ms=?, last_error=?
                        WHERE notification_id=? AND channel_id=?""",
                    (now_ms + _DELEGATED_RECHECK_S * 1000, result.error[:300], n.notification_id, channel_id),
                )
            else:
                tries = attempts + 1
                cap = _MAX_ATTEMPTS.get(n.severity)
                if cap is not None and tries >= cap:
                    conn.execute(
                        f"""UPDATE {_DELIVERIES} SET state='failed', attempts=?, last_error=?
                            WHERE notification_id=? AND channel_id=?""",
                        (tries, result.error[:300], n.notification_id, channel_id),
                    )
                else:
                    delay = backoff_seconds(tries, n.severity)
                    if result.retry_after_s:
                        delay = max(delay, min(int(result.retry_after_s) + 1, 600))
                    conn.execute(
                        f"""UPDATE {_DELIVERIES} SET attempts=?, next_attempt_ms=?, last_error=?
                            WHERE notification_id=? AND channel_id=?""",
                        (tries, now_ms + delay * 1000, result.error[:300], n.notification_id, channel_id),
                    )
            self._complete_if_done(conn, n.notification_id)

    @staticmethod
    def _complete_if_done(conn, notification_id: str) -> None:
        row = conn.execute(
            f"""SELECT o.severity, o.acknowledged_at_ms, o.first_delivered_ms,
                       (SELECT COUNT(*) FROM {_DELIVERIES} d
                        WHERE d.notification_id=o.notification_id AND d.state='pending') AS pending
                FROM {_OUTBOX} o WHERE o.notification_id=?""",
            (notification_id,),
        ).fetchone()
        if row is None or row["pending"]:
            return
        if row["severity"] == "CRITICAL" and not row["acknowledged_at_ms"] and not row["first_delivered_ms"]:
            return  # stays open: the escalation pass will retry every channel
        conn.execute(f"UPDATE {_OUTBOX} SET completed=1 WHERE notification_id=?", (notification_id,))

    async def dispatch_due(self, now_ms: Optional[int] = None) -> int:
        """One delivery pass. Returns how many channel deliveries succeeded."""
        now = int(now_ms or _now_ms())
        try:
            due = await asyncio.to_thread(self._prepare, now)
        except Exception as exc:  # noqa: BLE001
            log.warning("notification outbox unavailable: %s", type(exc).__name__)
            return await self._deliver_spooled(now)
        delivered = 0
        if self.spooled():
            delivered += await self._deliver_spooled(now)
        channel_cache: dict[str, dict[str, ChannelConfig]] = {}
        for n, channel_id, attempts in due:
            if n.uid not in channel_cache:
                channel_cache[n.uid] = {
                    c.channel_id: c for c in await asyncio.to_thread(load_channels, n.uid)
                }
            channel = channel_cache[n.uid].get(channel_id)
            if channel is None:
                result = DeliveryResult(False, "channel was removed", skipped=True)
            else:
                result = await self._send(channel, n)
                if not result.waiting and not result.skipped:
                    await asyncio.to_thread(record_channel_health, n.uid, channel, result.ok, result.error)
            if result.ok:
                delivered += 1
            elif not result.waiting and not result.skipped:
                # Never log the error text verbatim beyond the adapter's own safe summary.
                # Throttled per channel/severity/category/error: an unregistered
                # phone fails identically on every retry of every alert.
                log_throttled(log, logging.WARNING,
                              ("notify-delivery", channel_id, n.severity, n.category,
                               str(result.error)[:120]),
                              "notification delivery failed [%s/%s %s]: %s",
                              channel_id, n.severity, n.category, result.error)
            try:
                await asyncio.to_thread(self._record, n, channel_id, attempts, result, now)
            except Exception as exc:  # noqa: BLE001
                log.warning("notification delivery bookkeeping failed: %s", type(exc).__name__)
        return delivered

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        while True:
            try:
                await self.dispatch_due()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - delivery must never disrupt trading
                log.warning("notification dispatch cycle failed: %s", type(exc).__name__)
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=_DISPATCH_INTERVAL_S)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()

    # ── operator surface ────────────────────────────────────────────────────
    def list_for(self, uids: Sequence[str], *, limit: int = 50, unacknowledged_only: bool = False) -> list[dict]:
        uids = [u for u in dict.fromkeys(uids) if u]
        if not uids:
            return []
        marks = ",".join("?" for _ in uids)
        _init()
        with _conn(_DRAIN_TIMEOUT_S) as conn:
            where = f"uid IN ({marks})"
            if unacknowledged_only:
                where += " AND acknowledged_at_ms=0"
            rows = conn.execute(
                f"SELECT * FROM {_OUTBOX} WHERE {where} ORDER BY created_at_ms DESC LIMIT ?",
                (*uids, max(1, min(int(limit), 200))),
            ).fetchall()
            ids = [r["notification_id"] for r in rows]
            deliveries: dict[str, list[dict]] = {}
            if ids:
                q = ",".join("?" for _ in ids)
                for d in conn.execute(
                    f"""SELECT notification_id, channel_id, state, attempts, last_error, delivered_ms
                        FROM {_DELIVERIES} WHERE notification_id IN ({q})""", ids,
                ).fetchall():
                    deliveries.setdefault(d["notification_id"], []).append({
                        "channel": d["channel_id"], "state": d["state"], "attempts": int(d["attempts"]),
                        "last_error": d["last_error"], "delivered_ms": int(d["delivered_ms"]),
                    })
        items = []
        for r in rows:
            n = _row_to_notification(r)
            item = n.as_dict()
            item["deliveries"] = deliveries.get(n.notification_id, [])
            items.append(item)
        # Held in memory while the database is down: still shown, never hidden.
        for n in self.spooled():
            if n.uid in uids and (not unacknowledged_only or not n.acknowledged_at_ms):
                item = n.as_dict()
                item["deliveries"] = []
                item["held_in_memory"] = True
                items.insert(0, item)
        return items

    def counts(self, uids: Sequence[str]) -> dict:
        uids = [u for u in dict.fromkeys(uids) if u]
        if not uids:
            return {"unacknowledged": 0, "critical_unacknowledged": 0}
        marks = ",".join("?" for _ in uids)
        _init()
        with _conn(_DRAIN_TIMEOUT_S) as conn:
            row = conn.execute(
                f"""SELECT COUNT(*) AS n,
                           SUM(CASE WHEN severity='CRITICAL' THEN 1 ELSE 0 END) AS c
                    FROM {_OUTBOX} WHERE uid IN ({marks}) AND acknowledged_at_ms=0""",
                uids,
            ).fetchone()
        spooled = [n for n in self.spooled() if n.uid in uids]
        return {
            "unacknowledged": int(row["n"] or 0) + len(spooled),
            "critical_unacknowledged": int(row["c"] or 0) + sum(1 for n in spooled if n.critical),
        }

    def acknowledge(self, uids: Sequence[str], notification_ids: Optional[Sequence[str]], by: str) -> int:
        """Acknowledge notifications (``None`` = all visible). Stops escalation and retries."""
        uids = [u for u in dict.fromkeys(uids) if u]
        if not uids:
            return 0
        now = _now_ms()
        marks = ",".join("?" for _ in uids)
        changed = 0
        with self._spool_lock:
            for nid, (n, delivered, last) in list(self._spool.items()):
                if n.uid in uids and (notification_ids is None or nid in notification_ids):
                    self._spool[nid] = (replace(n, acknowledged_at_ms=now, acknowledged_by=by), delivered, last)
        _init()
        with _conn(_DRAIN_TIMEOUT_S) as conn:
            if notification_ids is None:
                ids = [r[0] for r in conn.execute(
                    f"SELECT notification_id FROM {_OUTBOX} WHERE uid IN ({marks}) AND acknowledged_at_ms=0",
                    uids,
                ).fetchall()]
            else:
                q = ",".join("?" for _ in notification_ids) or "''"
                ids = [r[0] for r in conn.execute(
                    f"""SELECT notification_id FROM {_OUTBOX}
                        WHERE uid IN ({marks}) AND acknowledged_at_ms=0 AND notification_id IN ({q})""",
                    (*uids, *notification_ids),
                ).fetchall()]
            for nid in ids:
                conn.execute(
                    f"UPDATE {_OUTBOX} SET acknowledged_at_ms=?, acknowledged_by=? WHERE notification_id=?",
                    (now, str(by or "")[:80], nid),
                )
                # A human has it: stop paging every other channel about it.
                conn.execute(
                    f"""UPDATE {_DELIVERIES} SET state='skipped', last_error='acknowledged'
                        WHERE notification_id=? AND state='pending'""", (nid,),
                )
                self._complete_if_done(conn, nid)
                changed += 1
        return changed

    async def send_test(self, uid: str, channel_id: str) -> DeliveryResult:
        """Send a test straight through one channel (not via the outbox)."""
        channel = next((c for c in load_channels(uid) if c.channel_id == channel_id), None)
        if channel is None:
            raise KeyError(channel_id)
        n = Notification(
            notification_id="NTF-test-" + uuid.uuid4().hex[:12], uid=uid, severity="INFO",
            category="test", title="Sterling test notification",
            what_happened=f"This is a test from Sterling to {channel.label or channel.kind}.",
            trading_blocked=False, affected=(), next_action="Nothing. If you can read this, the channel works.",
            dedupe_key="test:" + uuid.uuid4().hex, source="test", created_at_ms=_now_ms(),
        )
        adapter = self.adapter_for(channel)
        result = DeliveryResult(False, f"{channel.kind} channel is unavailable") if adapter is None else None
        if result is None:
            try:
                result = await asyncio.wait_for(adapter.send(channel, n, test=True), timeout=_SEND_TIMEOUT_S)
            except asyncio.TimeoutError:
                result = DeliveryResult(False, "timed out")
            except Exception as exc:  # noqa: BLE001
                result = DeliveryResult(False, f"{channel.kind} delivery failed ({type(exc).__name__})")
        await asyncio.to_thread(record_channel_health, uid, channel, result.ok, result.error)
        return result

    def channel_status(self, uid: str) -> list[dict]:
        """Channels for one user, with availability and last successful delivery."""
        health = channel_health()
        result = []
        for ch in load_channels(uid):
            adapter = self.adapter_for(ch)
            try:
                available, reason = adapter.availability(ch, uid) if adapter else (False, "unavailable")
            except Exception as exc:  # noqa: BLE001
                available, reason = False, f"unavailable ({type(exc).__name__})"
            h = health.get((ch.owner_uid or uid, ch.channel_id), {})
            result.append({
                "id": ch.channel_id, "kind": ch.kind, "label": ch.label, "source": ch.source,
                "enabled": ch.enabled, "min_severity": ch.min_severity, "categories": list(ch.categories),
                "available": bool(available), "status": reason,
                "masked_url": mask_url(ch.url) if ch.url else "",
                "removable": ch.source == "settings",
                # Reaches a human with no Sterling tab open, for every CRITICAL.
                "critical_capable": bool(ch.enabled and available and ch.kind != "in_app"
                                         and not ch.categories),
                "last_success_ms": h.get("last_success_ms", 0),
                "last_failure_ms": h.get("last_failure_ms", 0),
                "last_error": h.get("last_error", ""),
            })
        return result

    def reset_for_tests(self) -> None:
        with self._spool_lock:
            self._spool.clear()
        _initialised_paths.clear()


def known_uids() -> list[str]:
    """Every uid that has channel settings, notifications or is the env owner."""
    uids = {env_owner_uid()}
    try:
        _init()
        with _conn() as conn:
            uids.update(r[0] for r in conn.execute(f"SELECT DISTINCT owner_uid FROM {_CHANNELS}").fetchall())
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.services.exchanges.kite import accounts as kite_accounts

        uids.update(str(a.user_id) for a in kite_accounts.all_accounts() if getattr(a, "is_active", False))
    except Exception:  # noqa: BLE001
        pass
    return sorted(u for u in uids if u)


#: Process singleton. Every alert source emits here.
notification_router = NotificationRouter()


def emit(*args, **kwargs) -> Optional[str]:
    return notification_router.emit(*args, **kwargs)
