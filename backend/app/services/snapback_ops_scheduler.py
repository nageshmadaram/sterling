"""Operations scheduler for the frozen Snapback prospective runtime.

Two duties, one background task:

    poll_health()  every minute: server-truth health -> operational alerts.
    run_due()      once per trading session after 15:40 IST:
                   SQLite online backup -> checksum verification ->
                   daily evidence report -> health -> alerts.

A session is marked complete only after both the backup verified and the report
generated. A failed or missing state file means rerun, never skip: the backup and
report are idempotent, a silently skipped session is not recoverable.

This module contains no strategy or execution logic and never places orders.
"""

from __future__ import annotations

import asyncio
import fcntl
import shutil
import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, List, Optional

log = logging.getLogger(__name__)

_IST = timezone(timedelta(hours=5, minutes=30))

# Market closes at 15:30 IST; the EOD phase runs to 15:30. Operations start after.
POST_MARKET_START = time(15, 40)

_POLL_INTERVAL_SECONDS = 60
_BACKUP_RETRY_SECONDS = 3600
_BACKUP_RESERVE_BYTES = 512 * 1024**2

_task: Optional[asyncio.Task] = None


@dataclass
class OpsCycleResult:
    status: str
    session_date: Optional[str] = None
    backup_ok: Optional[bool] = None
    report_ok: Optional[bool] = None
    alert_sent: int = 0
    alert_suppressed: int = 0
    alert_failed: int = 0
    errors: List[str] = field(default_factory=list)


def _default_path(env_key: str, fallback: str) -> Path:
    override = (os.environ.get(env_key) or "").strip()
    if override:
        return Path(override)
    if (os.environ.get("STERLING_STATE_ROOT") or "").strip():
        from app.core.state_paths import state_root, source_root
        persistent = {
            "STERLING_OBSERVATIONS_DB_PATH": "data/snapback_observations.db",
            "STERLING_SNAPBACK_BACKUP_ROOT": "data/backups/snapback",
            "STERLING_FORWARD_REPORT_ROOT": "data/artifacts/snapback_forward",
            "STERLING_POST_MARKET_STATE_PATH": "data/snapback/post_market_ops_state.json",
        }
        if env_key in persistent:
            return state_root() / persistent[env_key]
        if env_key == "STERLING_FREEZE_RECORD_PATH":
            return source_root() / fallback
    return Path(fallback)


class SnapbackOpsScheduler:
    def __init__(
        self,
        *,
        source_db: Optional[Path] = None,
        backup_root: Optional[Path] = None,
        freeze_record: Optional[Path] = None,
        report_root: Optional[Path] = None,
        state_path: Optional[Path] = None,
        backup_fn: Optional[Callable[..., Any]] = None,
        verify_backup_fn: Optional[Callable[..., bool]] = None,
        augment_backup_fn: Optional[Callable[..., Any]] = None,
        report_fn: Optional[Callable[..., Any]] = None,
        health_fn: Optional[Callable[[], dict]] = None,
        dispatcher: Any = None,
        is_trading_day_fn: Optional[Callable[[date], bool]] = None,
        session_evidence_complete_fn: Optional[Callable[[date], bool]] = None,
        finalize_session_fn: Optional[Callable[[date], bool]] = None,
    ) -> None:
        from app.services import snapback_backup
        from app.services.snapback_alerts import AlertDispatcher, LoggingAlertSink
        from app.services.snapback_alert_telegram import CompositeAlertSink, TelegramAlertSink
        from app.services.snapback_alerts import OutboxAlertSink

        self.source_db = Path(
            source_db
            or _default_path("STERLING_OBSERVATIONS_DB_PATH", "snapback_observations.db")
        )
        self.backup_root = Path(
            backup_root
            or _default_path(
                "STERLING_SNAPBACK_BACKUP_ROOT",
                str(Path.home() / "Sterling" / "backups" / "snapback"),
            )
        )
        self.freeze_record = Path(
            freeze_record
            or _default_path(
                "STERLING_FREEZE_RECORD_PATH",
                "docs/strategy/snapback/PROSPECTIVE_FREEZE_RECORD.md",
            )
        )
        self.report_root = Path(
            report_root
            or _default_path("STERLING_FORWARD_REPORT_ROOT", "artifacts/snapback_forward")
        )
        self.state_path = Path(
            state_path
            or _default_path(
                "STERLING_POST_MARKET_STATE_PATH",
                "data/snapback/post_market_ops_state.json",
            )
        )

        self.backup_fn = backup_fn or snapback_backup.create_backup
        self.verify_backup_fn = verify_backup_fn or snapback_backup.verify_backup
        self.augment_backup_fn = augment_backup_fn
        self.report_fn = report_fn or self._default_report_fn
        self.health_fn = health_fn or self._default_health_fn
        # Logging always; Telegram additionally when a target is configured.
        # Logging is immediate; delivery is durable. The Telegram transport is driven
        # by the outbox worker, which records what actually happened.
        self.dispatcher = dispatcher or AlertDispatcher(
            sink=CompositeAlertSink(LoggingAlertSink(), OutboxAlertSink())
        )
        self.is_trading_day_fn = is_trading_day_fn or self._default_trading_day_fn
        self.session_evidence_complete_fn = (
            session_evidence_complete_fn or self._default_session_evidence_complete
        )
        self.finalize_session_fn = finalize_session_fn or self._default_finalize_session

        self._last_backup_ok = True

    # ----------------------------------------------------------------- defaults

    @staticmethod
    def _default_report_fn(**kwargs):
        from study.snapback_forward_report import generate_forward_report

        return generate_forward_report(**kwargs)

    # ------------------------------------------------------- loop isolation

    async def run_due_async(self, *, now_ist: Optional[datetime] = None):
        """Run the post-market chain on a worker thread.

        The chain does seconds-to-minutes of synchronous SQLite and file work.
        Awaited inline it stalls every other task in the process, including the
        liveness endpoint and alert delivery.
        """
        return await asyncio.to_thread(self.run_due, now_ist=now_ist)

    async def poll_health_async(self, *, now_ist: Optional[datetime] = None):
        return await asyncio.to_thread(self.poll_health, now_ist=now_ist)

    @staticmethod
    def _default_health_fn() -> dict:
        from app.services.snapback_health import get_prospective_health

        return get_prospective_health()

    @staticmethod
    def _default_session_evidence_complete(session_date: date) -> bool:
        from app.services.snapback_prospective_collector import SnapbackObservationWarehouse
        from app.services.snapback_session_ledger import (
            session_market_evidence_complete, session_record,
        )

        warehouse = SnapbackObservationWarehouse()
        return session_market_evidence_complete(
            session_record(warehouse, session_date.isoformat()) or {}
        )

    @staticmethod
    def _default_finalize_session(session_date: date) -> bool:
        """One deterministic finalisation attempt from persisted evidence."""
        from app.services.snapback import get_effective_config as get_config
        from app.services.snapback_eod import finalize_eod_session
        from app.services.snapback_prospective_collector import SnapbackObservationWarehouse

        warehouse = SnapbackObservationWarehouse()
        result = finalize_eod_session(
            cfg=get_config("default"), warehouse=warehouse, session_date=session_date,
            finalized_at=datetime.now(_IST),
        )
        return result.status == "COMPLETE"

    @staticmethod
    def _default_trading_day_fn(d: date) -> bool:
        from app.services.navigator.calendar import is_trading_day

        return bool(is_trading_day(d))

    # -------------------------------------------------------------------- state

    def _read_state(self) -> dict:
        """Read the completion state. A missing or corrupt file means 'not complete'."""
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except Exception as exc:
            log.warning(
                "Snapback ops: state file %s unreadable (%s); rerunning the cycle",
                self.state_path,
                exc,
            )
            return {}

    def _write_state(self, session_date: str, now_ist: datetime) -> None:
        payload = {
            "last_completed_session": session_date,
            "completed_at": now_ist.isoformat(),
            "scanner_complete": True,
            "entry_phase_complete": True,
            "eod_complete": True,
            "backup_verified": True,
            "report_generated": True,
            "promotion_evaluated": True,
            "package_complete": True,
        }
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=self.state_path.name + ".", dir=str(self.state_path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.state_path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise

    # ------------------------------------------------------------------- duties

    def poll_health(self, *, now_ist: Optional[datetime] = None) -> Optional[OpsCycleResult]:
        """Probe health and dispatch operational alerts. Runs every minute."""
        now_ist = now_ist or datetime.now(_IST)
        result = OpsCycleResult(status="HEALTH_POLLED", session_date=now_ist.date().isoformat())

        try:
            health = self.health_fn()
        except Exception as exc:
            log.exception("Snapback ops: health probe failed: %s", exc)
            health = {
                "status": "HALTED",
                "healthy": False,
                "unresolved_errors": ["health_probe_failed"],
            }
            result.errors.append(f"health_probe_failed:{exc}")

        self._dispatch(health, result, now_ist, backup_ok=self._last_backup_ok, report_ok=True)
        return result

    def run_due(self, *, now_ist: Optional[datetime] = None) -> OpsCycleResult:
        """Serialize post-market work and persist retry throttling."""
        now_ist = now_ist or datetime.now(_IST)
        session_date = now_ist.date()
        session = session_date.isoformat()

        try:
            trading_day = bool(
                self.is_trading_day_fn(session_date)
            )
        except Exception as exc:
            log.warning(
                "Snapback ops: calendar check failed: %s",
                exc,
            )
            return OpsCycleResult(
                status="CALENDAR_UNAVAILABLE",
                session_date=session,
                errors=[f"calendar_unavailable:{exc}"],
            )

        if not trading_day:
            return OpsCycleResult(
                status="NON_TRADING_DAY",
                session_date=session,
            )

        if now_ist.timetz().replace(tzinfo=None) < POST_MARKET_START:
            return OpsCycleResult(
                status="NOT_DUE",
                session_date=session,
            )

        self.state_path.parent.mkdir(parents=True, exist_ok=True)

        lock_path = self.state_path.with_suffix(".lock")
        retry_path = self.state_path.with_suffix(".retry.json")

        fd = os.open(
            lock_path,
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
            0o600,
        )

        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return OpsCycleResult(
                    status="BACKUP_BUSY", session_date=session
                )

            state = self._read_state()
            if (
                state.get("last_completed_session") == session
                and state.get("package_complete") is True
            ):
                return OpsCycleResult(
                    status="ALREADY_COMPLETE", session_date=session
                )

            try:
                retry = json.loads(retry_path.read_text())
            except FileNotFoundError:
                retry = {}
            except (OSError, ValueError):
                return OpsCycleResult(
                    status="RETRY_STATE_UNAVAILABLE",
                    session_date=session,
                )

            try:
                if not isinstance(retry, dict):
                    raise ValueError("Invalid retry state")
                next_attempt = float(
                    retry.get("next_attempt", 0)
                )
                if not 0 <= next_attempt < float("inf"):
                    raise ValueError("Invalid retry timestamp")
            except (TypeError, ValueError, OverflowError):
                return OpsCycleResult(
                    status="RETRY_STATE_UNAVAILABLE",
                    session_date=session,
                    errors=["invalid_backup_retry_state"],
                )

            if (
                retry.get("session") == session
                and next_attempt > now_ist.timestamp()
            ):
                return OpsCycleResult(
                    status="RETRY_BACKOFF", session_date=session
                )

            # Persist before expensive work, including crash recovery.
            retry_fd, retry_tmp = tempfile.mkstemp(
                prefix=".backup-retry-",
                dir=str(retry_path.parent),
            )
            try:
                with os.fdopen(retry_fd, "w") as fh:
                    json.dump({
                        "session": session,
                        "next_attempt": (
                            now_ist.timestamp()
                            + _BACKUP_RETRY_SECONDS
                        ),
                    }, fh)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(retry_tmp, retry_path)
            finally:
                Path(retry_tmp).unlink(missing_ok=True)

            result = self._run_due_impl(now_ist=now_ist)

            if result.status in (
                "COMPLETE", "ALREADY_COMPLETE",
                "NON_TRADING_DAY", "NOT_DUE",
                "CALENDAR_UNAVAILABLE",
            ):
                retry_path.unlink(missing_ok=True)

            return result
        finally:
            os.close(fd)

    def _run_due_impl(self, *, now_ist: Optional[datetime] = None) -> OpsCycleResult:
        """Run the once-per-session post-market chain when it is due."""
        now_ist = now_ist or datetime.now(_IST)
        session_date = now_ist.date()
        session_key = session_date.isoformat()

        state = self._read_state()
        # A legacy state file cannot prove the phases this cycle now requires.
        if (
            state.get("last_completed_session") == session_key
            and state.get("package_complete") is True
        ):
            return OpsCycleResult(status="ALREADY_COMPLETE", session_date=session_key)

        result = OpsCycleResult(status="RUNNING", session_date=session_key)

        # 0. A session is only packaged once its MARKET evidence is complete. Backing
        # up and reporting a session whose close mark never happened produces a
        # complete-looking package around a hole.
        evidence_ok = False
        try:
            evidence_ok = bool(self.session_evidence_complete_fn(session_date))
            if not evidence_ok:
                # One deterministic attempt from already-persisted observations.
                evidence_ok = bool(self.finalize_session_fn(session_date))
        except Exception as exc:
            log.exception("Snapback ops: session evidence check failed: %s", exc)
            result.errors.append(f"session_evidence_check_failed:{exc}")

        if not evidence_ok:
            result.errors.append("session_market_evidence_incomplete")
            try:
                health = self.health_fn()
            except Exception as exc:
                health = {"status": "HALTED", "healthy": False,
                          "unresolved_errors": ["health_probe_failed"]}
                result.errors.append(f"health_probe_failed:{exc}")
            self._dispatch(
                health, result, now_ist, backup_ok=self._last_backup_ok, report_ok=True,
                session_evidence_incomplete=True,
            )
            result.status = "PARTIAL_FAILURE"
            return result

        # Deduplicated mode must never fall back to date-directory snapshots
        # when repository configuration, capture or reporting fails.
        from app.core.recovery_store import configured_recovery, capture_snapshot

        backup_ok = report_ok = False
        try:
            recovery = configured_recovery()
        except Exception as exc:
            recovery = False
            result.errors.append(f"recovery_configuration_failed:{exc}")

        if recovery is False:
            result.errors.append("report_skipped_no_verified_snapshot")
        elif recovery is not None:
            try:
                def report_from_snapshot(path: Path) -> None:
                    self.report_fn(
                        output_root=self.report_root,
                        report_date=session_date,
                        snapshot_db_path=path,
                    )

                receipt = capture_snapshot(
                    *recovery, report_callback=report_from_snapshot,
                    required_db_name=self.source_db.name,
                )
                backup_ok = report_ok = receipt.get("restore_verified") is True
                if not backup_ok:
                    result.errors.append("deduplicated_recovery_unverified")
            except Exception as exc:
                log.exception("Snapback ops: deduplicated recovery failed")
                result.errors.append(f"deduplicated_recovery_failed:{exc}")
        else:
            # 1. Backup + 2. checksum verification
            backup_ok = False
            artifact = None
            try:
                self.backup_root.mkdir(
                    parents=True, exist_ok=True
                )
                # Admit the complete package before creating another evidence
                # attempt; a tiny source DB does not represent the main DB copy.
                from app.core.backup_manifest import declared_databases
                from app.core.storage_capacity import require_capacity
                sources = {p.resolve(): p for p in (*declared_databases(), self.source_db) if p.is_file()}
                package_bytes = 0
                for source in sources.values():
                    wal = Path(str(source) + "-wal")
                    package_bytes += 2 * (source.stat().st_size + (wal.stat().st_size if wal.is_file() else 0))
                require_capacity(((self.backup_root, package_bytes + 1024**2),))
                free = shutil.disk_usage(self.backup_root).free
                source_bytes = (
                    self.source_db.stat().st_size
                    if self.source_db.is_file() else 0
                )
                required = (
                    2 * source_bytes
                    + _BACKUP_RESERVE_BYTES
                )
                if free < required:
                    raise RuntimeError(
                        "Backup blocked: insufficient free storage"
                    )
                artifact = self.backup_fn(
                    source_db=self.source_db,
                    backup_root=self.backup_root,
                    freeze_record=self.freeze_record if Path(self.freeze_record).exists() else None,
                    now=now_ist.astimezone(timezone.utc),
                )
                backup_ok = bool(self.verify_backup_fn(artifact.db_path, artifact.checksum_path))
                if not backup_ok:
                    result.errors.append("backup_verification_failed")
                else:
                    # Section 14.1 asks for the runtime databases and the release
                    # identity too. Additive on purpose: the evidence snapshot above
                    # is the verified one, and a failure here must not discard it.
                    try:
                        from app.core.backup_manifest import augment_backup_directory

                        augment = self.augment_backup_fn or augment_backup_directory
                        extra = augment(
                            artifact.directory, already_included=[artifact.db_path]
                        )
                        for name in extra.missing:
                            result.errors.append(f"backup_database_absent:{name}")
                        for name in extra.gaps:
                            result.errors.append(f"backup_artifact_gap:{name}")
                        if extra.missing or extra.gaps:
                            # A verified evidence snapshot is NOT a complete
                            # recoverable backup. Preserve its bytes, report the
                            # missing coverage, and retry the session instead of
                            # falsely recording package_complete.
                            backup_ok = False
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Snapback ops: backup not augmented: %s", exc)
                        result.errors.append(f"backup_manifest_failed:{exc}")
                        backup_ok = False
            except Exception as exc:
                log.exception("Snapback ops: evidence backup failed: %s", exc)
                result.errors.append(f"backup_failed:{exc}")
            result.backup_ok = backup_ok
            self._last_backup_ok = backup_ok

            # 3. Daily evidence report, read from the verified snapshot.
            #
            # Reporting from the live database reads a file that is still being
            # written: the numbers are real but they are not any single moment. An
            # unverified snapshot is worse than none, because its report is
            # indistinguishable from a good one.
            report_ok = False
            if not backup_ok:
                result.errors.append("report_skipped_no_verified_snapshot")
            else:
                try:
                    self.report_fn(
                        output_root=self.report_root,
                        report_date=session_date,
                        snapshot_db_path=Path(artifact.db_path),
                    )
                    report_ok = True
                except Exception as exc:
                    log.exception("Snapback ops: evidence report failed: %s", exc)
                    result.errors.append(f"report_failed:{exc}")
            result.report_ok = report_ok


        result.backup_ok = backup_ok
        self._last_backup_ok = backup_ok
        result.report_ok = report_ok

        # 4. Health + 5. alerts. Always runs, even when the steps above failed.
        try:
            health = self.health_fn()
        except Exception as exc:
            log.exception("Snapback ops: health probe failed: %s", exc)
            health = {
                "status": "HALTED",
                "healthy": False,
                "unresolved_errors": ["health_probe_failed"],
            }
            result.errors.append(f"health_probe_failed:{exc}")

        self._dispatch(health, result, now_ist, backup_ok=backup_ok, report_ok=report_ok)

        # 6. Only a fully successful core cycle marks the session complete.
        if backup_ok and report_ok:
            try:
                self._write_state(session_key, now_ist)
                try:
                    from app.services.snapback_prospective_collector import SnapbackObservationWarehouse
                    from app.services.snapback_session_ledger import SessionStatus, update_session_phase

                    update_session_phase(
                        SnapbackObservationWarehouse(), session_key,
                        package_status=SessionStatus.COMPLETE,
                    )
                except Exception as exc:
                    log.warning("Snapback ops: could not mark package complete: %s", exc)
                result.status = "COMPLETE"
            except Exception as exc:
                log.exception("Snapback ops: could not persist session state: %s", exc)
                result.errors.append(f"state_write_failed:{exc}")
                result.status = "PARTIAL_FAILURE"
        else:
            result.status = "PARTIAL_FAILURE"

        return result

    # ------------------------------------------------------------------ helpers

    async def deliver_alerts(self) -> None:
        """Drain the outbox, recording each delivery outcome honestly."""
        try:
            from app.services.snapback_alert_outbox import AlertOutbox, morning_login_alert
            from app.services.snapback_alert_telegram import TelegramAlertSink

            outbox = AlertOutbox()
            now_ist = datetime.now(_IST)

            try:
                health = self.health_fn()
            except Exception:
                health = {}
            morning_login_alert(
                outbox,
                broker_connected=bool(health.get("broker_connected")),
                now=now_ist,
                trading_session=now_ist.date().isoformat(),
            )

            sink = TelegramAlertSink()

            async def send(payload: dict) -> str:
                from types import SimpleNamespace

                alert = SimpleNamespace(**payload)
                if not sink.targets_configured():
                    # No transport is not delivery; leave it queued and visible.
                    raise RuntimeError("no Telegram target configured")
                await sink.deliver(alert)
                return f"telegram:{payload.get('code')}"

            await outbox.process(send=send, now=datetime.now(timezone.utc))
        except Exception as exc:
            log.warning("Snapback ops: alert delivery failed: %s", exc)

    def _stale_state(self, health: dict) -> dict:
        """Stuck EXIT_PENDING / PROCESSING_ENTRY, preferring the health snapshot."""
        if health and "exit_pending_stale" in health:
            return {
                "exit_pending_stale": health.get("exit_pending_stale"),
                "processing_entry_stale": health.get("processing_entry_stale"),
            }
        try:
            from app.services.snapback_prospective_collector import SnapbackObservationWarehouse
            from app.services.snapback_stale import stale_lifecycle_state

            return stale_lifecycle_state(SnapbackObservationWarehouse())
        except Exception as exc:
            log.warning("Snapback ops: stale lifecycle probe failed: %s", exc)
            return {"exit_pending_stale": True, "processing_entry_stale": True}

    def _dispatch(
        self,
        health: dict,
        result: OpsCycleResult,
        now_ist: datetime,
        *,
        backup_ok: bool,
        report_ok: bool,
        session_evidence_incomplete: bool = False,
    ) -> None:
        from app.services.snapback_alerts import derive_operational_alerts

        try:
            # Derived from the ledger, not hardcoded: these alerts existed but could
            # never fire while their inputs were pinned to False.
            stale = self._stale_state(health)
            alerts = derive_operational_alerts(
                health=health,
                backup_ok=backup_ok,
                report_ok=report_ok,
                exit_pending_stale=bool(stale.get("exit_pending_stale")),
                processing_entry_stale=bool(stale.get("processing_entry_stale")),
                session_evidence_incomplete=session_evidence_incomplete,
                session_evidence_gaps=list(result.errors),
            )
            dispatched = self.dispatcher.dispatch(alerts, now=now_ist)
            result.alert_sent = int(getattr(dispatched, "sent", 0) or 0)
            result.alert_suppressed = int(getattr(dispatched, "suppressed", 0) or 0)
            result.alert_failed = int(getattr(dispatched, "failed", 0) or 0)
        except Exception as exc:
            # Alerting must never fail the evidence cycle.
            log.exception("Snapback ops: alert dispatch failed: %s", exc)
            result.errors.append(f"alert_dispatch_failed:{exc}")


# --------------------------------------------------------------------------- #
# Background task
# --------------------------------------------------------------------------- #


async def run_forever() -> None:
    scheduler = SnapbackOpsScheduler()
    log.info("Snapback operations scheduler started")
    while True:
        try:
            await scheduler.poll_health_async()
            await scheduler.run_due_async()
            await scheduler.deliver_alerts()
        except asyncio.CancelledError:
            log.info("Snapback operations scheduler cancelled")
            raise
        except Exception as exc:
            log.exception("Snapback operations scheduler iteration failed: %s", exc)
        await asyncio.sleep(_POLL_INTERVAL_SECONDS)


def start() -> asyncio.Task:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(run_forever(), name="snapback-ops-scheduler")
        log.info("Started snapback-ops-scheduler background task")
    return _task


def stop() -> None:
    global _task
    if _task is not None and not _task.done():
        _task.cancel()
        log.info("Stopped snapback-ops-scheduler background task")
    _task = None
