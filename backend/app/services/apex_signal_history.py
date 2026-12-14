"""Durable, account-scoped records of actual Apex signal emissions only."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import threading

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
    db.execute("""CREATE TABLE IF NOT EXISTS apex_session_runs (
        scope TEXT NOT NULL, session_date TEXT NOT NULL, run_id TEXT NOT NULL,
        updated_ms INTEGER NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(scope, session_date, run_id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS apex_scanner_pauses (
        scope TEXT NOT NULL, session_date TEXT NOT NULL,
        PRIMARY KEY (scope, session_date)
    )""")

    db.execute("""CREATE TABLE IF NOT EXISTS apex_signal_progress (
        scope TEXT NOT NULL, signal_id TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(scope, signal_id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS apex_signal_preferences (
        scope TEXT PRIMARY KEY, enabled INTEGER NOT NULL, minimum INTEGER NOT NULL
    )""")


def _validate_preferences(enabled, minimum):
    if type(enabled) is not bool or type(minimum) is not int or not 1 <= minimum <= 2147483647:
        raise ValueError("invalid minimum lot preference")


def read_preferences(scope):
    if not scope:
        raise ValueError("Apex signal scope is required")
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return {"enabled":False,"minimum":1000}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_signal_preferences'").fetchone():
            return {"enabled":False,"minimum":1000}
        row = db.execute("SELECT enabled, minimum FROM apex_signal_preferences WHERE scope=?", (scope,)).fetchone()
        if row is None:
            return {"enabled":False,"minimum":1000}
        if row[0] not in (0,1):
            raise ValueError("invalid persisted preference")
        enabled, minimum = bool(row[0]), row[1]
        _validate_preferences(enabled,minimum)
        return {"enabled":enabled,"minimum":minimum}


def write_preferences(scope, enabled, minimum):
    if not scope:
        raise ValueError("Apex signal scope is required")
    _validate_preferences(enabled,minimum)
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path,timeout=2)) as db, db:
        _ensure_schema(db)
        db.execute("""INSERT INTO apex_signal_preferences VALUES (?,?,?)
            ON CONFLICT(scope) DO UPDATE SET enabled=excluded.enabled, minimum=excluded.minimum""",
            (scope,int(enabled),minimum))
    return {"enabled":enabled,"minimum":minimum}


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

def _emission_identity(row):
    # The same canonical identity is used by both writer paths.
    emission = dict(row)
    supplied_id = emission.pop("signal_id", None)
    payload = json.dumps(emission, sort_keys=True, separators=(",", ":"), allow_nan=False)
    signal_id = sha256(payload.encode()).hexdigest()
    if supplied_id is not None and supplied_id != signal_id:
        raise ValueError("Signal identity does not match immutable emission")
    return signal_id,payload


def _insert_emission(db,scope,session_date,row):
    if not scope:
        raise ValueError("Apex signal scope is required")
    signal_id,payload = _emission_identity(row)
    db.execute("""INSERT INTO apex_signals(scope, signal_id, session_date, timestamp_ms, payload)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT(scope, signal_id) DO NOTHING""",
        (scope, signal_id, session_date.isoformat(), row["timestamp_ms"], payload))
    return signal_id


def record(scope, session_date, row):
    if not scope:
        raise ValueError("Apex signal scope is required")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        _ensure_schema(db)
        return _insert_emission(db,scope,session_date,row)


_PROGRESS_FIELDS = frozenset({
    "target_reached", "outcome_state", "last_quote_ms", "option_bid",
    "last_observed_option_ltp", "outcome_at_ms", "exit_reference",
    "target_first_observed_ms", "min_observed_bid", "max_observed_bid",
    "coverage_end_reason", "trailing_reference", "entry_latency_reference",
    "active_stop", "net_points", "net_rupees",
})
_TERMINAL_STATES = frozenset({
    "STOP_OBSERVED", "FINAL_TARGET_OBSERVED", "WINDOW_ENDED", "COVERAGE_INTERRUPTED",
    "TRAIL_OBSERVED", "STRUCTURE_EXIT_OBSERVED", "HORIZON_EXIT_OBSERVED",
    "TARGET_DELAYED_EXIT_OBSERVED",
})


def _validate_progress(scope, signal_id, progress):
    if not scope or not signal_id:
        raise ValueError("Missing signal progress identity")
    if not isinstance(progress, dict) or not progress.keys() <= _PROGRESS_FIELDS:
        raise ValueError("Invalid signal progress fields")
    state = progress.get("outcome_state")
    if state not in _TERMINAL_STATES | {"OBSERVING"}:
        raise ValueError("Invalid signal outcome state")
    if type(progress.get("last_quote_ms")) is not int or type(progress.get("target_reached")) is not int:
        raise ValueError("Invalid signal progress clock or target")
    if progress["last_quote_ms"] < 0 or not 0 <= progress["target_reached"] <= 4:
        raise ValueError("Invalid signal progress clock or target")
    return json.dumps(progress, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _update_progress(db,scope,session_date,signal_id,progress,payload):
    row = db.execute("""SELECT s.payload, p.payload FROM apex_signals s
        LEFT JOIN apex_signal_progress p ON p.scope=s.scope AND p.signal_id=s.signal_id
        WHERE s.scope=? AND s.session_date=? AND s.signal_id=?""",
        (scope, session_date.isoformat(), signal_id)).fetchone()
    if row is None:
        raise ValueError("Unknown scoped signal")
    previous = json.loads(row[0])
    previous.update(json.loads(row[1] or "{}"))
    if previous.get("outcome_state") in _TERMINAL_STATES:
        if row[1] == payload:
            return
        raise ValueError("Cannot overwrite terminal signal evidence")
    if (progress["last_quote_ms"] < previous.get("last_quote_ms", previous["timestamp_ms"])
            or progress["target_reached"] < previous.get("target_reached", 0)):
        raise ValueError("Cannot regress signal progress")
    db.execute("""INSERT INTO apex_signal_progress VALUES (?, ?, ?)
        ON CONFLICT(scope, signal_id) DO UPDATE SET payload=excluded.payload""",
        (scope, signal_id, payload))



def record_progress(scope, session_date, signal_id, progress):
    payload = _validate_progress(scope,signal_id,progress)
    with closing(sqlite3.connect(_path(), timeout=2)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _ensure_schema(db)
        _update_progress(db,scope,session_date,signal_id,progress,payload)


class DurableSignalWriter:
    """Scoped reusable WAL connection, FULL synchronous commits.

    No background acknowledgement, queueing or dropped updates. Calls are
    serialized so the async scanner may consume frames on a worker thread.
    Keep opt-in until host validation establishes benefit.
    """
    def __init__(self,scope,session_date):
        if not scope:
            raise ValueError("Apex signal scope is required")
        self.scope,self.session_date = scope,session_date
        path = _path()
        path.parent.mkdir(parents=True,exist_ok=True)
        # APEX consumes frames in a worker thread. Calls share this connection
        # sequentially, with explicit serialization across threads.
        self._lock = threading.RLock()
        self.db = sqlite3.connect(path,timeout=2,check_same_thread=False)
        try:
            mode = self.db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if mode.lower() != "wal":
                raise sqlite3.OperationalError("Apex WAL unavailable")
            self.db.execute("PRAGMA synchronous=FULL")
            with self.db:
                _ensure_schema(self.db)
        except BaseException:
            self.db.close()
            raise

    def record(self,row):
        with self._lock:
            with self.db:
                return _insert_emission(self.db,self.scope,self.session_date,row)

    def record_progress(self,signal_id,progress):
        payload = _validate_progress(self.scope,signal_id,progress)
        with self._lock:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                _update_progress(self.db,self.scope,self.session_date,signal_id,progress,payload)

    def close(self):
        with self._lock:
            self.db.close()


def read(scope, session_date, limit=100, offset=0):
    return _read_sessions(scope, [session_date], limit, offset, include_date=False)


def read_sessions(scope, session_dates, limit=100, offset=0):
    """Read recorded emissions across bounded sessions, newest first."""
    return _read_sessions(scope, session_dates, limit, offset, include_date=True)


def _read_sessions(scope, session_dates, limit, offset, *, include_date):
    dates = tuple(dict.fromkeys(day.isoformat() for day in session_dates))
    if not scope or not 1 <= limit <= 100 or offset < 0 or len(dates) > 31:
        raise ValueError("Invalid Apex history query")
    if not dates:
        return [], 0
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return [], 0
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        slots = ",".join("?" for _ in dates)
        args = (scope, *dates)
        where = " WHERE scope=? AND session_date IN (" + slots + ")"
        total = db.execute("SELECT COUNT(*) FROM apex_signals" + where, args).fetchone()[0]
        records = db.execute("SELECT signal_id, payload, session_date FROM apex_signals" + where +
            " ORDER BY session_date DESC, timestamp_ms DESC, signal_id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset)).fetchall()
        progress = {}
        if records and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_signal_progress'").fetchone():
            ids = [signal_id for signal_id, _, _ in records]
            slots = ",".join("?" for _ in ids)
            progress = dict(db.execute(
                "SELECT signal_id,payload FROM apex_signal_progress WHERE scope=? AND signal_id IN (" + slots + ")",
                (scope, *ids)).fetchall())
        rows = []
        for signal_id, payload, session_date in records:
            row = {**json.loads(payload), **json.loads(progress.get(signal_id, "{}")),
                   "signal_id": signal_id}
            if include_date:
                row["session_date"] = session_date
            rows.append(row)
        return rows, total


def session_summaries(scope, days):
    """One read-only transaction for bounded, account-scoped session counts.

    Include requested dates even when there is no stored signal or coverage.
    A missing database is unknown coverage, never proof of a complete scan.
    """
    days = tuple(dict.fromkeys(day.isoformat() for day in days))
    if not scope or not 1 <= len(days) <= 31:
        raise ValueError("Invalid Apex session summary query")
    result = {day: {"session_date": day, "total": 0,
                    "coverage_state": "UNKNOWN"} for day in days}
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return list(result.values())
    slots = ",".join("?" for _ in days)
    args = (scope, *days)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "apex_signals" in tables:
            for day, total in db.execute(
                "SELECT session_date, COUNT(*) FROM apex_signals WHERE scope=? "
                "AND session_date IN (" + slots + ") GROUP BY session_date", args):
                result[day]["total"] = total
        if "apex_session_runs" in tables:
            for day, payload in db.execute(
                "SELECT session_date,payload FROM apex_session_runs WHERE scope=? "
                "AND session_date IN (" + slots + ")", args):
                frames = json.loads(payload)["frames"]
                if frames > 0:
                    result[day]["coverage_state"] = "OBSERVED_FRAMES"
                elif result[day]["coverage_state"] == "UNKNOWN":
                    result[day]["coverage_state"] = "NO_OBSERVED_FRAMES"
    return list(result.values())


def save_coverage(scope, session_date, run_id, updated_ms, payload):
    """Persist bounded cumulative counters per run, never individual quote frames."""
    if not scope or not run_id:
        raise ValueError("Missing coverage identity")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        _ensure_schema(db)
        db.execute("""INSERT INTO apex_session_runs VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(scope,session_date,run_id) DO UPDATE SET
              updated_ms=excluded.updated_ms,payload=excluded.payload
            WHERE excluded.updated_ms>=apex_session_runs.updated_ms""",
            (scope, session_date.isoformat(), run_id, updated_ms,
             json.dumps(payload,allow_nan=False,separators=(",",":"))))


def coverage(scope, session_date):
    """A missing ledger is unknown coverage, not a completed zero-signal scan."""
    path = _path()
    try:
        path.stat()
    except FileNotFoundError:
        return None
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='apex_session_runs'").fetchone():
            return None
        rows=db.execute("""SELECT updated_ms,payload FROM apex_session_runs
              WHERE scope=? AND session_date=? ORDER BY updated_ms DESC,run_id DESC""",
              (scope,session_date.isoformat())).fetchall()
    if not rows:
        return None
    records=[json.loads(row[1]) for row in rows]
    newest=records[0]
    from collections import Counter
    diagnostics = Counter()
    for record in records:
        diagnostics.update(record.get("diagnostics",{}))
    return {"state":"OBSERVED_FRAMES" if any(r["frames"]>0 for r in records) else "NO_OBSERVED_FRAMES",
            "frames":sum(r["frames"] for r in records),
            "rejected":sum(r["rejected"] for r in records),
            "stocks":max((r["stocks"] for r in records),default=0),
            "contracts":max((r["contracts"] for r in records),default=0),
            "attempts":sum(r.get("attempt",False) for r in records),
            "last_phase":newest["phase"],"last_reason":newest.get("reason"),
            "last_updated_ms":rows[0][0],"complete_session":False,
            "diagnostics":dict(diagnostics) if any("diagnostics" in r for r in records) else None}
