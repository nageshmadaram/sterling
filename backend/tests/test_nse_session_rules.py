"""Boundary and paired-tape regressions for the CAS 2.0 research policy."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.nse_session_rules import (
    cash_continuous_close, derivative_continuous_close,
    paired_continuous_close, settlement_reference_window,
)
from app.core.research_coverage import paired_session_coverage

IST = ZoneInfo("Asia/Kolkata")
OLD = date(2026, 12, 4)
NEW = date(2026, 12, 7)
EXPIRY = date(2026, 12, 29)


@pytest.mark.parametrize("day,kind,expiry,cash,derivative", [
    (date(2026, 7, 31), "stock", EXPIRY, time(15, 30), time(15, 30)),
    (OLD, "stock", EXPIRY, time(15, 15), time(15, 40)),
    (OLD, "index", EXPIRY, time(15, 30), time(15, 40)),
    (NEW, "stock", EXPIRY, time(15, 30), time(15, 45)),
    (NEW, "stock", NEW, time(15, 30), time(15, 45)),
    (NEW, "index", NEW, time(15, 30), time(15, 30)),
    (NEW, "index", EXPIRY, time(15, 30), time(15, 45)),
])
def test_effective_close(day, kind, expiry, cash, derivative):
    assert cash_continuous_close(day, cas_eligible=kind == "stock") == cash
    assert derivative_continuous_close(day, kind=kind, expiry=expiry) == derivative
    assert paired_continuous_close(day, kind=kind, expiry=expiry) == min(cash, derivative)


def bars(day, n):
    start = datetime.combine(day, time(9, 15), IST)
    return [[(start + timedelta(minutes=i)).timestamp(), 100, 101, 99, 100, 1000]
            for i in range(n)]


def audit(day, kind, u, o, *, expiry=EXPIRY, as_of=None):
    return paired_session_coverage(
        u, o, start=day, end=day, interval_minutes=1,
        as_of=as_of or datetime.combine(day, time(16), IST),
        contract_kind=kind, option_expiry=expiry,
    )


@pytest.mark.parametrize("day,kind,n,m", [
    (OLD, "stock", 360, 385),
    (OLD, "index", 375, 385),
    (NEW, "stock", 375, 390),
    (NEW, "index", 375, 390),
])
def test_complete_shared_grid(day, kind, n, m):
    result = audit(day, kind, bars(day, n), bars(day, m))
    assert result["all_sessions_complete"]
    assert len(result["accepted_timestamps"]) == n
    assert result["normalization_audit"]["excluded_option_bars"] == m - n
    assert result["normalization_audit"]["synthetic_bars"] == 0


def test_missing_underlying_rejected_even_when_tail_valid():
    result = audit(OLD, "stock", bars(OLD, 359), bars(OLD, 385))
    assert not result["all_sessions_complete"]
    assert result["sessions"][0]["missing_underlying"] == 1


def test_missing_option_rejected_even_when_tail_valid():
    o = bars(OLD, 385)
    result = audit(OLD, "stock", bars(OLD, 360), o[:20] + o[21:])
    assert not result["all_sessions_complete"]
    assert result["sessions"][0]["missing_option"] == 1


def test_expiring_index_cannot_have_derivative_tail():
    result = audit(NEW, "index", bars(NEW, 375), bars(NEW, 390), expiry=NEW)
    assert not result["all_sessions_complete"]
    assert "OPTION_UNEXPECTED_BARS" in result["sessions"][0]["gap_codes"]


def test_after_derivative_close_rejected():
    result = audit(OLD, "index", bars(OLD, 375), bars(OLD, 386))
    assert not result["all_sessions_complete"]
    assert "OPTION_UNEXPECTED_BARS" in result["sessions"][0]["gap_codes"]


def test_duplicate_tail_not_erased():
    o = bars(OLD, 385)
    result = audit(OLD, "index", bars(OLD, 375), o + [o[-1]])
    assert not result["all_sessions_complete"]
    assert "OPTION_DUPLICATE_BARS" in result["sessions"][0]["gap_codes"]


def test_invalid_tail_not_erased():
    o = bars(OLD, 385)
    o[-1][3] = -1
    result = audit(OLD, "index", bars(OLD, 375), o)
    assert not result["all_sessions_complete"]
    assert "OPTION_INVALID_OHLC" in result["sessions"][0]["gap_codes"]


def test_open_session_never_complete():
    result = audit(NEW, "index", bars(NEW, 375), bars(NEW, 390),
                   as_of=datetime.combine(NEW, time(12), IST))
    assert not result["all_sessions_complete"]
    assert "SESSION_IN_PROGRESS" in result["sessions"][0]["gap_codes"]


def test_missing_contract_metadata_and_expired_contract_rejected():
    with pytest.raises(ValueError):
        derivative_continuous_close(NEW, kind="unknown", expiry=EXPIRY)
    with pytest.raises(ValueError):
        derivative_continuous_close(NEW, kind="index", expiry=OLD)
    with pytest.raises(ValueError):
        paired_session_coverage([], [], start=NEW, end=NEW, interval_minutes=1,
                                as_of=datetime.combine(NEW, time(16), IST),
                                contract_kind="index")


def test_settlement_reference_window_is_date_effective():
    with pytest.raises(ValueError):
        settlement_reference_window(OLD)
    assert settlement_reference_window(NEW) == (time(15), time(15, 30))


def test_legacy_default_does_not_silently_normalize():
    result = paired_session_coverage(bars(OLD, 375), bars(OLD, 385),
                                    start=OLD, end=OLD, interval_minutes=1,
                                    as_of=datetime.combine(OLD, time(16), IST))
    assert not result["all_sessions_complete"]
    assert "OPTION_UNEXPECTED_BARS" in result["sessions"][0]["gap_codes"]
