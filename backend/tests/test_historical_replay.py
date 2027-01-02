import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services import historical_replay as core, pcr_historical_replay as p

D = date(2026,12,31)
BAR = ["2026-12-31T15:00:00+05:30", 1, 2, 1, 2, 100, 50]


def test_reject_ambiguous_time_and_invalid_prices():
    feed = core.MinuteFeed(None,D,D,None)
    with pytest.raises(ValueError):
        feed.validate([BAR,BAR])
    with pytest.raises(ValueError):
        feed.validate([[BAR[0][:19],*BAR[1:]]])
    assert feed.validate([[BAR[0],1,1,1,3,100]]) == {}


async def test_cache_is_scoped_and_permission_rechecked():
    client = SimpleNamespace(get_historical=AsyncMock(return_value={"candles":[BAR]}))
    async def evaluate(feed):
        assert await feed.get(1) is await feed.get(1)
        return {}
    for owner in ("first","second"):
        assert (await core.replay(owner,client,D,D,lambda:None,evaluate))["requested"] == 1
    assert client.get_historical.await_count == 2
    with pytest.raises(ValueError):
        await core.replay("first",client,D,D+timedelta(days=7),lambda:None,evaluate)
    with pytest.raises(PermissionError):
        await p.run("first","bad",client,D,D,[("NFO","ABC","2027-01-05")])


async def test_serialize_and_release_after_failure():
    busy = False
    async def step(feed):
        nonlocal busy
        assert not busy
        busy = True
        await asyncio.sleep(.01)
        busy = False
        return {}
    await asyncio.gather(*(core.replay("same",None,D,D,lambda:None,step) for _ in range(2)))
    async def fail(feed):
        raise PermissionError
    with pytest.raises(PermissionError):
        await core.replay("same",None,D,D,lambda:None,fail)
    assert not core.scheduler._gates


def test_overnight_no_future_high_and_missing_minute():
    t = p.datetime(2026,12,31,9,15,tzinfo=p.IST)
    spot = {t+timedelta(minutes=i): BAR for i in range(348)}
    hit = dict(close="2026-12-31T15:03:00+05:30",side="call")
    plan = dict(btst=dict(min_close_location=.7))
    spot[t+timedelta(minutes=348)] = [None,1,99,1,1]
    assert p.overnight(plan,hit,spot)
    del spot[t]
    assert p.overnight(plan,hit,spot) is None


async def test_missing_contracts_are_not_negative_signals(monkeypatch):
    monkeypatch.setattr(p.accounts,"client_is_current",lambda *a,**k:True)
    monkeypatch.setattr(p.rotation,"enrollment",lambda *a:p.rotation.EXTRA)
    client = SimpleNamespace(_account_id="a",get_pcr_instrument_master=AsyncMock(return_value=[]))
    report = await p.run("o","a",client,D,D,[("NFO","X","2027-01-05")])
    assert len(report["checks"][str(D)]) == 5
    assert not report["entries_verified"]
    assert "error" in next(iter(report["results"].values()))
    assert report["checks"][str(D)]["Dual"]["same_day_plans_in_master"] == 0


async def test_job_uses_authorized_readonly_sample(monkeypatch):
    from app.services import pcr_replay_job, db
    from contextlib import nullcontext
    import json
    client = SimpleNamespace(_account_id="a",get_pcr_instrument_master=AsyncMock(return_value=[]))
    monkeypatch.setenv(p.rotation.ENV,json.dumps([dict(owner="o",account="a")]))
    monkeypatch.setattr(db,"begin_maintenance_inspection",lambda:None)
    monkeypatch.setattr(p.accounts,"bootstrap",lambda:None)
    monkeypatch.setattr(p.accounts,"get_active",lambda o:SimpleNamespace(id="a",is_paper=False,connected=True,token_is_live=True))
    monkeypatch.setattr(p.accounts,"client_is_current",lambda *a,**k:True)
    monkeypatch.setattr(p.rotation,"enrollment",lambda *a:p.rotation.EXTRA)
    monkeypatch.setattr(p.accounts,"acquire_client",AsyncMock(return_value=client))
    release = AsyncMock()
    monkeypatch.setattr(p.accounts,"release_client",release)
    def query(sql, params):
        assert params == ("o","a",str(D),str(D))
        return SimpleNamespace(fetchall=lambda:[("BFO","SENSEX","2027-01-07")])
    monkeypatch.setattr(db,"open_existing_readonly",lambda path:nullcontext(SimpleNamespace(execute=query)))
    report = await pcr_replay_job.execute(D,D)
    assert "BFO/SENSEX/2027-01-07" in report["results"]
    release.assert_awaited_once_with("a")
