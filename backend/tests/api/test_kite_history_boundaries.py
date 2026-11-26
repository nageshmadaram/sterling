from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from freezegun import freeze_time

from app.api.v1.endpoints import backtest
from app.schemas.backtest import UnifiedBacktestRequest


IST = ZoneInfo("Asia/Kolkata")
SESSION_START = datetime(2026, 11, 23, 9, 15, tzinfo=IST)


class KiteHistory:
    def __init__(self, start, *, minutes=5, count=20):
        self.rows = [
            [(start + timedelta(minutes=i * minutes)).isoformat(), 100, 102, 99, 101, 10]
            for i in range(count)
        ]

    async def get_historical(self, token, interval, start, end):
        assert token == 256265
        assert interval == "5minute"
        return {"candles": self.rows}


async def fetch(kite):
    user = SimpleNamespace(user_id="history-owner", view="live")
    async def owner_client(context):
        assert context.user_id == "history-owner"
        return kite
    body = UnifiedBacktestRequest(symbol="NIFTY 50", lookback_days=7, timeframe="5m")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(backtest, "_history_kite_client", owner_client)
        return await backtest._load_backtest_candles(body, user)


@pytest.mark.asyncio
@freeze_time("2026-11-25 05:34:00Z")
async def test_accepts_completed_regular_session_history():
    rows, source = await fetch(KiteHistory(SESSION_START))
    assert len(rows) == 20
    assert source == "ZERODHA_KITE"
    assert rows[0]["timestamp"] == SESSION_START.isoformat()


@pytest.mark.asyncio
@freeze_time("2026-11-25 05:34:00Z")
@pytest.mark.parametrize(
    "start, minutes, reason",
    [
        (SESSION_START - timedelta(days=60), 5, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
        (SESSION_START + timedelta(days=3), 5, "HISTORICAL_CANDLE_OUTSIDE_REQUEST_WINDOW"),
        (SESSION_START + timedelta(days=1), 5, "HISTORICAL_CANDLE_OUTSIDE_SESSION"),
        (SESSION_START.replace(hour=18), 5, "HISTORICAL_CANDLE_OUTSIDE_SESSION"),
        (SESSION_START, 1, "HISTORICAL_CANDLE_TIMEFRAME_MISMATCH"),
    ],
)
async def test_rejects_evidence_outside_requested_kite_contract(start, minutes, reason):
    with pytest.raises(HTTPException) as exc:
        await fetch(KiteHistory(start, minutes=minutes))
    assert exc.value.status_code == 503
    assert exc.value.detail == reason


@pytest.mark.asyncio
@freeze_time("2026-11-25 05:34:00Z")
async def test_excludes_current_unfinished_bar():
    today = SESSION_START + timedelta(days=2)
    rows, _ = await fetch(KiteHistory(today, count=22))
    assert rows[-1]["timestamp"] == today.replace(hour=10, minute=55).isoformat()
    assert len(rows) == 21


def test_history_retains_validated_shortened_session_close_not_a_full_hour():
    from app.services.market_data.replay_history import validate_history
    days=[datetime(2026,11,19,9,15,tzinfo=IST),datetime(2026,11,20,9,15,tzinfo=IST),datetime(2026,11,23,9,15,tzinfo=IST)]
    rows=[dict(timestamp=(day+timedelta(hours=i)).isoformat(),open=100,high=102,low=99,close=101,volume=10)
          for day in days for i in range(7)]
    result=validate_history(rows,provider='kite',symbol='NIFTY 50',timeframe='1h',
        window_start=days[0],window_end=datetime(2026,11,23,15,30,tzinfo=IST),
        as_of=datetime(2026,11,23,16,0,tzinfo=IST))
    assert len(result)==21
    assert result[-1]['timestamp']=='2026-11-23T15:15:00+05:30'
    assert result[-1]['bar_close_timestamp']=='2026-11-23T15:30:00+05:30'
