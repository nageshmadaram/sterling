"""Persistent, tenant-scoped multi-day signal store for Sector RS.

Follows Sterling's durability pattern (matching ``nifty_regime/signal_store.py``):
- ``app.core.state_paths.state_path`` (survives restarts & honors ``STERLING_STATE_ROOT``).
- ``app.services.sqlite_writer.begin`` (FIFO WAL writer admission).
- Read-only SQLite URI (``?mode=ro``) for instant cross-restart cold loads (<5ms).
- Strict tenant isolation keyed by ``f"{user_id}:{account_id}"``.
"""
from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Mapping, Sequence

from app.core.state_paths import state_path

log = logging.getLogger(__name__)
DEFAULT_RETENTION_DAYS = 90


def _db_path() -> Path:
    return state_path("data/sector-rs-signals.sqlite3")


def scope_key(user_id: str, account_id: str) -> str:
    uid = str(user_id or "").strip()
    aid = str(account_id or "").strip()
    if not uid or not aid:
        raise ValueError("user_id and account_id are required for Sector RS store scope")
    return f"{uid}:{aid}"


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS srs_signals (
            scope        TEXT    NOT NULL,
            signal_id    TEXT    NOT NULL,
            session_date TEXT    NOT NULL,
            symbol       TEXT    NOT NULL,
            status       TEXT    NOT NULL,
            picked       INTEGER NOT NULL DEFAULT 0,
            payload      TEXT    NOT NULL,
            updated_at   TEXT    NOT NULL,
            PRIMARY KEY (scope, signal_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_srs_signals_scope_date "
        "ON srs_signals(scope, session_date DESC, signal_id DESC)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS srs_days (
            scope        TEXT NOT NULL,
            session_date TEXT NOT NULL,
            regime       TEXT NOT NULL,
            payload      TEXT NOT NULL,
            updated_at   TEXT NOT NULL,
            PRIMARY KEY (scope, session_date)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS srs_scan_meta (
            scope             TEXT    PRIMARY KEY,
            universe_count    INTEGER NOT NULL DEFAULT 0,
            mapping_source    TEXT    NOT NULL DEFAULT 'unmapped',
            unmapped_sectors  TEXT    NOT NULL DEFAULT '[]',
            scanned_through   TEXT    NOT NULL DEFAULT '',
            as_of             TEXT    NOT NULL DEFAULT '',
            updated_at        TEXT    NOT NULL DEFAULT ''
        )
        """
    )


def _open_ro() -> sqlite3.Connection | None:
    path = _db_path()
    try:
        if not path.is_file():
            return None
        return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
    except Exception as exc:  # noqa: BLE001
        log.debug("sector_rs signal_store RO open skipped: %s", exc)
        return None


def load_feed(
    scope: str,
    *,
    days_limit: int = DEFAULT_RETENTION_DAYS,
    reference_date: str = "",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    """Load persisted signals, per-day context, and metadata instantly (RO SQLite)."""
    conn = _open_ro()
    if conn is None:
        return [], [], None
    try:
        with closing(conn):
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name IN ('srs_signals', 'srs_days', 'srs_scan_meta')"
                ).fetchall()
            }
            if "srs_signals" not in tables:
                return [], [], None

            ref_iso = reference_date[:10] if reference_date else datetime.now(timezone.utc).date().isoformat()
            cutoff_iso = (date.fromisoformat(ref_iso) - timedelta(days=max(1, int(days_limit)))).isoformat()

            sig_rows = conn.execute(
                "SELECT payload FROM srs_signals "
                "WHERE scope = ? AND session_date >= ? "
                "ORDER BY session_date DESC, picked DESC, signal_id ASC",
                (scope, cutoff_iso),
            ).fetchall()

            signals: list[dict[str, Any]] = []
            for (raw,) in sig_rows:
                try:
                    item = json.loads(raw)
                    if isinstance(item, dict):
                        signals.append(item)
                except Exception:  # noqa: BLE001
                    continue

            days: list[dict[str, Any]] = []
            if "srs_days" in tables:
                day_rows = conn.execute(
                    "SELECT payload FROM srs_days "
                    "WHERE scope = ? AND session_date >= ? "
                    "ORDER BY session_date DESC",
                    (scope, cutoff_iso),
                ).fetchall()
                for (raw,) in day_rows:
                    try:
                        item = json.loads(raw)
                        if isinstance(item, dict):
                            days.append(item)
                    except Exception:  # noqa: BLE001
                        continue

            meta: dict[str, Any] | None = None
            if "srs_scan_meta" in tables:
                mrow = conn.execute(
                    "SELECT universe_count, mapping_source, unmapped_sectors, scanned_through, as_of, updated_at "
                    "FROM srs_scan_meta WHERE scope = ?",
                    (scope,),
                ).fetchone()
                if mrow is not None:
                    try:
                        unmapped = json.loads(mrow[2] or "[]")
                    except Exception:  # noqa: BLE001
                        unmapped = []
                    meta = {
                        "universe_count": int(mrow[0] or 0),
                        "mapping_source": str(mrow[1] or "unmapped"),
                        "unmapped_sectors": unmapped if isinstance(unmapped, list) else [],
                        "scanned_through": str(mrow[3] or ""),
                        "as_of": str(mrow[4] or ""),
                        "updated_at": str(mrow[5] or ""),
                    }
            return signals, days, meta
    except Exception as exc:  # noqa: BLE001
        log.debug("sector_rs signal_store load failed: %s", exc)
        return [], [], None


def upsert_feed(
    scope: str,
    signals: Sequence[Mapping[str, Any]],
    days: Sequence[Mapping[str, Any]],
    *,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    today_iso: str = "",
    universe_count: int = 0,
    mapping_source: str = "unmapped",
    unmapped_sectors: Sequence[str] = (),
    as_of: str = "",
) -> int:
    """Persist signal rows, daily context summaries, and scan metadata atomically."""
    path = _db_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        ref_iso = today_iso[:10] if today_iso else datetime.now(timezone.utc).date().isoformat()
        cutoff_iso = (date.fromisoformat(ref_iso) - timedelta(days=max(1, int(retention_days)))).isoformat()

        sig_rows = []
        for s in signals:
            sid = str(s.get("id") or "")
            sdate = str(s.get("session_date") or "")[:10]
            sym = str(s.get("symbol") or "")
            if not sid or not sdate or not sym:
                continue
            status = str(s.get("status") or "EOD_EXIT")
            picked = 1 if s.get("selected_pick") else 0
            payload = json.dumps(dict(s), sort_keys=True, separators=(",", ":"), allow_nan=False)
            sig_rows.append((scope, sid, sdate, sym, status, picked, payload, now_iso))

        day_rows = []
        for d in days:
            sdate = str(d.get("session_date") or "")[:10]
            regime = str((d.get("anchor") or {}).get("regime") or "NEUTRAL_CHOP")
            if not sdate:
                continue
            payload = json.dumps(dict(d), sort_keys=True, separators=(",", ":"), allow_nan=False)
            day_rows.append((scope, sdate, regime, payload, now_iso))

        scanned_dates = [d.get("session_date", "")[:10] for d in days if d.get("session_date")]
        scanned_through = max(scanned_dates) if scanned_dates else ref_iso

        with closing(sqlite3.connect(path, timeout=30.0)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            _ensure_schema(conn)
            from app.services import sqlite_writer

            sqlite_writer.begin(conn, "sector_rs_signals")
            # Replace signals on scanned dates so stale candidates from re-evaluated days do not linger.
            for sdate in sorted(set(scanned_dates)):
                conn.execute(
                    "DELETE FROM srs_signals WHERE scope = ? AND session_date = ?",
                    (scope, sdate),
                )
            if sig_rows:
                conn.executemany(
                    """
                    INSERT INTO srs_signals (
                        scope, signal_id, session_date, symbol, status, picked, payload, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scope, signal_id) DO UPDATE SET
                        session_date=excluded.session_date,
                        symbol=excluded.symbol,
                        status=excluded.status,
                        picked=excluded.picked,
                        payload=excluded.payload,
                        updated_at=excluded.updated_at
                    """,
                    sig_rows,
                )
            if day_rows:
                conn.executemany(
                    """
                    INSERT INTO srs_days (
                        scope, session_date, regime, payload, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(scope, session_date) DO UPDATE SET
                        regime=excluded.regime,
                        payload=excluded.payload,
                        updated_at=excluded.updated_at
                    """,
                    day_rows,
                )
            conn.execute(
                """
                INSERT INTO srs_scan_meta (
                    scope, universe_count, mapping_source, unmapped_sectors, scanned_through, as_of, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scope) DO UPDATE SET
                    universe_count=excluded.universe_count,
                    mapping_source=excluded.mapping_source,
                    unmapped_sectors=excluded.unmapped_sectors,
                    scanned_through=excluded.scanned_through,
                    as_of=excluded.as_of,
                    updated_at=excluded.updated_at
                """,
                (
                    scope,
                    int(universe_count),
                    str(mapping_source),
                    json.dumps(list(unmapped_sectors)),
                    scanned_through,
                    as_of or now_iso,
                    now_iso,
                ),
            )
            conn.execute("DELETE FROM srs_signals WHERE scope = ? AND session_date < ?", (scope, cutoff_iso))
            conn.execute("DELETE FROM srs_days WHERE scope = ? AND session_date < ?", (scope, cutoff_iso))
            conn.commit()
        return len(sig_rows)
    except Exception as exc:  # noqa: BLE001
        log.warning("sector_rs signal_store upsert failed: %s", exc)
        return 0
