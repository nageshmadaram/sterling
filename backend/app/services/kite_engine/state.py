"""Shared in-memory state for the Kite engine: per-user config, activity log and
scan status. Used by both the HTTP endpoints and the background auto-scan loop.
"""
from __future__ import annotations

import time
import logging
from threading import RLock
from datetime import date
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Set
import json
from math import isfinite
from pathlib import Path

from app.engines.analytics.correlation import CorrelationTracker
from app.engines.risk.circuit_breaker import CircuitBreakerConfig, DrawdownCircuitBreaker
from app.engines.sterling_kite_engine.schemas import ActivityEvent, EngineConfigModel
from app.services import db
from app.services.kite_engine import drawdown_witness
from app.services import trade_journal_adapters as _journal

log = logging.getLogger(__name__)
#: ``log`` is rebound below to the activity log, so module diagnostics use this name.
_logger = logging.getLogger(__name__)

_ACTIVITY_MAX = 2000

@dataclass
class _Status:
    scanning: bool = False
    last_scan_ms: int = 0
    next_scan_ms: int = 0
    signal_count: int = 0
    cancel_cooldown_ms: int = 0

_config: Dict[str, EngineConfigModel] = {}
_activity: Dict[str, Deque[ActivityEvent]] = {}
_status: Dict[str, _Status] = {}
_auto_open: Dict[str, Set[str]] = {}
_breakers: Dict[str, DrawdownCircuitBreaker] = {}
_correlation: Dict[str, CorrelationTracker] = {}
#: (uid, asset) -> timestamp of the last 1H bar fed, so a re-scan of the same
#: finalized bar does not append a duplicate close (a zero return) to the series.
_correlation_last_ts: Dict[tuple, int] = {}
_daily_pnl: Dict[str, tuple] = {}

def get_config(uid: str) -> EngineConfigModel:
    if uid not in _config:
        try:
            saved = db.get_config(f"kite_engine_config_{uid}")
            _config[uid] = EngineConfigModel.model_validate_json(saved) if saved else EngineConfigModel()
        except Exception:_config[uid] = EngineConfigModel()
        _config[uid] = _migrate_risk_infra(uid, _config[uid])
    return _config[uid]

#: One-time marker per user. Configs saved while ``wire_risk_infra`` still defaulted
#: to False carried that False forward on every later save, so production ran with
#: the drawdown breaker and correlation sizing off. The first load after this
#: release turns it back on once; an operator who turns it off afterwards is honoured.
_RISK_INFRA_MIGRATION_KEY = "kite_engine_risk_infra_migrated_{uid}"

def _migrate_risk_infra(uid: str, cfg: EngineConfigModel) -> EngineConfigModel:
    key = _RISK_INFRA_MIGRATION_KEY.format(uid=uid)
    try:
        if db.get_config(key):
            return cfg
    except Exception:
        return cfg
    if not cfg.wire_risk_infra:
        migrated = cfg.model_copy(update={"wire_risk_infra": True})
        try:
            db.set_config_strict(f"kite_engine_config_{uid}", migrated.model_dump_json())
        except Exception as exc:  # noqa: BLE001 - keep the stored value; retry next load
            _logger.error("SuperTrend %s: could not re-enable wire_risk_infra (%s); retrying on next load", uid, exc)
            return cfg
        _logger.warning("SuperTrend %s: stored config had wire_risk_infra=False; re-enabled the drawdown "
                    "breaker and correlation sizing (one-time migration)", uid)
        cfg = migrated
    try:
        db.set_config(key, str(int(time.time() * 1000)))
    except Exception:
        pass
    return cfg

def get_effective_config(uid: str) -> EngineConfigModel:
    from app.services.shared_risk import supertrend_config
    return supertrend_config(uid, get_config(uid))

def config_for_mutation(uid: str) -> tuple[EngineConfigModel, str]:
    """Read durable configuration for an authenticated authoring operation."""
    from fastapi import HTTPException

    try:
        raw = db.get_config_strict(f"kite_engine_config_{uid}")
        current = EngineConfigModel.model_validate_json(raw) if raw else EngineConfigModel()
    except Exception as exc:
        raise HTTPException(503, "Stored SuperTrend configuration unavailable; save refused") from exc
    return current, raw


def set_config(uid: str, cfg: EngineConfigModel, *,
               expected_raw: str | None = None) -> EngineConfigModel:
    """Persist engine configuration before publishing it in memory.

    Safety controls such as AUTO, engine enabled, daily-loss limits and stop mode
    must survive restart exactly as acknowledged to the operator. A failed write
    therefore leaves the previous in-memory configuration unchanged and raises.
    """
    previous = (get_config(uid) if expected_raw is None
                else EngineConfigModel.model_validate_json(expected_raw)
                if expected_raw else EngineConfigModel())
    changed_mode = (previous.horizon_mode, previous.signal_timeframe_minutes) != (cfg.horizon_mode, cfg.signal_timeframe_minutes)
    if changed_mode:
        from app.services.kite_engine.positions import open_positions
        if open_positions(uid):
            from fastapi import HTTPException
            raise HTTPException(409, 'Close existing SuperTrend positions before changing their signal mode or timeframe')
    key = f"kite_engine_config_{uid}"
    payload = cfg.model_dump_json()
    if expected_raw is None:
        db.set_config_strict(key, payload)
    else:
        from fastapi import HTTPException

        try:
            if not db.is_available():
                raise RuntimeError("database unavailable")
            with db.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
                if (row["value"] if row else "") != expected_raw:
                    raise HTTPException(409, "Configuration changed during save; reload and retry")
                conn.execute("INSERT OR REPLACE INTO system_config (key,value) VALUES (?,?)", (key, payload))
        except HTTPException:
            _config.pop(uid, None)
            raise
        except Exception as exc:
            raise HTTPException(503, "SuperTrend configuration could not be saved") from exc
    _config[uid] = cfg
    return cfg

def apply_production_preset(uid: str) -> EngineConfigModel:
    """Apply only disclosed preset fields; never reset the entire operator config.

    The preset is not an arming operation. Preserve tighter existing numerical
    limits, and reject a stale durable snapshot rather than overwrite it.
    """
    from fastapi import HTTPException
    from app.services.kite_engine.positions import open_positions

    current = get_config(uid)
    key = f"kite_engine_config_{uid}"
    raw = db.get_config_strict(key)
    persisted = EngineConfigModel.model_validate_json(raw) if raw else EngineConfigModel()
    if persisted.model_dump() != current.model_dump():
        _config.pop(uid, None)
        raise HTTPException(409, "Configuration changed; reload before applying preset")
    if current.auto_execute or open_positions(uid):
        raise HTTPException(409, "Disarm AUTO and close existing SuperTrend positions before applying preset")

    preset = EngineConfigModel.production()
    fields = ("trail_target", "exit_mode", "exit_aligned_trail", "price_stop_exit",
              "wire_risk_infra", "stop_mode", "risk_sizing", "allow_min_lot_over_risk")
    changes = {name: getattr(preset, name) for name in fields}
    for name in ("max_daily_loss_pct", "max_spread_pct", "time_stop_bars"):
        old, new = getattr(current, name), getattr(preset, name)
        changes[name] = min(old, new) if old is not None and old > 0 else new
    for name in ("risk_pct", "max_lots"):
        changes[name] = min(getattr(current, name), getattr(preset, name))
    for name in ("adx_min", "min_oi", "block_entry_minutes_before_close"):
        changes[name] = max(getattr(current, name) or 0, getattr(preset, name))
    updated = EngineConfigModel.model_validate({**current.model_dump(), **changes})

    # Compare the exact stored bytes under the SQLite writer lock. No cached
    # browser state or later in-process read may substitute for this check.
    with db.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        if (row["value"] if row else "") != raw:
            _config.pop(uid, None)
            raise HTTPException(409, "Configuration changed; reload before applying preset")
        conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
                     (key, updated.model_dump_json()))
    _config[uid] = updated
    return updated

def log(uid: str, kind: str, message: str) -> None:
    _activity.setdefault(uid,deque(maxlen=_ACTIVITY_MAX)).append(ActivityEvent(ts_ms=int(time.time()*1000),kind=kind,message=message))
    _journal.st_note_log(uid, kind, message)  # trade journal: a refusal logged while a signal is decided becomes a skip
    try:
        from app.services.kite_engine import entry_decisions as _decisions
        _decisions.note_log(uid, kind, message)  # board: why ALGO did/didn't take this signal
    except Exception:  # noqa: BLE001 - observation must never reach the trading path
        pass
def activity(uid: str, limit: int=200)->List[ActivityEvent]:
    buf=_activity.get(uid);return [] if not buf else list(buf)[-limit:]
def status(uid:str)->_Status:return _status.setdefault(uid,_Status())
def set_scanning(uid:str,scanning:bool)->None:status(uid).scanning=scanning
def mark_scan_done(uid:str,*,signal_count:int,next_in_s:float)->None:
    s=status(uid);now=int(time.time()*1000);s.scanning=False;s.last_scan_ms=now;s.next_scan_ms=now+int(next_in_s*1000);s.signal_count=signal_count

_COOLDOWN_S=60
def clear_cooldown(uid:str)->bool:
    s=status(uid);return bool(s.cancel_cooldown_ms and time.time()*1000<s.cancel_cooldown_ms)
def set_cooldown(uid:str)->None:status(uid).cancel_cooldown_ms=int(time.time()*1000+_COOLDOWN_S*1000)

def _load_auto_open(uid:str)->Set[str]:
    if uid not in _auto_open:
        try:
            raw=db.get_config(f"kite_engine_auto_open_{uid}");_auto_open[uid]=set(json.loads(raw)) if raw else set()
        except Exception:_auto_open[uid]=set()
    return _auto_open[uid]
def _persist_auto_open(uid:str)->None:
    try:db.set_config(f"kite_engine_auto_open_{uid}",json.dumps(sorted(_auto_open.get(uid,set()))))
    except Exception:pass
def is_auto_open(uid:str,underlying:str)->bool:return underlying in _load_auto_open(uid)
def mark_auto_open(uid:str,underlying:str)->None:_load_auto_open(uid).add(underlying);_persist_auto_open(uid)
def clear_auto_open(uid:str,underlying:str)->None:_load_auto_open(uid).discard(underlying);_persist_auto_open(uid)
def auto_open_underlyings(uid:str)->Set[str]:return set(_load_auto_open(uid))
def reconcile_auto_open(uid:str,broker_slots:Set[str])->Set[str]:
    reconciled=_load_auto_open(uid)&set(broker_slots);_auto_open[uid]=reconciled;_persist_auto_open(uid);return reconciled

#: Durable breaker record: the equity peak and last state. The state is a function
#: of the peak, so persisting the peak is what makes a HALT survive a restart; the
#: state and timestamps are kept for operators.
_BREAKER_KEY = "kite_engine_drawdown_{uid}"
_BREAKER_INITIALIZED_KEY = "kite_engine_breaker_initialized_{uid}"
_BREAKER_EXTERNAL_MARKER = "external-v1"
_BREAKER_LOCK = RLock()

class BreakerStorageError(RuntimeError):
    """The drawdown safety state could not be read or durably saved."""


def _breaker_witness_root(marker: str | None, *, require_existing: bool = False):
    """A successfully witnessed record must not fall back to legacy admission."""
    if marker not in (None, "1", _BREAKER_EXTERNAL_MARKER):
        raise ValueError("drawdown breaker initialization marker invalid")
    if require_existing and marker is None:
        raise ValueError("drawdown breaker initialization marker missing")
    root = drawdown_witness.configured_root()
    if marker == _BREAKER_EXTERNAL_MARKER and root is None:
        raise ValueError("required independent drawdown witness is not configured")
    return root


def _validate_permissive_breaker_state(peak: float, equity: float, saved_state: str) -> None:
    """A permissive record must agree with the drawdown at its saved equity.

    HALT and RESET are sticky operator latches, so recovered equity is valid
    for those states. Never infer clearance from recovery of a latched record.
    """
    if saved_state in {"clear", "warning"}:
        probe = DrawdownCircuitBreaker(CircuitBreakerConfig(), peak)
        if probe.update(equity).value != saved_state:
            raise ValueError("saved drawdown state contradicts recorded equity")


def _load_breaker(uid: str, portfolio_value: float, *,
                  require_existing: bool = False) -> tuple[DrawdownCircuitBreaker, str | None, str | None, Path | None]:
    # Only an ABSENT record may initialize a new peak. Corrupt or unreadable
    # records are not equivalent to no record: forgetting the prior HALT/peak
    # would allow additional live exposure after a restart.
    try:
        # get_config silently turns I/O failures into empty strings. That is
        # unsafe for a circuit breaker: a failed read could erase a HALT.
        # An absent row is first-ever only if the initialization marker is also absent.
        raw = db.get_config_strict(_BREAKER_KEY.format(uid=uid), default=None)
        marker = db.get_config_strict(_BREAKER_INITIALIZED_KEY.format(uid=uid), default=None)
        root = _breaker_witness_root(marker, require_existing=require_existing)
        if root is not None:
            drawdown_witness.verify(root, _BREAKER_KEY.format(uid=uid), raw)
        peak = portfolio_value
        saved_state = None
        if raw is None and (require_existing or marker is not None):
            raise ValueError("previously initialized persisted breaker is missing")
        if raw is not None:
            record = json.loads(raw)
            if not isinstance(record, dict):
                raise ValueError("saved drawdown record is not an object")
            saved = float(record["peak"])
            observed = float(record["equity"])
            saved_state = record["state"]
            if (not isfinite(saved) or saved <= 0
                    or not isfinite(observed) or observed <= 0
                    or saved < observed):
                raise ValueError("invalid saved drawdown equity or peak")
            if saved_state not in {"clear", "warning", "halt", "reset"}:
                raise ValueError("unknown saved drawdown state")
            _validate_permissive_breaker_state(saved, observed, saved_state)
            # Return the actual saved peak. update() must observe and persist a
            # new high; pre-promoting it here would hide the change.
            peak = saved
        brk = DrawdownCircuitBreaker(CircuitBreakerConfig(), peak)
        # A HALT/RESET is an operator-relevant event, not an ephemeral
        # in-process indicator. Recovery of equity alone must not silently
        # grant a fresh trading budget on restart; the verified admin reset
        # is the explicit release of this latch.
        if saved_state in {"halt", "reset"}:
            brk._manual_halt = True
        return brk, raw, marker, root
    except Exception as exc:  # noqa: BLE001 - refuse exposure if any state is unreadable
        raise BreakerStorageError("drawdown breaker record unreadable") from exc


def _compare_and_set_breaker(key: str, expected: str | None, payload: str,
                             expected_marker: str | None, expected_root: Path | None) -> None:
    """Reject stale writes under the same SQLite transaction as the update."""
    if not db.is_available():
        raise RuntimeError("drawdown breaker database unavailable")
    with db.connection() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0] != 2:
            raise RuntimeError("drawdown breaker full sync unavailable")
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        if (row["value"] if row is not None else None) != expected:
            raise ValueError("drawdown breaker changed during assessment")
        # Commit the record and its initialization witness in the same transaction.
        # Recheck the witness under the writer lock so a concurrent create/delete
        # cannot be mistaken for first-ever initialization.
        marker = _BREAKER_INITIALIZED_KEY.format(uid=key.removeprefix("kite_engine_drawdown_"))
        witness = conn.execute("SELECT value FROM system_config WHERE key=?", (marker,)).fetchone()
        previous_marker = witness["value"] if witness is not None else None
        if previous_marker != expected_marker:
            raise ValueError("drawdown breaker initialization marker changed during assessment")
        root = _breaker_witness_root(previous_marker)
        if root != expected_root:
            raise ValueError("drawdown witness configuration changed during assessment")
        if witness is not None and expected is None:
            raise ValueError("previously initialized persisted breaker is missing")
        conn.execute("INSERT OR REPLACE INTO system_config (key,value) VALUES (?,?)", (key, payload))
        marker_value = _BREAKER_EXTERNAL_MARKER if root is not None else "1"
        conn.execute("INSERT OR REPLACE INTO system_config (key,value) VALUES (?,?)", (marker, marker_value))
        # Advance the independent witness before the SQL transaction commits.
        # Any interrupted cross-store transition is a mismatch, not permission.
        if root is not None:
            drawdown_witness.advance(root, key, expected, payload)


def _persist_breaker(uid: str, brk: DrawdownCircuitBreaker,
                     portfolio_value: float, *, expected_raw: str | None,
                     expected_marker: str | None, expected_root: Path | None) -> str:
    payload = json.dumps({
        "peak": brk.peak, "state": brk.state.value, "equity": portfolio_value,
        "updated_ms": int(time.time() * 1000),
    })
    try:
        key = _BREAKER_KEY.format(uid=uid)
        _compare_and_set_breaker(key, expected_raw, payload, expected_marker, expected_root)
        # A successful write call is insufficient if the record is absent,
        # stale, or unreadable on immediate read-back. Do not admit exposure
        # until the exact durable safety state has been observed.
        if db.get_config_strict(key, default=None) != payload:
            raise ValueError("drawdown breaker write could not be verified")
        marker = db.get_config_strict(_BREAKER_INITIALIZED_KEY.format(uid=uid), default=None)
        root = _breaker_witness_root(marker, require_existing=True)
        required_marker = _BREAKER_EXTERNAL_MARKER if expected_root is not None else "1"
        if marker != required_marker or root != expected_root:
            raise ValueError("drawdown witness requirement could not be verified")
        if root is not None:
            drawdown_witness.verify(root, key, payload)
        return payload
    except Exception as exc:  # noqa: BLE001 - caller MUST block new entries
        raise BreakerStorageError("drawdown breaker persistence failed") from exc


def _halt_breaker_storage(uid: str, failure: str) -> None:
    """Persist a tenant-appropriate halt on any critical breaker storage fault.

    SAFE_MODE is stored independently of the trading DB, so a failed breaker
    write or uncertain admin reset cannot turn into new exposure on restart.
    """
    reason = f"drawdown safety storage unavailable: {failure}"
    try:
        from app.services.simulation.identity import is_sim_uid
        if not is_sim_uid(uid):
            from app.services.safe_mode import SafeModeService, SafeModeTrigger
            from app.services.safety_supervisor import safe_mode_path
            SafeModeService(safe_mode_path()).engage(
                trigger=SafeModeTrigger.STORAGE_UNAVAILABLE, reason=reason,
            )
    except Exception as safe_exc:  # noqa: BLE001
        _logger.critical("SuperTrend %s: file-backed SAFE_MODE failed: %s",
                         uid, safe_exc)
    try:
        from app.services.simulation.halt import engage_kill_switch
        engage_kill_switch(uid, reason)
    except Exception as halt_exc:  # noqa: BLE001
        _logger.critical("SuperTrend %s: durable halt also failed: %s",
                         uid, halt_exc)


def drawdown_multiplier(uid: str, portfolio_value: float) -> tuple:
    """Fail closed on invalid equity or loss of the durable safety state.

    Return a zero multiplier (never an apparently clear state) and attempt
    a durable tenant-aware kill switch. Do not change the protective exit path.
    """
    if not isfinite(portfolio_value) or portfolio_value <= 0:
        return 0.0, "equity_unavailable"
    with _BREAKER_LOCK:
        return _drawdown_multiplier_locked(uid, portfolio_value)


def _drawdown_multiplier_locked(uid: str, portfolio_value: float) -> tuple:
    try:
        brk = _breakers.get(uid)
        fresh = brk is None
        # Read the durable record at EACH new-entry assessment, even if the
        # in-process multiplier is unchanged. A cache hit must never mask a
        # subsequently corrupted/deleted peak or an unreadable trading DB.
        persisted, expected_raw, expected_marker, expected_root = _load_breaker(
            uid, portfolio_value, require_existing=not fresh)
        if fresh:
            brk = persisted
        else:
            # Preserve whichever peak and safety latch are more restrictive.
            # A concurrent worker must not lower an already observed peak.
            brk._peak = max(brk.peak, persisted.peak)
            brk._manual_halt = brk._manual_halt or persisted._manual_halt
        old_peak, old_state = brk.peak, brk.state
        old_manual_halt = brk._manual_halt
        st = brk.update(portfolio_value)
        # Once the 10% HALT or 15% RESET threshold is crossed, a subsequent
        # equity recovery is not a fresh authorization to trade. The reset
        # endpoint is the only supported operation that clears this latch.
        if st.value in {"halt", "reset"}:
            brk._manual_halt = True
        if (fresh or brk.peak != old_peak or st != old_state
                or brk._manual_halt != old_manual_halt
                or brk.peak != persisted.peak
                or (expected_raw is not None
                    and json.loads(expected_raw)["state"] != st.value)):
            _persist_breaker(uid, brk, portfolio_value, expected_raw=expected_raw,
                             expected_marker=expected_marker, expected_root=expected_root)
        else:
            # Even an unchanged assessment must not accept a stale snapshot
            # if another process has replaced or deleted the durable record.
            try:
                if db.get_config_strict(_BREAKER_KEY.format(uid=uid), default=None) != expected_raw:
                    raise ValueError("drawdown breaker changed during assessment")
                marker = db.get_config_strict(_BREAKER_INITIALIZED_KEY.format(uid=uid), default=None)
                root = _breaker_witness_root(marker, require_existing=True)
                if marker != expected_marker or root != expected_root:
                    raise ValueError("drawdown witness requirement changed during assessment")
                if root is not None:
                    if marker != _BREAKER_EXTERNAL_MARKER:
                        raise ValueError("independent witness adoption requires a fresh assessment")
                    drawdown_witness.verify(root, _BREAKER_KEY.format(uid=uid), expected_raw)
            except Exception as exc:
                raise BreakerStorageError("drawdown breaker read-back failed") from exc
        # Publish a freshly loaded breaker only after its initial durable write.
        if fresh:
            _breakers[uid] = brk
        return brk.size_multiplier(), st.value
    except BreakerStorageError as exc:
        _logger.critical("SuperTrend %s: %s; new entries blocked", uid, exc)
        _halt_breaker_storage(uid, str(exc))
        return 0.0, "storage_unavailable"

def drawdown_status(uid: str) -> dict:
    """Report an unreadable breaker as UNKNOWN, never as an empty/clear record."""
    cfg = CircuitBreakerConfig()
    thresholds = {"warn_dd": cfg.warn_dd, "halt_dd": cfg.halt_dd,
                  "reset_dd": cfg.reset_dd}
    try:
        raw = db.get_config_strict(_BREAKER_KEY.format(uid=uid), default=None)
        marker = db.get_config_strict(_BREAKER_INITIALIZED_KEY.format(uid=uid), default=None)
        root = _breaker_witness_root(marker, require_existing=uid in _breakers)
        if root is not None:
            drawdown_witness.verify(root, _BREAKER_KEY.format(uid=uid), raw)
        if raw is None:
            if uid in _breakers or marker is not None:
                raise ValueError("previously initialized persisted breaker is missing")
            return {**thresholds, "state": "uninitialized", "storage_ok": True}
        rec = json.loads(raw)
        if not isinstance(rec, dict) or rec.get("state") not in {
            "clear", "warning", "halt", "reset"
        }:
            raise ValueError("invalid saved breaker state")
        peak, equity = float(rec["peak"]), float(rec["equity"])
        if (not isfinite(peak) or not isfinite(equity)
                or equity <= 0 or peak < equity):
            raise ValueError("invalid saved breaker values")
        _validate_permissive_breaker_state(peak, equity, rec["state"])
        return {**rec, **thresholds, "storage_ok": True}
    except Exception as exc:  # noqa: BLE001 - fail honest in operator UI
        _logger.error("SuperTrend %s: breaker diagnostic unreadable: %s", uid, exc)
        return {**thresholds, "state": "unknown", "storage_ok": False,
                "error": "drawdown_storage_unavailable"}

def reset_drawdown_breaker(uid:str,equity:float)->dict:
    """Re-seed the peak at ``equity`` (an administrator decision, e.g. after a payout)."""
    if not (isfinite(equity) and equity>0):raise ValueError("equity must be a positive number")
    with _BREAKER_LOCK:
        return _reset_drawdown_breaker_locked(uid, equity)


def _reset_drawdown_breaker_locked(uid: str, equity: float) -> dict:
    brk=DrawdownCircuitBreaker(CircuitBreakerConfig(),equity);brk.update(equity)
    # A reset may already have changed the durable peak before its read-back
    # fails. Even when the HTTP endpoint returns an error, latch SAFE_MODE so
    # the unconfirmed reset cannot re-enable entries after restart.
    try:
        expected_raw = db.get_config_strict(_BREAKER_KEY.format(uid=uid), default=None)
        expected_marker = db.get_config_strict(_BREAKER_INITIALIZED_KEY.format(uid=uid), default=None)
        expected_root = _breaker_witness_root(expected_marker, require_existing=uid in _breakers)
        payload = _persist_breaker(uid, brk, equity, expected_raw=expected_raw,
                                   expected_marker=expected_marker, expected_root=expected_root)
        stored = db.get_config_strict(_BREAKER_KEY.format(uid=uid), default=None)
        if stored != payload:
            raise ValueError("saved breaker differs from the verified reset payload")
    except Exception as exc:  # noqa: BLE001
        _halt_breaker_storage(uid, f"admin breaker reset unverified: {exc}")
        raise BreakerStorageError("drawdown breaker reset could not be verified") from exc
    _breakers[uid]=brk
    cfg = CircuitBreakerConfig()
    return {**json.loads(payload), "warn_dd": cfg.warn_dd, "halt_dd": cfg.halt_dd,
            "reset_dd": cfg.reset_dd, "storage_ok": True}

def _ist_today_iso()->str:
    from datetime import datetime,timezone,timedelta
    return datetime.now(timezone(timedelta(hours=5,minutes=30))).date().isoformat()

def _load_daily_pnl(uid:str)->tuple|None:
    if uid not in _daily_pnl:
        try:
            raw=db.get_config(f"kite_engine_daily_pnl_{uid}")
            if raw:
                d=json.loads(raw);_daily_pnl[uid]=(str(d[0]),float(d[1]))
        except Exception:pass
    return _daily_pnl.get(uid)

def _persist_daily_pnl(uid:str)->None:
    cur=_daily_pnl.get(uid);db.set_config_strict(f"kite_engine_daily_pnl_{uid}",json.dumps([cur[0],cur[1]]) if cur else "")

def _increment_daily_pnl(uid: str, pnl: float, day: str) -> float:
    """Serialize each read/modify/write against the durable accumulator."""
    if not isinstance(uid, str) or not uid.strip():
        raise ValueError("realized P&L requires a user identity")
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError("invalid realized P&L trading day")
    if type(pnl) not in (int, float) or not isfinite(pnl):
        raise ValueError("invalid realized P&L increment")
    if not db.is_available():
        raise RuntimeError("realized P&L storage unavailable")
    key = f"kite_engine_daily_pnl_{uid}"
    with db.connection() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0] != 2:
            raise RuntimeError("realized P&L full sync unavailable")
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        prior = 0.0
        if row is not None and row[0] != "":
            stored = json.loads(row[0])
            if (not isinstance(stored, list) or len(stored) != 2
                    or not isinstance(stored[0], str)
                    or date.fromisoformat(stored[0]).isoformat() != stored[0]
                    or type(stored[1]) not in (int, float) or not isfinite(stored[1])):
                raise ValueError("invalid durable daily P&L")
            if stored[0] > day:
                raise ValueError("cannot overwrite a newer P&L trading day")
            if stored[0] == day:
                prior = float(stored[1])
        total = prior + float(pnl)
        if not isfinite(total):
            raise ValueError("realized P&L total overflow")
        conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
                     (key, json.dumps([day, total], allow_nan=False)))
    return total


def record_realized_pnl(uid:str,pnl:float,*,day_iso:str|None=None)->float:
    day = _ist_today_iso() if day_iso is None else day_iso
    try:
        total = _increment_daily_pnl(uid, pnl, day)
    except Exception as exc:
        _daily_pnl.pop(uid, None)
        try:
            from app.services.simulation.halt import engage_kill_switch
            engage_kill_switch(uid,f"Kite realized PnL persistence failed for {uid}: {exc}")
        except Exception:pass
        raise RuntimeError(f"daily PnL persistence failed: {exc}") from exc
    # Cache is only a display optimization, never the next writer's input.
    _daily_pnl.pop(uid, None)
    return total

def record_realized_pnl_once(
    uid: str,
    event_key: str,
    pnl: float,
    *,
    day_iso: str | None = None,
    source: str = "",
    account_id: str = "",
) -> bool:
    """Durably book one additive realized-PnL event exactly once.

    Gamma-Unwind cannot use the shared execution cost-basis ledger because that
    ledger intentionally pools one account/symbol inventory across strategies.
    This event ledger is additive only: the broker exit identity is the
    idempotency key, so a crash after booking but before position projection
    replays as a no-op instead of crediting/debiting the daily-loss cap twice.

    True means a new event was inserted. False means the identical event was
    already durable. Reusing an event key with a different day or PnL is a
    reconciliation conflict and fails closed.
    """
    key = str(event_key or "").strip()
    user = str(uid or "").strip()
    day = str(day_iso or _ist_today_iso()).strip()
    if not isinstance(account_id, str) or account_id != account_id.strip():
        raise ValueError("realized_pnl_account_invalid")
    if type(pnl) not in (int, float):
        raise ValueError("realized_pnl_nonfinite")
    value = float(pnl)
    if not user:
        raise ValueError("realized_pnl_uid_required")
    if not key:
        raise ValueError("realized_pnl_event_key_required")
    if len(key) > 240:
        raise ValueError("realized_pnl_event_key_too_long")
    try:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError as exc:
        raise ValueError("realized_pnl_day_invalid") from exc
    if not isfinite(value):
        raise ValueError("realized_pnl_nonfinite")
    if not db.is_available():
        raise RuntimeError("realized_pnl_event_ledger_unavailable")

    try:
        with db.connection() as conn:
            conn.execute("PRAGMA synchronous=FULL")
            if conn.execute("PRAGMA synchronous").fetchone()[0] != 2:
                raise RuntimeError("realized_pnl_event_full_sync_unavailable")
            conn.execute("BEGIN IMMEDIATE")
            if key.startswith("gamma-unwind:"):
                # The signed ledger's broker-order identity is account-wide,
                # not user-specific. Check under the same writer lock as the
                # additive insert, even for an idempotent gross-event replay.
                pieces = key.split(":")
                if len(pieces) != 3 or not pieces[1] or not pieces[2]:
                    raise ValueError("gamma_exit_event_identity_invalid")
                _, event_account, order_id = pieces
                if account_id and account_id != event_account:
                    raise ValueError("realized_pnl_event_account_conflict")
                prefix = f"broker-fees:{event_account}:{order_id}:"
                if conn.execute("""SELECT 1 FROM kite_realized_pnl_events
                    WHERE uid<>? AND (event_key=? OR substr(event_key,1,?)=?) LIMIT 1""",
                    (user,key,len(prefix),prefix)).fetchone():
                    raise ValueError("gamma_exit_event_owner_conflict")
                # A durable canonical order link, when available, must name
                # this Gamma owner and a SELL, never another strategy's exit.
                intents = conn.execute("""SELECT uid,strategy_id,side FROM kite_order_intents
                    WHERE account_id=? AND order_id=? LIMIT 2""",
                    (event_account,order_id)).fetchall()
                if intents and (len(intents)!=1 or
                        (intents[0]["uid"],intents[0]["strategy_id"],intents[0]["side"])
                        !=(user,"gamma_move","SELL")):
                    raise ValueError("gamma_exit_event_order_conflict")
                if conn.execute("""SELECT 1 FROM kite_execution_increments
                    WHERE account_id=? AND order_id=? LIMIT 1""",
                    (event_account, order_id)).fetchone():
                    raise ValueError("fee_accounting_path_overlap")
            row = conn.execute(
                "SELECT day_iso, pnl, source, account_id FROM kite_realized_pnl_events "
                "WHERE uid=? AND event_key=?",
                (user, key),
            ).fetchone()
            if row is not None:
                prior_day = str(row["day_iso"])
                prior_pnl = float(row["pnl"])
                prior_account = row["account_id"]
                if (prior_account and account_id and prior_account != account_id):
                    raise RuntimeError("realized_pnl_event_account_conflict")
                # Do not backfill an unattributed historical event on replay.
                if prior_day == day and abs(prior_pnl - value) <= 1e-9:
                    return False
                raise RuntimeError(
                    "realized_pnl_event_conflict:"
                    f"{key}:existing={prior_day}/{prior_pnl}:new={day}/{value}"
                )
            conn.execute(
                "INSERT INTO kite_realized_pnl_events "
                "(uid,event_key,day_iso,pnl,source,created_ms,account_id) VALUES (?,?,?,?,?,?,?)",
                (user, key, day, value, str(source or ""), int(time.time() * 1000), account_id),
            )
        return True
    except Exception as exc:
        try:
            from app.services.simulation.halt import engage_kill_switch
            engage_kill_switch(user, f"Realized PnL event persistence failed for {user}: {exc}")
        except Exception as halt_exc:
            log.critical("Realized PnL failure could not halt %s: %s", user, halt_exc)
        raise


def _event_realized(uid: str, day: str) -> float:
    """Realized PnL from idempotent additive events for one IST trading day."""
    if not db.is_available():
        return 0.0
    with db.connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(pnl),0) AS total "
            "FROM kite_realized_pnl_events WHERE uid=? AND day_iso=?",
            (str(uid), str(day)),
        ).fetchone()
    return float(row["total"] if row is not None else 0.0)


def _ledger_realized(uid:str,day:str)->float:
    """Realized PnL for LIVE broker fills, summed from the signed execution ledger.

    Two accumulators is not duplication: simulated exits never produce a broker
    fill, so paper PnL can only live in ``_daily_pnl``, while a live exit is only
    real once the broker says so and therefore only ever settles in the ledger.
    Whichever booked an exit, it is counted once.

    Deliberately NOT wrapped in a bare except: this feeds the INR daily-loss
    breaker, and a read error that silently returns 0 is a breaker that fails
    OPEN. No database at all is the one benign case — nothing can trade live
    without one, because the order journal refuses to reserve an intent.
    """
    if not db.is_available():
        return 0.0
    from app.services.kite_engine import fill_ledger
    return fill_ledger.realized_pnl(uid,day_iso=day)

def daily_realized_pnl(uid:str,*,day_iso:str|None=None)->float:
    day=day_iso or _ist_today_iso();cur=_load_daily_pnl(uid)
    paper=cur[1] if cur and cur[0]==day else 0.0
    return paper+_event_realized(uid,day)+_ledger_realized(uid,day)

def _realized_pnl_snapshot(uid: str, day: str) -> tuple:
    """Read all three durable sources at one SQLite snapshot."""
    if not db.is_available():
        raise RuntimeError("realized P&L storage unavailable")
    with db.connection() as conn:
        conn.execute("BEGIN")
        row = conn.execute("SELECT value FROM system_config WHERE key=?",
                           (f"kite_engine_daily_pnl_{uid}",)).fetchone()
        raw = row[0] if row is not None else ""
        totals = []
        for sql in (
            "SELECT SUM(pnl), COUNT(*), COUNT(CASE WHEN typeof(pnl) IN ('integer','real') THEN 1 END) "
            "FROM kite_realized_pnl_events WHERE uid=? AND day_iso=?",
            "SELECT SUM(realized_delta), COUNT(*), COUNT(CASE WHEN typeof(realized_delta) IN ('integer','real') THEN 1 END) "
            "FROM kite_execution_increments WHERE uid=? AND day_iso=?",
        ):
            value, count, numeric_count = conn.execute(sql, (uid, day)).fetchone()
            if count != numeric_count or (count and (value is None or not isfinite(value))):
                raise ValueError("Invalid realized P&L ledger evidence")
            totals.append(value if count else 0.0)
    return raw, totals[0], totals[1]


def daily_realized_pnl_strict(uid:str,*,day_iso:str|None=None)->float:
    """Read durable user-level realized P&L at one consistent snapshot."""
    day = _ist_today_iso() if day_iso is None else day_iso
    if not isinstance(uid, str) or not uid.strip():
        raise ValueError("Invalid realized P&L user identity")
    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid realized P&L trading day")
    raw, event, ledger = _realized_pnl_snapshot(uid, day)
    paper = 0.0
    if raw != "":
        d = json.loads(raw)
        if (not isinstance(d, list) or len(d) != 2
                or not isinstance(d[0], str) or type(d[1]) not in (int, float)):
            raise ValueError("Invalid durable daily P&L")
        if date.fromisoformat(d[0]).isoformat() != d[0] or not isfinite(d[1]):
            raise ValueError("Invalid durable daily P&L")
        if d[0] == day:
            paper = float(d[1])
    if any(type(v) not in (int, float) or not isfinite(v) for v in (event, ledger)):
        raise ValueError("Invalid realized P&L evidence")
    total = paper + event + ledger
    if not isfinite(total):
        raise ValueError("Realized P&L overflow")
    return total

def feed_correlation(uid:str,asset:str,close:float,*,bar_ts_ms:int|None=None)->None:
    """Append one FINALIZED 1H close. With ``bar_ts_ms`` a bar already fed (or an
    older one) is ignored."""
    if close<=0:return
    if bar_ts_ms is not None:
        k=(uid,asset);last=_correlation_last_ts.get(k)
        if last is not None and int(bar_ts_ms)<=last:return
        _correlation_last_ts[k]=int(bar_ts_ms)
    trk=_correlation.get(uid)
    if trk is None:trk=CorrelationTracker(assets=[]);_correlation[uid]=trk
    trk.update(asset,float(close))
def correlation_penalty(uid:str,new_asset:str,open_assets:list)->float:
    trk=_correlation.get(uid)
    if trk is None or not open_assets:return 1.0
    try:return float(trk.portfolio_correlation_penalty(new_asset,list(open_assets)))
    except Exception:return 1.0

#: How long a signal stays on the board once it has ended. The scanner's own retention
#: (``scanner._SIGNAL_RETENTION_MS``) is this value; the persisted board must age out on
#: the same clock or a row the scan has stopped emitting would live in the cache forever.
SIGNAL_RETENTION_MS = 15 * 24 * 60 * 60 * 1000


def _row_ts(row) -> int:
    try:
        return int(row.get("timestamp_ms") or 0)
    except (AttributeError, TypeError, ValueError):
        return 0


def _row_group(row: dict) -> tuple:
    return (row.get("source") or "spot", row.get("underlying"))


def _row_key(row: dict) -> tuple:
    # Direction and option type are part of the identity: a CE and a PE derivatives
    # parent that fire on the same bar are two rows, and (underlying, timestamp) alone
    # let the second overwrite the first.
    return (*_row_group(row), row.get("direction"), row.get("option_type"), row.get("timestamp_ms"))


_signal_cache_version: Dict[str, int] = {}
def signal_cache_version(uid:str)->int:
    """Bumped on every save. The board poll uses it to skip re-reading (and re-parsing)
    the whole persisted blob when nothing has been written since it last looked."""
    return _signal_cache_version.get(uid,0)


def save_signal_cache(uid:str,rows:list,generated_ms:int,*,replace:bool=False)->None:
    """Persist the board, merged with what is already stored.

    ``replace=True`` commits the scanner's complete projection, including pending
    and failed groups. Successful empty groups must not be resurrected by merging.
    That authoritative write is strict: failure cannot be acknowledged as saved.

    The merge exists so a mid-scan flush (which only knows the instruments it has
    reached) or an instrument whose candle fetch failed does not blank the rows it
    could not refresh. It must not become a graveyard, though:

    * an underlying the incoming rows cover is authoritative for its (source,
      underlying) group — a row the scan no longer emits has been superseded, and
      keeping it left a stale ``is_active`` entry on the board indefinitely;
    * anything older than the board's own retention is dropped.
    """
    try:
        existing = None if replace else load_signal_cache(uid)
        incoming_groups = {_row_group(r) for r in rows if r.get("underlying")}
        merged_by_key = {}
        if existing and existing[0]:
            for r in existing[0]:
                if _row_group(r) in incoming_groups:
                    continue
                k = _row_key(r)
                if k[1] and k[4]:
                    merged_by_key[k] = r
        for r in rows:
            k = _row_key(r)
            if k[1] and k[4]:
                merged_by_key[k] = r
            else:
                merged_by_key[(r.get("underlying") or str(len(merged_by_key)), generated_ms)] = r
        merged_rows = sorted(merged_by_key.values(), key=lambda x: x.get("timestamp_ms", 0))
        persist = db.set_config_strict if replace else db.set_config
        persist(f"kite_engine_signals_{uid}", json.dumps({"rows": merged_rows, "generated_ms": generated_ms}))
        _signal_cache_version[uid]=_signal_cache_version.get(uid,0)+1
    except Exception:
        if replace:
            raise
def load_signal_cache(uid:str):
    raw=db.get_config(f"kite_engine_signals_{uid}")
    if not raw:return None
    try:
        data=json.loads(raw);rows=data["rows"];gen=data["generated_ms"]
    except Exception:return None
    # Boards written before pruning existed may hold rows the scan stopped emitting
    # long ago. They must not be hydrated back as live signals.
    cutoff=int(time.time()*1000)-SIGNAL_RETENTION_MS
    from app.core.mode_execution import timeframe_minutes
    if "|view:" in uid:
        # A view-only preview slot holds another mode's rows at that mode's default timeframe.
        mode = uid.split("|view:", 1)[1]
        tf = timeframe_minutes(mode, None)
    else:
        cfg = get_config(uid)
        mode = cfg.horizon_mode
        tf = timeframe_minutes(cfg.horizon_mode, cfg.signal_timeframe_minutes)
    return [r for r in rows if (_row_ts(r)<=0 or _row_ts(r)>=cutoff)
            and r.get('horizon_mode', 'swing') == mode
            and r.get('signal_timeframe_minutes', 60) == tf],gen

def reset(uid:str="")->None:
    if uid:
        _config.pop(uid,None);_activity.pop(uid,None);_status.pop(uid,None);_auto_open.pop(uid,None);_breakers.pop(uid,None);_correlation.pop(uid,None);[_correlation_last_ts.pop(k,None) for k in [k for k in _correlation_last_ts if k[0]==uid]];_daily_pnl.pop(uid,None)
        # Cache/test reset must NOT erase the durable peak or an existing HALT.
        # Only reset_drawdown_breaker (the separately audited admin operation)
        # can intentionally re-seed the stored peak.
        try:db.set_config(f"kite_engine_daily_pnl_{uid}","")
        except Exception:pass
    else:
        _config.clear();_activity.clear();_status.clear();_auto_open.clear();_breakers.clear();_correlation.clear();_correlation_last_ts.clear();_daily_pnl.clear()
