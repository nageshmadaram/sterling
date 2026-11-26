"""Validate provider history at the unified replay boundary, not at trade admission."""
from datetime import datetime, time, timedelta
from math import isfinite
from zoneinfo import ZoneInfo

from fastapi import HTTPException

IST = ZoneInfo("Asia/Kolkata")
KITE_INTERVALS = {
    "1m": ("minute", 1), "3m": ("3minute", 3), "5m": ("5minute", 5),
    "15m": ("15minute", 15), "30m": ("30minute", 30),
    "1h": ("60minute", 60), "day": ("day", None),
}


def historical_now() -> datetime:
    return datetime.now(IST).replace(microsecond=0)


def _kite_candle_close(ts: datetime, exchange: str, minutes: int | None) -> datetime:
    from app.core.exchange_calendar import special_session
    from app.services.kite_engine import market_hours

    day = ts.date()
    special = special_session(day)
    session_open = datetime.combine(day, special.open_time if special else time(9, 15), IST)
    phase = market_hours.session_phase(session_open, exchange=exchange)
    if phase == market_hours.PHASE_CALENDAR_UNKNOWN:
        raise HTTPException(status_code=503, detail="HISTORICAL_SESSION_CALENDAR_UNAVAILABLE")
    if phase not in ("continuous", market_hours.PHASE_SPECIAL_CONTINUOUS):
        raise HTTPException(status_code=503, detail="HISTORICAL_CANDLE_OUTSIDE_SESSION")
    session_close = datetime.combine(day, market_hours.continuous_close(day, exchange), IST)
    if minutes is None:
        # Daily candles may be date-labelled or session-open-labelled.
        if ts.time() not in (time(0), session_open.time()):
            raise HTTPException(status_code=503, detail="HISTORICAL_CANDLE_TIMEFRAME_MISMATCH")
        return session_close
    if not session_open <= ts < session_close:
        raise HTTPException(status_code=503, detail="HISTORICAL_CANDLE_OUTSIDE_SESSION")
    interval = timedelta(minutes=minutes)
    if (ts - session_open) % interval:
        raise HTTPException(status_code=503, detail="HISTORICAL_CANDLE_TIMEFRAME_MISMATCH")
    return min(ts + interval, session_close)


def validate_history(candles: list, *, provider: str, symbol: str, timeframe: str,
                     window_start: datetime, window_end: datetime, as_of: datetime) -> list[dict]:
    """Validate bounds and OHLCV; for Kite, require completed session-aligned bars.

    TrueData timestamp-label semantics have not been established, so no Kite
    session/closure assumption is applied to it. Coverage completeness is not
    implied for either provider. Naive timestamps retain the adapter's IST contract.
    """
    kite = provider in {"kite", "auto"}
    if provider not in {"kite", "auto", "truedata"}:
        raise HTTPException(status_code=422, detail="UNSUPPORTED_HISTORICAL_PROVIDER")
    if kite and timeframe not in KITE_INTERVALS:
        raise HTTPException(status_code=422, detail="UNSUPPORTED_HISTORICAL_TIMEFRAME")
    minutes = KITE_INTERVALS[timeframe][1] if kite else None
    exchange = "BSE" if symbol == "SENSEX" else "NSE"
    previous = None
    complete = []
    for row in candles:
        try:
            if not isinstance(row, dict):
                raise ValueError("invalid candle")
            raw_ts = row.get("timestamp")
            if not isinstance(raw_ts, (str, datetime)):
                raise ValueError("missing timestamp")
            if isinstance(raw_ts, str) and len(raw_ts.strip()) <= 10 and (not kite or minutes is not None):
                raise ValueError("intraday candle requires a time")
            ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")) if isinstance(raw_ts, str) else raw_ts
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=IST)
            ts = ts.astimezone(IST)
            values = [row[k] for k in ("open", "high", "low", "close", "volume")]
            if any(isinstance(value, bool) for value in values):
                raise ValueError("boolean OHLCV")
            o, h, l, c, v = map(float, values)
            if not all(isfinite(x) for x in (o, h, l, c, v)):
                raise ValueError("non-finite candle")
            if min(o, h, l, c) <= 0 or l > min(o, c) or h < max(o, c) or v < 0:
                raise ValueError("invalid OHLCV")
            if previous is not None and (ts <= previous or (kite and minutes is None and ts.date() == previous.date())):
                raise ValueError("duplicate or unordered timestamps")
            previous = ts
        except (KeyError, ValueError, TypeError, OverflowError):
            raise HTTPException(status_code=503, detail="INVALID_HISTORICAL_CANDLE") from None
        if not window_start <= ts <= min(window_end, as_of):
            raise HTTPException(status_code=503, detail="HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW")
        closing = _kite_candle_close(ts, exchange, minutes) if kite else None
        if closing is not None and closing > as_of:
            continue
        normalized = {**row, "timestamp": ts.isoformat(), "open": o, "high": h,
                      "low": l, "close": c, "volume": v}
        if closing is not None:
            normalized["bar_close_timestamp"] = closing.isoformat()
        else:
            # Do not retain an unverified caller/provider assertion as validated
            # closing-time metadata; TrueData label semantics remain unestablished.
            normalized.pop("bar_close_timestamp", None)
        complete.append(normalized)
    if len(complete) < 20:
        raise HTTPException(status_code=503, detail="HISTORICAL_DATA_UNAVAILABLE: fewer than 20 usable bars")
    return complete
