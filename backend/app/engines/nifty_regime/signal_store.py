"""Persistent, tenant-scoped multi-week signal store for Options Signals.

Follows Sterling's shared durability conventions:
- ``app.core.state_paths.state_path`` (survives restarts & honors ``STERLING_STATE_ROOT``).
- ``app.services.sqlite_writer.begin`` (FIFO WAL writer admission across threads).
- Read-only SQLite URI (``?mode=ro``) for instant cross-restart cold loads (<5ms)
  so the UI never flashes the sample archive after a deploy/restart.
- Strict tenant isolation keyed by ``f"{user_id}:{account_id}"`` (matches
  ``apex_signal_history``).

Strictly read-only research state — never stores broker secrets or order authority.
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
_OPEN_STATUSES = ("EOD_EXIT", "CARRIED", "ACTIVE")


def _db_path() -> Path:
    return state_path("data/nifty-regime-signals.sqlite3")


def scope_key(user_id: str, account_id: str) -> str:
    uid = str(user_id or "").strip()
    aid = str(account_id or "").strip()
    if not uid or not aid:
        raise ValueError("user_id and account_id are required for signal store scope")
    return f"{uid}:{aid}"


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nr_signals (
            scope           TEXT    NOT NULL,
            signal_id       TEXT    NOT NULL,
            session_date    TEXT    NOT NULL,
            symbol          TEXT    NOT NULL,
            option_token    INTEGER,
            origin_id       TEXT,
            carried_forward INTEGER NOT NULL DEFAULT 0,
            status          TEXT    NOT NULL,
            payload         TEXT    NOT NULL,
            updated_at      TEXT    NOT NULL,
            PRIMARY KEY (scope, signal_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_nr_signals_scope_date "
        "ON nr_signals(scope, session_date DESC, signal_id DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_nr_signals_open "
        "ON nr_signals(scope, status)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nr_scan_meta (
            scope                  TEXT    PRIMARY KEY,
            universe_count         INTEGER NOT NULL DEFAULT 0,
            total_fno_underlyings  INTEGER NOT NULL DEFAULT 0,
            scanned_through_date   TEXT    NOT NULL DEFAULT '',
            as_of                  TEXT    NOT NULL DEFAULT '',
            updated_at             TEXT    NOT NULL DEFAULT '',
            rules_version          TEXT    NOT NULL DEFAULT ''
        )
        """
    )
    cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(nr_scan_meta)").fetchall()}
    if "rules_version" not in cols:
        conn.execute("ALTER TABLE nr_scan_meta ADD COLUMN rules_version TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS nr_spot_coverage (
            scope      TEXT NOT NULL,
            underlying TEXT NOT NULL,
            last_date  TEXT NOT NULL,
            PRIMARY KEY (scope, underlying)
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
        log.debug("nifty_regime signal_store RO open skipped: %s", exc)
        return None


def load_signals(
    scope: str,
    *,
    days_limit: int = DEFAULT_RETENTION_DAYS,
    reference_date: str = "",
    expected_rules_version: str = "",
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Load persisted signals + scan metadata for one tenant/account scope (instant RO read)."""
    conn = _open_ro()
    if conn is None:
        return [], None
    try:
        with closing(conn):
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name IN ('nr_signals', 'nr_scan_meta')"
                ).fetchall()
            }
            if "nr_signals" not in tables:
                return [], None

            meta: dict[str, Any] | None = None
            stored_version = ""
            if "nr_scan_meta" in tables:
                cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(nr_scan_meta)").fetchall()}
                sel_ver = ", rules_version" if "rules_version" in cols else ""
                mrow = conn.execute(
                    f"SELECT universe_count, total_fno_underlyings, scanned_through_date, as_of, updated_at{sel_ver} "
                    "FROM nr_scan_meta WHERE scope = ?",
                    (scope,),
                ).fetchone()
                if mrow is not None:
                    stored_version = str(mrow[5] or "") if len(mrow) > 5 else ""
                    meta = {
                        "universe_count": int(mrow[0] or 0),
                        "total_fno_underlyings": int(mrow[1] or 0),
                        "scanned_through_date": str(mrow[2] or ""),
                        "as_of": str(mrow[3] or ""),
                        "updated_at": str(mrow[4] or ""),
                        "rules_version": stored_version,
                    }

            if expected_rules_version and stored_version != expected_rules_version:
                return [], meta

            ref_iso = reference_date[:10] if reference_date else datetime.now(timezone.utc).date().isoformat()
            cutoff_iso = (date.fromisoformat(ref_iso) - timedelta(days=max(1, int(days_limit)))).isoformat()
            rows = conn.execute(
                "SELECT payload FROM nr_signals "
                "WHERE scope = ? AND session_date >= ? "
                "ORDER BY session_date DESC, signal_id DESC",
                (scope, cutoff_iso),
            ).fetchall()

            signals: list[dict[str, Any]] = []
            for (raw,) in rows:
                try:
                    item = json.loads(raw)
                    if isinstance(item, dict):
                        signals.append(item)
                except Exception:  # noqa: BLE001
                    continue

            return signals, meta
    except Exception as exc:  # noqa: BLE001
        log.warning("nifty_regime signal_store load failed: %s", exc)
        return [], None


def load_open_origins(
    scope: str,
    today_iso: str,
    *,
    expected_rules_version: str = "",
) -> list[dict[str, Any]]:
    """Return Day 0 origin rows whose carry-forward chain is still unresolved and unexpired."""
    signals, _ = load_signals(
        scope,
        days_limit=DEFAULT_RETENTION_DAYS,
        reference_date=today_iso,
        expected_rules_version=expected_rules_version,
    )
    if not signals:
        return []

    by_id: dict[str, dict[str, Any]] = {str(s["id"]): s for s in signals if s.get("id")}
    latest_by_origin: dict[str, dict[str, Any]] = {}
    for s in signals:
        oid = str(s.get("origin_id") or s.get("id") or "")
        if not oid:
            continue
        cur = latest_by_origin.get(oid)
        if cur is None or str(s.get("session_date", "")) > str(cur.get("session_date", "")):
            latest_by_origin[oid] = s

    open_origins: list[dict[str, Any]] = []
    for oid, latest in latest_by_origin.items():
        if latest.get("status") not in _OPEN_STATUSES:
            continue
        origin = by_id.get(oid)
        if origin is None or origin.get("carried_forward"):
            continue
        if origin.get("status") != "EOD_EXIT":
            continue
        if origin.get("carry_eligible") is False:
            continue
        expiry = str(origin.get("expiry") or "")[:10]
        if expiry and today_iso and expiry < today_iso[:10]:
            continue
        open_origins.append(origin)
    return open_origins


def load_settled_origin_ids(
    scope: str,
    *,
    expected_rules_version: str = "",
) -> set[str]:
    """Return Day 0 origin IDs already settled terminally (STOP_HIT / TARGET_HIT)."""
    conn = _open_ro()
    if conn is None:
        return set()
    try:
        with closing(conn):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nr_signals'"
            ).fetchone()
            if not exists:
                return set()
            if expected_rules_version:
                meta_exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nr_scan_meta'"
                ).fetchone()
                stored_version = ""
                if meta_exists:
                    cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(nr_scan_meta)").fetchall()}
                    if "rules_version" in cols:
                        mrow = conn.execute(
                            "SELECT rules_version FROM nr_scan_meta WHERE scope = ?",
                            (scope,),
                        ).fetchone()
                        stored_version = str(mrow[0] or "") if mrow else ""
                if stored_version != expected_rules_version:
                    return set()
            rows = conn.execute(
                "SELECT COALESCE(NULLIF(origin_id, ''), signal_id) "
                "FROM nr_signals WHERE scope = ? AND status IN ('STOP_HIT', 'TARGET_HIT')",
                (scope,),
            ).fetchall()
            return {str(r[0]) for r in rows if r[0]}
    except Exception as exc:  # noqa: BLE001
        log.debug("nifty_regime load_settled_origin_ids skipped: %s", exc)
        return set()


def load_spot_coverage(scope: str) -> dict[str, str]:
    """Return ``{underlying: last_scanned_iso_date}`` for incremental sweeps."""
    conn = _open_ro()
    if conn is None:
        return {}
    try:
        with closing(conn):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nr_spot_coverage'"
            ).fetchone()
            if not exists:
                return {}
            rows = conn.execute(
                "SELECT underlying, last_date FROM nr_spot_coverage WHERE scope = ?",
                (scope,),
            ).fetchall()
            return {str(u): str(d) for u, d in rows if u and d}
    except Exception as exc:  # noqa: BLE001
        log.debug("nifty_regime load_spot_coverage skipped: %s", exc)
        return {}


def upsert_signals(
    scope: str,
    signals: Sequence[dict[str, Any]],
    *,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    today_iso: str = "",
    universe_count: int = 0,
    total_fno_underlyings: int = 0,
    as_of: str = "",
    spot_coverage: Mapping[str, str] | None = None,
    rules_version: str = "",
) -> int:
    """Persist signal rows + scan metadata atomically using Sterling's FIFO WAL writer."""
    path = _db_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        ref_iso = today_iso[:10] if today_iso else datetime.now(timezone.utc).date().isoformat()
        cutoff_iso = (date.fromisoformat(ref_iso) - timedelta(days=max(1, int(retention_days)))).isoformat()

        rows = []
        for s in signals:
            sid = str(s.get("id") or "")
            sdate = str(s.get("session_date") or "")[:10]
            sym = str(s.get("symbol") or "")
            if not sid or not sdate or not sym:
                continue
            tok = s.get("option_token")
            tok_val = int(tok) if isinstance(tok, (int, float)) and int(tok) > 0 else None
            origin_id = str(s["origin_id"]) if s.get("origin_id") else None
            carried = 1 if s.get("carried_forward") else 0
            status = str(s.get("status") or "EOD_EXIT")
            payload = json.dumps(s, sort_keys=True, separators=(",", ":"), allow_nan=False)
            rows.append((scope, sid, sdate, sym, tok_val, origin_id, carried, status, payload, now_iso))

        with closing(sqlite3.connect(path, timeout=30.0)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")
            _ensure_schema(conn)
            from app.services import sqlite_writer

            sqlite_writer.begin(conn, "nifty_regime_signals")
            if rules_version:
                mrow = conn.execute(
                    "SELECT rules_version FROM nr_scan_meta WHERE scope = ?",
                    (scope,),
                ).fetchone()
                prev_ver = str(mrow[0] or "") if mrow else ""
                if prev_ver != rules_version:
                    # Drop old-rule ghost rows atomically so old & new rule sets never mix.
                    conn.execute("DELETE FROM nr_signals WHERE scope = ?", (scope,))
                    conn.execute("DELETE FROM nr_spot_coverage WHERE scope = ?", (scope,))

            if rows:
                conn.executemany(
                    """
                    INSERT INTO nr_signals (
                        scope, signal_id, session_date, symbol, option_token,
                        origin_id, carried_forward, status, payload, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scope, signal_id) DO UPDATE SET
                        session_date=excluded.session_date,
                        symbol=excluded.symbol,
                        option_token=COALESCE(excluded.option_token, nr_signals.option_token),
                        origin_id=excluded.origin_id,
                        carried_forward=excluded.carried_forward,
                        status=excluded.status,
                        payload=excluded.payload,
                        updated_at=excluded.updated_at
                    """,
                    rows,
                )

            if spot_coverage:
                cov_rows = [
                    (scope, str(u).upper(), str(d)[:10])
                    for u, d in spot_coverage.items()
                    if u and d
                ]
                if cov_rows:
                    conn.executemany(
                        """
                        INSERT INTO nr_spot_coverage (scope, underlying, last_date)
                        VALUES (?, ?, ?)
                        ON CONFLICT(scope, underlying) DO UPDATE SET
                            last_date = MAX(nr_spot_coverage.last_date, excluded.last_date)
                        """,
                        cov_rows,
                    )

            conn.execute(
                """
                INSERT INTO nr_scan_meta (
                    scope, universe_count, total_fno_underlyings,
                    scanned_through_date, as_of, updated_at, rules_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scope) DO UPDATE SET
                    universe_count = CASE WHEN excluded.universe_count > 0 THEN excluded.universe_count ELSE nr_scan_meta.universe_count END,
                    total_fno_underlyings = CASE WHEN excluded.total_fno_underlyings > 0 THEN excluded.total_fno_underlyings ELSE nr_scan_meta.total_fno_underlyings END,
                    scanned_through_date = CASE WHEN excluded.scanned_through_date != '' THEN excluded.scanned_through_date ELSE nr_scan_meta.scanned_through_date END,
                    as_of = CASE WHEN excluded.as_of != '' THEN excluded.as_of ELSE nr_scan_meta.as_of END,
                    updated_at = excluded.updated_at,
                    rules_version = CASE WHEN excluded.rules_version != '' THEN excluded.rules_version ELSE nr_scan_meta.rules_version END
                """,
                (
                    scope,
                    int(universe_count or 0),
                    int(total_fno_underlyings or 0),
                    ref_iso,
                    as_of or now_iso,
                    now_iso,
                    rules_version,
                ),
            )

            # Gentle retention prune for this scope only (multi-week history stays intact).
            conn.execute(
                "DELETE FROM nr_signals WHERE scope = ? AND session_date < ?",
                (scope, cutoff_iso),
            )
            conn.commit()
            return len(rows)
    except Exception as exc:  # noqa: BLE001
        log.warning("nifty_regime signal_store upsert failed: %s", exc)
        return 0


def clear_scope(scope: str | None = None) -> None:
    """Test helper: remove persisted rows for one scope (or all scopes)."""
    path = _db_path()
    if not path.is_file():
        return
    try:
        with closing(sqlite3.connect(path, timeout=5.0)) as conn, conn:
            if scope is None:
                for tbl in ("nr_signals", "nr_scan_meta", "nr_spot_coverage"):
                    conn.execute(f"DELETE FROM {tbl}")
            else:
                for tbl in ("nr_signals", "nr_scan_meta", "nr_spot_coverage"):
                    conn.execute(f"DELETE FROM {tbl} WHERE scope = ?", (scope,))
    except Exception:  # noqa: BLE001
        pass
