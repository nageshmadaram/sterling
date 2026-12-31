"""Durable per-user Telegram lifecycle outbox.

Trade state transitions must never wait on Telegram HTTP. Writers persist a small
event locally; the existing Telegram alert worker drains the queue and records
acknowledgement per destination. A failed destination remains pending and is
retried with bounded exponential backoff.

This queue is for the release trading lifecycle (entry/protection/trail/exit),
not strategy signal generation. Signal dedupe remains in telegram_kite.py.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

_TABLE = "telegram_lifecycle_outbox"
_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000
_MAX_ROWS_PER_USER = 1000
#: Writers run on trading coroutines.  The shared ``db._conn()`` waits up to 15 s
#: for a busy writer; an alert must never hold the event loop that long, so the
#: outbox uses a short lock timeout and spools in memory on contention instead.
_FAST_TIMEOUT_S = 1.5
_SPOOL_MAX = 500
log = logging.getLogger(__name__)

_init_lock = threading.Lock()
_initialised_paths: set[str] = set()
_spool: "deque[dict]" = deque(maxlen=_SPOOL_MAX)
_spool_lock = threading.Lock()


@dataclass(frozen=True)
class LifecycleEvent:
    event_id: str
    uid: str
    dedupe_key: str
    strategy: str
    event_type: str
    title: str
    detail: str
    severity: str
    created_at_ms: int
    delivered_to: tuple[str, ...]
    attempts: int
    next_attempt_ms: int
    last_error: str


def _now_ms() -> int:
    return int(time.time() * 1000)


@contextmanager
def _fast_conn(timeout_s: float | None = None):
    """Short-timeout connection to the shared SQLite store (see ``_FAST_TIMEOUT_S``)."""
    from app.services import db

    timeout_s = _FAST_TIMEOUT_S if timeout_s is None else timeout_s
    # sqlite3.connect(path) silently creates a new empty database if the
    # deployment loses/misconfigures its original durable journal. A fresh
    # empty outbox would falsely appear to contain no undelivered trade alerts.
    # mode=rw allows writes only to an EXISTING SQLite file.
    path = Path(db._DB_PATH).expanduser()
    if not path.is_file():
        raise FileNotFoundError("Telegram lifecycle durable database missing")
    conn = sqlite3.connect(
        f"{path.resolve(strict=True).as_uri()}?mode=rw",
        uri=True,
        timeout=timeout_s,
    )
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f"PRAGMA busy_timeout={int(timeout_s * 1000)}")
        conn.execute("PRAGMA synchronous=NORMAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _init() -> None:
    """Create the table once per database path (not on every alert)."""
    from app.services import db

    if not db.is_available():
        raise RuntimeError("lifecycle alert outbox database unavailable")
    path = str(db._DB_PATH)
    if path in _initialised_paths and os.path.exists(path):
        return
    with _init_lock:
        if path in _initialised_paths and os.path.isfile(path):
            return
        # Table initialization runs on the alerting path. Use the same
        # short-timeout existing-file connection as event insertion rather
        # than db._conn()'s longer writer wait.
        with _fast_conn() as conn:
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {_TABLE} (
                    event_id        TEXT PRIMARY KEY,
                    uid             TEXT NOT NULL,
                    dedupe_key      TEXT NOT NULL,
                    strategy        TEXT NOT NULL,
                    event_type      TEXT NOT NULL,
                    title           TEXT NOT NULL,
                    detail          TEXT NOT NULL,
                    severity        TEXT NOT NULL,
                    created_at_ms   INTEGER NOT NULL,
                    delivered_json  TEXT NOT NULL DEFAULT '[]',
                    attempts        INTEGER NOT NULL DEFAULT 0,
                    next_attempt_ms INTEGER NOT NULL DEFAULT 0,
                    last_error      TEXT NOT NULL DEFAULT '',
                    completed       INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(uid, dedupe_key)
                )
                """
            )
            columns = {
                str(row[1])
                for row in conn.execute(f"PRAGMA table_info({_TABLE})").fetchall()
            }
            if "completed" not in columns:
                conn.execute(
                    f"ALTER TABLE {_TABLE} ADD COLUMN completed INTEGER NOT NULL DEFAULT 0"
                )
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS ix_{_TABLE}_due "
                f"ON {_TABLE}(uid, completed, next_attempt_ms, created_at_ms)"
            )
        _initialised_paths.add(path)


def _insert(conn, row: dict) -> bool:
    cur = conn.execute(
        f"""
        INSERT OR IGNORE INTO {_TABLE} (
            event_id, uid, dedupe_key, strategy, event_type, title, detail,
            severity, created_at_ms, delivered_json, attempts,
            next_attempt_ms, last_error, completed
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', 0, 0, '', 0)
        """,
        (
            row["event_id"], row["uid"], row["dedupe_key"], row["strategy"],
            row["event_type"], row["title"], row["detail"], row["severity"],
            row["created_at_ms"],
        ),
    )
    if cur.rowcount != 1:
        return False

    # Bound a pathological undeliverable queue.  Aged rows go first; on count
    # overflow, already-delivered rows (kept only for dedupe) are evicted before
    # any event that has not reached Telegram yet.
    owner = row["uid"]
    conn.execute(
        # Never erase a still-undelivered event just because a later alert has
        # arrived more than seven days afterward. The explicit expiry pass in
        # due() records 'expired undelivered' before marking history complete.
        f"DELETE FROM {_TABLE} WHERE uid = ? AND completed = 1 AND created_at_ms < ?",
        (owner, row["created_at_ms"] - _MAX_AGE_MS),
    )
    count = conn.execute(
        f"SELECT COUNT(*) FROM {_TABLE} WHERE uid = ?", (owner,)
    ).fetchone()[0]
    overflow = max(0, int(count) - _MAX_ROWS_PER_USER)
    if overflow:
        # Only successfully delivered events may be aged out for capacity.
        # The old LIMIT query also deleted pending alerts once all completed
        # rows were exhausted, silently discarding broker protection warnings.
        conn.execute(
            f"""
            DELETE FROM {_TABLE}
            WHERE event_id IN (
                SELECT event_id FROM {_TABLE}
                WHERE uid = ? AND completed = 1
                ORDER BY created_at_ms ASC
                LIMIT ?
            )
            """,
            (owner, overflow),
        )
        remaining = conn.execute(
            f"SELECT COUNT(*) FROM {_TABLE} WHERE uid = ?", (owner,)
        ).fetchone()[0]
        if remaining > _MAX_ROWS_PER_USER:
            # Roll back insertion of this NEW alert, preserving the backlog
            # already awaiting delivery. The caller gets a clear failure.
            raise RuntimeError(
                "telegram_lifecycle_outbox_full: undelivered alerts preserved; "
                "new alert was NOT persisted"
            )
    return True


def _flush_spool() -> int:
    """Persist events that could not be written while the database was busy."""
    if not _spool:
        return 0
    flushed = 0
    while True:
        with _spool_lock:
            if not _spool:
                break
            row = _spool[0]
        try:
            _init()
            with _fast_conn() as conn:
                _insert(conn, row)
        except Exception as exc:  # noqa: BLE001
            # A disk, schema, or transient DB failure is NOT proof that the
            # alert was persisted. Never discard it until the insertion has
            # committed (or its durable dedupe identity already exists).
            log.warning(
                "Telegram lifecycle spool flush deferred (event retained): %s",
                type(exc).__name__,
            )
            break
        with _spool_lock:
            if _spool and _spool[0] is row:
                _spool.popleft()
        flushed += 1
    return flushed


def spooled_count() -> int:
    return len(_spool)


def enqueue(
    uid: str,
    *,
    dedupe_key: str,
    strategy: str,
    event_type: str,
    title: str,
    detail: str,
    severity: str = "INFO",
    created_at_ms: int | None = None,
) -> str | None:
    """Persist one lifecycle event; duplicate identities are ignored.

    Notification persistence is non-authoritative for trading. Callers should
    catch failures and continue managing the position; this helper intentionally
    raises so the caller can log that alert durability was unavailable.

    The write never waits longer than ``_FAST_TIMEOUT_S`` for the database: on
    writer contention the event is parked in a bounded in-memory spool and
    flushed by the next drain cycle, so a busy database cannot stall the trading
    coroutine that raised the alert.
    """
    owner = str(uid or "").strip()
    key = str(dedupe_key or "").strip()
    if not owner or not key:
        raise ValueError("lifecycle alert uid and dedupe_key are required")
    row = {
        "event_id": "TGL-" + uuid.uuid4().hex,
        "uid": owner,
        "dedupe_key": key,
        "strategy": str(strategy or "Sterling"),
        "event_type": str(event_type or "UPDATE"),
        "title": str(title or ""),
        "detail": str(detail or ""),
        "severity": str(severity or "INFO").upper(),
        "created_at_ms": int(created_at_ms or _now_ms()),
    }
    try:
        # Initialization also takes a SQLite write lock. Keep it inside the
        # contention handler so a busy schema lock retains this event in the
        # same bounded spool as a busy insert.
        _init()
        with _fast_conn() as conn:
            inserted = _insert(conn, row)
    except sqlite3.OperationalError as exc:
        _mirror_to_router(row)
        # Bounded spooling must not silently evict an older undelivered alert.
        # If there is no remaining capacity, tell the caller persistence failed
        # instead of returning an ID for an event that will never be delivered.
        with _spool_lock:
            if len(_spool) >= min(_SPOOL_MAX, _spool.maxlen or _SPOOL_MAX):
                raise RuntimeError(
                    "telegram_lifecycle_spool_full: alert was NOT retained"
                ) from exc
            _spool.append(row)
        log.warning(
            "Telegram lifecycle alert spooled (database busy) [%s/%s]: %s",
            row["strategy"], row["event_type"], exc,
        )
        return row["event_id"]
    if inserted:
        _mirror_to_router(row)
    return row["event_id"] if inserted else None


def _mirror_to_router(row: dict) -> None:
    """Hand the event to the universal notification router (web push, in-app, Apprise).

    Telegram delivery stays owned by this outbox; the router only observes it.
    Never raises: the lifecycle row is already the durable record.
    """
    try:
        from app.services.notifications.notification_router import notification_router

        notification_router.mirror_lifecycle(row)
    except Exception as exc:  # noqa: BLE001
        log.warning("notification router mirror skipped: %s", type(exc).__name__)


def enqueue_best_effort(
    uid: str,
    *,
    dedupe_key: str,
    strategy: str,
    event_type: str,
    title: str,
    detail: str,
    severity: str = "INFO",
    created_at_ms: int | None = None,
) -> str | None:
    """Persist an alert without allowing notification failure to alter trading."""
    try:
        return enqueue(
            uid,
            dedupe_key=dedupe_key,
            strategy=strategy,
            event_type=event_type,
            title=title,
            detail=detail,
            severity=severity,
            created_at_ms=created_at_ms,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning(
            "Telegram lifecycle alert could not be persisted [%s/%s]: %s",
            strategy, event_type, exc,
        )
        return None


def _event(row) -> LifecycleEvent:
    try:
        delivered = tuple(
            str(v) for v in json.loads(row["delivered_json"] or "[]") if str(v)
        )
    except Exception:
        delivered = ()
    return LifecycleEvent(
        event_id=str(row["event_id"]),
        uid=str(row["uid"]),
        dedupe_key=str(row["dedupe_key"]),
        strategy=str(row["strategy"]),
        event_type=str(row["event_type"]),
        title=str(row["title"]),
        detail=str(row["detail"]),
        severity=str(row["severity"]),
        created_at_ms=int(row["created_at_ms"] or 0),
        delivered_to=delivered,
        attempts=int(row["attempts"] or 0),
        next_attempt_ms=int(row["next_attempt_ms"] or 0),
        last_error=str(row["last_error"] or ""),
    )


_DRAIN_TIMEOUT_S = 5.0


def due(
    uid: str, *, now_ms: int | None = None, limit: int = 50,
    event_id: str | None = None,
) -> list[LifecycleEvent]:
    _init()
    _flush_spool()
    now = int(now_ms or _now_ms())

    with _fast_conn(_DRAIN_TIMEOUT_S) as conn:
        # A CRITICAL that ages out undelivered must be loud, never silent. The
        # notification router keeps its own copy until a human acknowledges it.
        expired, lost = conn.execute(
            f"""
            SELECT COUNT(*), SUM(CASE WHEN severity IN ('CRITICAL', 'ERROR')
                AND delivered_json IN ('', '[]') THEN 1 ELSE 0 END)
            FROM {_TABLE}
            WHERE uid = ? AND completed = 0 AND created_at_ms < ?
            """,
            (str(uid), now - _MAX_AGE_MS),
        ).fetchone()
        if lost:
            log.error(
                "Telegram: %s CRITICAL alert(s) for %s expired with no Telegram delivery; "
                "they remain unacknowledged in the Sterling notification centre",
                lost, uid,
            )
        # An alert this old is history, not news; stop retrying it forever.
        if expired:
            conn.execute(
                f"""
                UPDATE {_TABLE}
                SET completed = 1, next_attempt_ms = 0, last_error = 'expired undelivered'
                WHERE uid = ? AND completed = 0 AND created_at_ms < ?
                """,
                (str(uid), now - _MAX_AGE_MS),
            )
        rows = conn.execute(
            f"""
            SELECT * FROM {_TABLE}
            WHERE uid = ? AND completed = 0 AND created_at_ms >= ? AND next_attempt_ms <= ?
              AND (? IS NULL OR event_id = ?)
            ORDER BY CASE
                WHEN severity IN ('CRITICAL', 'ERROR') THEN 0
                WHEN event_type = 'BROKER CONNECTED' THEN 1
                ELSE 2
            END, created_at_ms ASC
            LIMIT ?
            """,
            (str(uid), now - _MAX_AGE_MS, now, event_id, event_id, max(1, min(int(limit), 200))),
        ).fetchall()
    return [_event(row) for row in rows]


def pending_user_ids() -> list[str]:
    try:
        _init()
        _flush_spool()
        with _fast_conn() as conn:
            rows = conn.execute(
                f"SELECT DISTINCT uid FROM {_TABLE} WHERE completed = 0 ORDER BY uid"
            ).fetchall()
        return [str(row[0]) for row in rows if str(row[0] or "").strip()]
    except Exception as exc:  # noqa: BLE001
        # Durable outbox reads may be unavailable during a disk-full incident.
        # Do not silently hide user identities of alerts safely retained in the
        # process spool: the alert worker still needs to rediscover those users.
        log.warning(
            "Telegram pending-user discovery unavailable; using in-memory spool: %s",
            type(exc).__name__,
        )
        with _spool_lock:
            return sorted({
                str(row.get("uid") or "").strip()
                for row in _spool
                if str(row.get("uid") or "").strip()
            })


def pending_summary(uid: str, *, now_ms: int | None = None) -> dict:
    """Operator-facing queue health: how many alerts are waiting and for how long."""
    now = int(now_ms or _now_ms())
    try:
        _init()
        with _fast_conn() as conn:
            row = conn.execute(
                f"""
                SELECT COUNT(*) AS n, MIN(created_at_ms) AS oldest,
                       COALESCE(MAX(attempts), 0) AS max_attempts
                FROM {_TABLE} WHERE uid = ? AND completed = 0
                """,
                (str(uid),),
            ).fetchone()
        n = int(row["n"] or 0)
        oldest = int(row["oldest"] or 0)
        return {
            "pending": n,
            "oldest_age_s": max(0, (now - oldest) // 1000) if n and oldest else 0,
            "max_attempts": int(row["max_attempts"] or 0),
            "spooled": spooled_count(),
            "readable": True,
        }
    except Exception as exc:  # noqa: BLE001
        # A failed outbox read must not masquerade as zero queued alerts.
        log.warning("Telegram lifecycle queue health UNKNOWN: %s", type(exc).__name__)
        return {
            "pending": None,
            "oldest_age_s": None,
            "max_attempts": None,
            "spooled": spooled_count(),
            "readable": False,
            "error": type(exc).__name__,
        }


def delivery_state(event_id: str) -> dict:
    """Read-only probe used by the notification router's Telegram channel."""
    _init()
    with _fast_conn() as conn:
        row = conn.execute(
            f"SELECT delivered_json, completed, last_error FROM {_TABLE} WHERE event_id = ?",
            (str(event_id),),
        ).fetchone()
    if row is None:
        with _spool_lock:
            spooled = any(r.get("event_id") == event_id for r in _spool)
        return {"state": "pending" if spooled else "missing", "delivered_to": [], "last_error": ""}
    try:
        delivered = [str(v) for v in json.loads(row["delivered_json"] or "[]") if str(v)]
    except Exception:  # noqa: BLE001
        delivered = []
    if delivered:
        state = "delivered"
    elif int(row["completed"] or 0):
        state = "expired"
    else:
        state = "pending"
    return {"state": state, "delivered_to": delivered, "last_error": str(row["last_error"] or "")}


def mark_delivered(event_id: str, destination: str) -> None:
    _init()

    with _fast_conn(_DRAIN_TIMEOUT_S) as conn:
        row = conn.execute(
            f"SELECT delivered_json FROM {_TABLE} WHERE event_id = ?",
            (str(event_id),),
        ).fetchone()
        if row is None:
            return
        try:
            delivered = {str(v) for v in json.loads(row[0] or "[]") if str(v)}
        except Exception:
            delivered = set()
        delivered.add(str(destination))
        conn.execute(
            f"""
            UPDATE {_TABLE}
            SET delivered_json = ?, last_error = ''
            WHERE event_id = ?
            """,
            (json.dumps(sorted(delivered), separators=(",", ":")), str(event_id)),
        )


def backoff_seconds(attempts: int, severity: str = "INFO") -> int:
    """Retry delay: 30 s doubling per attempt, capped so a halt alert is never parked.

    CRITICAL/ERROR events (protection failed, kill switch, unknown outcome) cap at
    2 minutes; everything else at 15 minutes.
    """
    cap = 120 if str(severity or "").upper() in {"CRITICAL", "ERROR"} else 900
    return min(cap, max(30, 30 * (2 ** min(max(int(attempts), 1) - 1, 6))))


def mark_failure(
    event_id: str,
    error: str,
    *,
    now_ms: int | None = None,
    retry_after_s: float | None = None,
) -> None:
    _init()
    now = int(now_ms or _now_ms())

    with _fast_conn(_DRAIN_TIMEOUT_S) as conn:
        row = conn.execute(
            f"SELECT attempts, severity FROM {_TABLE} WHERE event_id = ?",
            (str(event_id),),
        ).fetchone()
        if row is None:
            return
        attempts = int(row[0] or 0) + 1
        delay_s = backoff_seconds(attempts, str(row[1] or "INFO"))
        if retry_after_s:
            # Honour Telegram's own flood-wait hint, bounded so one bad reply
            # cannot park an alert for hours.
            delay_s = max(delay_s, min(int(retry_after_s) + 1, 600))
        conn.execute(
            f"""
            UPDATE {_TABLE}
            SET attempts = ?, next_attempt_ms = ?, last_error = ?
            WHERE event_id = ?
            """,
            (attempts, now + delay_s * 1000, str(error or "")[:500], str(event_id)),
        )


def complete_if_delivered(event_id: str, destinations: Iterable[str]) -> bool:
    """Mark the event done once every currently configured destination acknowledged it.

    The row is retained (``completed = 1``) so its dedupe identity keeps
    suppressing a replay of the same transition.
    """
    wanted = {str(v) for v in destinations if str(v)}
    if not wanted:
        return False
    _init()

    with _fast_conn(_DRAIN_TIMEOUT_S) as conn:
        row = conn.execute(
            f"SELECT delivered_json FROM {_TABLE} WHERE event_id = ?",
            (str(event_id),),
        ).fetchone()
        if row is None:
            return True
        try:
            delivered = {str(v) for v in json.loads(row[0] or "[]") if str(v)}
        except Exception:
            delivered = set()
        if not wanted.issubset(delivered):
            return False
        conn.execute(
            f"""
            UPDATE {_TABLE}
            SET completed = 1, next_attempt_ms = 0, last_error = ''
            WHERE event_id = ?
            """,
            (str(event_id),),
        )
        return True


def expire_backlog(uid: str, *, keep_recent_ms: int = 60 * 60 * 1000,
                   now_ms: int | None = None) -> int:
    """Retire alerts queued while ``uid`` had no Telegram destination.

    Called when the administrator links a user's first chat: days-old trade
    alerts would arrive as a confusing burst. Alerts from the last hour are
    kept and delivered. Rows stay (``completed = 1``) for dedupe.
    """
    _init()
    cutoff = int(now_ms or _now_ms()) - int(keep_recent_ms)
    with _fast_conn(_DRAIN_TIMEOUT_S) as conn:
        cur = conn.execute(
            f"""
            UPDATE {_TABLE}
            SET completed = 1, next_attempt_ms = 0, last_error = 'expired: queued before Telegram was linked'
            WHERE uid = ? AND completed = 0 AND created_at_ms < ?
            """,
            (str(uid), cutoff),
        )
        expired = int(cur.rowcount or 0)
    if expired:
        log.info("Telegram: retired %s alert(s) queued for %s before its chat was linked", expired, uid)
    return expired


def clear_for_tests(uid: str | None = None) -> None:
    with _spool_lock:
        _spool.clear()
    try:
        _init()
        from app.services import db
        with db._conn() as conn:
            if uid is None:
                conn.execute(f"DELETE FROM {_TABLE}")
            else:
                conn.execute(f"DELETE FROM {_TABLE} WHERE uid = ?", (str(uid),))
    except Exception:
        pass


__all__ = [
    "LifecycleEvent",
    "backoff_seconds",
    "clear_for_tests",
    "complete_if_delivered",
    "due",
    "enqueue",
    "enqueue_best_effort",
    "mark_delivered",
    "mark_failure",
    "pending_summary",
    "pending_user_ids",
    "spooled_count",
]
