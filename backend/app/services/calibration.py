"""
Adaptive calibration service. Persisted to SQLite.
IVR via record_ivr(); win_rate via record_trade(), which is called on every
SuperTrend position close (paper, sim and live all close through
``kite_engine.positions.close``) by ``record_position_close``.

Never construct or import the singleton directly: obtain it through
``get_calibration_service`` (a FastAPI ``Depends`` provider, and the provider the
position registry is injected with).
"""
import math
import json
import sqlite3
import time
from collections import deque

import numpy as np

from app.core.logging import get_logger

log = get_logger(__name__)

_DB_PATH_DEFAULT = "sterling_paper.db"


class CalibrationService:
    IVR_WINDOW  = 90
    WIN_RATE_N  = 50

    def __init__(self, db_path: str = _DB_PATH_DEFAULT):
        self._db_path = db_path
        self._ivr_history: dict = {}
        self._closed_trades: deque = deque(maxlen=self.WIN_RATE_N)
        self._ensure_tables()
        self._load_from_db()

    # ── IVR percentile ──────────────────────────────────────────────────
    def record_ivr(self, underlying: str, ivr: float) -> None:
        if underlying not in self._ivr_history:
            self._ivr_history[underlying] = deque(maxlen=self.IVR_WINDOW)
        self._ivr_history[underlying].append(ivr)
        self._persist_ivr(underlying)

    def ivr_bands(self, underlying: str) -> tuple:
        """Returns (buy_threshold, sell_threshold). Falls back to (30, 70) if < 20 readings."""
        hist = list(self._ivr_history.get(underlying, []))
        if len(hist) < 20:
            return 30.0, 70.0
        return float(np.percentile(hist, 30)), float(np.percentile(hist, 70))

    # ── Adaptive win-rate ────────────────────────────────────────────────
    def record_trade(self, pnl_pct: float, regime: str) -> None:
        self._closed_trades.append({'pnl': pnl_pct, 'regime': regime, 'ts': time.time()})
        self._persist_trade(pnl_pct, regime)

    def record_trade_once(self, event_key: str, pnl_pct: float, regime: str) -> bool:
        """Atomic durable deduplication of canonical position-close samples.

        Existing legacy records have no event identity and are not backfilled.
        """
        if not event_key or not math.isfinite(pnl_pct) or not regime:
            raise ValueError("invalid_calibration_event")
        with self._conn() as c:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            c.execute("""CREATE TABLE IF NOT EXISTS calibration_close_events (
                event_key TEXT PRIMARY KEY, pnl_pct REAL NOT NULL, regime TEXT NOT NULL
            )""")
            prior = c.execute("SELECT pnl_pct,regime FROM calibration_close_events WHERE event_key=?",
                              (event_key,)).fetchone()
            if prior is not None:
                if prior["pnl_pct"] != pnl_pct or prior["regime"] != regime:
                    raise ValueError("calibration_event_conflict")
            else:
                c.execute("INSERT INTO calibration_close_events VALUES (?,?,?)",
                          (event_key, pnl_pct, regime))
                c.execute("INSERT INTO calibration_trades (pnl_pct,regime) VALUES (?,?)",
                          (pnl_pct, regime))
        # Refresh from committed rows rather than appending a duplicate on replay.
        self._refresh_closed_trades()
        return True

    def _refresh_closed_trades(self) -> None:
        with self._conn() as c:
            rows = c.execute("SELECT pnl_pct,regime FROM calibration_trades ORDER BY id DESC LIMIT ?",
                             (self.WIN_RATE_N,)).fetchall()
        self._closed_trades = deque(
            ({"pnl": row["pnl_pct"], "regime": row["regime"], "ts": 0} for row in reversed(rows)),
            maxlen=self.WIN_RATE_N)

    MIN_TRADES_FOR_WIN_RATE = 10

    def win_rate(
        self,
        regime: str | None = None,
        track: str | None = None,
        *,
        fallback: float | None = None,
    ) -> float | None:
        """
        Trailing win rate from the last `WIN_RATE_N` closed trades.

        TTACE Phase 3: returns `None` when the sample is insufficient
        (< MIN_TRADES_FOR_WIN_RATE) unless the caller passes an explicit
        `fallback`. The previous silent 0.52 fallback has been removed —
        cold start must fail closed at the sizing boundary.

        Optional `regime` / `track` filters narrow the sample.
        """
        trades = list(self._closed_trades)
        if regime:
            trades = [t for t in trades if t.get('regime') == regime]
        if track:
            trades = [t for t in trades if t.get('track') == track]
        if len(trades) < self.MIN_TRADES_FOR_WIN_RATE:
            return fallback
        return float(np.mean([t['pnl'] > 0 for t in trades]))

    def is_cold_start(self, regime: str | None = None) -> bool:
        """True when win_rate cannot be calibrated from the current sample."""
        return self.win_rate(regime=regime, fallback=None) is None

    def trade_count(self) -> int:
        return len(self._closed_trades)

    def ivr_readings_count(self, underlying: str) -> int:
        return len(self._ivr_history.get(underlying, []))

    # ── Persistence ──────────────────────────────────────────────────────
    def _conn(self):
        c = sqlite3.connect(self._db_path)
        c.row_factory = sqlite3.Row
        return c

    def _ensure_tables(self) -> None:
        try:
            with self._conn() as c:
                c.execute("CREATE TABLE IF NOT EXISTS calibration_state ("
                          "underlying TEXT PRIMARY KEY, ivr_history_json TEXT, updated_at TIMESTAMP)")
                c.execute("CREATE TABLE IF NOT EXISTS calibration_trades ("
                          "id INTEGER PRIMARY KEY AUTOINCREMENT, pnl_pct REAL, regime TEXT, "
                          "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        except Exception as exc:
            log.warning("calibration tables unavailable: %s", exc)

    def _persist_ivr(self, underlying: str) -> None:
        try:
            hist = list(self._ivr_history.get(underlying, []))
            with self._conn() as c:
                c.execute(
                    "INSERT OR REPLACE INTO calibration_state (underlying, ivr_history_json, updated_at)"
                    " VALUES (?, ?, CURRENT_TIMESTAMP)",
                    (underlying, json.dumps(hist)),
                )
        except Exception as exc:
            log.warning("calibration_state persist failed: %s", exc)
        from app.services import orm_mirror
        orm_mirror.record("calibration_state", underlying, {"ivr_history": hist})

    def _persist_trade(self, pnl_pct: float, regime: str) -> None:
        try:
            with self._conn() as c:
                c.execute(
                    "INSERT INTO calibration_trades (pnl_pct, regime) VALUES (?, ?)",
                    (pnl_pct, regime),
                )
        except Exception as exc:
            log.warning("calibration_trades persist failed: %s", exc)

    def _load_from_db(self) -> None:
        try:
            with self._conn() as c:
                rows = c.execute("SELECT underlying, ivr_history_json FROM calibration_state").fetchall()
                for row in rows:
                    hist = json.loads(row["ivr_history_json"] or "[]")
                    self._ivr_history[row["underlying"]] = deque(hist, maxlen=self.IVR_WINDOW)

                trades = c.execute(
                    "SELECT pnl_pct, regime FROM calibration_trades ORDER BY id DESC LIMIT ?",
                    (self.WIN_RATE_N,),
                ).fetchall()
                for t in reversed(trades):
                    self._closed_trades.append({'pnl': t["pnl_pct"], 'regime': t["regime"], 'ts': 0})
        except Exception as exc:
            log.debug("calibration load from db (expected on first run): %s", exc)


# ── Singleton provider (dependency injection) ─────────────────────────────────
calibration_service: "CalibrationService | None" = None


def get_calibration_service() -> CalibrationService:
    """The process singleton, created on first use in the app database file.

    Use as ``Depends(get_calibration_service)`` in endpoints; services receive it
    through the same provider rather than importing the class.
    """
    global calibration_service
    if calibration_service is None:
        from app.services import db
        calibration_service = CalibrationService(db_path=db._DB_PATH)
    return calibration_service


def record_position_close(entry: float, exit_price: float, direction: str = "long",
                          regime: str = "unknown", *, service: "CalibrationService | None" = None) -> bool:
    """Record one closed trade's return (%) for the adaptive win-rate.

    Skipped (returns False) when either price is unknown: a fabricated 0% or -100%
    would bias the win-rate the sizing layer reads."""
    try:
        entry, exit_price = float(entry or 0.0), float(exit_price or 0.0)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(entry) and math.isfinite(exit_price)) or entry <= 0 or exit_price <= 0:
        return False
    sign = -1.0 if str(direction).lower() == "short" else 1.0
    pnl_pct = (exit_price - entry) / entry * 100.0 * sign
    (service or get_calibration_service()).record_trade(pnl_pct, regime or "unknown")
    return True
