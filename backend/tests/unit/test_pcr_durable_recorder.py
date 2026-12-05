import asyncio
import json
from datetime import datetime
from pathlib import Path
import pytest

from app.engines.pcr.recorder import Receipt
from app.services import db, research_workspace as store, pcr_durable_recorder as rec

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)

@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"test-recording.db"))
    monkeypatch.setattr(db,"_available",True)
    monkeypatch.setattr(rec,"now_ms",lambda:T)
    monkeypatch.setattr(store.time,"time",lambda:T/1000)
    monkeypatch.setattr(rec,"_tasks",{})
    monkeypatch.delenv(rec.ENV,raising=False)
    monkeypatch.setattr(rec,"_storage",lambda *a:{"database_bytes":1,"free_bytes":2**34})

def grant(tmp_path,monkeypatch,**overrides):
    g={"owner":"u","account":"a","evidence_id":"fixture","valid_until_ms":T+3600000,
       "extended_allowed":True,"retention_allowed":True,"storage_root":str(tmp_path),
       "min_free_bytes":2**30,"max_db_bytes":2**30,"duration_ms":120000,"interval_seconds":35,
       "capture_limit":2,"scopes":[{"underlying":"NIFTY","exchange":"NFO"},{"underlying":"SENSEX","exchange":"BFO"}]}
    g.update(overrides)
    monkeypatch.setenv(rec.ENV,json.dumps([g]))
    return g

def frame(p,stamp=T):
    return {"kind":"chain","underlying":p["underlying"],"exchange":p["exchange"],"asof_ms":stamp}

def test_grant_requires_retention_and_distinct_scoped_enrollment(monkeypatch,tmp_path):
    with pytest.raises(store.ResearchError):rec.permission("u","a")
    g=grant(tmp_path,monkeypatch)
    assert rec.permission("u","a")==g
    with pytest.raises(store.ResearchError):rec.permission("u","b")
    for overrides in ({"retention_allowed":False},{"min_free_bytes":0},{"interval_seconds":1},
                      {"scopes":[g["scopes"][0]]*2},{"valid_until_ms":T}):
        grant(tmp_path,monkeypatch,**overrides)
        with pytest.raises(store.ResearchError):rec.permission("u","a")


def test_cross_worker_fence_and_atomic_snapshot_journal(monkeypatch,tmp_path):
    g=grant(tmp_path,monkeypatch)
    j=rec._open("u","a",g)
    jid=j["job_id"]
    with pytest.raises(store.ResearchError):rec._open("u","a",g)
    p=g["scopes"][0]
    lease=store.begin_record("u","a")
    saved=rec._save("u","a",jid,g,p,frame(p),Receipt(T-100,T-50,T),lease)
    x=rec.status("u","a")
    assert x["captured"]==1 and x["coverage"][0]["unique_snapshots"]==1
    assert store.capture_receipt("u","a",saved["id"])["ready_ms"]==T
    with store.connection() as conn:
        rows=conn.execute("SELECT snapshot_id,ready_ms FROM pcr_durable_events").fetchall()
        assert [tuple(r) for r in rows]==[(saved["id"],T)]
    assert rec.stop("u","a",jid)["stopped"]
    monkeypatch.setattr(rec,"now_ms",lambda:T+35000)
    monkeypatch.setattr(store.time,"time",lambda:(T+35000)/1000)
    lease=store.begin_record("u","a")
    with pytest.raises(store.ResearchError,match="fence"):
        rec._save("u","a",jid,g,g["scopes"][1],frame(g["scopes"][1],T+35000),
                  Receipt(T+34000,T+34900,T+35000),lease)
    store.cancel_record("u","a",lease)
    assert rec.status("u","a")["captured"]==1
    assert store.recording_status("u","a")["snapshot_count"]==1


def test_restart_reconciliation_preserves_prior_recording(monkeypatch,tmp_path):
    g=grant(tmp_path,monkeypatch,duration_ms=300000)
    j=rec._open("u","a",g)
    monkeypatch.setattr(rec,"now_ms",lambda:T+120001)
    old=rec.status("u","a")
    assert old["state"]=="interrupted" and old["automatic_restart"] is False
    assert old["job_id"]==j["job_id"]
    new=rec._open("u","a",g)
    assert new["job_id"]!=j["job_id"]
    with store.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM pcr_durable_jobs").fetchone()[0]==2


@pytest.mark.asyncio
async def test_unattended_capture_saves_all_scopes_and_no_retry(monkeypatch,tmp_path):
    g=grant(tmp_path,monkeypatch)
    clock=[T]
    monkeypatch.setattr(rec,"now_ms",lambda:clock[0])
    monkeypatch.setattr(store.time,"time",lambda:clock[0]/1000)
    async def advance(seconds):
        clock[0]+=int(seconds*1000)
    monkeypatch.setattr(rec.asyncio,"sleep",advance)
    calls=[]
    async def check():pass
    async def read(p):
        calls.append(p)
        return frame(p,clock[0]),Receipt(clock[0]-100,clock[0]-50,clock[0])
    j=await rec.start("u","a",g,read,check,lambda *a:True)
    await rec._tasks[j["job_id"]]
    result=rec.status("u","a")
    assert result["state"]=="completed" and result["captured"]==2
    assert calls==g["scopes"] and [x["unique_snapshots"] for x in result["coverage"]]==[1,1]
    assert result["qualified"] is False and result["live_entry_authorized"] is False
    assert not rec._tasks


def test_atomic_journal_error_rolls_back_observation(monkeypatch,tmp_path):
    g=grant(tmp_path,monkeypatch)
    j=rec._open("u","a",g)
    p=g["scopes"][0]
    lease=store.begin_record("u","a")
    calls=[0]
    def fail_after_insert(*args):
        calls[0]+=1
        if calls[0]==2:raise store.ResearchError("Injected storage fault")
    monkeypatch.setattr(rec,"_storage",fail_after_insert)
    with pytest.raises(store.ResearchError):
        rec._save("u","a",j["job_id"],g,p,frame(p),Receipt(T-100,T-50,T),lease)
    assert store.recording_status("u","a")["snapshot_count"]==0
    assert rec.status("u","a")["captured"]==0


def test_persisted_session_revocation_rolls_back_snapshot_and_job_progress(monkeypatch,tmp_path):
    g=grant(tmp_path,monkeypatch)
    j=rec._open("u","a",g)
    p=g["scopes"][0]
    lease=store.begin_record("u","a")
    calls=[0]
    def check(conn):
        calls[0]+=1
        if calls[0]==2:raise store.ResearchError("Session revoked")
    with pytest.raises(store.ResearchError,match="revoked"):
        rec._save("u","a",j["job_id"],g,p,frame(p),Receipt(T-100,T-50,T),lease,write_check=check)
    assert rec.status("u","a")["captured"]==0
    assert store.recording_status("u","a")["snapshot_count"]==0
