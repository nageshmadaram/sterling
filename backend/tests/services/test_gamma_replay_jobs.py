import asyncio
from datetime import date
from unittest.mock import AsyncMock,Mock
import pytest
from app.services import gamma_move_replay_jobs as jobs
from app.engines.gamma_move import GammaMoveConfig

@pytest.mark.asyncio
async def test_duplicate_history_jobs_share_work_and_owner_status_is_isolated(monkeypatch):
    gate=asyncio.Event();calls=[]
    async def replay(uid,day,cfg):
        calls.append(uid);await gate.wait()
        return {'day':day.isoformat(),'complete':False,'issue':'Option OI missing','signals':[],'watchlist':[]}
    saved=Mock();monkeypatch.setattr('app.services.gamma_move_historical.replay_day',replay);monkeypatch.setattr('app.services.gamma_move_history.record_replay',saved)
    day=date(2026,12,28);a=jobs.start('owner-a',day,GammaMoveConfig());b=jobs.start('owner-a',day,GammaMoveConfig())
    assert a['job_id']==b['job_id']
    assert jobs.status('owner-b',day,a['job_id'])['state']=='interrupted'
    task=jobs._tasks[jobs._key('owner-a',day)];gate.set();await task
    assert calls==['owner-a'] and saved.call_count==1
    assert jobs.status('owner-a',day,a['job_id'])['state']=='partial'

@pytest.mark.asyncio
async def test_failed_job_never_commits_or_claims_complete(monkeypatch):
    replay=AsyncMock(side_effect=RuntimeError('broker unavailable'));saved=Mock()
    monkeypatch.setattr('app.services.gamma_move_historical.replay_day',replay);monkeypatch.setattr('app.services.gamma_move_history.record_replay',saved)
    day=date(2026,12,24);a=jobs.start('failure-owner',day,GammaMoveConfig());await jobs._tasks[jobs._key('failure-owner',day)]
    assert jobs.status('failure-owner',day,a['job_id'])['state']=='failed';saved.assert_not_called()

@pytest.mark.asyncio
async def test_owner_history_days_run_serially_and_cancellation_is_explicit(monkeypatch):
    gate=asyncio.Event();entered=[]
    async def replay(uid,day,cfg):entered.append(day);await gate.wait();return {'day':day.isoformat(),'complete':True}
    monkeypatch.setattr('app.services.gamma_move_historical.replay_day',replay);monkeypatch.setattr('app.services.gamma_move_history.record_replay',Mock())
    first=date(2026,12,23);second=date(2026,12,24)
    jobs.start('serial-owner',first,GammaMoveConfig());jobs.start('serial-owner',second,GammaMoveConfig())
    a=jobs._tasks[jobs._key('serial-owner',first)];b=jobs._tasks[jobs._key('serial-owner',second)]
    await asyncio.sleep(0);assert entered==[first]
    b.cancel()
    with pytest.raises(asyncio.CancelledError):await b
    assert jobs.status('serial-owner',second)['state']=='interrupted'
    gate.set();await a;assert jobs.status('serial-owner',first)['state']=='complete'

@pytest.mark.asyncio
async def test_owner_queue_is_bounded_without_cancelling_existing_jobs(monkeypatch):
    gate=asyncio.Event()
    async def replay(uid,day,cfg):await gate.wait();return {'day':day.isoformat(),'complete':True}
    monkeypatch.setattr('app.services.gamma_move_historical.replay_day',replay);monkeypatch.setattr('app.services.gamma_move_history.record_replay',Mock())
    for d in range(1,7):jobs.start('bounded-owner',date(2026,12,d),GammaMoveConfig())
    with pytest.raises(jobs.ReplayQueueFull):jobs.start('bounded-owner',date(2026,12,7),GammaMoveConfig())
    tasks=[task for key,task in jobs._tasks.items() if key[1]=='bounded-owner']
    assert len(tasks)==6
    gate.set();await asyncio.gather(*tasks)

@pytest.mark.asyncio
async def test_expired_history_job_retains_saved_archive_and_explains_retry(monkeypatch):
    from app.services.exchanges.kite.errors import KiteTokenError
    replay=AsyncMock(side_effect=KiteTokenError('expired'));saved=Mock()
    monkeypatch.setattr('app.services.gamma_move_historical.replay_day',replay);monkeypatch.setattr('app.services.gamma_move_history.record_replay',saved)
    day=date(2026,12,28);job=jobs.start('expired-owner',day,GammaMoveConfig());await jobs._tasks[jobs._key('expired-owner',day)]
    result=jobs.status('expired-owner',day,job['job_id'])
    assert result['state']=='failed' and 'Reconnect Kite' in result['message'];saved.assert_not_called()
