import pytest
from app.services import db, research_workspace as store, pcr_job_journal as j

T=1794889800000

@pytest.fixture
def fixture(monkeypatch,tmp_path):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"metadata.sqlite"))
    monkeypatch.setattr(db,"_available",True)
    clock=[T]
    monkeypatch.setattr(j,"now_ms",lambda:clock[0])
    return clock,{"retain_job_metadata":True,"valid_until_ms":T+1000000}

def guard(conn):pass

def test_fence_checkpoint_and_restart_reconciliation(fixture):
    clock,g=fixture
    j.open_job("u","a","universe_sweep","one",g,3,guard)
    j.checkpoint("u","a","universe_sweep","one",g,1,guard)
    with pytest.raises(store.ResearchError):
        j.open_job("u","b","stream_repeat","two",g,2,guard)
    with pytest.raises(store.ResearchError):
        j.finish("u","a","universe_sweep","one",g,"completed")
    assert j.latest("u","b","universe_sweep",g) is None
    assert j.latest("other","a","universe_sweep",g) is None
    assert j.latest("u","a","universe_sweep",{**g,"valid_until_ms":T+2000000}) is None
    clock[0]+=j.LEASE_MS+1
    with pytest.raises(store.ResearchError):
        j.checkpoint("u","a","universe_sweep","one",g,2,guard)
    x=j.latest("u","a","universe_sweep",g)
    assert x["state"]=="interrupted" and x["checkpointed"]==1
    assert x["automatic_restart"] is False and x["contains_market_data"] is False
    j.open_job("u","a","universe_sweep","two",g,2,guard)
    with pytest.raises(store.ResearchError):
        j.finish("u","a","universe_sweep","one",g,"stopped")
    j.checkpoint("u","a","universe_sweep","two",g,2,guard)
    j.finish("u","a","universe_sweep","two",g,"completed")
    assert j.latest("u","a","universe_sweep",g)["state"]=="completed"

def test_grant_guard_and_monotonic_progress(fixture):
    clock,g=fixture
    with pytest.raises(store.ResearchError):
        j.open_job("u","a","stream_repeat","one",{**g,"retain_job_metadata":False},2,guard)
    j.open_job("u","a","stream_repeat","one",g,2,guard)
    j.checkpoint("u","a","stream_repeat","one",g,1,guard)
    def denied(conn):raise store.ResearchError("revoked")
    with pytest.raises(store.ResearchError,match="revoked"):
        j.checkpoint("u","a","stream_repeat","one",g,2,denied)
    for n in (0,3):
        with pytest.raises(store.ResearchError):
            j.checkpoint("u","a","stream_repeat","one",g,n,guard)
    assert j.latest("u","a","stream_repeat",g)["checkpointed"]==1
    j.finish("u","a","stream_repeat","one",g,"stopped")
    assert j.latest("u","a","stream_repeat",g)["state"]=="stopped"
