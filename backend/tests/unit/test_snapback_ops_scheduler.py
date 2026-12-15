from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.snapback_alerts import (
    AlertDispatcher,
    LoggingAlertSink,
)
from app.services.snapback_ops_scheduler import (
    POST_MARKET_START,
    SnapbackOpsScheduler,
)


_IST = timezone(timedelta(hours=5, minutes=30))


class FakeDispatcher:
    def __init__(self):
        self.calls = []

    def dispatch(self, alerts, *, now=None):
        alerts = list(alerts)
        self.calls.append((alerts, now))
        return SimpleNamespace(
            sent=len(alerts),
            suppressed=0,
            failed=0,
            codes_sent=[a.code for a in alerts],
        )


def _dt(hour: int, minute: int = 0):
    return datetime(
        2026, 9, 16,
        hour, minute,
        tzinfo=_IST,
    )


def _healthy():
    return {
        "status": "HEALTHY",
        "healthy": True,
        "runner_alive": True,
        "broker_connected": True,
        "market_data_fresh": True,
        "market_open": False,
        "calendar_ok": True,
        "database_ok": True,
        "manifest_ok": True,
        "pending_entries": 0,
        "processing_entries": 0,
        "open_positions": 0,
        "exit_pending": 0,
        "unresolved_errors": [],
        "runtime_sha":
            "9e989dd910995deb5e77385b983e5992c58883c0",
        "strategy_manifest": "manifest-test",
    }


def _scheduler(tmp_path, calls, **overrides):
    backup_artifact = SimpleNamespace(
        db_path=tmp_path / "backup.db",
        checksum_path=tmp_path / "backup.db.sha256",
        directory=tmp_path / "backups",
    )

    def backup_fn(**kwargs):
        calls.append("backup")
        return backup_artifact

    def verify_fn(db, checksum):
        calls.append("verify")
        return True

    def report_fn(**kwargs):
        calls.append("report")
        return SimpleNamespace(
            directory=tmp_path / "report",
        )

    def health_fn():
        calls.append("health")
        return _healthy()

    defaults = dict(
        source_db=tmp_path / "prospective.db",
        backup_root=tmp_path / "backups",
        freeze_record=tmp_path / "freeze.md",
        report_root=tmp_path / "reports",
        state_path=tmp_path / "ops-state.json",
        backup_fn=backup_fn,
        verify_backup_fn=verify_fn,
        augment_backup_fn=lambda *_a, **_k: SimpleNamespace(missing=(), gaps=()),
        report_fn=report_fn,
        health_fn=health_fn,
        dispatcher=FakeDispatcher(),
        is_trading_day_fn=lambda d: d == date(2026, 9, 16),
        # Backup tests start from completed synthetic market evidence. Exercise
        # the real evidence/finalization gate in its dedicated test module.
        session_evidence_complete_fn=lambda _d: True,
        finalize_session_fn=lambda _d: pytest.fail("healthy fixture must not finalize runtime evidence"),
    )

    defaults.update(overrides)

    return SnapbackOpsScheduler(**defaults)


def test_injected_scheduler_fixture_never_reads_runtime_market_evidence(tmp_path, monkeypatch):
    def runtime_probe(_session_date):
        pytest.fail("backup unit fixture reached the runtime evidence warehouse")

    monkeypatch.setattr(
        SnapbackOpsScheduler, "_default_session_evidence_complete", staticmethod(runtime_probe)
    )
    monkeypatch.setattr(
        SnapbackOpsScheduler, "_default_finalize_session", staticmethod(runtime_probe)
    )
    calls = []
    result = _scheduler(tmp_path, calls).run_due(now_ist=_dt(15, 40))
    assert result.status == "COMPLETE"
    assert calls == ["backup", "verify", "report", "health"]


def test_before_post_market_window_does_nothing(tmp_path):
    calls = []
    scheduler = _scheduler(tmp_path, calls)

    result = scheduler.run_due(now_ist=_dt(15, 39))

    assert result.status == "NOT_DUE"
    assert calls == []


def test_post_market_cycle_runs_backup_verify_report_then_alerts(tmp_path):
    calls = []
    dispatcher = FakeDispatcher()

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=dispatcher,
    )

    result = scheduler.run_due(now_ist=_dt(15, 40))

    assert result.status == "COMPLETE"
    assert result.backup_ok is True
    assert result.report_ok is True

    assert calls == [
        "backup",
        "verify",
        "report",
        "health",
    ]

    assert len(dispatcher.calls) == 1


def test_same_session_runs_only_once(tmp_path):
    calls = []
    scheduler = _scheduler(tmp_path, calls)

    first = scheduler.run_due(now_ist=_dt(15, 40))
    second = scheduler.run_due(now_ist=_dt(16, 10))

    assert first.status == "COMPLETE"
    assert second.status == "ALREADY_COMPLETE"

    assert calls.count("backup") == 1
    assert calls.count("report") == 1


def test_completed_session_survives_process_restart(tmp_path):
    calls_a = []
    scheduler_a = _scheduler(tmp_path, calls_a)

    assert scheduler_a.run_due(
        now_ist=_dt(15, 40)
    ).status == "COMPLETE"

    calls_b = []
    scheduler_b = _scheduler(tmp_path, calls_b)

    result = scheduler_b.run_due(
        now_ist=_dt(17, 0)
    )

    assert result.status == "ALREADY_COMPLETE"
    assert calls_b == []


def test_backup_verification_failure_does_not_suppress_alerts(tmp_path):
    calls = []
    dispatcher = FakeDispatcher()

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=dispatcher,
        verify_backup_fn=lambda *_a, **_k: False,
    )

    result = scheduler.run_due(
        now_ist=_dt(15, 40)
    )

    assert result.status == "PARTIAL_FAILURE"
    assert result.backup_ok is False

    # Health/alert phase must still execute.
    assert "health" in calls
    assert len(dispatcher.calls) == 1

    sent_codes = {
        alert.code
        for alert in dispatcher.calls[0][0]
    }

    assert "backup_failed" in sent_codes


@pytest.mark.parametrize(
    ("failure", "expected_error"),
    [
        ("missing", "backup_database_absent:sterling_paper.db"),
        ("gap", "backup_artifact_gap:safety_state"),
        ("exception", "backup_manifest_failed:disk I/O error"),
    ],
)
def test_incomplete_full_backup_does_not_mark_session_complete_or_hide_alerts(
    tmp_path, failure, expected_error
):
    calls = []
    dispatcher = FakeDispatcher()

    def augmentation(_directory, *, already_included):
        calls.append("augment")
        assert already_included == [tmp_path / "backup.db"]
        if failure == "exception":
            raise OSError("disk I/O error")
        if failure == "missing":
            return SimpleNamespace(missing=("sterling_paper.db",), gaps=())
        return SimpleNamespace(missing=(), gaps=("safety_state",))

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=dispatcher,
        augment_backup_fn=augmentation,
    )
    first = scheduler.run_due(now_ist=_dt(15, 40))
    assert first.status == "PARTIAL_FAILURE"
    assert first.backup_ok is False
    assert first.report_ok is False
    assert expected_error in first.errors
    assert "report_skipped_no_verified_snapshot" in first.errors
    assert not (tmp_path / "ops-state.json").exists()
    assert len(dispatcher.calls) == 1
    assert "backup_failed" in {a.code for a in dispatcher.calls[0][0]}

    second = scheduler.run_due(now_ist=_dt(15, 45))
    assert second.status == "RETRY_BACKOFF"
    assert calls.count("backup") == 1
    assert calls.count("augment") == 1

    third = scheduler.run_due(now_ist=_dt(16, 40))
    assert third.status == "PARTIAL_FAILURE"
    assert calls.count("backup") == 2
    assert calls.count("augment") == 2


def test_report_failure_does_not_suppress_alerts(tmp_path):
    calls = []
    dispatcher = FakeDispatcher()

    def broken_report(**kwargs):
        calls.append("report")
        raise RuntimeError("report generation failed")

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=dispatcher,
        report_fn=broken_report,
    )

    result = scheduler.run_due(
        now_ist=_dt(15, 40)
    )

    assert result.status == "PARTIAL_FAILURE"
    assert result.report_ok is False

    assert len(dispatcher.calls) == 1

    sent_codes = {
        alert.code
        for alert in dispatcher.calls[0][0]
    }

    assert "evidence_report_failed" in sent_codes


def test_failed_core_cycle_is_not_marked_complete(tmp_path):
    calls = []

    scheduler = _scheduler(
        tmp_path,
        calls,
        verify_backup_fn=lambda *_a, **_k: False,
    )

    first = scheduler.run_due(
        now_ist=_dt(15, 40)
    )

    second = scheduler.run_due(
        now_ist=_dt(15, 45)
    )

    assert first.status == "PARTIAL_FAILURE"

    assert second.status == "RETRY_BACKOFF"
    assert calls.count("backup") == 1

    third = scheduler.run_due(now_ist=_dt(16, 40))
    assert third.status == "PARTIAL_FAILURE"
    assert calls.count("backup") == 2


def test_alert_transport_failure_does_not_make_core_cycle_fail(tmp_path):
    calls = []

    class BrokenDispatcher:
        def dispatch(self, alerts, *, now=None):
            return SimpleNamespace(
                sent=0,
                suppressed=0,
                failed=1,
                codes_sent=[],
            )

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=BrokenDispatcher(),
    )

    result = scheduler.run_due(
        now_ist=_dt(15, 40)
    )

    # Evidence is backed up and reported.
    assert result.backup_ok is True
    assert result.report_ok is True
    assert result.status == "COMPLETE"

    # Transport failure is separately visible.
    assert result.alert_failed == 1


def test_non_trading_day_does_not_create_fake_session(tmp_path):
    calls = []

    scheduler = _scheduler(
        tmp_path,
        calls,
        is_trading_day_fn=lambda _d: False,
    )

    result = scheduler.run_due(
        now_ist=_dt(16, 0)
    )

    assert result.status == "NON_TRADING_DAY"
    assert calls == []


def test_corrupt_state_file_fails_safe_by_rerunning_idempotent_cycle(
    tmp_path,
):
    calls = []

    state = tmp_path / "ops-state.json"
    state.write_text(
        "{this-is-corrupt-json",
        encoding="utf-8",
    )

    scheduler = _scheduler(tmp_path, calls)

    result = scheduler.run_due(
        now_ist=_dt(15, 40)
    )

    # Safer to rerun idempotent backup/report than silently skip.
    assert result.status == "COMPLETE"
    assert calls.count("backup") == 1


def test_health_poll_dispatches_operational_fault_without_waiting_for_close(
    tmp_path,
):
    calls = []
    dispatcher = FakeDispatcher()

    health = _healthy()
    health["healthy"] = False
    health["status"] = "DEGRADED"
    health["broker_connected"] = False
    health["unresolved_errors"] = [
        "broker_disconnected",
    ]

    scheduler = _scheduler(
        tmp_path,
        calls,
        dispatcher=dispatcher,
        health_fn=lambda: health,
    )

    result = scheduler.poll_health(
        now_ist=_dt(11, 0)
    )

    assert result is not None
    assert len(dispatcher.calls) == 1

    codes = {
        a.code
        for a in dispatcher.calls[0][0]
    }

    assert "broker_disconnected" in codes



def test_deduplicated_scheduler_never_creates_legacy_copy(tmp_path, monkeypatch):
    from app.core import recovery_store
    calls = []
    configured = (tmp_path / "repo", tmp_path / "scratch", tmp_path / "password")
    monkeypatch.setattr(recovery_store, "configured_recovery", lambda: configured)

    def capture(*paths, report_callback, required_db_name):
        assert paths == configured
        assert required_db_name == "prospective.db"
        calls.append("capture")
        report_callback(tmp_path / "verified.db")
        return {"restore_verified": True}

    monkeypatch.setattr(recovery_store, "capture_snapshot", capture)
    result = _scheduler(tmp_path, calls).run_due(now_ist=_dt(15, 40))
    assert result.status == "COMPLETE"
    assert calls == ["capture", "report", "health"]


def test_deduplicated_scheduler_failure_does_not_fallback(tmp_path, monkeypatch):
    from app.core import recovery_store
    calls = []
    monkeypatch.setattr(recovery_store, "configured_recovery", lambda: (None, None, None))

    def fail(*args, **kwargs):
        calls.append("capture")
        raise RuntimeError("repository unavailable")

    monkeypatch.setattr(recovery_store, "capture_snapshot", fail)
    result = _scheduler(tmp_path, calls).run_due(now_ist=_dt(15, 40))
    assert result.status == "PARTIAL_FAILURE"
    assert not result.backup_ok and not result.report_ok
    assert calls == ["capture", "health"]
    assert not (tmp_path / "ops-state.json").exists()


def test_storage_guard_blocks_insufficient_capacity(
    tmp_path, calls=None, monkeypatch=None
):
    from app.services import snapback_ops_scheduler as module
    calls = []
    from unittest.mock import patch

    with patch.object(
        module.shutil, "disk_usage",
        return_value=SimpleNamespace(free=0),
    ):
        result = _scheduler(
            tmp_path, calls
        ).run_due(now_ist=_dt(15, 40))

    assert result.status == "PARTIAL_FAILURE"
    assert result.backup_ok is False
    assert "backup" not in calls
    assert "report" not in calls


def test_backup_backoff_survives_restart(tmp_path):
    calls = []
    first = _scheduler(
        tmp_path, calls,
        verify_backup_fn=lambda *_: False,
    )
    assert first.run_due(
        now_ist=_dt(15, 40)
    ).status == "PARTIAL_FAILURE"

    restarted = _scheduler(tmp_path, calls)
    assert restarted.run_due(
        now_ist=_dt(15, 45)
    ).status == "RETRY_BACKOFF"

    assert calls.count("backup") == 1

def test_full_package_admission_precedes_small_evidence_attempt(tmp_path,monkeypatch):
    from app.core import backup_manifest,storage_capacity
    large=tmp_path/'large.db'
    with large.open('wb') as f:f.truncate(1536*1024**2)
    monkeypatch.setattr(backup_manifest,'declared_databases',lambda:(large,))
    monkeypatch.setattr(storage_capacity.shutil,'disk_usage',lambda _:SimpleNamespace(free=3*1024**3))
    calls=[];scheduler=_scheduler(tmp_path,calls)
    result=scheduler.run_due(now_ist=_dt(16))
    assert result.backup_ok is False
    assert 'backup' not in calls
    assert not list((tmp_path/'backups').iterdir())
