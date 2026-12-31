"""Versioned NSE session policy; auction phases never authorize strategy orders.

Sources verified 2026-09-05: NSE CMTR/71775, CMTR/72260 (holidays),
CMTR/74466 and FAOP/74467 (CAS), SEBI circular 99122 (pre-open).
Special sessions and unverified calendar years fail closed for new entries.

Entries and the management of positions that already exist are different
questions. A date with no verified holiday list refuses every NEW entry, but a
position that is open must still be watched, protected and exited, so
:func:`management_session_phase` answers on weekday hours alone for those dates
and never invents a holiday. The holiday lists and special sessions live in
:mod:`app.core.exchange_calendar`, the one table every calendar reads; adding a
year means adding it there. Until then 2028 and later stay entry-refused.

Special sessions (Muhurat): during the published window the exchange is open,
so :func:`is_market_open` and :func:`is_management_session` say so and open
positions are protected, trailed and exited. New automated entries stay
refused (``session_special_muhurat``) unless the operator sets
``STERLING_MUHURAT_NEW_ENTRIES=1``: one thin, hour-long session is not the
market the strategies were validated on.
"""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.exchange_calendar import (
    EXCHANGE_VERIFIED_YEARS,
    PENDING_YEARS,
    holidays_in,
    special_session,
)

_IST = ZoneInfo("Asia/Kolkata")
POLICY_VERSION = "nse-2026-12-31-v3"
CAS_START = date(2026, 8, 3)
PREOPEN_START = date(2026, 9, 7)

#: Calendar years whose holiday list has been verified against the exchange
#: circulars cited above. A date outside these years is not "probably a working
#: day" — it is unknown, and every caller must fail closed on it.
VERIFIED_YEARS = EXCHANGE_VERIFIED_YEARS
_HOLIDAYS = holidays_in(VERIFIED_YEARS)

SUPPORTED_EXCHANGES = frozenset({"NSE", "NFO", "BSE", "BFO"})

#: ``session_phase`` for a date the verified calendar cannot answer.
PHASE_CALENDAR_UNKNOWN = "calendar_unknown"
#: ``management_session_phase`` when the calendar cannot answer but it is a weekday
#: inside the continuous session: open positions are managed, nothing new is opened.
PHASE_CONTINUOUS_UNVERIFIED = "continuous_unverified"
#: Warn this many days before the last verified year ends.
CALENDAR_RUNWAY_WARN_DAYS = 60
#: ``session_phase`` inside a special session's continuous window (Muhurat).
PHASE_SPECIAL_CONTINUOUS = "special_continuous"
#: ``session_phase`` in a special session's pre-open (never authorizes orders).
PHASE_SPECIAL_PREOPEN = "special_preopen"
#: Entry refusal inside a special session unless the operator opts in.
REASON_SPECIAL_SESSION = "session_special_muhurat"
#: Operator opt-in for new automated entries during a special session.
SPECIAL_SESSION_ENTRIES_ENV = "STERLING_MUHURAT_NEW_ENTRIES"


def special_session_entries_allowed() -> bool:
    """Has the operator opted in to new automated entries during Muhurat? Default no."""
    return (os.environ.get(SPECIAL_SESSION_ENTRIES_ENV) or "").strip().lower() in {
        "1", "true", "yes", "on"}


def pending_calendar_note() -> str:
    """Why the next year is not loaded yet (empty when nothing is pending)."""
    if not VERIFIED_YEARS:
        return ""
    return PENDING_YEARS.get(max(VERIFIED_YEARS) + 1, "")


def calendar_covers(day: date) -> bool:
    """Is ``day`` inside the verified holiday calendar?"""
    return day.year in VERIFIED_YEARS


def is_trading_day(day: date, exchange: str = "NFO") -> bool:
    """Day-level session question, with no time-of-day component.

    Raises when the calendar cannot answer, rather than returning ``False``:
    "not a trading day" and "I do not know" lead to opposite decisions, and
    collapsing them would let an unknown date silently shorten a holding
    period.
    """
    if exchange.upper() not in SUPPORTED_EXCHANGES:
        raise ValueError(f"unsupported session exchange: {exchange}")
    if not calendar_covers(day):
        raise LookupError(
            f"holiday calendar does not cover {day.isoformat()}; verified years "
            f"are {sorted(VERIFIED_YEARS)}"
        )
    return day.weekday() < 5 and day not in _HOLIDAYS


def _local(now: datetime | None = None) -> datetime:
    value = now if now is not None else datetime.now(_IST)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("session timestamps must be timezone-aware")
    return value.astimezone(_IST)


def continuous_close(day: date, exchange: str = "NFO", *, cas_eligible: bool = False) -> time:
    exchange = exchange.upper()
    if exchange not in {"NSE", "NFO", "BSE", "BFO"}:
        raise ValueError(f"unsupported session exchange: {exchange}")
    if day >= CAS_START:
        if exchange == "NFO":
            return time(15, 40)
        if exchange == "NSE" and cas_eligible:
            return time(15, 15)
    # BSE retains its legacy bound until its separate policy is verified.
    return time(15, 30)


def session_phase(now: datetime | None = None, *, exchange: str = "NFO",
                  cas_eligible: bool = False) -> str:
    t = _local(now)
    exchange = exchange.upper()
    if t.year not in VERIFIED_YEARS or exchange not in SUPPORTED_EXCHANGES:
        return "calendar_unknown"
    special = special_session(t.date())
    if special is not None:
        clock = t.time()
        close = continuous_close(t.date(), exchange, cas_eligible=cas_eligible)
        if special.open_time <= clock < close:
            return PHASE_SPECIAL_CONTINUOUS
        if exchange in {"NSE", "NFO"} and special.preopen_start <= clock < special.open_time:
            return PHASE_SPECIAL_PREOPEN
        return "closed"
    if t.weekday() >= 5 or t.date() in _HOLIDAYS:
        return "closed"
    clock = t.time()
    if time(9, 15) <= clock < continuous_close(t.date(), exchange, cas_eligible=cas_eligible):
        return "continuous"
    if exchange in {"NSE", "NFO"} and time(9) <= clock < time(9, 15):
        if t.date() < PREOPEN_START:
            return "preopen_legacy"
        if clock < time(9, 5):
            return "preopen_market_limit"
        if clock < time(9, 8):
            return "preopen_limit"
        if clock < time(9, 10):
            return "preopen_random_or_matching"
        return "preopen_matching" if clock < time(9, 12) else "preopen_buffer"
    if exchange == "NSE" and cas_eligible and t.date() >= CAS_START:
        for end, phase in ((time(15, 20), "cas_transition"),
                           (time(15, 25), "cas_market_limit"),
                           (time(15, 28), "cas_limit"),
                           (time(15, 30), "cas_random_or_matching"),
                           (time(15, 35), "cas_matching")):
            if time(15, 15) <= clock < end:
                return phase
    return "closed"


def is_market_open(now: datetime | None = None, *, exchange: str = "NFO",
                   cas_eligible: bool = False, include_special: bool = True) -> bool:
    """Is the continuous market trading? A special session (Muhurat) counts unless
    ``include_special`` is False; whether it may originate entries is a separate
    question answered by :func:`entry_block_reason`."""
    phase = session_phase(now, exchange=exchange, cas_eligible=cas_eligible)
    if phase == PHASE_SPECIAL_CONTINUOUS:
        return include_special
    return phase == "continuous"


def is_special_session(now: datetime | None = None, *, exchange: str = "NFO",
                       cas_eligible: bool = False) -> bool:
    """Is a special session's continuous window (Muhurat) open right now?"""
    return session_phase(now, exchange=exchange,
                         cas_eligible=cas_eligible) == PHASE_SPECIAL_CONTINUOUS


def management_session_phase(now: datetime | None = None, *, exchange: str = "NFO",
                             cas_eligible: bool = False) -> str:
    """Session phase for managing a position that is ALREADY open.

    Identical to :func:`session_phase` wherever the calendar is verified. Where it
    is not (a year beyond ``VERIFIED_YEARS``) it answers ``continuous_unverified``
    on a weekday inside the continuous session instead of ``calendar_unknown``, so
    exits, protection and reconciliation keep running. No holiday is assumed: on an
    unlisted exchange holiday the broker simply has no market, and the caller's own
    data-gap handling applies. New entries never use this; they stay on
    :func:`session_phase` and are refused for an unverified date.
    """
    phase = session_phase(now, exchange=exchange, cas_eligible=cas_eligible)
    if phase != PHASE_CALENDAR_UNKNOWN:
        return phase
    t = _local(now)
    if exchange.upper() not in SUPPORTED_EXCHANGES or calendar_covers(t.date()):
        return PHASE_CALENDAR_UNKNOWN
    if t.weekday() >= 5:
        return "closed"
    close = continuous_close(t.date(), exchange, cas_eligible=cas_eligible)
    if time(9, 15) <= t.time() < close:
        return PHASE_CONTINUOUS_UNVERIFIED
    return "closed"


def is_management_session(now: datetime | None = None, *, exchange: str = "NFO",
                          cas_eligible: bool = False) -> bool:
    """Should open positions be managed right now? See :func:`management_session_phase`."""
    return management_session_phase(now, exchange=exchange, cas_eligible=cas_eligible) in {
        "continuous", PHASE_SPECIAL_CONTINUOUS, PHASE_CONTINUOUS_UNVERIFIED}


def last_session_close(now: datetime | None = None, *, exchange: str = "NFO",
                       lookback_days: int = 14) -> datetime | None:
    """The most recent continuous-session close at or before ``now``.

    Used to decide whether a closed-market refresh already happened. A day the
    verified calendar cannot answer falls back to the weekday test (it can only
    report a close that did not happen, i.e. ask for one refresh too many).
    Returns ``None`` when no close is found inside ``lookback_days``.
    """
    t = _local(now)
    for offset in range(max(1, lookback_days) + 1):
        day = t.date() - timedelta(days=offset)
        if day.year in VERIFIED_YEARS:
            traded = special_session(day) is not None or (
                day.weekday() < 5 and day not in _HOLIDAYS)
        else:
            traded = day.weekday() < 5
        if not traded:
            continue
        close = datetime.combine(day, continuous_close(day, exchange), tzinfo=_IST)
        if close <= t:
            return close
    return None


def tick_is_fresh(last_tick_ms: int, now: datetime | None = None, *,
                  max_age_ms: int = 60_000, exchange: str = "NFO") -> bool:
    """A tick is fresh only while the market is trading AND it is recent.

    Kite answers a subscription with a snapshot tick even on a closed market, so
    "a tick arrived 20s ago" on a Sunday says nothing about a live feed.
    """
    if not last_tick_ms or last_tick_ms <= 0:
        return False
    t = _local(now)
    if not is_management_session(t, exchange=exchange):
        return False
    age = int(t.timestamp() * 1000) - int(last_tick_ms)
    return 0 <= age <= max_age_ms


def calendar_runway_days(today: date | None = None) -> int:
    """Days from ``today`` to the end of the last verified year (negative once past it)."""
    day = today if today is not None else datetime.now(_IST).date()
    return (date(max(VERIFIED_YEARS), 12, 31) - day).days


def minutes_to_close(now: datetime | None = None, *, exchange: str = "NFO",
                     cas_eligible: bool = False) -> float | None:
    t = _local(now)
    if not is_market_open(t, exchange=exchange, cas_eligible=cas_eligible):
        return None
    close = datetime.combine(t.date(), continuous_close(t.date(), exchange,
                             cas_eligible=cas_eligible), tzinfo=_IST)
    return (close - t).total_seconds() / 60


def entry_block_reason(now: datetime | None = None, *, exchange: str = "NFO",
                       cash_signal: bool = False, buffer_minutes: int = 0) -> str:
    """Require continuous traded market and continuous signal source.

    Cash/index feeds can contain auction observations after 15:15. Stop
    cash-derived origination there; held derivatives retain stop monitoring.
    """
    t = _local(now)
    phase = session_phase(t, exchange=exchange)
    if phase == PHASE_SPECIAL_CONTINUOUS:
        if not special_session_entries_allowed():
            return REASON_SPECIAL_SESSION
    elif phase != "continuous":
        return f"session_{phase}"
    if cash_signal and t.date() >= CAS_START and t.time() >= time(15, 15):
        return "cash_signal_auction"
    remaining = minutes_to_close(t, exchange=exchange)
    if cash_signal and t.date() >= CAS_START:
        cash_close = t.replace(hour=15, minute=15, second=0, microsecond=0)
        remaining = min(remaining, (cash_close - t).total_seconds() / 60)
    if remaining <= max(0, buffer_minutes):
        return "entry_close_buffer"
    return ""
