import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock
import pytest
from app.services import stepup_signals as s,stepup_php_capture as capture,db

def test_real_database_readiness_contract_reaches_background_recorder(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls.fromisoformat('2026-12-16T09:20:00+05:30')
    monkeypatch.setattr(s,'datetime',Clock)
    monkeypatch.setattr(db,'_available',True)
    monkeypatch.setattr(s,'is_trading_day',lambda *a:True)
    monkeypatch.setattr(s,'_runtime_session_date',lambda now:now.date())
    acct=SimpleNamespace(id='account',user_id='test',is_paper=False,connected=True,token_is_live=True,last_login_at_ms=1)
    monkeypatch.setattr(s.accounts,'live_accounts',lambda:[acct])
    runner=SimpleNamespace(ticker_subscribed=True,tokens={x:i for i,x in enumerate(s.STEPUP_UNIVERSE_42)},hydrated=set(s.STEPUP_UNIVERSE_42))
    monkeypatch.setattr(s,'_runners',{('test','account'):runner})
    monkeypatch.setattr(s,'_runner_needs_refresh',lambda *a:False)
    monkeypatch.setattr(s,'_next_minute_refresh_due',lambda *a:False)
    subscription=AsyncMock();recorder=AsyncMock()
    monkeypatch.setattr(s,'_ensure_ticker_subscription',subscription)
    monkeypatch.setattr(s,'_drain_live_ticks',Mock())
    monkeypatch.setattr(capture,'record_runner',recorder)
    monkeypatch.setattr(s.asyncio,'sleep',AsyncMock(side_effect=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):asyncio.run(s.supervise())
    subscription.assert_awaited_once_with(runner)
    recorder.assert_awaited_once_with(runner)

def test_recorded_row_keeps_its_actual_hydration_source():
    runner=s.SessionRunner('test','account',1,'2026-12-16')
    runner.tokens={'BSE':1};runner.hydrated={'BSE'};runner.data_sources={'BSE':'hybrid_tape_and_1m'}
    runner.engine.seed_from_open_bar(symbol='BSE',session_date='2026-12-16',session_open=4090,bar0_close=4091,ts='09:16:00')
    row=capture.snapshot(runner,datetime.fromisoformat('2026-12-16T09:20:00+05:30'))['rows'][0]
    assert row['entry']==4090 and row['exit']==4135
    assert row['data_source']=='hybrid_tape_and_1m'
    assert row['last_observation_time']=='09:16:00'
