"""
Optional SQLite persistence layer for paper positions.
Fails CLOSED on a storage fault: SAFE_MODE + CRITICAL alert + backoff reopen (see note_storage_failure).
Path configured via STERLING_DB_PATH env var (default: sterling_paper.db).
Set to :memory: for tests (not recommended — use mock instead; see test_persistence.py).
"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import List

from app.core.logging import get_logger

log = get_logger(__name__)

_DB_PATH = os.environ.get("STERLING_DB_PATH", "sterling_paper.db")
def _resolve_default_db_path() -> str:
    env_path = os.environ.get("STERLING_DB_PATH")
    if env_path:
        return env_path
    if (os.environ.get("STERLING_STATE_ROOT") or "").strip():
        from app.core.state_paths import runtime_database_path
        return runtime_database_path("STERLING_DB_PATH", "sterling_paper.db")
    if os.path.exists("backend/sterling_paper.db") and not os.path.exists("app"):
        return "backend/sterling_paper.db"
    return "sterling_paper.db"

_DB_PATH = _resolve_default_db_path()
_available = False
_CHECKOUT_DB_PATH = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", "..", "sterling_paper.db"))


def under_test() -> bool:
    """True inside pytest and in any process a test spawned (conftest exports the flag)."""
    return os.environ.get("STERLING_UNDER_TEST") == "1" or "pytest" in sys.modules


def is_disposable_path(path: str) -> bool:
    """Fixture databases are disposable; the checkout's operator database never is."""
    if not path or path == ":memory:" or path.startswith("file::memory:"):
        return True
    real = os.path.realpath(path)
    if real == _CHECKOUT_DB_PATH:
        return False
    tmp = os.path.realpath(tempfile.gettempdir())
    return real.startswith(tmp + os.sep) or "test" in os.path.basename(real).lower()


def _refuse_live_db_under_test() -> None:
    # 2026-10-22: a test run opened the operator's live sterling_paper.db and
    # kite_accounts.clear() deleted the real Kite account. Tests never touch it.
    if under_test() and not is_disposable_path(_DB_PATH):
        raise RuntimeError(
            f"refusing to open {_DB_PATH} under test: tests must use a temporary database"
        )


class ControlPlaneUnavailableError(RuntimeError):
    """Raised when database or control plane state is uninitialized, unavailable, or unreadable."""
    pass


class ExecutionControlCASConflictError(RuntimeError):
    """Raised when a set_execution_control compare-and-swap (CAS) revision check fails."""
    pass


def _ensure_columns(conn, table: str, columns: dict[str, str]) -> None:
    """Add missing columns to an existing table. Idempotent, and a no-op when the
    table does not exist yet (CREATE TABLE above already carries the full schema)."""
    try:
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    except Exception:
        return
    if not existing:
        return
    for name, decl in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
            log.info("db: added missing column %s.%s", table, name)


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS positions (
            id          TEXT    PRIMARY KEY,
            underlying  TEXT    NOT NULL,
            status      TEXT    NOT NULL,
            data        TEXT    NOT NULL,
            entry_ts    INTEGER NOT NULL,
            updated_ts  INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS exchange_configs (
            id           TEXT PRIMARY KEY,
            name         TEXT NOT NULL,
            display_name TEXT NOT NULL,
            api_key      TEXT NOT NULL DEFAULT '',
            api_secret   TEXT NOT NULL DEFAULT '',
            is_paper     INTEGER NOT NULL DEFAULT 1,
            is_active    INTEGER NOT NULL DEFAULT 0,
            extra        TEXT NOT NULL DEFAULT '{}'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_accounts (
            id               TEXT PRIMARY KEY,
            user_id          TEXT NOT NULL,
            label            TEXT NOT NULL DEFAULT 'My Kite',
            api_key          TEXT NOT NULL DEFAULT '',
            api_secret_enc   TEXT NOT NULL DEFAULT '',
            access_token_enc TEXT NOT NULL DEFAULT '',
            public_token     TEXT NOT NULL DEFAULT '',
            kite_user_id     TEXT NOT NULL DEFAULT '',
            is_paper         INTEGER NOT NULL DEFAULT 0,
            is_active        INTEGER NOT NULL DEFAULT 0,
            last_login_at_ms INTEGER,
            created_at_ms    INTEGER NOT NULL,
            updated_at_ms    INTEGER NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS ix_kite_accounts_user ON kite_accounts(user_id)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS webhooks (
            id               TEXT PRIMARY KEY,
            name             TEXT NOT NULL,
            webhook_type     TEXT NOT NULL,
            url              TEXT NOT NULL,
            extra            TEXT NOT NULL DEFAULT '{}',
            active           INTEGER NOT NULL DEFAULT 1,
            created_at_ms    INTEGER NOT NULL,
            last_triggered_ms INTEGER,
            trigger_count    INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id               TEXT PRIMARY KEY,
            underlying       TEXT NOT NULL,
            condition        TEXT NOT NULL,
            threshold        REAL,
            target_state     TEXT,
            cooldown_hours   REAL NOT NULL DEFAULT 0,
            notes            TEXT NOT NULL DEFAULT '',
            status           TEXT NOT NULL DEFAULT 'active',
            triggered_at_ms  INTEGER,
            trigger_value    REAL,
            created_at_ms    INTEGER NOT NULL,
            fire_count       INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signal_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying  TEXT NOT NULL,
            data        TEXT NOT NULL,
            timestamp_ms INTEGER NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_signal_history_underlying ON signal_history(underlying)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS arrows (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying   TEXT    NOT NULL,
            arrow_type   TEXT    NOT NULL,
            spot_price   REAL    NOT NULL,
            direction    TEXT    NOT NULL,
            state        TEXT    NOT NULL,
            source       TEXT    NOT NULL,
            timestamp_ms INTEGER NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_arrows_und ON arrows(underlying, timestamp_ms)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS system_config (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    # Monotonic registry revisions survive value ABA, DELETE and REPLACE.
    # Triggers also cover legacy binaries using system_config directly.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_position_registry_revisions (
            key TEXT PRIMARY KEY,
            revision INTEGER NOT NULL CHECK (revision > 0)
        )
    """)
    for event, ref in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
        conn.execute(f"""
            CREATE TRIGGER IF NOT EXISTS kite_registry_revision_{event.lower()}
            AFTER {event} ON system_config
            WHEN {ref}.key GLOB 'kite_engine_positions_*'
            BEGIN
                INSERT INTO kite_position_registry_revisions(key, revision)
                VALUES ({ref}.key, 1)
                ON CONFLICT(key) DO UPDATE SET revision=revision+1;
            END
        """)
    # A key-changing UPDATE must also invalidate the old registry identity.
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS kite_registry_revision_rename
        AFTER UPDATE OF key ON system_config
        WHEN OLD.key <> NEW.key AND OLD.key GLOB 'kite_engine_positions_*'
        BEGIN
            INSERT INTO kite_position_registry_revisions(key, revision)
            VALUES (OLD.key, 1)
            ON CONFLICT(key) DO UPDATE SET revision=revision+1;
        END
    """)
    conn.execute("""
        INSERT OR IGNORE INTO kite_position_registry_revisions(key, revision)
        SELECT key, 1 FROM system_config WHERE key GLOB 'kite_engine_positions_*'
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS unified_research_experiments (
            experiment_id TEXT PRIMARY KEY,
            owner_uid TEXT NOT NULL,
            symbol TEXT NOT NULL,
            plan_sha256 TEXT NOT NULL,
            dataset_sha256 TEXT NOT NULL,
            exposure_start TEXT NOT NULL,
            exposure_end TEXT NOT NULL,
            holdout_dates_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('STARTED','COMPLETED','FAILED')),
            prior_overlap_count INTEGER NOT NULL,
            started_ms INTEGER NOT NULL,
            finished_ms INTEGER,
            summary_json TEXT
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS ix_unified_research_exposure
        ON unified_research_experiments(owner_uid, symbol, exposure_start, exposure_end)
    """)
    conn.execute("INSERT OR IGNORE INTO system_config VALUES ('trading_mode', 'swing')")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_order_intents (
            intent_key      TEXT PRIMARY KEY,
            uid             TEXT NOT NULL,
            account_id      TEXT NOT NULL,
            strategy_id     TEXT NOT NULL,
            generation_id   TEXT NOT NULL,
            signal_id       TEXT NOT NULL,
            exchange        TEXT NOT NULL,
            symbol          TEXT NOT NULL,
            side            TEXT NOT NULL,
            quantity        INTEGER NOT NULL,
            tag             TEXT NOT NULL UNIQUE,
            state           TEXT NOT NULL,
            order_id        TEXT NOT NULL DEFAULT '',
            payload_json    TEXT NOT NULL DEFAULT '{}',
            error           TEXT NOT NULL DEFAULT '',
            capital_required REAL NOT NULL DEFAULT 0,
            observed_quantity INTEGER NOT NULL DEFAULT 0,
            observed_value REAL NOT NULL DEFAULT 0,
            reconciliation_required INTEGER NOT NULL DEFAULT 0,
            projection_pending INTEGER NOT NULL DEFAULT 0,
            projection_version INTEGER NOT NULL DEFAULT 0,
            created_ms      INTEGER NOT NULL,
            updated_ms      INTEGER NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS ix_kite_intents_uid_state ON kite_order_intents(uid, state)")
    # Diagnostic invocation outcomes are separate from immutable broker fills.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS strategy_execution_attempts (
            attempt_id TEXT PRIMARY KEY,
            uid TEXT NOT NULL,
            account_id TEXT NOT NULL,
            strategy_id TEXT NOT NULL,
            generation_id TEXT NOT NULL,
            signal_id TEXT NOT NULL,
            exchange TEXT NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            requested_quantity INTEGER,
            exposure_effect TEXT NOT NULL,
            started_ms INTEGER NOT NULL,
            finished_ms INTEGER NOT NULL,
            outcome TEXT NOT NULL,
            reason_category TEXT NOT NULL,
            intent_key TEXT NOT NULL DEFAULT '',
            order_id TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute("""CREATE INDEX IF NOT EXISTS ix_strategy_attempt_scope
        ON strategy_execution_attempts(uid,account_id,started_ms)""")
    # Additive migration for databases created by the initial journal rollout.
    journal_columns = {r[1] for r in conn.execute("PRAGMA table_info(kite_order_intents)")}
    for name, declaration in (
        ("capital_required", "REAL NOT NULL DEFAULT 0"),
        ("capital_evidence_ms", "INTEGER"),
        ("capital_evidence_available", "REAL"),
        ("observed_quantity", "INTEGER NOT NULL DEFAULT 0"),
        ("observed_value", "REAL NOT NULL DEFAULT 0"),
        ("reconciliation_required", "INTEGER NOT NULL DEFAULT 0"),
        ("projection_pending", "INTEGER NOT NULL DEFAULT 0"),
        ("projection_version", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if name not in journal_columns:
            conn.execute(f"ALTER TABLE kite_order_intents ADD COLUMN {name} {declaration}")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_kite_intents_account_order ON kite_order_intents(account_id, order_id)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_order_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            intent_key TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            order_id TEXT NOT NULL,
            broker_status TEXT NOT NULL,
            filled_quantity INTEGER NOT NULL,
            filled_value REAL NOT NULL,
            disposition TEXT NOT NULL,
            received_ts_ms INTEGER NOT NULL,
            raw_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE(intent_key, fingerprint)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_fill_ledger (
            account_id       TEXT NOT NULL,
            order_id         TEXT NOT NULL,
            trade_id         TEXT NOT NULL,
            uid              TEXT NOT NULL,
            symbol           TEXT NOT NULL,
            side             TEXT NOT NULL,
            quantity         INTEGER NOT NULL,
            price            REAL NOT NULL,
            fees             REAL NOT NULL DEFAULT 0,
            exchange_ts_ms   INTEGER NOT NULL DEFAULT 0,
            received_ts_ms   INTEGER NOT NULL,
            raw_json         TEXT NOT NULL DEFAULT '{}',
            PRIMARY KEY (account_id, order_id, trade_id)
        )
    """)
    # ── signed execution ledger (P0-1) ───────────────────────────────────────
    # One immutable row per broker execution INCREMENT, keyed by the cumulative
    # quantity the broker reported for that order. The key is what makes a
    # duplicate/replayed postback a no-op and a crash mid-projection replayable:
    # the same cumulative evidence always lands on the same row.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_execution_increments (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id          TEXT NOT NULL,
            uid                 TEXT NOT NULL,
            symbol              TEXT NOT NULL,
            exchange            TEXT NOT NULL,
            order_id            TEXT NOT NULL,
            side                TEXT NOT NULL,
            source              TEXT NOT NULL,
            cumulative_quantity INTEGER NOT NULL,
            cumulative_value    REAL NOT NULL,
            signed_quantity     INTEGER NOT NULL,
            lot_size            INTEGER NOT NULL DEFAULT 0,
            price               REAL NOT NULL,
            fees                REAL NOT NULL DEFAULT 0,
            fees_source         TEXT NOT NULL DEFAULT '',
            realized_delta      REAL NOT NULL DEFAULT 0,
            day_iso             TEXT NOT NULL,
            exchange_ts_ms      INTEGER NOT NULL DEFAULT 0,
            received_ts_ms      INTEGER NOT NULL,
            raw_json            TEXT NOT NULL DEFAULT '{}',
            UNIQUE(account_id, order_id, cumulative_quantity)
        )
    """)
    # Additive transition only: existing rows retain unknown frozen identity.
    # No historical product is guessed and the canonical primary key is unchanged.
    _ensure_columns(conn, "kite_execution_increments", {
        "product_identity": "TEXT NOT NULL DEFAULT '' CHECK(product_identity IN ('','MIS','NRML','CNC'))",
    })
    conn.execute("CREATE INDEX IF NOT EXISTS ix_kite_incr_position "
                 "ON kite_execution_increments(account_id, uid, symbol)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_kite_incr_day "
                 "ON kite_execution_increments(uid, day_iso)")
    # Realized-PnL events that cannot safely enter the shared cost-basis ledger
    # (currently Gamma-Unwind exits). The durable event key makes a broker exit
    # exactly-once across crash/restart; a replay with changed value is a conflict,
    # never a second credit/debit.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_realized_pnl_events (
            uid         TEXT NOT NULL,
            event_key   TEXT NOT NULL,
            day_iso     TEXT NOT NULL,
            pnl         REAL NOT NULL,
            source      TEXT NOT NULL DEFAULT '',
            created_ms  INTEGER NOT NULL,
            account_id  TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (uid, event_key)
        )
    """)
    _ensure_columns(conn, "kite_realized_pnl_events", {"account_id": "TEXT NOT NULL DEFAULT ''"})
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_kite_realized_pnl_events_account_day "
        "ON kite_realized_pnl_events(uid, account_id, day_iso)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_kite_realized_pnl_events_day "
        "ON kite_realized_pnl_events(uid, day_iso)"
    )
    # Derived state. Never authoritative on its own: every write recomputes it by
    # replaying the increments above, so a late or reordered increment converges
    # instead of leaving a wrong running total behind.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_inventory (
            account_id              TEXT NOT NULL,
            uid                     TEXT NOT NULL,
            symbol                  TEXT NOT NULL,
            exchange                TEXT NOT NULL DEFAULT '',
            net_quantity            INTEGER NOT NULL DEFAULT 0,
            lot_size                INTEGER NOT NULL DEFAULT 0,
            average_cost            REAL NOT NULL DEFAULT 0,
            realized_pnl            REAL NOT NULL DEFAULT 0,
            fees                    REAL NOT NULL DEFAULT 0,
            fees_complete           INTEGER NOT NULL DEFAULT 0,
            reconciliation_required INTEGER NOT NULL DEFAULT 0,
            reconciliation_reason   TEXT NOT NULL DEFAULT '',
            version                 INTEGER NOT NULL DEFAULT 0,
            updated_ms              INTEGER NOT NULL,
            PRIMARY KEY (account_id, uid, symbol)
        )
    """)
    # Evidence we refused to apply. Contradictions are quarantined, never dropped
    # and never silently applied: a wrong inventory is worse than a stalled one.
    # ── cross-process execution leases (P0-2) ────────────────────────────────
    # One holder per (scope, account, user, symbol) across PROCESSES, not just
    # across coroutines on one event loop. A row here is "someone is already
    # talking to the broker about this position".
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_execution_leases (
            scope       TEXT NOT NULL,
            account_id  TEXT NOT NULL,
            uid         TEXT NOT NULL,
            symbol      TEXT NOT NULL,
            owner       TEXT NOT NULL,
            acquired_ms INTEGER NOT NULL,
            expires_ms  INTEGER NOT NULL,
            PRIMARY KEY (scope, account_id, uid, symbol)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS kite_execution_conflicts (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id          TEXT NOT NULL,
            uid                 TEXT NOT NULL,
            symbol              TEXT NOT NULL,
            order_id            TEXT NOT NULL,
            side                TEXT NOT NULL,
            cumulative_quantity INTEGER NOT NULL,
            cumulative_value    REAL NOT NULL,
            reason              TEXT NOT NULL,
            received_ts_ms      INTEGER NOT NULL,
            raw_json            TEXT NOT NULL DEFAULT '{}'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS iv_history (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying TEXT NOT NULL,
            ivr        REAL NOT NULL,
            ts         REAL NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_iv_history_und ON iv_history(underlying, ts)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS option_iv_ticks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying TEXT NOT NULL,
            expiry     TEXT NOT NULL,
            strike     REAL NOT NULL,
            opt_type   TEXT NOT NULL,
            mark_iv    REAL,
            bid_iv     REAL,
            ask_iv     REAL,
            delta      REAL,
            gamma      REAL,
            theta      REAL,
            vega       REAL,
            rho        REAL,
            ts         REAL NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_option_iv_ticks_und_ts ON option_iv_ticks(underlying, ts)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_option_iv_ticks_expiry ON option_iv_ticks(expiry)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS iv_surface_params (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying TEXT NOT NULL,
            c0         REAL NOT NULL,
            c1         REAL NOT NULL,
            c2         REAL NOT NULL,
            c3         REAL NOT NULL,
            c4         REAL NOT NULL,
            ts         REAL NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_iv_surface_params_und_ts ON iv_surface_params(underlying, ts)"
    )
    # Add trail stop columns to positions (idempotent)
    for stmt in [
        "ALTER TABLE positions ADD COLUMN trail_stop_json TEXT",
        "ALTER TABLE positions ADD COLUMN trail_mode TEXT",
        "ALTER TABLE positions ADD COLUMN entry_price_real REAL",
    ]:
        try:
            conn.execute(stmt)
        except Exception as _exc:
            log.debug("suppressed: %s", _exc)
    # v3 tables
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wf_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying TEXT NOT NULL,
            run_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            config_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            recommended_threshold REAL,
            oos_sharpe REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS parameter_sensitivity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            underlying TEXT NOT NULL,
            computed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            results_json TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS calibration_state (
            underlying TEXT PRIMARY KEY,
            ivr_history_json TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS calibration_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_trade_id TEXT UNIQUE,
            pnl_pct REAL NOT NULL,
            regime TEXT,
            closed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Legacy stores predate source_trade_id. Add it in place rather than failing the
    # whole init(): an aborted init sets _available=False, and every config read —
    # including the frozen Snapback config — then falls back to "defaults OFF".
    _ensure_columns(conn, "calibration_trades", {"source_trade_id": "TEXT"})
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_calibration_trades_source ON calibration_trades(source_trade_id)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS execution_control (
            scope TEXT NOT NULL DEFAULT 'global',
            uid TEXT NOT NULL DEFAULT 'default',
            account_id TEXT NOT NULL DEFAULT 'default',
            operator_state TEXT NOT NULL DEFAULT 'RUNNING',
            recovery_state TEXT NOT NULL DEFAULT 'CLEAN',
            reason_code TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            revision INTEGER NOT NULL DEFAULT 1,
            actor TEXT NOT NULL DEFAULT 'system',
            last_reconciled_ms INTEGER NOT NULL DEFAULT 0,
            initialized INTEGER NOT NULL DEFAULT 0,
            created_ms INTEGER NOT NULL DEFAULT 0,
            updated_ms INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (scope, uid, account_id)
        )
    """)
    cols = [r[1] if isinstance(r, tuple) else r["name"] for r in conn.execute("PRAGMA table_info(execution_control)").fetchall()]
    if "operator_state" not in cols:
        conn.execute("ALTER TABLE execution_control ADD COLUMN operator_state TEXT NOT NULL DEFAULT 'RUNNING'")
    if "recovery_state" not in cols:
        conn.execute("ALTER TABLE execution_control ADD COLUMN recovery_state TEXT NOT NULL DEFAULT 'CLEAN'")
    if "reason_code" not in cols:
        conn.execute("ALTER TABLE execution_control ADD COLUMN reason_code TEXT NOT NULL DEFAULT ''")
    if "last_reconciled_ms" not in cols:
        conn.execute("ALTER TABLE execution_control ADD COLUMN last_reconciled_ms INTEGER NOT NULL DEFAULT 0")
    if "initialized" not in cols:
        # A row that predates this column was written by a running system, so it
        # has been through startup. Only the absence of a row is uninitialised.
        conn.execute("ALTER TABLE execution_control ADD COLUMN initialized INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE execution_control SET initialized = 1")
    if "state" in cols:
        conn.execute("UPDATE execution_control SET operator_state = 'HALTED', recovery_state = 'CLEAN' WHERE state = 'HALTED'")
        conn.execute("UPDATE execution_control SET operator_state = 'RUNNING', recovery_state = 'RECOVERY_REQUIRED' WHERE state = 'RECOVERY_REQUIRED'")
        conn.execute("UPDATE execution_control SET operator_state = 'RUNNING', recovery_state = 'CLEAN' WHERE state = 'RUNNING'")
        try:
            conn.execute("UPDATE execution_control SET state = 'MIGRATED' WHERE state IS NOT NULL AND state != 'MIGRATED'")
        except Exception:
            pass

    conn.execute("""
        CREATE TABLE IF NOT EXISTS atm_trades (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            session_date  TEXT NOT NULL,
            underlying    TEXT NOT NULL,
            option_type   TEXT NOT NULL,
            strike        REAL,
            expiry        TEXT,
            quantity      INTEGER NOT NULL,
            entry_price   REAL NOT NULL,
            exit_price    REAL NOT NULL,
            points        REAL NOT NULL,
            pnl           REAL NOT NULL,
            exit_reason   TEXT,
            mode          TEXT NOT NULL,
            is_sim        INTEGER NOT NULL DEFAULT 0,
            raw           TEXT,
            closed_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_atm_trades_date ON atm_trades(session_date)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS equity_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            portfolio_value REAL NOT NULL,
            recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            drawdown REAL,
            circuit_breaker_state TEXT
        )
    """)
    for stmt in [
        "ALTER TABLE positions ADD COLUMN greeks_json TEXT",
        "ALTER TABLE positions ADD COLUMN notional REAL",
        "ALTER TABLE positions ADD COLUMN slippage_bps REAL",
    ]:
        try:
            conn.execute(stmt)
        except Exception as _exc:
            log.debug("suppressed: %s", _exc)

    # ── Sterling Value-Flow Navigator (Kite-only) — spec §14 ────────────────
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_configs (
            user_id                 TEXT PRIMARY KEY,
            schema_version          INTEGER NOT NULL,
            revision                INTEGER NOT NULL,
            payload_json            TEXT NOT NULL,
            activation_watermark_ms INTEGER NOT NULL,
            calibration_readiness   TEXT NOT NULL,
            calibration_report_id   TEXT,
            created_at_ms           INTEGER NOT NULL,
            updated_at_ms           INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_config_audit (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       TEXT NOT NULL,
            revision      INTEGER NOT NULL,
            changed_at_ms INTEGER NOT NULL,
            previous_hash TEXT,
            new_hash      TEXT NOT NULL,
            payload_json  TEXT NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_config_audit_user "
        "ON navigator_config_audit(user_id, revision)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_option_snapshots (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            account_scope         TEXT NOT NULL,
            underlying            TEXT NOT NULL,
            spot_token            INTEGER,
            spot                  REAL,
            exchange              TEXT NOT NULL,
            expiry                TEXT NOT NULL,
            instrument_token      INTEGER NOT NULL,
            tradingsymbol         TEXT NOT NULL,
            option_type           TEXT NOT NULL,
            strike                REAL NOT NULL,
            lot_size              INTEGER,
            tick_size             REAL,
            bid                   REAL,
            ask                   REAL,
            last_price            REAL,
            mid                   REAL,
            implied_volatility    REAL,
            open_interest         INTEGER,
            cumulative_volume     INTEGER,
            exchange_timestamp_ms INTEGER,
            received_at_ms        INTEGER NOT NULL,
            sample_bucket_ms      INTEGER NOT NULL,
            quote_quality         TEXT NOT NULL,
            config_revision       INTEGER NOT NULL,
            UNIQUE(account_scope, instrument_token, sample_bucket_ms)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_option_snapshots_scope "
        "ON navigator_option_snapshots(account_scope, underlying, expiry, sample_bucket_ms)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_option_snapshots_token "
        "ON navigator_option_snapshots(instrument_token, sample_bucket_ms)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_feature_snapshots (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id             TEXT NOT NULL,
            underlying          TEXT NOT NULL,
            timeframe           TEXT NOT NULL,
            bar_close_ms        INTEGER NOT NULL,
            observed_at_ms      INTEGER NOT NULL,
            config_revision     INTEGER NOT NULL,
            model_versions_json TEXT NOT NULL,
            quality             TEXT NOT NULL,
            avwap_json          TEXT,
            range_json          TEXT,
            volatility_json     TEXT,
            flow_json           TEXT,
            gamma_json          TEXT,
            input_hash          TEXT NOT NULL,
            UNIQUE(user_id, underlying, timeframe, bar_close_ms, config_revision, input_hash)
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_feature_snapshots_lookup "
        "ON navigator_feature_snapshots(user_id, underlying, timeframe, bar_close_ms)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_signal_events (
            decision_id        TEXT PRIMARY KEY,
            user_id            TEXT NOT NULL,
            underlying         TEXT NOT NULL,
            bar_close_ms       INTEGER NOT NULL,
            generated_at_ms    INTEGER NOT NULL,
            direction          TEXT NOT NULL,
            status             TEXT NOT NULL,
            effective_score    REAL,
            execution_eligible INTEGER NOT NULL,
            config_revision    INTEGER NOT NULL,
            payload_json       TEXT NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_signal_events_user "
        "ON navigator_signal_events(user_id, underlying, bar_close_ms)"
    )
    conn.execute("""
        CREATE TABLE IF NOT EXISTS navigator_calibration_state (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id                TEXT NOT NULL,
            report_id              TEXT NOT NULL,
            model_version          TEXT NOT NULL,
            cohort                 TEXT NOT NULL,
            train_window_json      TEXT NOT NULL,
            validation_window_json TEXT NOT NULL,
            sample_count           INTEGER NOT NULL,
            metrics_json           TEXT NOT NULL,
            artifact_hash          TEXT NOT NULL,
            promotion_state        TEXT NOT NULL,
            created_at_ms          INTEGER NOT NULL
        )
    """)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_navigator_calibration_user "
        "ON navigator_calibration_state(user_id, created_at_ms)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_navigator_calibration_report "
        "ON navigator_calibration_state(report_id)"
    )

    conn.commit()


_wal_lock = threading.Lock()
_wal_initialized_keys: set[tuple[str, int, int]] = set()


def _db_wal_key(path: str) -> tuple[str, int, int] | None:
    if not path or path == ":memory:" or path.startswith("file:"):
        return None
    try:
        real = os.path.realpath(path)
        st = os.stat(real)
        return (real, st.st_dev, st.st_ino)
    except OSError:
        return None


def _configure(conn: sqlite3.Connection) -> None:
    """Apply concurrency pragmas. WAL lets readers and a writer coexist (the
    server runs ~10 background loops against this DB); busy_timeout makes a
    blocked writer WAIT instead of failing instantly with 'database is locked'
    (the cause of dropped config/position/state writes on the 2.8GB store)."""
    try:
        key = _db_wal_key(_DB_PATH)
        with _wal_lock:
            need_wal = key is None or key not in _wal_initialized_keys
        if need_wal:
            conn.execute("PRAGMA journal_mode=WAL")
            if key is not None:
                with _wal_lock:
                    _wal_initialized_keys.add(key)
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA synchronous=NORMAL")
    except Exception as _exc:
        log.debug("suppressed: %s", _exc)


# ─── fail-closed storage ──────────────────────────────────────────────────────
#
# A trading control plane must not "carry on in memory" when its durable store
# fails: the stop monitor, reconciliation and the order journal would then read
# nothing and act on that. A disk I/O failure therefore (1) engages SAFE_MODE so
# no new entry is opened (exits, protection and reconciliation are never gated by
# it), (2) raises a CRITICAL operator alert, and (3) retries opening the file DB
# with exponential backoff. Recovery reopens the store but leaves SAFE_MODE for a
# person to release, like every other investigated trigger.
STORAGE_RETRY_INITIAL_S = 1.0
STORAGE_RETRY_MAX_S = 60.0
_STORAGE_FAULT_MARKERS = (
    "disk i/o", "unable to open", "readonly database", "malformed", "not a database",
    "disk is full", "database or disk is full", "no such file", "permission denied",
)
_storage_lock = threading.Lock()
_storage_fault: dict = {}
_storage_fault_epoch = 0
_retry_timer = None


def is_storage_fault(exc: BaseException) -> bool:
    """Whether ``exc`` means the durable file itself is failing (not a query/schema bug)."""
    if isinstance(exc, OSError):
        # A real filesystem failure carries an errno. Application code raises
        # PermissionError("...administrator access required") without one; that
        # is an authorization refusal, and treating it as a disk fault let one
        # unauthorized request engage SAFE_MODE for every strategy.
        return exc.errno is not None
    if isinstance(exc, sqlite3.DatabaseError):
        text = str(exc).lower()
        return any(marker in text for marker in _STORAGE_FAULT_MARKERS)
    return False


def storage_fault() -> dict:
    """The current storage fault (empty when the store is healthy): error, since_ms, attempts, next_retry_s."""
    with _storage_lock:
        return dict(_storage_fault)


def _engage_storage_safe_mode(reason: str) -> bool:
    try:
        from app.services.live_runtime import _safe_mode_service
        from app.services.safe_mode import SafeModeTrigger

        _safe_mode_service().engage(trigger=SafeModeTrigger.STORAGE_UNAVAILABLE, reason=reason)
        return True
    except Exception as exc:  # noqa: BLE001 - logged CRITICAL; the in-process block below still holds
        log.critical("SAFE_MODE could not be engaged for a storage fault: %s", exc)
        return False


def _raise_storage_alert(reason: str) -> None:
    try:
        from app.core.operator_alerts import OperatorAlert, Severity, render_alert

        text = render_alert(OperatorAlert(
            code="database_unavailable", severity=Severity.CRITICAL,
            what_happened=f"The trading database {_DB_PATH} failed: {reason}",
            trading_blocked=True,
            next_action=("New entries are blocked (SAFE_MODE); exits and protection continue. Check the "
                         "disk, then release SAFE_MODE once the store has reopened."),
        ))
    except Exception:  # noqa: BLE001
        text = f"database_unavailable: {reason}"
    log.critical("STORAGE FAULT - new entries blocked, retrying the file database:\n%s", text)
    try:  # best effort: the outbox may itself live on the failing disk
        from app.services.notifications import system_alerts

        if not system_alerts._suppressed_for_tests():
            system_alerts._emit(system_alerts._tenants(), key=f"storage-fault:{_storage_fault.get('since_ms', 0)}",
                                event_type="STORAGE FAULT", title="ALL STRATEGIES", detail=text,
                                severity="CRITICAL")
    except Exception as exc:  # noqa: BLE001
        log.debug("storage alert could not be queued: %s", type(exc).__name__)


def _schedule_reopen(delay_s: float) -> None:
    """Retry opening the file database after ``delay_s`` (a daemon timer; replaced, never stacked)."""
    global _retry_timer
    with _storage_lock:
        if not _storage_fault:
            return
        if _retry_timer is not None:
            _retry_timer.cancel()
        _retry_timer = threading.Timer(delay_s, retry_reopen)
        _retry_timer.daemon = True
        _retry_timer.start()


def note_storage_failure(exc: BaseException) -> None:
    """Fail closed on a storage fault: SAFE_MODE + CRITICAL alert (once per fault) + backoff reopen."""
    global _storage_fault_epoch
    with _wal_lock:
        _wal_initialized_keys.clear()
    reason = f"{type(exc).__name__}: {exc}"
    with _storage_lock:
        first = not _storage_fault
        _storage_fault_epoch += 1
        epoch = _storage_fault_epoch
        attempts = int(_storage_fault.get("attempts", 0)) + 1
        delay = min(STORAGE_RETRY_MAX_S, STORAGE_RETRY_INITIAL_S * (2 ** min(attempts - 1, 30)))
        _storage_fault.update(error=reason, attempts=attempts, next_retry_s=delay,
                              since_ms=_storage_fault.get("since_ms") or int(time.time() * 1000))
        if "independent_marker" not in _storage_fault:
            try:
                from app.services import storage_fault_witness
                _storage_fault["independent_marker"] = storage_fault_witness.begin()
            except Exception as witness_exc:  # retain local fault and attempt normal durable halt
                log.critical("independent storage fault witness could not be recorded: %s", witness_exc)
    if first:
        engaged = _engage_storage_safe_mode(reason)
        with _storage_lock:
            # A late result is not evidence for a newer incident, and cannot
            # recreate a fault that a concurrent recovery already cleared.
            if _storage_fault_epoch == epoch and _storage_fault:
                _storage_fault["safe_mode"] = engaged
        _raise_storage_alert(reason)
    else:
        log.error("trading database still unavailable (attempt %d, next in %.0fs): %s", attempts, delay, reason)
    _schedule_reopen(delay)


def retry_reopen() -> bool:
    """One reopen attempt (the backoff timer's job). True once the file store is open again."""
    if init():
        return True
    return False


def _storage_recovered(expected_epoch: int | None = None) -> None:
    global _retry_timer, _storage_fault_epoch
    with _storage_lock:
        if expected_epoch is not None and expected_epoch != _storage_fault_epoch:
            return
        epoch = _storage_fault_epoch
        had = dict(_storage_fault)
    if had and (not had.get("safe_mode") or had.get("independent_marker")):
        # Reopening SQLite is not authorization to trade. If the original disk
        # fault also prevented recording the independent halt, establish it
        # before removing the in-process admission block. Do not hold the
        # storage lock while engaging SAFE_MODE (its read consults storage).
        reason = "database reopened after storage fault; operator review required: " + str(had.get("error", ""))
        if not _engage_storage_safe_mode(reason):
            log.critical("database reopened but durable SAFE_MODE remains unverified; keeping storage halt")
            _schedule_reopen(float(had.get("next_retry_s") or STORAGE_RETRY_INITIAL_S))
            return
    retirement_failed = False
    with _storage_lock:
        # A newer failure or overlapping recovery must not be cleared by the
        # result of an older reopen attempt.
        if _storage_fault_epoch != epoch or _storage_fault != had:
            return
        if had:
            try:
                from app.services import storage_fault_witness
                storage_fault_witness.finish(had.get("independent_marker"))
            except Exception as witness_exc:
                # Cannot certify marker retirement. Keep local fault; a restart
                # must still respect any surviving independent marker.
                log.critical("independent storage fault witness could not be retired: %s", witness_exc)
                retirement_failed = True
            else:
                _storage_fault_epoch += 1
        if not retirement_failed:
            _storage_fault.clear()
            timer, _retry_timer = _retry_timer, None
    if retirement_failed:
        # The running timer has already fired. Re-arm outside the non-reentrant
        # storage lock rather than silently abandoning the recovery sequence.
        _schedule_reopen(float(had.get("next_retry_s") or STORAGE_RETRY_INITIAL_S))
        return
    if timer is not None:
        timer.cancel()
    if had:
        log.critical("trading database reopened after %d attempt(s); SAFE_MODE stays engaged until an "
                     "operator releases it", int(had.get("attempts", 0)))


_announced_paths: set = set()


# Explicit one-shot maintenance inspection; never selected from deployment env.
# The CLI runs in a separate process. Runtime boot and normal writers retain
# their existing initialization and connection behavior.
_maintenance_readonly = False


def maintenance_readonly() -> bool:
    return _maintenance_readonly


def open_existing_readonly(path):
    from pathlib import Path

    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise RuntimeError("Maintenance database is not a regular file")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        return conn
    except BaseException:
        conn.close()
        raise


@contextmanager
def hold_wal_open():
    """Avoid last-connection checkpoints on every short poll.

    A query-only idle handle has no read transaction and holds no snapshot.
    Actual reads/writes still use fresh connections with normal durability,
    auto-checkpoints and fault recovery. Only the service lifespan owns this.
    """
    if not _available or _maintenance_readonly:
        raise RuntimeError("Database must be initialized before opening WAL keeper")
    conn = open_existing_readonly(_DB_PATH)
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchall()
        yield
    finally:
        conn.close()


def begin_maintenance_inspection() -> None:
    """One-shot CLI only: attach to a bootstrapped database without migrations."""
    global _available, _maintenance_readonly
    _refuse_live_db_under_test()
    if _available or _maintenance_readonly:
        raise RuntimeError("Maintenance inspection requires a fresh process")
    conn = open_existing_readonly(_DB_PATH)
    try:
        for table in ("execution_control", "system_config", "kite_accounts",
                      "users", "kite_order_intents"):
            conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
    finally:
        conn.close()
    _maintenance_readonly = True
    _available = True


def init() -> bool:
    global _available
    if _maintenance_readonly:
        raise RuntimeError("Schema initialization refused in maintenance inspection")
    conn = None
    # Snapshot before opening SQLite, not after an expensive reopen/migration.
    with _storage_lock:
        recovery_epoch = _storage_fault_epoch
    try:
        _refuse_live_db_under_test()
        conn = sqlite3.connect(_DB_PATH, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        key = _db_wal_key(_DB_PATH)
        if key is not None:
            with _wal_lock:
                _wal_initialized_keys.add(key)
        # Wait for a concurrent writer instead of failing init with 'database is locked'.
        conn.execute("PRAGMA busy_timeout=30000")
        _create_tables(conn)
        _available = True
        # init() is re-entered by many callers (CLI probes, health checks): say it
        # once per path at INFO, then only at DEBUG (it was ~24k lines a month).
        if _DB_PATH not in _announced_paths:
            _announced_paths.add(_DB_PATH)
            log.info("SQLite positions store: %s", _DB_PATH)
        else:
            log.debug("SQLite positions store: %s", _DB_PATH)
        _storage_recovered(recovery_epoch)
        return True
    except Exception as exc:
        _available = False
        if is_storage_fault(exc):
            # Never "running in-memory only": block new entries, alert, and keep retrying.
            note_storage_failure(exc)
        else:
            log.error("SQLite unavailable: %s", exc)
            # A transient non-storage error (for example, SQLITE_BUSY) during
            # recovery is not a new storage incident, but must not stop retries
            # of an existing unresolved incident.
            with _storage_lock:
                retry_delay = float(_storage_fault.get("next_retry_s") or STORAGE_RETRY_INITIAL_S) if _storage_fault else None
            if retry_delay is not None:
                _schedule_reopen(retry_delay)
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 - closing a broken handle must not mask the result
                pass


@contextmanager
def _conn(*, diagnostic: bool = False):
    _refuse_live_db_under_test()
    if _maintenance_readonly:
        conn = open_existing_readonly(_DB_PATH)
        try:
            yield conn
        finally:
            conn.close()
        return
    try:
        c = sqlite3.connect(_DB_PATH, timeout=0.1 if diagnostic else 30.0)
    except Exception as exc:
        if is_storage_fault(exc):
            note_storage_failure(exc)
        raise
    c.row_factory = sqlite3.Row
    # Diagnostic writes run only against an already-initialized store. Do not
    # renegotiate WAL or install the normal 15s writer wait on the return path.
    if not diagnostic:
        _configure(c)
    try:
        yield c
        c.commit()
    except Exception as exc:
        if is_storage_fault(exc):
            note_storage_failure(exc)
        try:
            c.rollback()
        except Exception:  # noqa: BLE001 - the original error is the one that matters
            pass
        raise
    finally:
        c.close()


def is_available() -> bool:
    """Whether the SQLite store initialized successfully. Navigator's
    repository must check this itself and raise a visible error rather than
    silently no-op like the legacy helpers below — see spec §3.2.C."""
    return _available


@contextmanager
def connection():
    """Public transactional connection for callers (e.g. Navigator's
    repository) that need real error propagation instead of the legacy
    swallow-and-log wrappers in this module. Identical pragmas/behavior to
    the private `_conn()` used everywhere else — commits on a clean exit,
    rolls back and re-raises on any exception inside the `with` block."""
    with _conn() as c:
        yield c


@contextmanager
def diagnostic_connection():
    """Short lock-wait SQLite connection; otherwise normal fault handling."""
    if not is_available():
        raise RuntimeError("Diagnostic store unavailable")
    with _conn(diagnostic=True) as conn:
        yield conn


def _mirror_position_upsert(pos_dict: dict) -> None:
    """Phase 5b dual-write: mirror into the SQLAlchemy store when enabled.
    No-op (and no sqlalchemy import) unless settings.use_sqlalchemy is on.
    Fail-safe: a mirror error never affects the primary sqlite write."""
    try:
        from app.core.config import settings
        if not getattr(settings, "use_sqlalchemy", False):
            return
        from app.persistence.sync import mirror_position_upsert
        mirror_position_upsert(pos_dict)
    except Exception as exc:
        log.warning("ORM mirror upsert failed (non-fatal): %s", exc)


def _mirror_position_remove(pos_id: str) -> None:
    """Phase 5b dual-write counterpart for deletes. Guarded + fail-safe."""
    try:
        from app.core.config import settings
        if not getattr(settings, "use_sqlalchemy", False):
            return
        from app.persistence.sync import mirror_position_remove
        mirror_position_remove(pos_id)
    except Exception as exc:
        log.warning("ORM mirror remove failed (non-fatal): %s", exc)


def _mirror_equity_snapshot(portfolio_value, drawdown, cb_state) -> None:
    """Phase 5c-prep dual-write for equity snapshots. Guarded + fail-safe."""
    try:
        from app.core.config import settings
        if not getattr(settings, "use_sqlalchemy", False):
            return
        from app.persistence.sync import mirror_equity_snapshot
        mirror_equity_snapshot(portfolio_value, drawdown, cb_state)
    except Exception as exc:
        log.warning("ORM mirror equity snapshot failed (non-fatal): %s", exc)


def upsert(pos_dict: dict) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute("""
                INSERT OR REPLACE INTO positions
                    (id, underlying, status, data, entry_ts, updated_ts)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                pos_dict["id"],
                pos_dict["underlying"],
                pos_dict["status"],
                json.dumps(pos_dict),
                pos_dict["entry_timestamp_ms"],
                int(time.time() * 1000),
            ))
    except Exception as exc:
        log.warning("DB upsert failed: %s", exc)
    _mirror_position_upsert(pos_dict)


def remove(pos_id: str) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute("DELETE FROM positions WHERE id = ?", (pos_id,))
    except Exception as exc:
        log.warning("DB delete failed: %s", exc)
    _mirror_position_remove(pos_id)


def get_trading_mode() -> str:
    if not _available:
        return "swing"
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT value FROM system_config WHERE key='trading_mode'"
            ).fetchone()
        return row["value"] if row else "swing"
    except Exception:
        return "swing"


def get_config(key: str, default: str = "") -> str:
    if not _available:
        return default
    try:
        with _conn() as c:
            row = c.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default
    except Exception:
        return default


def get_all_configs() -> dict[str, str]:
    if not _available:
        return {}
    try:
        with _conn() as c:
            rows = c.execute("SELECT key, value FROM system_config").fetchall()
        return {r["key"]: r["value"] for r in rows}
    except Exception:
        return {}


def set_config(key: str, value: str) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            from app.services import sqlite_writer
            sqlite_writer.begin(c, "config")
            c.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
                (key, value),
            )
    except Exception as exc:
        log.warning("DB set_config failed for %s: %s", key, exc)


def get_config_strict(key: str, default: str = "") -> str:
    """Read capital-critical config without converting I/O failure into absence."""
    if not _available:
        raise ControlPlaneUnavailableError(
            f"Cannot read system_config {key!r}: Database unavailable"
        )
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT value FROM system_config WHERE key=?", (key,)
            ).fetchone()
        return row["value"] if row else default
    except Exception as exc:  # noqa: BLE001
        raise ControlPlaneUnavailableError(
            f"Database read failure for system_config {key!r}: {exc}"
        ) from exc


def get_all_configs_strict() -> dict[str, str]:
    """Read every config key or raise; an unreadable registry index is UNKNOWN."""
    if not _available:
        raise ControlPlaneUnavailableError(
            "Cannot enumerate system_config: Database unavailable"
        )
    try:
        with _conn() as c:
            rows = c.execute("SELECT key, value FROM system_config").fetchall()
        return {str(r["key"]): r["value"] for r in rows}
    except Exception as exc:  # noqa: BLE001
        raise ControlPlaneUnavailableError(
            f"Database read failure enumerating system_config: {exc}"
        ) from exc


def set_config_strict(key: str, value: str) -> None:
    """Persist capital-critical config or raise instead of silently losing it."""
    if not _available:
        raise ControlPlaneUnavailableError(
            f"Cannot write system_config {key!r}: Database unavailable"
        )
    try:
        with _conn() as c:
            from app.services import sqlite_writer
            sqlite_writer.begin(c, "config")
            c.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
                (key, value),
            )
    except Exception as exc:  # noqa: BLE001
        raise ControlPlaneUnavailableError(
            f"Database write failure for system_config {key!r}: {exc}"
        ) from exc


def set_trading_mode(name: str) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO system_config (key, value) VALUES ('trading_mode', ?)",
                (name,),
            )
    except Exception as exc:
        log.warning("DB set_trading_mode failed: %s", exc)


def record_iv(underlying: str, ivr: float) -> None:
    if not _available:
        return
    import time
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO iv_history (underlying, ivr, ts) VALUES (?, ?, ?)",
                (underlying, ivr, time.time()),
            )
    except Exception as exc:
        log.warning("DB record_iv failed: %s", exc)


def record_option_ticks(ticks_data: list[tuple]) -> None:
    if not _available or not ticks_data:
        return
    try:
        with _conn() as c:
            c.executemany(
                """INSERT INTO option_iv_ticks 
                   (underlying, expiry, strike, opt_type, mark_iv, bid_iv, ask_iv, delta, gamma, theta, vega, rho, ts) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ticks_data
            )
    except Exception as exc:
        log.warning("DB record_option_ticks failed: %s", exc)


def record_surface_params(underlying: str, coeffs: list[float], ts: float) -> None:
    if not _available or len(coeffs) != 5:
        return
    try:
        with _conn() as c:
            c.execute(
                """INSERT INTO iv_surface_params 
                   (underlying, c0, c1, c2, c3, c4, ts) 
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (underlying, coeffs[0], coeffs[1], coeffs[2], coeffs[3], coeffs[4], ts)
            )
    except Exception as exc:
        log.warning("DB record_surface_params failed: %s", exc)


def get_iv_history(underlying: str, limit: int = 252) -> list:
    if not _available:
        return []
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT ivr FROM iv_history WHERE underlying=? ORDER BY ts DESC LIMIT ?",
                (underlying, limit),
            ).fetchall()
        return [r["ivr"] for r in rows]
    except Exception:
        return []


def get_option_iv_ticks(
    underlying: str, since: float | None = None, limit: int = 200_000
) -> list[dict]:
    """Read the forward IV recorder's option-surface ticks for `underlying`,
    oldest-first. Each row is one option contract captured at one moment.

    Used by study validation method 2 (real-only/forward) to reconstruct
    genuine historical IV surfaces. Returns [] when the recorder has no data
    yet (the honest "futures only" case until history accrues)."""
    if not _available:
        return []
    cols = ("underlying, expiry, strike, opt_type, mark_iv, bid_iv, ask_iv, "
            "delta, gamma, theta, vega, rho, ts")
    try:
        with _conn() as c:
            if since is not None:
                rows = c.execute(
                    f"SELECT {cols} FROM option_iv_ticks "
                    "WHERE underlying=? AND ts>=? ORDER BY ts ASC LIMIT ?",
                    (underlying, since, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    f"SELECT {cols} FROM option_iv_ticks "
                    "WHERE underlying=? ORDER BY ts ASC LIMIT ?",
                    (underlying, limit),
                ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def persist_arrow(
    underlying: str,
    arrow_type: str,
    spot_price: float,
    direction: str,
    state: str,
    source: str,
    timestamp_ms: int,
) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute(
                """INSERT INTO arrows
                   (underlying, arrow_type, spot_price, direction, state, source, timestamp_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (underlying, arrow_type, spot_price, direction, state, source, timestamp_ms),
            )
    except Exception as exc:
        log.warning("DB persist_arrow failed: %s", exc)


def load_arrows(underlying: str | None = None, limit: int = 500, ttl_hours: int = 168) -> list:
    if not _available:
        return []
    import time as _time
    cutoff_ms = int((_time.time() - ttl_hours * 3600) * 1000)
    try:
        with _conn() as c:
            if underlying:
                rows = c.execute(
                    "SELECT * FROM arrows WHERE underlying=? AND timestamp_ms >= ?"
                    " ORDER BY timestamp_ms DESC LIMIT ?",
                    (underlying, cutoff_ms, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM arrows WHERE timestamp_ms >= ?"
                    " ORDER BY timestamp_ms DESC LIMIT ?",
                    (cutoff_ms, limit),
                ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        log.warning("DB load_arrows failed: %s", exc)
        return []


def get_recent_closed_trades(n: int = 5) -> list:
    if not _available:
        return []
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT data FROM positions WHERE status='closed' ORDER BY updated_ts DESC LIMIT ?",
                (n,),
            ).fetchall()
        import json as _json
        return [_json.loads(r["data"]) for r in rows]
    except Exception:
        return []


def load_all() -> List[dict]:
    if not _available:
        return []
    try:
        with _conn() as c:
            rows = c.execute("SELECT data FROM positions").fetchall()
        return [json.loads(r["data"]) for r in rows]
    except Exception as exc:
        log.warning("DB load failed: %s", exc)
        return []


def record_equity_snapshot(portfolio_value: float, drawdown: float | None = None, cb_state: str | None = None) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO equity_snapshots (portfolio_value, drawdown, circuit_breaker_state) VALUES (?, ?, ?)",
                (portfolio_value, drawdown, cb_state),
            )
    except Exception as exc:
        log.warning("record_equity_snapshot failed: %s", exc)
    _mirror_equity_snapshot(portfolio_value, drawdown, cb_state)


def save_wf_result(underlying: str, config_json: str, result_json: str, rec_threshold: float, oos_sharpe: float) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO wf_results (underlying, config_json, result_json, recommended_threshold, oos_sharpe)"
                " VALUES (?, ?, ?, ?, ?)",
                (underlying, config_json, result_json, rec_threshold, oos_sharpe),
            )
    except Exception as exc:
        log.warning("save_wf_result failed: %s", exc)


def get_latest_wf_result(underlying: str) -> dict | None:
    if not _available:
        return None
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT * FROM wf_results WHERE underlying=? ORDER BY run_at DESC LIMIT 1",
                (underlying,),
            ).fetchone()
        return dict(row) if row else None
    except Exception:
        return None


def save_sensitivity(underlying: str, results_json: str) -> None:
    if not _available:
        return
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO parameter_sensitivity (underlying, results_json) VALUES (?, ?)",
                (underlying, results_json),
            )
    except Exception as exc:
        log.warning("save_sensitivity failed: %s", exc)


def get_latest_sensitivity(underlying: str) -> dict | None:
    if not _available:
        return None
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT * FROM parameter_sensitivity WHERE underlying=? ORDER BY computed_at DESC LIMIT 1",
                (underlying,),
            ).fetchone()
        return dict(row) if row else None
    except Exception:
        return None


def get_closed_positions_for(underlying: str | None = None) -> list:
    if not _available:
        return []
    try:
        with _conn() as c:
            if underlying:
                rows = c.execute(
                    "SELECT data FROM positions WHERE status='closed' AND underlying=? ORDER BY updated_ts DESC",
                    (underlying,),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT data FROM positions WHERE status='closed' ORDER BY updated_ts DESC"
                ).fetchall()
        return [json.loads(r["data"]) for r in rows]
    except Exception:
        return []


def get_equity_snapshots(limit: int = 500) -> list:
    if not _available:
        return []
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT portfolio_value, drawdown, circuit_breaker_state, recorded_at"
                " FROM equity_snapshots ORDER BY recorded_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []


def execution_ready() -> bool:
    return _available


def risk_state_ready() -> bool:
    return _available


def credentials_ready() -> bool:
    return _available


IST = timezone(timedelta(hours=5, minutes=30))


def halted_execution_controls() -> list[dict]:
    """Every durable HALTED row: what blocks new entries regardless of safe mode."""
    if not _available:
        raise ControlPlaneUnavailableError("Cannot read execution control: Database unavailable")
    with _conn() as c:
        rows = c.execute(
            "SELECT scope, uid, account_id, reason_code, reason, actor, updated_ms"
            " FROM execution_control WHERE operator_state='HALTED' ORDER BY updated_ms"
        ).fetchall()
    return [dict(zip(("scope", "uid", "account_id", "reason_code", "reason", "actor", "updated_ms"), r)) for r in rows]


def describe_halt(row: dict) -> str:
    """One line an operator can act on: where, why, who, since when."""
    since = ""
    if row.get("updated_ms"):
        since = datetime.fromtimestamp(int(row["updated_ms"]) / 1000, IST).strftime("%Y-%m-%d %H:%M IST")
    where = "everyone" if (row.get("uid"), row.get("account_id")) == ("default", "default") else f"{row.get('uid')}/{row.get('account_id')}"
    return (f"{row.get('reason_code') or 'halted'} for {where}: {row.get('reason') or 'no reason recorded'}"
            f" (by {row.get('actor') or 'unknown'}{', since ' + since if since else ''})")


def get_execution_control(
    scope: str = "global",
    uid: str = "default",
    account_id: str = "default",
) -> dict:
    if not _available:
        raise ControlPlaneUnavailableError("Cannot read execution control: Database unavailable")
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT scope, uid, account_id, operator_state, recovery_state, reason_code, reason, revision, actor, last_reconciled_ms, initialized, created_ms, updated_ms"
                " FROM execution_control WHERE scope=? AND uid=? AND account_id=?",
                (scope, uid, account_id),
            ).fetchone()
        if not row:
            # No row means startup recovery has never run for this scope. That is
            # not a clean state: reporting CLEAN would let a brand-new database
            # assert "we have reconciled with the broker" without ever having
            # spoken to it. Only reconciliation may write CLEAN.
            return {
                "scope": scope,
                "uid": uid,
                "account_id": account_id,
                "operator_state": "RUNNING",
                "state": "RUNNING",
                "recovery_state": "RECOVERY_REQUIRED",
                "reason_code": "uninitialized_control_plane",
                "reason": "no execution-control state; startup recovery has not run",
                "revision": 0,
                "actor": "system",
                "last_reconciled_ms": 0,
                "initialized": 0,
                "created_ms": 0,
                "updated_ms": 0,
            }
        d = dict(row)
        op = d.get("operator_state") or d.get("state")
        rec = d.get("recovery_state", "CLEAN")
        if not op or op not in ("RUNNING", "HALTED"):
            raise ControlPlaneUnavailableError(f"Corrupt or invalid operator_state in execution_control: '{op}'")
        if not rec or rec not in ("CLEAN", "RECOVERY_REQUIRED"):
            raise ControlPlaneUnavailableError(f"Corrupt or invalid recovery_state in execution_control: '{rec}'")
        d["operator_state"] = op
        d["state"] = op
        d["recovery_state"] = rec
        # A row written before the column existed is initialised by construction:
        # something had to be running to write it.
        d["initialized"] = int(d.get("initialized", 1) or 0)
        if not d["initialized"]:
            d["recovery_state"] = "RECOVERY_REQUIRED"
            d["reason_code"] = d.get("reason_code") or "uninitialized_control_plane"
        return d
    except Exception as exc:
        if isinstance(exc, ControlPlaneUnavailableError):
            raise
        raise ControlPlaneUnavailableError(f"Database read failure in get_execution_control: {exc}") from exc


def set_execution_control(
    operator_state: str | None = None,
    recovery_state: str | None = None,
    reason_code: str = "",
    reason: str = "",
    actor: str = "system",
    scope: str = "global",
    uid: str = "default",
    account_id: str = "default",
    expected_revision: int | None = None,
    last_reconciled_ms: int | None = None,
    state: str | None = None,
) -> dict:
    if state is not None:
        operator_state = state

    if not _available:
        raise ControlPlaneUnavailableError("Cannot write execution control: Database unavailable")

    now_ms = int(time.time() * 1000)
    with _conn() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT revision, operator_state, recovery_state, last_reconciled_ms, created_ms, reason_code FROM execution_control WHERE scope=? AND uid=? AND account_id=?",
            (scope, uid, account_id),
        ).fetchone()

        if expected_revision is not None:
            curr_rev = row["revision"] if row else 0
            if curr_rev != expected_revision:
                raise ExecutionControlCASConflictError(
                    f"CAS conflict in set_execution_control: expected revision {expected_revision}, current revision is {curr_rev}"
                )

        if operator_state is None:
            operator_state = row["operator_state"] if row else "RUNNING"
        if recovery_state is None:
            # Creating the first row must not invent a reconciliation that never
            # happened. Only an explicit set_recovery_state("CLEAN") — which is
            # what reconciliation calls — may assert a clean state.
            recovery_state = row["recovery_state"] if row else "RECOVERY_REQUIRED"

        if operator_state not in ("RUNNING", "HALTED"):
            raise ValueError(f"Invalid operator_state: '{operator_state}'. Must be 'RUNNING' or 'HALTED'.")
        if recovery_state not in ("CLEAN", "RECOVERY_REQUIRED"):
            raise ValueError(f"Invalid recovery_state: '{recovery_state}'. Must be 'CLEAN' or 'RECOVERY_REQUIRED'.")

        next_rev = (row["revision"] + 1) if row else 1
        created_ms = row["created_ms"] if row else now_ms
        reconciled_ms = last_reconciled_ms if last_reconciled_ms is not None else (row["last_reconciled_ms"] if row else 0)

        prev_state = (
            {
                "operator_state": row["operator_state"],
                "recovery_state": row["recovery_state"],
                "reason_code": row["reason_code"],
            }
            if row else None
        )
        c.execute(
            "INSERT INTO execution_control ("
            "scope, uid, account_id, operator_state, recovery_state, reason_code, reason, revision, actor, last_reconciled_ms, initialized, created_ms, updated_ms"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)"
            " ON CONFLICT(scope, uid, account_id) DO UPDATE SET"
            " operator_state=excluded.operator_state, recovery_state=excluded.recovery_state,"
            " reason_code=excluded.reason_code, reason=excluded.reason, revision=excluded.revision,"
            " actor=excluded.actor, last_reconciled_ms=excluded.last_reconciled_ms,"
            " initialized=1, updated_ms=excluded.updated_ms",
            (scope, uid, account_id, operator_state, recovery_state, reason_code, reason, next_rev, actor, reconciled_ms, created_ms, now_ms),
        )

    result = {
        "scope": scope,
        "uid": uid,
        "account_id": account_id,
        "operator_state": operator_state,
        "state": operator_state,
        "recovery_state": recovery_state,
        "reason_code": reason_code,
        "reason": reason,
        "revision": next_rev,
        "actor": actor,
        "last_reconciled_ms": reconciled_ms,
        "initialized": 1,
        "created_ms": created_ms,
        "updated_ms": now_ms,
    }
    # The transaction has committed.  Tell the operator about a halt / recovery
    # transition (kill switch, unknown-outcome order, startup reconciliation).
    # Notification can never fail or slow the control-plane write itself.
    try:
        from app.services.notifications import system_alerts

        system_alerts.control_plane_changed_from_db(prev_state, result)
    except Exception as _exc:  # noqa: BLE001
        log.debug("control-plane alert hook skipped: %s", _exc)
    return result


def set_operator_state(
    operator_state: str,
    reason_code: str = "",
    reason: str = "",
    actor: str = "system",
    scope: str = "global",
    uid: str = "default",
    account_id: str = "default",
    expected_revision: int | None = None,
) -> dict:
    """Set operator permission state (RUNNING | HALTED), preserving orthogonal recovery_state in transaction."""
    return set_execution_control(
        operator_state=operator_state,
        recovery_state=None,
        reason_code=reason_code,
        reason=reason,
        actor=actor,
        scope=scope,
        uid=uid,
        account_id=account_id,
        expected_revision=expected_revision,
    )


def set_recovery_state(
    recovery_state: str,
    reason_code: str = "",
    reason: str = "",
    actor: str = "system",
    scope: str = "global",
    uid: str = "default",
    account_id: str = "default",
    expected_revision: int | None = None,
    last_reconciled_ms: int | None = None,
) -> dict:
    """Set reconciliation recovery state (CLEAN | RECOVERY_REQUIRED), preserving orthogonal operator_state in transaction."""
    return set_execution_control(
        operator_state=None,
        recovery_state=recovery_state,
        reason_code=reason_code,
        reason=reason,
        actor=actor,
        scope=scope,
        uid=uid,
        account_id=account_id,
        expected_revision=expected_revision,
        last_reconciled_ms=last_reconciled_ms,
    )


def get_inventory(account_id: str, uid: str, symbol: str) -> dict | None:
    if not _available:
        return None
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT account_id, uid, symbol, exchange, net_quantity, lot_size, average_cost, realized_pnl, fees, reconciliation_required, reconciliation_reason, version, updated_ms"
                " FROM kite_inventory WHERE account_id=? AND uid=? AND symbol=?",
                (account_id, uid, symbol),
            ).fetchone()
            return dict(row) if row else None
    except Exception:
        return None


def get_inventory_strict(account_id: str, uid: str, symbol: str) -> dict | None:
    """Strict inventory reader for safety-critical execution. Raises on database failure."""
    if not _available:
        raise ControlPlaneUnavailableError("Cannot read inventory: Database unavailable")
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT account_id, uid, symbol, exchange, net_quantity, lot_size, average_cost, realized_pnl, fees, reconciliation_required, reconciliation_reason, version, updated_ms"
                " FROM kite_inventory WHERE account_id=? AND uid=? AND symbol=?",
                (account_id, uid, symbol),
            ).fetchone()
            return dict(row) if row else None
    except Exception as exc:
        raise ControlPlaneUnavailableError(f"Database error reading inventory for {symbol}: {exc}") from exc


def get_inventory_all(account_id: str, uid: str) -> list[dict]:
    if not _available:
        return []
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT account_id, uid, symbol, exchange, net_quantity, lot_size, average_cost, realized_pnl, fees, reconciliation_required, reconciliation_reason, version, updated_ms"
                " FROM kite_inventory WHERE account_id=? AND uid=?",
                (account_id, uid),
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception:
        return []


def get_inventory_all_strict(account_id: str, uid: str) -> list[dict]:
    """Strict inventory reader for all symbols. Raises on database failure."""
    if not _available:
        raise ControlPlaneUnavailableError("Cannot read inventory: Database unavailable")
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT account_id, uid, symbol, exchange, net_quantity, lot_size, average_cost, realized_pnl, fees, reconciliation_required, reconciliation_reason, version, updated_ms"
                " FROM kite_inventory WHERE account_id=? AND uid=?",
                (account_id, uid),
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception as exc:
        raise ControlPlaneUnavailableError(f"Database error reading all inventory: {exc}") from exc


def set_inventory(account_id: str, uid: str, symbol: str, net_quantity: int, exchange: str = "NSE") -> dict:
    if not _available:
        raise ControlPlaneUnavailableError("Database unavailable")
    now_ms = int(time.time() * 1000)
    with _conn() as c:
        c.execute(
            "INSERT INTO kite_inventory (account_id, uid, symbol, exchange, net_quantity, updated_ms)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(account_id, uid, symbol) DO UPDATE SET net_quantity=excluded.net_quantity, updated_ms=excluded.updated_ms",
            (account_id, uid, symbol, exchange, int(net_quantity), now_ms),
        )
    return {"account_id": account_id, "uid": uid, "symbol": symbol, "net_quantity": net_quantity, "updated_ms": now_ms}


def record_calibration_trade(source_trade_id: str, pnl_pct: float, regime: str = "default") -> bool:
    """Record a trade close for calibration with exactly-once idempotency."""
    if not _available:
        return False
    try:
        with _conn() as c:
            c.execute(
                "INSERT INTO calibration_trades (source_trade_id, pnl_pct, regime) VALUES (?, ?, ?)"
                " ON CONFLICT(source_trade_id) DO NOTHING",
                (source_trade_id, float(pnl_pct), regime),
            )
        return True
    except Exception as exc:
        log.warning("record_calibration_trade failed: %s", exc)
        return False


