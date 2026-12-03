"""Recorder and bounded archived inspection contracts; all broker authority is a double."""
from dataclasses import replace
from types import SimpleNamespace
import time
import pytest

from app.services import db, pcr_recording as rec, pcr_stream_archive as archive
from app.services import pcr_opportunity_scan as scanner, research_workspace as store
from app.services.exchanges.kite import ticker_manager as manager
from app.engines.pcr import passive_stream as tap
from app.engines.pcr.scalp_research import Contract, Rules

T=1794889800000
C=Contract("kite","a","NFO","AXISBANK","TESTCE",123,"2026-11-26","call",1200,.05,"stock_option")
D=replace(C,token=124,symbol="TESTPE",side="put")
G=rec.Grant("u","a","fixture-permission",T+60000,True,True,True,(C,D),(("AXISBANK",456),))
R=Rules(1,120,1,20000,13.5,.5,1000,3000,1000,2000,.4,.1,1,3000,"fixed_target",1,1,True)


@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"recording.db"))
    monkeypatch.setattr(db,"_available",True)
    monkeypatch.setattr(tap,"_taps",{})
    ticker=SimpleNamespace(is_active=True,connected=True,status=lambda:{"subscribed":[123,124,456]})
    monkeypatch.setattr(manager,"_tickers",{"u":ticker})
    monkeypatch.setattr(manager,"_ticker_accounts",{"u":"a"})
    monkeypatch.setattr(manager,"_lifecycle_locks",{})
    account=SimpleNamespace(id="a",connected=True,is_paper=False)
    monkeypatch.setattr(manager._accounts,"get_active",lambda uid:account if uid=="u" else None)
    monkeypatch.setattr(manager._accounts,"get",lambda uid,aid:account if (uid,aid)==("u","a") else None)
    yield
    tap.clear()


def push():
    for i,bid in enumerate([10,10.5,11.5]):
        t=T+i*1000
        def level(p):
            return {"price":p,"quantity":1200,"orders":1}
        tap.push("u","a",[
            {"instrument_token":456,"mode":"full","tradable":True,"exchange_timestamp":t//1000,"last_price":100+i},
            {"instrument_token":123,"mode":"full","tradable":True,"exchange_timestamp":t//1000,"last_price":bid,
             "depth":{"buy":[level(bid)],"sell":[level(round(bid+.1,2))]}}],
            received_ms=time.monotonic_ns()//1000000,unix_ms=t+100)


@pytest.mark.parametrize("grant",[
    None,replace(G,extended_allowed=False),replace(G,retention_allowed=False),
    replace(G,storage_allowed=False),replace(G,account="b"),
    replace(G,valid_until_ms=T-1),replace(G,contracts=(replace(C,account="b"),)),
    replace(G,stock_tokens=(("OTHER",456),)),
])
def test_authorization_is_fail_closed(grant):
    with pytest.raises(store.ResearchError):
        rec.validate_grant(grant,"u","a",T)
    assert not tap._taps


@pytest.mark.asyncio
async def test_bounded_recording_persists_and_scans_all_enrolled_contracts(monkeypatch):
    clock=[T]
    calls=[0]
    monkeypatch.setattr(rec,"now_ms",lambda:clock[0])
    monkeypatch.setattr(rec,"monotonic_ms",lambda:clock[0]-T)
    async def authorize(owner,account):
        assert (owner,account)==("u","a")
        calls[0]+=1
        if calls[0]==2:
            push()
            clock[0]=T+3000
        return G
    out=await rec.record("u","a",authorize=authorize,duration_ms=3000,flush_interval_ms=100)
    assert out["state"]=="stopped"
    cid=out["capture_id"]
    assert len(archive.read_capture("u","a",cid))==6
    assert not tap._taps
    async def allow(*args):
        return True
    result=await scanner.scan("u","a",cid,authorize_read=allow,rules_by_token={123:R,124:R},
                              session_allowed=lambda t,e:True)
    assert result["enrolled"]==2 and result["candidate_count"]==1,result
    assert result["wait_count"]==1 and result["market_wide"] is False
    assert all(r["qualified"] is False for r in result["rows"])
    assert result["rows"][1]["reason"]=="Insufficient aligned option observations"
    with pytest.raises(store.ResearchError):
        await scanner.scan("u","b",cid,authorize_read=allow,rules_by_token={},session_allowed=lambda t,e:True)
    async def deny(*args):
        return False
    with pytest.raises(store.ResearchError):
        await scanner.scan("u","a",cid,authorize_read=deny,rules_by_token={},session_allowed=lambda t,e:True)


@pytest.mark.asyncio
async def test_revocation_stops_without_flushing_new_unapproved_data(monkeypatch):
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    calls=[0]
    async def authorize(*args):
        calls[0]+=1
        if calls[0]==2:
            push()
            return replace(G,retention_allowed=False)
        return G
    with pytest.raises(store.ResearchError):
        await rec.record("u","a",authorize=authorize,duration_ms=3000,flush_interval_ms=100)
    binding=tap.binding("u","a")
    assert binding.invalidated and binding.capture.status()["buffered"]==6
    assert rec.session("u","a",binding.identity)["state"]=="interrupted"
    assert archive.read_capture("u","a",binding.identity)==[]


def test_recovery_requires_exclusive_writer_and_never_resumes(monkeypatch):
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    rec._open(G,"a"*32,T+1000)
    with pytest.raises(store.ResearchError):
        rec.recover_expired("u","a")
    assert rec.recover_expired("u","a",exclusive_writer_verified=True)==0
    monkeypatch.setattr(rec,"now_ms",lambda:T+62000)
    assert rec.recover_expired("u","a",exclusive_writer_verified=True)==1
    assert rec.session("u","a","a"*32)["state"]=="interrupted"
    assert not tap._taps


def test_complete_capture_read_refuses_truncation_and_gap():
    cid=tap.start("u","a",[123,456],[123,456],connected=True)["capture_id"]
    push()
    _,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    assert len(archive.read_capture("u","a",cid))==6
    with pytest.raises(store.ResearchError):
        archive.read_capture("u","a",cid,max_frames=5)
    archive.persist("u","a","b"*32,frames[2:])
    with pytest.raises(store.ResearchError):
        archive.read_capture("u","a","b"*32)
