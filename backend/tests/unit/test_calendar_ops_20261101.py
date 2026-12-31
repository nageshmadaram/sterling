"""Go-live QA 2026-11-01, PR 5 (calendar and ops): M16, M17, M18, M21, M24, L3."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app.core import exchange_calendar as cal
from app.services.kite_engine import market_hours as mh

IST = timezone(timedelta(hours=5, minutes=30))


def at(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=IST)


# ── M16: one holiday table, 2028 fails closed until an operator loads it ──────

def test_every_calendar_reads_the_one_table():
    from app.engines.gamma_move import selection
    from app.services.navigator import calendar as nav

    assert mh._HOLIDAYS == cal.holidays_in(cal.EXCHANGE_VERIFIED_YEARS)
    assert mh.VERIFIED_YEARS == cal.EXCHANGE_VERIFIED_YEARS
    assert nav._HOLIDAYS_BY_YEAR == dict(cal.HOLIDAYS_BY_YEAR)
    assert nav.COVERED_YEARS == frozenset(cal.HOLIDAYS_BY_YEAR)
    # Gamma keeps its reference semantics: verified years only, weekday fallback.
    assert selection._NSE_HOLIDAYS == cal.holidays_in(cal.EXCHANGE_VERIFIED_YEARS)
    assert selection.is_trading_day(date(2025, 2, 26)) is True


def test_2028_is_pending_and_fails_closed_for_entries_not_for_exits():
    # Not loaded until an operator copies the NSE circular (TODO in exchange_calendar).
    assert 2028 not in cal.HOLIDAYS_BY_YEAR
    assert 2028 in cal.PENDING_YEARS
    assert "2028" in mh.pending_calendar_note()
    monday = at(2028, 1, 3, 10, 30)
    assert mh.session_phase(monday) == mh.PHASE_CALENDAR_UNKNOWN
    assert mh.entry_block_reason(monday) == "session_calendar_unknown"
    assert mh.is_management_session(monday) is True
    with pytest.raises(LookupError):
        mh.is_trading_day(date(2028, 1, 3))


def test_runway_alert_says_what_is_and_is_not_blocked(monkeypatch):
    from app.services import snapback_dispatcher, snapback_live_wiring

    sent = []
    monkeypatch.setattr(snapback_live_wiring, "alert",
                        lambda event, title, detail, **kw: sent.append(detail))
    dispatcher = snapback_dispatcher.SnapbackDispatcher.__new__(
        snapback_dispatcher.SnapbackDispatcher)
    dispatcher._runway_alerted = ""
    dispatcher.now = lambda: at(2027, 11, 1, 1, 0)
    dispatcher._warn_calendar_runway()
    assert sent, "runway alert expected inside 60 days"
    text = sent[0]
    assert "NOT blocked yet" in text and "1 Jan 2028" in text
    assert "exits" in text


# ── M21: Muhurat is a live market for management, not for new entries ────────

MUHURAT = (2026, 11, 8)


def test_muhurat_window_is_open_and_managed():
    t = at(*MUHURAT, 14, 30)
    assert mh.session_phase(t) == mh.PHASE_SPECIAL_CONTINUOUS
    assert mh.is_market_open(t) is True
    assert mh.is_market_open(t, include_special=False) is False
    assert mh.is_special_session(t) is True
    assert mh.is_management_session(t) is True
    assert mh.minutes_to_close(t) == pytest.approx(70.0)   # NFO closes 15:40


def test_muhurat_boundaries():
    assert mh.session_phase(at(*MUHURAT, 10, 0)) == "closed"
    assert mh.session_phase(at(*MUHURAT, 14, 10)) == mh.PHASE_SPECIAL_PREOPEN
    assert mh.is_management_session(at(*MUHURAT, 14, 10)) is False
    assert mh.session_phase(at(*MUHURAT, 15, 35), exchange="NFO") == mh.PHASE_SPECIAL_CONTINUOUS
    assert mh.session_phase(at(*MUHURAT, 15, 35), exchange="NSE") == "closed"
    assert mh.session_phase(at(*MUHURAT, 15, 45), exchange="NFO") == "closed"
    # A day-level question still says Sunday is not a regular trading day.
    assert mh.is_trading_day(date(*MUHURAT)) is False


def test_muhurat_blocks_new_entries_by_default(monkeypatch):
    monkeypatch.delenv(mh.SPECIAL_SESSION_ENTRIES_ENV, raising=False)
    assert mh.entry_block_reason(at(*MUHURAT, 14, 30)) == mh.REASON_SPECIAL_SESSION


def test_muhurat_entries_are_an_explicit_operator_opt_in(monkeypatch):
    monkeypatch.setenv(mh.SPECIAL_SESSION_ENTRIES_ENV, "1")
    assert mh.entry_block_reason(at(*MUHURAT, 14, 30)) == ""
    # The close buffer still applies inside the special session.
    assert mh.entry_block_reason(at(*MUHURAT, 15, 38), buffer_minutes=5) == "entry_close_buffer"


def test_regular_days_are_unchanged():
    assert mh.session_phase(at(2026, 11, 2, 10, 0)) == "continuous"
    assert mh.session_phase(at(2026, 11, 7, 14, 30)) == "closed"      # Saturday
    assert mh.session_phase(at(2026, 11, 10, 14, 30)) == "closed"     # Balipratipada


# ── M18: closed-market scans and snapshot ticks ───────────────────────────────

def test_last_session_close():
    assert mh.last_session_close(at(2026, 11, 1, 1, 3)) == at(2026, 10, 30, 15, 40)
    assert mh.last_session_close(at(2026, 11, 2, 10, 0)) == at(2026, 10, 30, 15, 40)
    assert mh.last_session_close(at(*MUHURAT, 16, 0)) == at(*MUHURAT, 15, 40)
    # Before Monday's open, the last close is the Sunday Muhurat session.
    assert mh.last_session_close(at(2026, 11, 9, 9, 0)) == at(*MUHURAT, 15, 40)
    # Balipratipada (Tue 10 Nov) is a holiday: the last close is Monday's.
    assert mh.last_session_close(at(2026, 11, 10, 20, 0)) == at(2026, 11, 9, 15, 40)


def test_snapshot_ticks_on_a_closed_market_are_not_fresh():
    sunday = at(2026, 11, 1, 1, 3)
    recent = int(sunday.timestamp() * 1000) - 24_000
    assert mh.tick_is_fresh(recent, sunday) is False
    weekday = at(2026, 11, 2, 10, 0)
    assert mh.tick_is_fresh(int(weekday.timestamp() * 1000) - 5_000, weekday) is True
    assert mh.tick_is_fresh(int(weekday.timestamp() * 1000) - 120_000, weekday) is False
    assert mh.tick_is_fresh(0, weekday) is False


@pytest.fixture
def scan_clock(monkeypatch):
    from app.services.kite_engine import service

    monkeypatch.setattr(service, "_first_scan_done", True)
    monkeypatch.setattr(service, "_last_scan_wall_s", 0.0)
    return service


def test_no_weekend_rescan_after_the_post_close_refresh(scan_clock):
    service = scan_clock
    service._last_scan_wall_s = at(2026, 10, 30, 15, 45).timestamp()
    assert service._closed_market_scan_due(at(2026, 11, 1, 1, 3).timestamp()) is False
    assert service._closed_market_scan_due(at(2026, 11, 1, 23, 0).timestamp()) is False


def test_one_post_close_refresh_when_the_session_close_was_missed(scan_clock):
    service = scan_clock
    service._last_scan_wall_s = at(2026, 10, 30, 15, 0).timestamp()
    assert service._closed_market_scan_due(at(2026, 10, 30, 15, 41).timestamp()) is False
    assert service._closed_market_scan_due(at(2026, 10, 30, 15, 43).timestamp()) is True
    assert service._closed_market_scan_due(at(2026, 11, 1, 1, 3).timestamp()) is True


def test_restart_on_a_closed_market_reuses_the_persisted_board(scan_clock, monkeypatch):
    service = scan_clock
    monkeypatch.setattr(service, "_first_scan_done", False)
    monkeypatch.setattr(service, "_persisted_board_generated_s",
                        lambda: at(2026, 10, 30, 15, 50).timestamp())
    assert service._closed_market_scan_due(at(2026, 11, 1, 1, 3).timestamp()) is False
    monkeypatch.setattr(service, "_persisted_board_generated_s", lambda: 0.0)
    assert service._closed_market_scan_due(at(2026, 11, 1, 1, 3).timestamp()) is True


def test_start_sequence_never_calls_a_closed_market_tick_fresh(monkeypatch):
    import time

    from app.services import service_lifecycle as lifecycle

    tick = int(time.time() * 1000) - 2_000
    monkeypatch.setattr(lifecycle, "_ops_get", lambda path, timeout=5.0: {
        "feed": {"connected": True, "last_tick_ms": tick, "session_open": False}})
    result = lifecycle._step_fresh_feed()
    assert result.ok is True
    assert "closed-session snapshot" in result.detail


# ── M17: evidence runner is advisory, separate from execution recovery ────────

def _preflight_with(*failing):
    from app.services.snapback_preflight import PreflightCheck, PreflightResult

    codes = ["config_identity", "evidence_meta", "dataset_start", "clock", "kite_session"]
    checks = [PreflightCheck(code=c, passed=c not in failing) for c in codes]
    return PreflightResult(passed=not failing, checks=checks)


@pytest.fixture
def health_env(monkeypatch):
    from app.core.health import ComponentHealth, SystemHealth
    from app.services import snapback_health, snapback_preflight, snapback_system_health as ssh

    for name in ("safe_mode", "evidence", "market_data"):
        monkeypatch.setitem(ssh._COMPONENTS, name,
                            lambda name=name: ComponentHealth(name, SystemHealth.NORMAL, "ok"))
    monkeypatch.setattr(snapback_health, "_heartbeats", {})
    monkeypatch.setattr(snapback_health, "_errors", {})

    def use(result):
        monkeypatch.setattr(snapback_preflight, "run_preflight", lambda **_: result)
    return ssh, use


def test_evidence_runner_noise_does_not_read_as_recovery_required(health_env):
    ssh, use = health_env
    use(_preflight_with("config_identity", "evidence_meta", "dataset_start"))
    report = ssh.system_health()
    by = {c.name: c for c in report.components}
    assert by["reconciliation"].status.value == "normal"
    assert by["evidence_runner"].advisory is True
    assert by["evidence_runner"].status.value == "evidence_error"
    assert "dataset_start" in by["evidence_runner"].detail
    assert report.overall.value == "normal"


def test_a_real_recovery_failure_still_reads_recovery_required(health_env):
    ssh, use = health_env
    use(_preflight_with("clock", "evidence_meta"))
    report = ssh.system_health()
    by = {c.name: c for c in report.components}
    assert by["reconciliation"].status.value == "recovery_required"
    assert "clock" in by["reconciliation"].detail
    assert "evidence_meta" not in by["reconciliation"].detail
    assert report.overall.value == "recovery_required"


def test_a_dead_runner_is_named_not_waived(health_env):
    from app.services import snapback_health

    ssh, use = health_env
    use(_preflight_with())
    snapback_health.record_cycle("runner_tick",
                                 datetime.now(timezone.utc) - timedelta(minutes=10))
    by = {c.name: c for c in ssh.system_health().components}
    assert "runner DEAD" in by["evidence_runner"].detail
    assert by["evidence_runner"].status.value == "evidence_error"


def test_runner_refused_by_preflight_is_named(health_env):
    from app.services import snapback_health

    ssh, use = health_env
    use(_preflight_with())
    snapback_health.record_error("prospective_runner_unavailable", "preflight failed")
    by = {c.name: c for c in ssh.system_health().components}
    assert "NOT STARTED" in by["evidence_runner"].detail


def test_cli_asks_the_service_for_runner_state(health_env, monkeypatch):
    ssh, use = health_env
    use(_preflight_with())
    monkeypatch.setattr(ssh, "runner_state_from_service",
                        lambda: {"state": "alive", "age_s": 12})
    by = {c.name: c for c in ssh.system_health(ask_service=True).components}
    assert by["evidence_runner"].status.value == "normal"
    assert "alive" in by["evidence_runner"].detail


def test_dashboard_lists_research_separately():
    from app.core.health import ComponentHealth, SystemHealth, compose_health
    from app.core.operator_report import operator_dashboard, render_dashboard

    readings = {n: ComponentHealth(n, SystemHealth.NORMAL, "ok")
                for n in ("broker", "market_data", "evidence", "reconciliation", "safe_mode")}
    readings["evidence_runner"] = ComponentHealth(
        "evidence_runner", SystemHealth.EVIDENCE_ERROR, "runner DEAD", advisory=True)
    report = compose_health(readings)
    assert report.overall is SystemHealth.NORMAL
    text = render_dashboard(operator_dashboard(report))
    assert "RESEARCH (advisory" in text
    assert text.index("RESEARCH") < text.index("evidence_runner")


# ── M24: rate-limited repeats and quiet access logs ──────────────────────────

def test_log_throttled_logs_first_then_counts(caplog):
    from app.core.logging import log_throttled, reset_log_throttle

    logger = logging.getLogger("test.throttle")
    reset_log_throttle()
    with caplog.at_level(logging.WARNING, logger="test.throttle"):
        assert log_throttled(logger, logging.WARNING, "k", "boom %s", 1, now=0.0) is True
        assert log_throttled(logger, logging.WARNING, "k", "boom %s", 2, now=10.0) is False
        assert log_throttled(logger, logging.WARNING, "k", "boom %s", 3, now=20.0) is False
        assert log_throttled(logger, logging.WARNING, "k", "boom %s", 4, now=700.0) is True
        assert log_throttled(logger, logging.WARNING, "other", "x", now=21.0) is True
    messages = [r.getMessage() for r in caplog.records]
    assert messages == ["boom 1", "boom 4 (repeated 2x in the last 10 min)", "x"]
    reset_log_throttle()


def _access(method, status):
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                             '%s - "%s %s HTTP/%s" %d',
                             ("127.0.0.1:1", method, "/api/v1/x", "1.1", status), None)


def test_quiet_access_filter(monkeypatch):
    from app.core.logging import QuietAccessLogFilter

    monkeypatch.delenv("STERLING_ACCESS_LOG_ALL", raising=False)
    f = QuietAccessLogFilter()
    assert f.filter(_access("GET", 200)) is False
    assert f.filter(_access("GET", 401)) is True
    assert f.filter(_access("GET", 500)) is True
    assert f.filter(_access("POST", 200)) is True
    monkeypatch.setenv("STERLING_ACCESS_LOG_ALL", "1")
    assert f.filter(_access("GET", 200)) is True


def test_setup_logging_keeps_httpx_at_warning_and_quiets_access():
    from app.core.logging import _QUIET_ACCESS, setup_logging

    setup_logging()
    assert logging.getLogger("httpx").level == logging.WARNING
    assert _QUIET_ACCESS in logging.getLogger("uvicorn.access").filters


# ── L3: candle fetch failures name the exception and the timeout ─────────────

def test_empty_timeout_errors_are_described():
    from app.services.exchanges.kite.client import describe_fetch_error

    text = describe_fetch_error(httpx.ReadTimeout(""), 10.0)
    assert text == "ReadTimeout (no message) after timeout 10s"
    assert describe_fetch_error(ValueError("bad"), 10.0) == "ValueError: bad"


def test_verified_2027_shared_regular_sessions():
    assert len(cal.HOLIDAYS_BY_YEAR[2027]) == 10
    for venue in ("NFO", "NSE", "BFO", "BSE"):
        assert mh.session_phase(at(2027, 1, 1, 10, 30), exchange=venue) == "continuous"
        for day in cal.HOLIDAYS_BY_YEAR[2027]:
            assert not mh.is_trading_day(day, exchange=venue)
