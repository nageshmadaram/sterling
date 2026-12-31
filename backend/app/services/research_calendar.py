"""Regular sessions for read-only GTI and Extended PCR research."""
from app.services.kite_engine import market_hours as calendar


def covers(day):
    return calendar.calendar_covers(day)


def regular(day, venue):
    return (covers(day) and calendar.is_trading_day(day, venue)
            and calendar.special_session(day) is None)
