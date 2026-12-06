import asyncio
from datetime import datetime,timedelta,time
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import pytest
from app.services import vector_runtime as runtime

T=datetime(2026,12,4,10,tzinfo=ZoneInfo("Asia/Kolkata"))

@pytest.fixture
def state(monkeypatch):
    for name,value in (("_supervision",None),("_supervision_reason","RESEARCH_PROVISIONING_REQUIRED"),
                       ("_attempt_key",None),("_attempts",0),("_next_attempt",None),("_states",{})):
        monkeypatch.setattr(runtime,name,value)
    monkeypatch.setattr(runtime,"archive_enabled",lambda owner, strategy: owner=="owner" and strategy=="vector")
    monkeypatch.setattr(runtime,"special_session",lambda d:None)
    monkeypatch.setattr(runtime,"is_trading_day",lambda d,e:True)
    monkeypatch.setattr(runtime,"continuous_close",lambda d,e:time(15,30))
    acct=SimpleNamespace(last_login_at_ms=100)
    monkeypatch.setattr(runtime,"_active",lambda *a:acct)
    return acct

def test_unconfigured_supervision_is_inert(state,monkeypatch):
    async def fail(*a,**kw):
        raise AssertionError("must not start without profile")
    monkeypatch.setattr(runtime,"start",fail)
    asyncio.run(runtime.supervision_step(lambda:T))
    assert runtime.status("owner","account")["supervision_configured"] is False

def test_wait_for_session_and_bound_retries(state,monkeypatch):
    calls=[]
    async def start(*a,**kw):
        calls.append(a)
        raise ValueError("synthetic provider failure")
    monkeypatch.setattr(runtime,"start",start)
    runtime.configure_supervision(runtime.Supervision("owner","account",lambda d:{},30,2))
    async def run():
        await runtime.supervision_step(lambda:T-timedelta(hours=2))
        assert not calls
        await runtime.supervision_step(lambda:T)
        await runtime.supervision_step(lambda:T+timedelta(seconds=10))
        assert len(calls)==1
        await runtime.supervision_step(lambda:T+timedelta(seconds=31))
        await runtime.supervision_step(lambda:T+timedelta(seconds=62))
        assert len(calls)==2
        assert runtime._supervision_reason=="RESEARCH_RETRY_LIMIT_REACHED"
        state.last_login_at_ms=200
        await runtime.supervision_step(lambda:T+timedelta(seconds=63))
        assert len(calls)==3
    asyncio.run(run())

def test_cleanup_required_blocks_start(state):
    runtime.configure_supervision(runtime.Supervision("owner","account",lambda d:{}))
    runtime._states["owner"]=SimpleNamespace(worker=SimpleNamespace(cleanup_required=True))
    asyncio.run(runtime.supervision_step(lambda:T))
    assert runtime._supervision_reason=="CAPTURE_CLEANUP_REQUIRED"

def test_supervision_refuses_automatic_publication(state,monkeypatch):
    async def fail(*a,**kw):
        raise AssertionError("unexpected start")
    monkeypatch.setattr(runtime,"start",fail)
    runtime.configure_supervision(runtime.Supervision("owner","account",
        lambda d:{"publication_approval":object()}))
    asyncio.run(runtime.supervision_step(lambda:T))
    assert runtime._supervision_reason=="RESEARCH_PROVISIONING_FAILED"
