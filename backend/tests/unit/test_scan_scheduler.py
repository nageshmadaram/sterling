import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.scan_scheduler import ScanScheduler, Lane

pytestmark = pytest.mark.asyncio


async def test_single_lane_repeats_without_overlap_and_stops_on_scope_change():
    scheduler = ScanScheduler(capacity=1)
    entered, release = asyncio.Event(), asyncio.Event()
    n = 0
    async def sweep(lane):
        nonlocal n
        n += 1
        entered.set()
        await release.wait()
        return n
    def start(scope=1, key="key"):
        return scheduler.ensure(key, scope, sweep, lease=2, interval=.01, describe=str)
    lane = start()
    await entered.wait()
    assert start() is lane and n == 1
    assert start(key="other") is None
    release.set()
    async with asyncio.timeout(1):
        while lane.completed < 2:
            await asyncio.sleep(.005)
    assert lane.latest == 2
    assert start(2) is None and lane.latest is None
    await lane.task
    assert not scheduler.lanes


async def test_expiry_and_retry_do_not_keep_results():
    scheduler = ScanScheduler()
    async def fail(lane):
        raise RuntimeError("private")
    lane = scheduler.ensure("key", (), fail, lease=.05, interval=1, describe=lambda exc:"busy")
    await asyncio.sleep(0)
    assert lane.reason == "busy" and lane.latest is None
    await asyncio.wait_for(lane.task, .5)
    assert not scheduler.lanes


async def test_automatic_board_entitlement_pause_and_heartbeat(monkeypatch):
    from app.api.v1.endpoints import research_workspace as api
    from app.services import pcr_market_board as board, scan_scheduler, pcr_automatic_scan
    scheduler = ScanScheduler()
    monkeypatch.setattr(scan_scheduler, "scheduler", scheduler)
    monkeypatch.setattr(api, "_board_pauses", {})
    user = SimpleNamespace(user_id="o", role="user")
    body = api.BoardSchedule(account_id="a", exchanges=["NFO","BFO"])
    request = object()
    grant = dict(valid_until_ms=4102444700000)
    session = AsyncMock(session_expires_ms=4102444700000, session_version=1)
    monkeypatch.setattr(api, "owned", lambda *args:None)
    monkeypatch.setattr(api, "_background_research_check", lambda *args:session)
    monkeypatch.setattr(api.accounts, "get_active", lambda owner:SimpleNamespace(id="a"))
    monkeypatch.setattr(api.accounts, "_client_identity", lambda active:"same")
    monkeypatch.setattr(board, "permission", lambda *args:grant)
    monkeypatch.setattr(board, "allowed", lambda *args:False)
    monkeypatch.setattr(pcr_automatic_scan, "running", lambda *args:False)
    async def poll(action="watch"):
        body.action=action
        return await api.pcr_market_schedule(body,request,user)
    with pytest.raises(api.HTTPException) as exc:
        await poll()
    assert exc.value.status_code == 403
    grant["auto_board"] = True
    assert (await poll())["state"] == "closed" and not scheduler.lanes
    monkeypatch.setattr(board, "allowed", lambda *args:True)
    result = dict(evaluated_ms=int(api.time.time()*1000),cycle=3)
    worker = AsyncMock(return_value=result)
    monkeypatch.setattr(api,"_scheduled_board_sweep",worker)
    assert (await poll("heartbeat"))["state"]=="running"
    await asyncio.sleep(0)
    lane=next(iter(scheduler.lanes.values()))
    assert (await poll())["latest"] == result
    assert (await poll("heartbeat"))["latest"] is None
    assert worker.await_count == 1
    assert (await poll("pause"))["state"] == "paused"
    await lane.task
    assert (await poll("heartbeat"))["state"] == "paused"
    assert not scheduler.lanes
    assert (await poll("resume"))["state"]=="running"
    lane=next(iter(scheduler.lanes.values()))
    await poll("pause")
    await lane.task


async def test_automatic_samples_keep_basket_and_recheck_authorization(monkeypatch):
    from app.api.v1.endpoints import research_workspace as api
    from app.services import pcr_market_board as board, pcr_foreground_monitor as monitor
    from app.services.pcr_scan_schedule import INTERVAL_SECONDS
    user=SimpleNamespace(user_id="o")
    grant={"auto_board":True}
    lane=Lane((),None,api.time.monotonic()+300)
    lane.wait=AsyncMock(return_value=True)
    session=AsyncMock()
    monkeypatch.setattr(api.accounts,"get_active",lambda owner:object())
    monkeypatch.setattr(api.accounts,"_client_identity",lambda active:"session")
    monkeypatch.setattr(board,"permission",lambda *args:grant)
    ids=[]
    async def read(body,user,check,disconnected):
        await check()
        assert not await disconnected()
        ids.append(body.monitor_id)
        return dict(cycle=len(ids),rows=[{},{}],monitor_id="a"*32)
    monkeypatch.setattr(api,"_board_sample",read)
    async def run():
        return await api._scheduled_board_sweep(lane,user,"a",("NFO","BFO"),grant,session,"session")
    assert (await run())["cycle"]==3
    assert lane.total==2 and ids==[None,"a"*32,"a"*32]
    assert [c.args for c in lane.wait.await_args_list]==[(INTERVAL_SECONDS,)]*2
    monkeypatch.setattr(api.accounts,"_client_identity",lambda active:"changed")
    with pytest.raises(api.HTTPException):
        await run()
    assert len(ids)==3
