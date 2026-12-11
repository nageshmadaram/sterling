"""Tenant-isolated non-blocking session tick tape for StepUp V4 signals.

Persists real live KiteTicker and batch quote updates per (user_id, account_id,
session_date) so restarts or manual resyncs replay actual sub-second ticks and
only backfill uncaptured downtime minutes from Kite 1-minute historical bars.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import math
import hashlib
import json
import logging
import os
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event, Thread
from typing import Any, Optional

from app.core.state_paths import state_path

_log = logging.getLogger(__name__)
_TAPE_DIR_OVERRIDE: Optional[Path] = None
_MAX_QUEUE_ITEMS = 8192
_RETENTION_DAYS = 7


def tape_root() -> Path:
    """Resolve persistent StepUp tick tape directory."""
    if _TAPE_DIR_OVERRIDE is not None:
        return _TAPE_DIR_OVERRIDE
    return state_path("data/stepup")


def scope_digest(user_id: str, account_id: str) -> str:
    """Compute pseudonymous filesystem key isolating tenant and broker account."""
    raw = f"{user_id}\0{account_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def tape_file_path(session_date: str, user_id: str, account_id: str) -> Path:
    """Return tenant-scoped session JSONL file path."""
    return tape_root() / f"{session_date}_{scope_digest(user_id, account_id)}.jsonl"


def _prune_old_files(directory: Path, active_session_date: str) -> None:
    try:
        cutoff = (date.fromisoformat(active_session_date) - timedelta(days=_RETENTION_DAYS)).isoformat()
    except ValueError:
        return
    try:
        for entry in directory.iterdir():
            if not entry.is_file() or not entry.name.endswith(".jsonl"):
                continue
            prefix = entry.name.split("_", 1)[0]
            if len(prefix) == 10 and prefix < cutoff:
                entry.unlink(missing_ok=True)
    except OSError:
        pass


@dataclass(frozen=True)
class OpenAnchor:
    session_open: float
    ltp: float
    hms: str
    ts_s: int
    live_open: bool


@dataclass(frozen=True)
class TapeTick:
    ts_s: int
    hms: str
    ltp: float
    session_open: Optional[float]
    from_post_close_feed: bool = False
    close_note: Optional[str] = None
    causal: bool = False
    source: Optional[str] = None
    received_ms: Optional[int] = None
    observation_id: Optional[str] = None


@dataclass
class SymbolTape:
    open_anchor: Optional[OpenAnchor] = None
    ticks: list[TapeTick] = field(default_factory=list)


@dataclass
class LoadedSessionTape:
    by_symbol: dict[str, SymbolTape]
    online_windows: list[tuple[int, int]]
    tick_count: int
    signal_records: dict[str, dict[str, Any]] = field(default_factory=dict)


def compute_online_windows(
    timestamps_s: list[int],
    gap_threshold_s: int = 75,
) -> list[tuple[int, int]]:
    """Collapse sorted epoch-second timestamps into continuous online [start, end] intervals."""
    if not timestamps_s:
        return []
    pts = sorted(timestamps_s)
    windows: list[tuple[int, int]] = []
    start = prev = pts[0]
    for cur in pts[1:]:
        if cur - prev > gap_threshold_s:
            windows.append((start, prev))
            start = cur
        prev = cur
    windows.append((start, prev))
    return windows


def timestamp_covered(windows: list[tuple[int, int]], ts_s: int) -> bool:
    """Return True when epoch-second timestamp falls within any continuous online window."""
    for start, end in windows:
        if start <= ts_s <= end:
            return True
    return False


def load_session_tape(session_date: str, user_id: str, account_id: str) -> LoadedSessionTape:
    """Load and index today's persisted real ticks cleanly for fast startup/resync replay."""
    return read_session_tape(tape_file_path(session_date, user_id, account_id), session_date)


def read_session_tape(path: Path, session_date: str, *, strict_io: bool = False) -> LoadedSessionTape:
    """Read an explicit tape path without creating a writer or touching broker state."""
    if not path.is_file():
        if strict_io:
            raise FileNotFoundError(path)
        return LoadedSessionTape(by_symbol={}, online_windows=[], tick_count=0)

    by_symbol: dict[str, SymbolTape] = {}
    all_ts: list[int] = []
    tick_count = 0
    signal_records: dict[str, dict[str, Any]] = {}

    try:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                raw = line.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(rec, dict):
                    continue
                kind = rec.get("kind")
                if kind == "next_signal":
                    row = rec.get("row")
                    if isinstance(row, dict) and rec.get("policy") == "stepup-next-v1":
                        key = row.get("signal_id")
                        qualified = row.get("qualified_at")
                        if (isinstance(key, str) and key.startswith(session_date + ":")
                                and isinstance(qualified, str) and qualified.startswith(session_date + "T")
                                and row.get("watch_side") in ("CE", "PE")
                                and row.get("status") == "HISTORICAL"
                                and row.get("evidence_kind") == "TICKER_QUALIFICATION"):
                            signal_records[key] = row
                    continue
                sym = rec.get("sym")
                ltp = rec.get("ltp")
                hms = rec.get("hms")
                ts_s = rec.get("ts_s")
                if (
                    not isinstance(sym, str)
                    or not isinstance(ltp, (int, float))
                    or not isinstance(hms, str)
                    or not isinstance(ts_s, int)
                ):
                    continue
                try:
                    dt = datetime.fromtimestamp(ts_s, ZoneInfo("Asia/Kolkata"))
                    if (type(ts_s) is not int or dt.date().isoformat() != session_date
                            or dt.strftime("%H:%M:%S") != hms
                            or not math.isfinite(ltp) or ltp <= 0 or isinstance(ltp, bool)):
                        continue
                except (ValueError, OverflowError, OSError):
                    continue
                bucket = by_symbol.setdefault(sym, SymbolTape())
                if kind == "open":
                    s_open = rec.get("open")
                    if isinstance(s_open, (int, float)) and not isinstance(s_open, bool) and math.isfinite(s_open) and s_open > 0:
                        bucket.open_anchor = OpenAnchor(
                            session_open=float(s_open),
                            ltp=float(ltp),
                            hms=hms,
                            ts_s=ts_s,
                            live_open=bool(rec.get("live_open")),
                        )
                        all_ts.append(ts_s)
                elif kind == "tick":
                    if hms < "09:15:00" or (hms > "16:00:00" and not (rec.get("schema") in (2, 3) and rec.get("post_close_feed") is True)):
                        continue
                    s_open = rec.get("open")
                    c_note = rec.get("close_note")
                    received_ms = rec.get("received_ms")
                    source = rec.get("source")
                    observation_id = rec.get("observation_id")
                    if rec.get("schema") == 3 and (
                        type(received_ms) is not int or received_ms < ts_s * 1000
                        or source not in ("ticker", "quote")
                        or not isinstance(observation_id, str) or not observation_id
                    ):
                        continue
                    bucket.ticks.append(
                        TapeTick(
                            ts_s=ts_s,
                            hms=hms,
                            ltp=float(ltp),
                            session_open=float(s_open) if isinstance(s_open, (int, float)) and not isinstance(s_open, bool) and math.isfinite(s_open) and s_open > 0 else None,
                            from_post_close_feed=bool(rec.get("post_close_feed")),
                            close_note=str(c_note) if isinstance(c_note, str) else None,
                            causal=rec.get("schema") in (2, 3),
                            source=source if source in ("ticker", "quote") else None,
                            received_ms=received_ms if type(received_ms) is int else None,
                            observation_id=observation_id if isinstance(observation_id, str) else None,
                        )
                    )
                    all_ts.append(ts_s)
                    tick_count += 1
    except OSError as exc:
        if strict_io:
            raise
        _log.warning("StepUp tick tape read failed (%s): %s", path.name, exc)

    for bucket in by_symbol.values():
        bucket.ticks.sort(key=lambda t: (t.ts_s, t.hms))

    return LoadedSessionTape(
        by_symbol=by_symbol,
        online_windows=compute_online_windows(all_ts),
        tick_count=tick_count,
        signal_records=signal_records,
    )


class SessionTickTape:
    """Non-blocking daemon-threaded JSONL recorder preserving repeated observations."""

    def __init__(self, session_date: str, user_id: str, account_id: str) -> None:
        self.session_date = session_date
        self.path = tape_file_path(session_date, user_id, account_id)
        self._queue: Queue[Optional[dict[str, Any]]] = Queue(maxsize=_MAX_QUEUE_ITEMS)
        self._stop = Event()
        self._open_written: set[str] = set()
        self.dropped_frames = 0
        self._thread = Thread(target=self._run, daemon=True, name=f"stepup-tape-{scope_digest(user_id, account_id)[:8]}")
        self._thread.start()

    def seed_existing_keys(self, loaded: LoadedSessionTape) -> None:
        """Preserve successfully persisted opening anchors only."""
        for sym, bucket in loaded.by_symbol.items():
            if bucket.open_anchor is not None:
                self._open_written.add(sym)

    def record_open(
        self,
        *,
        sym: str,
        session_open: float,
        ltp: float,
        hms: str,
        ts_s: int,
        live_open: bool,
    ) -> None:
        if sym in self._open_written:
            return
        if (isinstance(session_open, bool) or isinstance(ltp, bool)
                or not math.isfinite(session_open) or session_open <= 0
                or not math.isfinite(ltp) or ltp <= 0):
            self.dropped_frames += 1
            return
        if self._enqueue({
            "kind": "open",
            "sym": sym,
            "open": round(session_open, 4),
            "ltp": round(ltp, 4),
            "hms": hms,
            "ts_s": ts_s,
            "live_open": bool(live_open),
        }):
            self._open_written.add(sym)

    def record_tick(
        self,
        *,
        sym: str,
        ltp: float,
        hms: str,
        ts_s: int,
        session_open: Optional[float] = None,
        post_close_feed: bool = False,
        close_note: Optional[str] = None,
        source: Optional[str] = None,
        received_ms: Optional[int] = None,
        observation_id: Optional[str] = None,
    ) -> None:
        if isinstance(ltp, bool) or not math.isfinite(ltp) or ltp <= 0:
            return
        rec: dict[str, Any] = {
            "kind": "tick",
            "schema": 2,
            "sym": sym,
            "ltp": round(ltp, 4),
            "hms": hms,
            "ts_s": ts_s,
        }
        if source is not None or received_ms is not None or observation_id is not None:
            if (source not in ("ticker", "quote") or type(received_ms) is not int
                    or received_ms < ts_s * 1000 or not isinstance(observation_id, str)
                    or not observation_id):
                self.dropped_frames += 1
                return
            rec.update(schema=3, source=source, received_ms=received_ms, observation_id=observation_id)
        if session_open is not None and not isinstance(session_open, bool) and math.isfinite(session_open) and session_open > 0:
            rec["open"] = round(session_open, 4)
        if post_close_feed:
            rec["post_close_feed"] = True
        if close_note:
            rec["close_note"] = close_note
        self._enqueue(rec)

    def record_next_signal(self, row: dict[str, Any]) -> None:
        """Append a qualification/outcome update to the tenant session journal."""
        self._enqueue({"kind": "next_signal", "policy": "stepup-next-v1", "row": dict(row)})

    def _enqueue(self, rec: dict[str, Any]) -> bool:
        if self._stop.is_set() or not self._thread.is_alive():
            self.dropped_frames += 1
            return False
        try:
            self._queue.put_nowait(rec)
            return True
        except Full:
            self.dropped_frames += 1
            return False

    def _run(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(self.path.parent, 0o700)
            _prune_old_files(self.path.parent, self.session_date)
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                while not self._stop.is_set() or not self._queue.empty():
                    try:
                        item = self._queue.get(timeout=0.5)
                    except Empty:
                        continue
                    if item is None:
                        self._queue.task_done()
                        break
                    fh.write(json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n")
                    self._queue.task_done()
                    # Drain queued bursts in one flush cycle cleanly
                    while not self._queue.empty():
                        try:
                            nxt = self._queue.get_nowait()
                        except Empty:
                            break
                        if nxt is None:
                            self._queue.task_done()
                            self._stop.set()
                            break
                        fh.write(json.dumps(nxt, separators=(",", ":"), allow_nan=False) + "\n")
                        self._queue.task_done()
                    fh.flush()
        except Exception as exc:  # noqa: BLE001 - background logger must never crash app
            self.dropped_frames += 1
            self._stop.set()
            _log.warning("StepUp tick tape writer stopped (%s): %s", self.path.name, exc)

    def flush_and_close(self, timeout_s: float = 1.0) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        try:
            self._queue.put_nowait(None)
        except Full:
            pass
        self._thread.join(timeout=timeout_s)
