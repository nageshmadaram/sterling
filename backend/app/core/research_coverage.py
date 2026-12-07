"""Session coverage for paired real tapes; equal truncated tapes are incomplete."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from math import isfinite
from typing import Sequence
from zoneinfo import ZoneInfo

from app.services.kite_engine.market_hours import continuous_close, is_trading_day
from app.core.nse_session_rules import (
    POLICY_VERSION, derivative_continuous_close, paired_continuous_close,
)

IST = ZoneInfo("Asia/Kolkata")


def paired_session_coverage(
    underlying: Sequence[Sequence[float]], options: Sequence[Sequence[float]], *,
    start: date, end: date, interval_minutes: int, as_of: datetime,
    underlying_exchange: str = "NSE", option_exchange: str = "NFO",
    contract_kind: str | None = None, option_expiry: date | None = None,
) -> dict:
    """Audit every requested day, including days absent from BOTH responses.

    Inputs use candle-open Unix seconds. The shared continuous session is
    bounded by the earlier exchange close. No timestamp is synthesized into
    either tape, no unknown year is assumed to be a trading year, and failures
    remain in the report even when complete sessions are selected for replay.
    """
    if type(interval_minutes) is not int or interval_minutes <= 0 or interval_minutes > 375:
        raise ValueError("interval_minutes must be a positive intraday interval")
    if as_of.tzinfo is None or end < start or (end - start).days > 3700:
        raise ValueError("bounded dates and a timezone-aware observation are required")
    explicit_contract = contract_kind is not None or option_expiry is not None
    if explicit_contract and (underlying_exchange != "NSE" or option_exchange != "NFO"
                              or contract_kind not in ("index", "stock")
                              or type(option_expiry) is not date or option_expiry < end):
        raise ValueError("verified NSE/NFO contract kind and expiry required for requested range")
    excluded_by_day = Counter()
    excluded_duplicates = set()
    tapes = []
    for label, rows in (("UNDERLYING", underlying), ("OPTION", options)):
        removed = Counter()
        timestamps = []
        invalid_days = set()
        for row in rows:
            if len(row) < 5 or not all(isfinite(float(value)) for value in row[:5]):
                raise ValueError("malformed research candle")
            stamp, op, high, low, close = map(float, row[:5])
            day = datetime.fromtimestamp(stamp, IST).date()
            if not low <= min(op, close) <= max(op, close) <= high or low <= 0:
                invalid_days.add(day)
            # Only remove verified, whole-minute derivative-only observations
            # from a completed ordinary session. Never discard underlying bars,
            # in-window gaps, malformed OHLC, or duplicate evidence.
            if (explicit_contract and label == "OPTION" and interval_minutes == 1
                    and start <= day <= end):
                local = datetime.fromtimestamp(stamp, IST)
                try:
                    trading_day = is_trading_day(day, "NSE") and is_trading_day(day, "NFO")
                except (LookupError, ValueError):
                    trading_day = False
                if trading_day:
                    shared = paired_continuous_close(day, kind=contract_kind, expiry=option_expiry)
                    derivative = derivative_continuous_close(day, kind=contract_kind, expiry=option_expiry)
                    if (shared <= local.time() < derivative and local.second == 0
                            and local.microsecond == 0
                            and as_of >= datetime.combine(day, derivative, IST)):
                        removed[stamp] += 1
                        excluded_by_day[day.isoformat()] += 1
                        if removed[stamp] > 1:
                            excluded_duplicates.add(day)
                        continue
            timestamps.append(stamp)
        by_day = {}
        for stamp in timestamps:
            by_day.setdefault(datetime.fromtimestamp(stamp, IST).date(), Counter())[stamp] += 1
        tapes.append((by_day, invalid_days))
    sessions = []
    accepted = []
    cursor = start
    while cursor <= end:
        reasons = []
        try:
            trading = is_trading_day(cursor, underlying_exchange) and is_trading_day(cursor, option_exchange)
        except (LookupError, ValueError):
            trading = None
            reasons.append("CALENDAR_UNKNOWN")
        if trading is False:
            cursor += timedelta(days=1)
            continue
        expected = set()
        if trading:
            opening = datetime.combine(cursor, time(9, 15), IST)
            close = (paired_continuous_close(cursor, kind=contract_kind, expiry=option_expiry)
                     if explicit_contract else min(continuous_close(cursor, underlying_exchange),
                                                    continuous_close(cursor, option_exchange)))
            closing = datetime.combine(cursor, close, IST)
            if as_of < closing:
                reasons.append("SESSION_IN_PROGRESS")
            tick = opening
            bar_duration = timedelta(minutes=interval_minutes)
            # A candle is eligible only when the entire configured interval
            # fits within the shared continuous session. For 60-minute candles,
            # 15:15–16:15 is NOT a finished hourly bar at the 15:30 close.
            while tick + bar_duration <= closing:
                expected.add(tick.timestamp())
                tick += bar_duration
        counts = []
        for label, (by_day, invalid_days) in zip(("UNDERLYING", "OPTION"), tapes):
            tape = by_day.get(cursor, {})
            actual = set(tape)
            missing = expected - actual
            counts.append(len(missing))
            if missing:
                reasons.append(f"{label}_MISSING_BARS")
            # A complete expected grid is necessary, not sufficient. Off-grid
            # candles can be future data, a different timeframe, or
            # pre/post-market prints; accepting them silently contaminates
            # no-lookahead and forward replay evidence.
            if actual - expected:
                reasons.append(f"{label}_UNEXPECTED_BARS")
            if any(tape[t] > 1 for t in actual) or (label == "OPTION" and cursor in excluded_duplicates):
                reasons.append(f"{label}_DUPLICATE_BARS")
            if cursor in invalid_days:
                reasons.append(f"{label}_INVALID_OHLC")
        complete = not reasons and bool(expected)
        sessions.append({"day": cursor.isoformat(), "complete": complete,
                         "gap_codes": reasons, "expected_bars": len(expected),
                         "missing_underlying": counts[0], "missing_option": counts[1]})
        if complete:
            accepted.extend(sorted(expected))
        cursor += timedelta(days=1)
    return {"schema_version": 1, "sessions": sessions, "accepted_timestamps": accepted,
            **({"normalization_audit": {"policy": POLICY_VERSION,
                "contract_kind": contract_kind, "option_expiry": option_expiry.isoformat(),
                "excluded_option_bars": sum(excluded_by_day.values()),
                "excluded_by_day": dict(excluded_by_day), "synthetic_bars": 0}}
               if explicit_contract else {}),
            "complete_sessions": sum(s["complete"] for s in sessions),
            "requested_sessions": len(sessions),
            "all_sessions_complete": bool(sessions) and all(s["complete"] for s in sessions)}
