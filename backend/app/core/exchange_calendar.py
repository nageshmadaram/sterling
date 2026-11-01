"""The one table of NSE/BSE trading holidays and special sessions.

Every calendar in Sterling reads this module: the session policy
(``services/kite_engine/market_hours.py``), the Navigator/Snapback calendar
(``services/navigator/calendar.py``) and the Gamma-Unwind reference calendar
(``engines/gamma_move/selection.py``). They used to carry three hand-copied
lists, and a year added to one but not the others would surface as a mystery
force-exit or a refused entry on a normal trading day.

Sources
-------
2026: NSE circulars CMTR/71775 and CMTR/72260 (trading holidays), verified
2026-09-05. BSE equity and equity-derivative holidays are the same dates.
2025: two secondary aggregators that agreed exactly (cleartax, groww), fetched
2026-07-27. Kept for Navigator/Snapback history only; it is NOT an
exchange-verified year for the session policy.

Adding a year
-------------
1. Copy the dates from the exchange's own circular (nseindia.com > Circulars,
   "Trading holidays for the calendar year YYYY"), not from an aggregator.
2. Add them to ``HOLIDAYS_BY_YEAR`` and the year to ``EXCHANGE_VERIFIED_YEARS``.
3. Remove the year from ``PENDING_YEARS``.

Until then every caller fails closed for that year: new entries are refused
(``calendar_unknown`` / ``CALENDAR_UNKNOWN``) and open positions are still
managed on weekday hours (``market_hours.management_session_phase``).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from typing import Final, Iterable, Mapping

_NSE_HOLIDAYS_2025: Final[frozenset[date]] = frozenset({
    date(2025, 2, 26),   # Mahashivratri
    date(2025, 3, 14),   # Holi
    date(2025, 3, 31),   # Id-Ul-Fitr
    date(2025, 4, 10),   # Shri Mahavir Jayanti
    date(2025, 4, 14),   # Dr. Baba Saheb Ambedkar Jayanti
    date(2025, 4, 18),   # Good Friday
    date(2025, 5, 1),    # Maharashtra Day
    date(2025, 8, 15),   # Independence Day
    date(2025, 8, 27),   # Ganesh Chaturthi
    date(2025, 10, 2),   # Mahatma Gandhi Jayanti / Dussehra
    date(2025, 10, 21),  # Diwali Laxmi Pujan
    date(2025, 10, 22),  # Balipratipada
    date(2025, 11, 5),   # Prakash Gurpurb Sri Guru Nanak Dev
    date(2025, 12, 25),  # Christmas
})

_NSE_HOLIDAYS_2026: Final[frozenset[date]] = frozenset({
    date(2026, 1, 15),   # Municipal Corporation Election - Maharashtra
    date(2026, 1, 26),   # Republic Day
    date(2026, 3, 3),    # Holi
    date(2026, 3, 26),   # Shri Ram Navami
    date(2026, 3, 31),   # Shri Mahavir Jayanti
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Baba Saheb Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 5, 28),   # Bakri Id
    date(2026, 6, 26),   # Muharram
    date(2026, 9, 14),   # Ganesh Chaturthi
    date(2026, 10, 2),   # Mahatma Gandhi Jayanti
    date(2026, 10, 20),  # Dussehra
    date(2026, 11, 10),  # Diwali - Balipratipada
    date(2026, 11, 24),  # Prakash Gurpurb Sri Guru Nanak Dev
    date(2026, 12, 25),  # Christmas
})

#: Every holiday list Sterling knows, by calendar year.
HOLIDAYS_BY_YEAR: Final[Mapping[int, frozenset[date]]] = {
    2025: _NSE_HOLIDAYS_2025,
    2026: _NSE_HOLIDAYS_2026,
    # TODO(operator): 2027. NSE had not published its 2027 trading-holiday
    # circular as of 2026-11-01 (the 2026 list came out in December 2025), and
    # the third-party 2027 lists disagree with each other. Do not guess: add the
    # dates here from the NSE circular once it is out, then add 2027 to
    # EXCHANGE_VERIFIED_YEARS and remove it from PENDING_YEARS.
}

#: Years whose list was checked against the exchange's own circular. Only these
#: answer the session policy; any other year is "calendar unknown" for entries.
EXCHANGE_VERIFIED_YEARS: Final[frozenset[int]] = frozenset({2026})

#: Years an operator still has to load, and why. Reported by the runway alert.
PENDING_YEARS: Final[Mapping[int, str]] = {
    2027: "NSE 2027 trading-holiday circular not yet published or verified "
          "(expected December 2026); entries stop on 1 Jan 2027 until it is added",
}


@dataclass(frozen=True)
class SpecialSession:
    """A one-off exchange session on a day that is otherwise closed (Muhurat).

    ``open_time`` is the start of continuous trading. The session closes at the
    exchange's normal continuous close for that segment (NFO 15:40, NSE CAS
    15:15, otherwise 15:30), which is what the 2026 Muhurat circulars publish.
    """

    day: date
    kind: str
    open_time: time
    preopen_start: time
    source: str


#: Special sessions, by date. A date absent here is never assumed to have one.
SPECIAL_SESSIONS: Final[Mapping[date, SpecialSession]] = {
    date(2026, 11, 8): SpecialSession(
        day=date(2026, 11, 8),
        kind="muhurat",
        # Pre-open 14:05-14:20, continuous from 14:20; F&O to 15:40, cash
        # non-CAS to 15:30, CAS scrips 15:15.
        open_time=time(14, 20),
        preopen_start=time(14, 5),
        source=(
            "NSE circulars CMTR76941 (CM) and FAOP76940 (F&O), 19 Oct 2026, as "
            "reported by Kotak Neo and Arihant Plus; the PDFs themselves were "
            "not retrieved. Operator: confirm the times against the circulars."
        ),
    ),
}


def holidays_for(year: int) -> frozenset[date]:
    """The holiday list for ``year``. Raises ``LookupError`` if Sterling has none."""
    try:
        return HOLIDAYS_BY_YEAR[year]
    except KeyError:
        raise LookupError(f"no holiday list for {year}") from None


def holidays_in(years: Iterable[int]) -> frozenset[date]:
    """Union of the lists for ``years`` (every year must have one)."""
    out: set[date] = set()
    for year in years:
        out |= holidays_for(year)
    return frozenset(out)


def special_session(day: date) -> SpecialSession | None:
    """The special session on ``day``, if one is published."""
    return SPECIAL_SESSIONS.get(day)


__all__ = [
    "EXCHANGE_VERIFIED_YEARS",
    "HOLIDAYS_BY_YEAR",
    "PENDING_YEARS",
    "SPECIAL_SESSIONS",
    "SpecialSession",
    "holidays_for",
    "holidays_in",
    "special_session",
]
