import asyncio
import json
from types import SimpleNamespace
import pytest
from app.services import pcr_automatic_scan as scan
from app.services import research_workspace as store

T=1794889800000

@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(scan,"_jobs",{})
    monkeypatch.setattr(scan,"now_ms",lambda:T)
    monkeypatch.setattr(scan,"INTERVAL_SECONDS",0)
    monkeypatch.setattr(scan.monitor,"close",lambda *a:None)
    monkeypatch.delenv(scan.ENV,raising=False)

def grant():
    return {"owner":"u","account":"a","evidence_id":"fixture","valid_until_ms":T+1800000,
            "extended_allowed":True,"transient_allowed":True,
            "plans":[{"account_id":"a","underlying":"NIFTY","exchange":"NFO","expiry":"2026-11-26","mode":"continuation"},
                     {"account_id":"a","underlying":"AXISBANK","exchange":"NFO","expiry":"2026-11-26","mode":"breakout"}]}

def enroll(monkeypatch):
    g=grant()
    monkeypatch.setenv(scan.ENV,json.dumps([g]))
    return g,[SimpleNamespace(**p) for p in g["plans"]]

def test_grant_scope_and_retention_boundary(monkeypatch):
    with pytest.raises(store.ResearchError):scan.permission("u","a")
    g,_=enroll(monkeypatch)
    assert scan.permission("u","a")==g
    for who,acct in (("x","a"),("u","b")):
        with pytest.raises(store.ResearchError):scan.permission(who,acct)
    for bad in ({**g,"extended_allowed":False},{**g,"valid_until_ms":T},
                {**g,"plans":[{**g["plans"][0],"account_id":"b"}]},
                {**g,"plans":[{**g["plans"][0],"lifecycle":{}}]}):
        monkeypatch.setenv(scan.ENV,json.dumps([bad]))
        with pytest.raises(store.ResearchError):scan.permission("u","a")

def response(p,i):
    return {"account_id":"a","underlying":p.underlying,"exchange":p.exchange,"expiry":p.expiry,"mode":p.mode,
            "monitor_id":"a"*32,"qualified":False,"live_entry_authorized":False,"retention":"transient_memory_only",
            "remaining":6-i,"observations":i,"evaluated_ms":T,
            "result":{"status":"wait","card":None,"reason":"No eligible candidate"}}

@pytest.mark.asyncio
async def test_serial_scan_three_per_plan_and_scope_isolation(monkeypatch):
    g,plans=enroll(monkeypatch)
    calls=[]
    closed=[]
    monkeypatch.setattr(scan.monitor,"close",lambda *a:closed.append(a))
    async def check():pass
    async def read(p,identity):
        calls.append((p.underlying,identity))
        return response(p,sum(x[0]==p.underlying for x in calls))
    start=scan.start("u","a",g,plans,read,check)
    assert start["state"]=="running" and start["enrolled"]==2
    with pytest.raises(store.ResearchError):scan.start("u","a",g,plans,read,check)
    await scan._jobs["u"].task
    result=scan.get("u","a")
    assert result["state"]=="completed"
    assert [r["observations"] for r in result["rows"]]==[3,3]
    assert [r["state"] for r in result["rows"]]==["wait","wait"]
    assert calls==[(p.underlying,i) for p in plans for i in (None,"a"*32,"a"*32)]
    assert len(closed)==2
    assert scan.get("u","b") is None and scan.get("other","a") is None
    assert not result["qualified"] and not result["market_wide"]
    monkeypatch.delenv(scan.ENV)
    with pytest.raises(store.ResearchError):scan.get("u","a")

@pytest.mark.asyncio
async def test_failed_scope_is_not_retried_or_skipped(monkeypatch):
    g,plans=enroll(monkeypatch)
    calls=[]
    async def check():pass
    async def read(p,identity):
        calls.append(p.underlying)
        raise RuntimeError("private broker error")
    scan.start("u","a",g,plans,read,check)
    await scan._jobs["u"].task
    result=scan.get("u","a")
    assert result["state"]=="interrupted" and calls==["NIFTY"]
    assert all(r["state"]=="incomplete" for r in result["rows"])
    assert "private" not in str(result)

@pytest.mark.asyncio
async def test_stop_before_start_and_running_job_cleanup(monkeypatch):
    g,plans=enroll(monkeypatch)
    async def check():pass
    async def read(p,identity):
        await asyncio.Event().wait()
    x=scan.start("u","a",g,plans,read,check)
    with pytest.raises(store.ResearchError):await scan.stop("u","b",x["job_id"])
    await scan.stop("u","a",x["job_id"])
    assert scan.get("u","a")["state"]=="stopped"
    x=scan.start("u","a",g,plans,read,check)
    await asyncio.sleep(0)
    await scan.stop("u","a",x["job_id"])
    assert scan.get("u","a")["state"]=="stopped"


@pytest.mark.asyncio
async def test_full_sweep_cumulative_coverage_over_32_and_grant_required(monkeypatch):
    g={"allow_full_sweep":True}
    plans=[SimpleNamespace(underlying=f"S{i}",exchange="NFO",expiry="2026-11-26",mode="continuation") for i in range(33)]
    cov={"selected_families":33,"eligible_families":33}
    async def check():pass
    calls=[]
    async def read(p,identity):
        calls.append(p.underlying)
        return response(p,calls.count(p.underlying))
    with pytest.raises(store.ResearchError):
        scan.start("u","a",{},plans,read,check,permission_check=lambda *_:{},sweep_coverage=cov)
    with pytest.raises(store.ResearchError):
        scan.start("u","a",g,plans,read,check,permission_check=lambda *_:g)
    x=scan.start("u","a",g,plans,read,check,permission_check=lambda *_:g,sweep_coverage=cov)
    assert x["enrolled"]==33 and x["sweep_coverage"]==cov
    await scan._jobs["u"].task
    result=scan.get("u","a")
    assert result["state"]=="completed" and len(calls)==99
    assert all(r["state"]=="wait" and r["observations"]==3 for r in result["rows"])
    assert not result["market_wide"]


@pytest.mark.asyncio
async def test_sweep_preserves_completed_scopes_on_failure(monkeypatch):
    g={"allow_full_sweep":True}
    plans=[SimpleNamespace(underlying=f"S{i}",exchange="NFO",expiry="2026-11-26",mode="continuation") for i in range(3)]
    async def check():pass
    calls=[]
    async def read(p,identity):
        calls.append(p.underlying)
        if p.underlying=="S1":raise RuntimeError("broken feed")
        return response(p,calls.count(p.underlying))
    scan.start("u","a",g,plans,read,check,permission_check=lambda *_:g,
               sweep_coverage={"selected_families":3,"eligible_families":3})
    await scan._jobs["u"].task
    result=scan.get("u","a")
    assert result["state"]=="interrupted"
    assert [r["state"] for r in result["rows"]]==["wait","incomplete","incomplete"]
    assert calls==["S0","S0","S0","S1"]


@pytest.mark.asyncio
async def test_explicit_rolling_sweeps_are_fair_bounded_and_fresh(monkeypatch):
    g,plans=enroll(monkeypatch)
    plans=[SimpleNamespace(**{**vars(p),'mode':'continuation'}) for p in plans]
    g={**g,'allow_full_sweep':True,'rolling_sweeps':2}
    calls=[];observations={}
    async def check():pass
    async def read(p,identity):
        calls.append(p.underlying)
        observations[p.underlying]=observations.get(p.underlying,0)%3+1
        return response(p,observations[p.underlying])
    scan.start('u','a',g,plans,read,check,permission_check=lambda *a:g,
               sweep_coverage={'eligible_families':2,'selected_families':2})
    await scan._jobs['u'].task
    r=scan.get('u','a')
    assert r['state']=='completed' and r['completed_sweeps']==2 and r['completed_evaluations']==4
    assert calls==['NIFTY']*3+['AXISBANK']*3+['NIFTY']*3+['AXISBANK']*3
    assert all(row['observations']==3 for row in r['rows'])
    g['rolling_sweeps']=32
    g['valid_until_ms']=T+1000
    monkeypatch.setattr(scan,'_jobs',{})
    with pytest.raises(store.ResearchError):
        scan.start('u','a',g,plans,read,check,permission_check=lambda *a:g,
                   sweep_coverage={'eligible_families':2,'selected_families':2})


@pytest.mark.asyncio
async def test_stop_awaits_admitted_history_write(monkeypatch):
    import threading
    g,plans=enroll(monkeypatch)
    g={**g,"signal_history":{}}
    entered=threading.Event();release=threading.Event()
    calls=[]
    monkeypatch.setattr(scan.history,"preflight",lambda *a:None)
    def publish(*a,**kw):
        entered.set()
        if not release.wait(5):raise RuntimeError("fixture timeout")
        calls.append(kw["ordinal"])
    monkeypatch.setattr(scan.history,"publish",publish)
    async def check():pass
    reads=[]
    async def read(p,identity):
        reads.append(p.underlying)
        return response(p,len(reads))
    x=scan.start("u","a",g,plans,read,check,permission_check=lambda *_:g)
    try:
        assert await asyncio.to_thread(entered.wait,5)
        stopping=asyncio.create_task(scan.stop("u","a",x["job_id"]))
        await asyncio.sleep(0)
        assert not stopping.done() and calls==[]
    finally:
        release.set()
    await stopping
    result=scan.get("u","a")
    assert result["state"]=="stopped" and calls==[1]
    assert result["saved_history_count"]==result["completed_evaluations"]==1
    assert [r["state"] for r in result["rows"]]==["wait","incomplete"]


@pytest.mark.asyncio
async def test_explicit_approved_rolling_scan_respects_scope_retention_and_deadline(monkeypatch):
    g,plans=enroll(monkeypatch)
    g={**g,"rolling_sweeps":2,"signal_history":{}}
    monkeypatch.setattr(scan.history,"preflight",lambda *a:None)
    saved=[]
    monkeypatch.setattr(scan.history,"publish",lambda *a,**kw:saved.append(kw["ordinal"]))
    reads=[]
    async def check():pass
    async def read(p,identity):
        reads.append(p.underlying)
        return response(p,(reads.count(p.underlying)-1)%3+1)
    args=("u","a",g,plans,read,check)
    kw={"permission_check":lambda *_:g,"repeat_approved":True}
    with pytest.raises(store.ResearchError,match="cannot fit"):
        scan.start(*args,**kw,session_deadline_ms=T+1000)
    with pytest.raises(store.ResearchError,match="cannot fit"):
        scan.start(*args,permission_check=lambda *_:g,session_deadline_ms=T+1000)
    x=scan.start(*args,**kw,session_deadline_ms=T+900000)
    assert x["planned_sweeps"]==2 and x["deadline_ms"]==T+900000
    await scan._jobs["u"].task
    out=scan.get("u","a")
    assert out["completed_sweeps"]==2 and out["saved_history_count"]==out["completed_evaluations"]==4
    assert saved==[1,2,3,4] and reads==["NIFTY"]*3+["AXISBANK"]*3+["NIFTY"]*3+["AXISBANK"]*3
    monkeypatch.setattr(scan,"_jobs",{})
    plans[0].mode="btst"
    with pytest.raises(store.ResearchError,match="rolling plan"):
        scan.start(*args,**kw)
