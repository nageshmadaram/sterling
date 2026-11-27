"""One switch that means "take no new risk", and that survives a restart.

Sterling already fails closed in many individual places. What it lacked was a
single durable state an operator can read and set without understanding any of
them — and, more importantly, one that a process restart cannot clear. A safety
condition that evaporates when the service is restarted is worse than none,
because restarting is the first thing anyone does when something looks wrong.

The distinction that matters is between opening risk and managing it. SAFE_MODE
blocks new entries and blocks nothing else: reconciliation, protection repair,
hedge repair, position reduction, exit and evidence capture all continue. A
system that refused to close a position because it was in safe mode would have
turned a safety feature into a way to lose money.

Leaving SAFE_MODE is deliberately manual. Automatic recovery would clear the
state the moment a transient check passed, which is exactly when a human should
be looking at it.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

__all__ = [
    "NORMAL",
    "SAFE_MODE",
    "SafeModeTrigger",
    "SafeModeError",
    "SafeModeState",
    "SafeModeService",
]

NORMAL = "NORMAL"
SAFE_MODE = "SAFE_MODE"


class SafeModeTrigger:
    """Conditions that force safe mode. Each names a specific uncertainty."""

    SAFETY_STATE_UNAVAILABLE = "SAFETY_STATE_UNAVAILABLE"
    UNKNOWN_BROKER_EXPOSURE = "UNKNOWN_BROKER_EXPOSURE"
    POSITION_MISMATCH = "POSITION_MISMATCH"
    RECONCILIATION_FAILURE = "RECONCILIATION_FAILURE"
    PROTECTION_MISSING = "PROTECTION_MISSING"
    PROTECTION_FAILURE = "PROTECTION_FAILURE"
    EVIDENCE_WRITER_FAILURE = "EVIDENCE_WRITER_FAILURE"
    MARKET_DATA_INTEGRITY = "MARKET_DATA_INTEGRITY"
    RUNTIME_IDENTITY_MISMATCH = "RUNTIME_IDENTITY_MISMATCH"
    UNRESOLVED_ORDER = "UNRESOLVED_ORDER"
    EXECUTION_DISCREPANCY = "EXECUTION_DISCREPANCY"
    #: The durable trading database could not be opened or written (disk I/O).
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"
    OPERATOR = "OPERATOR"

    ALL = frozenset({
        SAFETY_STATE_UNAVAILABLE, STORAGE_UNAVAILABLE,
        UNKNOWN_BROKER_EXPOSURE, POSITION_MISMATCH, RECONCILIATION_FAILURE,
        PROTECTION_MISSING, PROTECTION_FAILURE, EVIDENCE_WRITER_FAILURE,
        MARKET_DATA_INTEGRITY, RUNTIME_IDENTITY_MISMATCH, UNRESOLVED_ORDER,
        EXECUTION_DISCREPANCY, OPERATOR,
    })

    #: Only an operator may clear these; they indicate capital is at stake and
    #: someone has to look. OPERATOR-triggered safe mode is the exception: a
    #: person turned it on, so a person turning it off needs no investigation.
    REQUIRES_INVESTIGATION = ALL - {OPERATOR}


class SafeModeError(RuntimeError):
    """Refusing to leave safe mode, or to record an unknown trigger."""


@dataclass(frozen=True)
class SafeModeState:
    """The persisted state. Plain enough for a person to read the file."""

    state: str
    triggers: tuple[str, ...]
    reason: str
    entered_at: Optional[str]
    updated_at: str
    runtime_sha: str

    @property
    def active(self) -> bool:
        return self.state == SAFE_MODE

    @property
    def may_open_new_exposure(self) -> bool:
        return not self.active

    @property
    def may_manage_existing_exposure(self) -> bool:
        # Always. Exiting, hedging and reconciling must never be blocked.
        return True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _storage_health_blocker() -> str:
    """An unreadable storage-health authority is not proof of recovery."""
    try:
        from app.services import db

        fault = db.storage_fault()
        if not isinstance(fault, dict):
            return "trading database health returned an invalid result"
        if fault:
            return f"trading database unavailable: {fault.get('error', '')}"
        # A process with an empty local fault dictionary may still share a
        # database with a different process whose durable halt write failed.
        from app.services import storage_fault_witness
        return storage_fault_witness.blocker()
    except Exception as exc:  # noqa: BLE001 - fail closed on unknown health
        return f"trading database health unreadable ({type(exc).__name__})"


def _require_storage_health() -> None:
    reason = _storage_health_blocker()
    if reason:
        raise SafeModeError(f"refusing NORMAL while {reason}")


def _with_storage_fault(state: SafeModeState) -> SafeModeState:
    """A live or unknown storage fault blocks new risk, not protective actions."""
    reason = _storage_health_blocker()
    if not reason or SafeModeTrigger.STORAGE_UNAVAILABLE in state.triggers:
        return state
    return SafeModeState(
        state=SAFE_MODE,
        triggers=tuple(sorted(set(state.triggers) | {SafeModeTrigger.STORAGE_UNAVAILABLE})),
        reason=state.reason if state.active else reason,
        entered_at=state.entered_at if state.active else None,
        updated_at=datetime.now(timezone.utc).isoformat(),
        runtime_sha=state.runtime_sha,
    )


class SafeModeService:
    """Reads and writes the safe-mode file. Deliberately boring and synchronous.

    The state lives in one small JSON file rather than a database, so an operator
    can read it with ``cat`` when the application will not start — which is
    precisely when they most need to know whether trading is blocked.
    """

    def __init__(self, path: Path | str, *, runtime_sha: str = "") -> None:
        self._path = Path(path)
        self._runtime_sha = runtime_sha

    @property
    def path(self) -> Path:
        return self._path

    def file_revision(self) -> str | None:
        """Opaque identity of the observed file; absence is distinct from read error."""
        try:
            return hashlib.sha256(self._path.read_bytes()).hexdigest()
        except FileNotFoundError:
            return "missing"
        except OSError:
            return None

    def read_with_revision(self) -> tuple[SafeModeState, str | None]:
        """Do not issue a review token for a state that changed during observation."""
        before = self.file_revision()
        state = self.read()
        after = self.file_revision()
        return state, before if before is not None and before == after else None

    def _require_revision(self, expected_revision: str | None) -> None:
        if expected_revision is not None and self.file_revision() != expected_revision:
            raise SafeModeError("safety state changed; refresh and review before resuming")

    def read(self) -> SafeModeState:
        """Current state. A missing or unreadable file is NOT treated as NORMAL.

        An unreadable safety file is itself an unknown, and the safe answer to an
        unknown is to block new risk. The only thing that reads as NORMAL is a
        file that says NORMAL.
        """
        if not self._path.exists():
            # A missing file is the loudest unknown of all: nobody can say whether
            # this is a machine that has never been initialised or one whose safety
            # state was deleted while capital was at risk. Both get the same answer.
            return self._unavailable(
                "safety state missing; refusing to assume NORMAL"
            )
        try:
            blob = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            return self._unavailable(
                f"safe-mode file unreadable ({type(exc).__name__}); refusing to assume NORMAL"
            )

        if not isinstance(blob, dict):
            return self._unavailable("safe-mode file must contain a JSON object")

        state = blob.get("state")
        triggers = blob.get("triggers", [])
        if (not isinstance(triggers, list)
                or any(not isinstance(t, str) or t not in SafeModeTrigger.ALL
                       for t in triggers)):
            return self._unavailable("safe-mode triggers are invalid")
        if state == NORMAL and triggers:
            return self._unavailable("NORMAL conflicts with recorded safety triggers")
        for key in ("reason", "updated_at", "runtime_sha"):
            if key in blob and not isinstance(blob[key], str):
                return self._unavailable(f"safe-mode metadata {key} is invalid")
        if blob.get("entered_at") is not None and not isinstance(blob["entered_at"], str):
            return self._unavailable("safe-mode entered_at is invalid")

        if state not in (NORMAL, SAFE_MODE):
            return SafeModeState(
                state=SAFE_MODE,
                triggers=(SafeModeTrigger.SAFETY_STATE_UNAVAILABLE,),
                reason=f"unrecognised state {state!r}; refusing to assume NORMAL",
                entered_at=blob.get("entered_at"),
                updated_at=datetime.now(timezone.utc).isoformat(),
                runtime_sha=self._runtime_sha,
            )

        return _with_storage_fault(SafeModeState(
            state=state,
            triggers=tuple(triggers),
            reason=blob.get("reason", ""),
            entered_at=blob.get("entered_at"),
            updated_at=blob.get("updated_at", ""),
            runtime_sha=blob.get("runtime_sha", ""),
        ))

    def _unavailable(self, reason: str) -> SafeModeState:
        """The state to report when the durable state cannot be read at all."""
        return SafeModeState(
            state=SAFE_MODE,
            triggers=(SafeModeTrigger.SAFETY_STATE_UNAVAILABLE,),
            reason=reason,
            entered_at=None,
            updated_at=datetime.now(timezone.utc).isoformat(),
            runtime_sha=self._runtime_sha,
        )

    def initialise(self, *, operator_ack: bool = False, note: str = "",
                   expected_revision: str | None = None) -> SafeModeState:
        """Create a NORMAL state on a machine that has never had one.

        This is the only way a missing file becomes NORMAL, and it is deliberately
        an explicit act rather than a side effect of reading. ``operator_ack`` is
        required because on a machine that once traded, an absent file is a deleted
        file, and only a person can tell those two cases apart.
        """
        with self._transition_lock():
            self._require_revision(expected_revision)
            if self._path.exists():
                return self.read()
            if not operator_ack:
                raise SafeModeError(
                    "refusing to initialise safety state without an explicit operator "
                    "acknowledgement: a missing file may be a deleted file"
                )
            _require_storage_health()
            now = datetime.now(timezone.utc).isoformat()
            state = SafeModeState(
                state=NORMAL, triggers=(), reason=note or "initialised by operator",
                entered_at=None, updated_at=now, runtime_sha=self._runtime_sha,
            )
            self._write(state)
            return state

    @contextmanager
    def _transition_lock(self):
        """Serialize cooperating writers, including separate CLI/backend processes."""
        import fcntl

        self._path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self._path.with_name(self._path.name + ".lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _write(self, state: SafeModeState) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        blob = json.dumps(state.as_dict(), indent=1, sort_keys=True)
        fd, staging = tempfile.mkstemp(prefix=self._path.name + ".", suffix=".staging",
                                       dir=self._path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(blob)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(staging, self._path)
            # Persist the rename itself, not merely the contents of the inode.
            dir_fd = os.open(self._path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        finally:
            try:
                os.unlink(staging)
            except FileNotFoundError:
                pass

    def engage(self, *, trigger: str, reason: str = "") -> SafeModeState:
        """Enter safe mode, or add a trigger to an existing one.

        Engaging twice does not reset ``entered_at``: how long Sterling has been
        blocked is information an operator needs, and a second trigger must not
        erase it.
        """
        if trigger not in SafeModeTrigger.ALL:
            raise SafeModeError(f"unknown safe-mode trigger {trigger!r}")

        with self._transition_lock():
            now = datetime.now(timezone.utc).isoformat()
            current = self.read()

            # SAFETY_STATE_UNAVAILABLE is a verdict about the read, not a condition of
            # the system. This write is about to make the state readable, so carrying
            # it forward would leave every engaged state permanently claiming its own
            # file could not be read.
            inherited = set(current.triggers) - {SafeModeTrigger.SAFETY_STATE_UNAVAILABLE}
            triggers = tuple(sorted(inherited | {trigger}))
            was_engaged = current.active and current.entered_at is not None

            state = SafeModeState(
                state=SAFE_MODE, triggers=triggers,
                reason=reason or (current.reason if was_engaged else "") or trigger,
                entered_at=current.entered_at if was_engaged else now,
                updated_at=now, runtime_sha=self._runtime_sha,
            )
            self._write(state)
        if not was_engaged or trigger not in inherited:
            try:  # a new SAFE_MODE or a new trigger; repeats are silent
                from app.services.notifications import system_alerts

                system_alerts.safe_mode_engaged(
                    triggers=triggers, reason=state.reason,
                    entered_at=state.entered_at or "",
                )
            except Exception:  # noqa: BLE001
                pass
        return state

    def release(self, *, operator_ack: bool = False, note: str = "",
                expected_revision: str | None = None) -> SafeModeState:
        """Leave safe mode. Refuses while an investigated trigger stands.

        ``operator_ack`` is the explicit statement that a human looked at the
        condition and resolved it. Without it this refuses, so that safe mode
        cannot be cleared by a script that simply wants to trade.
        """
        with self._transition_lock():
            self._require_revision(expected_revision)
            current = self.read()
            if not current.active:
                return current

            blocking = set(current.triggers) & SafeModeTrigger.REQUIRES_INVESTIGATION
            if blocking and not operator_ack:
                raise SafeModeError(
                    "refusing to leave SAFE_MODE while "
                    f"{', '.join(sorted(blocking))} stands; resolve the condition and "
                    "acknowledge explicitly with a reviewed safety revision"
                )

            # Acknowledgement does not override an active/unknown storage fault.
            # Otherwise a durable NORMAL could outlive the in-process overlay.
            _require_storage_health()
            now = datetime.now(timezone.utc).isoformat()
            state = SafeModeState(
                state=NORMAL, triggers=(), reason=note or "released by operator",
                entered_at=None, updated_at=now, runtime_sha=self._runtime_sha,
            )
            self._write(state)
        try:
            from app.services.notifications import system_alerts

            system_alerts.safe_mode_released(note=state.reason)
        except Exception:  # noqa: BLE001
            pass
        return state

    def may_open_new_exposure(self) -> bool:
        return self.read().may_open_new_exposure
