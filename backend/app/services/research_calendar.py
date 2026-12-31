"""Regular sessions for read-only GTI and Extended PCR research.

NSE CMTR/78111 and FAOP/78112, BSE notice 20261222-8 (22 Dec 2026).
The 2027 extension confers no entry authority. Exclude special sessions.
"""
from app.services.kite_engine import market_hours as calendar

CLOSED_2027 = {'01-26','03-10','03-22','03-26','04-14','04-15','04-19','05-17','06-16','10-29'}


def covers(day):
    return calendar.calendar_covers(day) or day.year == 2027


def regular(day, venue):
    if calendar.calendar_covers(day):
        return calendar.is_trading_day(day,venue) and calendar.special_session(day) is None
    return day.year == 2027 and day.weekday()<5 and day.strftime('%m-%d') not in CLOSED_2027
