from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.services.market_data.replay_history import IST, validate_history

AS_OF = datetime(2026, 11, 25, 11, 4, tzinfo=IST)
START = datetime(2026, 11, 23, 9, 15, tzinfo=IST)
WINDOW = datetime(2026, 11, 13, tzinfo=IST)


def bars(start=START, step=5, count=20):
    return [dict(timestamp=(start + timedelta(minutes=i * step)).isoformat(),
                 open=100, high=102, low=99, close=101, volume=10)
            for i in range(count)]


def validate(rows, **overrides):
    kwargs = dict(provider="kite", symbol="NIFTY 50", timeframe="5m",
                  window_start=WINDOW, window_end=AS_OF, as_of=AS_OF)
    kwargs.update(overrides)
    return validate_history(rows, **kwargs)


def test_completed_candles_are_normalized_without_mutating_provider_rows():
    rows = bars()
    rows[0]["timestamp"] = START.astimezone(__import__("datetime").timezone.utc).isoformat()
    normalized = validate(rows)
    assert len(normalized) == 20
    assert normalized[0]["timestamp"] == START.isoformat()
    assert rows[0]["timestamp"].endswith("+00:00")


@pytest.mark.parametrize("start,step,reason", [
    (START - timedelta(days=60), 5, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
    (START + timedelta(days=3), 5, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
    (START + timedelta(days=1), 5, "HISTORICAL_CANDLE_OUTSIDE_SESSION"),
    (START.replace(hour=18), 5, "HISTORICAL_CANDLE_OUTSIDE_SESSION"),
    (START, 1, "HISTORICAL_CANDLE_TIMEFRAME_MISMATCH"),
    (START.replace(minute=16), 5, "HISTORICAL_CANDLE_TIMEFRAME_MISMATCH"),
])
def test_invalid_kite_time_evidence(start, step, reason):
    with pytest.raises(HTTPException) as exc:
        validate(bars(start, step))
    assert exc.value.detail == reason


def test_incomplete_tail_is_excluded():
    today = START + timedelta(days=2)
    rows = validate(bars(today, count=22))
    assert len(rows) == 21
    assert rows[-1]["timestamp"] == today.replace(hour=10, minute=55).isoformat()


def test_insufficient_completed_history_refused():
    with pytest.raises(HTTPException) as exc:
        validate(bars(count=19))
    assert exc.value.detail.startswith("HISTORICAL_DATA_UNAVAILABLE")


@pytest.mark.parametrize("field,value", [
    ("volume", True), ("low", False), ("high", float("inf")),
    ("timestamp", "2026-11-23"), ("low", 103),
])
def test_invalid_candle_fields(field, value):
    rows = bars()
    rows[0][field] = value
    with pytest.raises(HTTPException) as exc:
        validate(rows)
    assert exc.value.detail == "INVALID_HISTORICAL_CANDLE"


def test_duplicate_timestamp_refused():
    rows = bars()
    rows[1]["timestamp"] = rows[0]["timestamp"]
    with pytest.raises(HTTPException) as exc:
        validate(rows)
    assert exc.value.detail == "INVALID_HISTORICAL_CANDLE"


def test_unverified_calendar_refused():
    old = START.replace(year=2025)
    with pytest.raises(HTTPException) as exc:
        validate(bars(old), window_start=old - timedelta(days=1))
    assert exc.value.detail == "HISTORICAL_SESSION_CALENDAR_UNAVAILABLE"


def test_daily_duplicate_date_refused():
    rows = bars(START.replace(hour=0, minute=0), count=20)
    rows[1]["timestamp"] = START.isoformat()
    with pytest.raises(HTTPException) as exc:
        validate(rows, timeframe="day")
    assert exc.value.detail == "INVALID_HISTORICAL_CANDLE"


def test_truedata_preserves_identity_and_validates_window_without_kite_label_assumption():
    rows = bars(START.replace(minute=16))
    assert len(validate(rows, provider="truedata", symbol="RELIANCE")) == 20
    rows[-1]["timestamp"] = (AS_OF + timedelta(minutes=1)).isoformat()
    with pytest.raises(HTTPException) as exc:
        validate(rows, provider="truedata", symbol="RELIANCE")
    assert exc.value.detail == "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"
