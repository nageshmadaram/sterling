"""Durable, account-scoped records of actual Apex signal emissions only."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from app.core.state_paths import state_path


def _path():
    return state_path("data/apex-signals.sqlite3")



def _ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS apex_signals (
        scope TEXT NOT NULL, signal_id TEXT NOT NULL,
        session_date TEXT NOT NULL, timestamp_ms INTEGER NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY (scope, signal_id)
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS apex_signals_by_session
        ON apex_signals(scope, session_date, timestamp_ms DESC, signal_id DESC)""")
    db.execute("""CREATE TABLE IF NOT EXISTS apex_scanner_pauses (
        scope TEXT NOT NULL, session_date TEXT NOT NULL,
        PRIMARY KEY (scope, session_date)
    )""")


def is_paused(scope, session_date):
    if not scope:
        raise ValueError("Apex signal scope is required")
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return False
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        # Existing history databases from the previous release have no pause table.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_scanner_pauses'").fetchone():
            return False
        return bool(db.execute("SELECT 1 FROM apex_scanner_pauses WHERE scope=? AND session_date=?",
                               (scope, session_date.isoformat())).fetchone())


def set_paused(scope, session_date, paused):
    if not scope:
        raise ValueError("Apex signal scope is required")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        _ensure_schema(db)
        if paused:
            db.execute("INSERT INTO apex_scanner_pauses VALUES (?, ?) ON CONFLICT DO NOTHING",
                       (scope, session_date.isoformat()))
        else:
            db.execute("DELETE FROM apex_scanner_pauses WHERE scope=? AND session_date=?",
                       (scope, session_date.isoformat()))

def record(scope, session_date, row):
    if not scope:
        raise ValueError("Apex signal scope is required")
    payload = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
    signal_id = sha256(payload.encode()).hexdigest()
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        _ensure_schema(db)
        db.execute("""INSERT INTO apex_signals(scope, signal_id, session_date, timestamp_ms, payload)
            VALUES (?, ?, ?, ?, ?) ON CONFLICT(scope, signal_id) DO NOTHING""",
            (scope, signal_id, session_date.isoformat(), row["timestamp_ms"], payload))


def read(scope, session_date, limit=100, offset=0):
    if not scope or not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Invalid Apex history query")
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return [], 0
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        args = (scope, session_date.isoformat())
        total = db.execute("SELECT COUNT(*) FROM apex_signals WHERE scope=? AND session_date=?", args).fetchone()[0]
        records = db.execute("""SELECT signal_id, payload FROM apex_signals
            WHERE scope=? AND session_date=? ORDER BY timestamp_ms DESC, signal_id DESC
            LIMIT ? OFFSET ?""", (*args, limit, offset)).fetchall()
        return [{**json.loads(payload), "signal_id": signal_id} for signal_id, payload in records], total
