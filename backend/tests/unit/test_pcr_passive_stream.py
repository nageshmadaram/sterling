"""Hermetic shared-feed PCR tests; no broker or real account access."""
import time
from datetime import datetime
from types import SimpleNamespace
from dataclasses import replace
import pytest

from app.engines.pcr import passive_stream as tap
from app.engines.pcr.stream_adapter import scalp_ticks
from app.engines.pcr.scalp_research import Contract
from app.engines.pcr.execution_economics import EconomicsError
from app.services import db, pcr_stream_archive as archive, research_workspace as store
from app.services.exchanges.kite import ticker_manager as manager

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
ID=Contract("kite","a","NFO","AXISBANK","AXISBANK-TEST-CE",123,
            "2026-11-26","call",1200,.05,"stock_option")


@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(tap,"_taps",{})
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"stream.db"))
    monkeypatch.setattr(db,"_available",True)
    monkeypatch.setattr(manager,"_tickers",{})
    monkeypatch.setattr(manager,"_ticker_accounts",{})
    monkeypatch.setattr(manager,"_lifecycle_locks",{})
    monkeypatch.setattr(manager,"_apex_captures",{})
    yield
    tap.clear()


def start(capacity=8):
    return tap.start("u","a",[123,456],[123,456,789],connected=True,capacity=capacity)


def ticks(i):
    level=lambda p:{"price":p,"quantity":1200,"orders":1}
    blank={"price":0,"quantity":0,"orders":0}
    return [{"instrument_token":456,"mode":"full","tradable":True,
             "exchange_timestamp":T//1000+i,"last_price":100+i},
            {"instrument_token":123,"mode":"full","tradable":True,
             "exchange_timestamp":T//1000+i,"last_price":10+i,
             "depth":{"buy":[level(10+i),blank],"sell":[level(10.1+i),blank]},
             "oi":100,"volume_traded":200}]


def push(i,owner="u",account="a"):
    tap.push(owner,account,ticks(i),received_ms=time.monotonic_ns()//1_000_000,
             unix_ms=T+i*1000+100)


def test_passive_capture_refuses_unsubscribed_and_duplicate_requests():
    with pytest.raises(ValueError,match="existing"):
        tap.start("u","a",[999],[123,456],connected=True)
    s=start()
    assert s["new_subscriptions"]==0 and not s["provider_capacity_verified"]
    with pytest.raises(ValueError):
        start()
    push(0,account="b")
    push(0,owner="other")
    assert tap.status("u","a")["buffered"]==0
    with pytest.raises(ValueError):
        tap.status("u","b")


def test_durable_batch_and_adapter_scope_and_deduplication():
    start()
    for i in range(3):
        push(i)
    cid,frames=tap.stage("u","a")
    result=archive.persist("u","a",cid,frames)
    assert result["saved"]==6 and not result["deduplicated"]
    assert archive.persist("u","a",cid,frames)["deduplicated"]
    with pytest.raises(store.ResearchError):
        archive.read_batch("other","a",cid,1)
    with pytest.raises(store.ResearchError):
        archive.read_batch("u","b",cid,1)
    rows=archive.read_batch("u","a",cid,1)
    normalized=scalp_ticks(rows,contract=ID,stock_tokens={"AXISBANK":456},
                           capture_id=cid,max_lag_ms=1000)
    assert len(normalized)==3 and [x.sequence for x in normalized]==[0,1,2]
    assert [x.spot for x in normalized]==[100,101,102]
    assert normalized[-1].source_ms==T+2000
    assert normalized[-1].receipt_ms==T+2100
    assert len(normalized[-1].buy_depth)==1
    assert normalized[-1].transport=="stream"
    tap.acknowledge("u","a",cid,frames)
    assert tap.status("u","a")["pending_persistence"]==0
    tap.close("u","a")
    assert len(archive.read_batch("u","a",cid,1))==6


def test_overflow_and_reconnect_are_explicit_discontinuities():
    start(2)
    push(0)
    push(1)
    assert tap.status("u","a")["dropped"]==2
    cid,frames=tap.stage("u","a")
    assert frames[0].sequence==3 and frames[0].snapshot.epoch>1
    archive.persist("u","a",cid,frames)
    tap.acknowledge("u","a",cid,frames)
    tap.transition("u","a",False)
    push(2)
    tap.transition("u","a",True)
    push(3)
    _,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    rows=archive.read_batch("u","a",cid,3)+archive.read_batch("u","a",cid,5)
    with pytest.raises(EconomicsError,match="discontinuity"):
        scalp_ticks(rows,contract=ID,stock_tokens={"AXISBANK":456},capture_id=cid,max_lag_ms=1000)


def test_quota_failure_keeps_staged_frames_and_prior_batches(monkeypatch):
    start()
    push(0)
    cid,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    tap.acknowledge("u","a",cid,frames)
    push(1)
    _,pending=tap.stage("u","a")
    monkeypatch.setattr(archive,"MAX_BATCHES",1)
    with pytest.raises(store.ResearchError,match="quota"):
        archive.persist("u","a",cid,pending)
    assert tap.stage("u","a")[1] is pending
    assert len(archive.read_batch("u","a",cid,1))==2
    with pytest.raises(ValueError,match="Persist"):
        tap.close("u","a")


def test_adapter_refuses_future_spot_partial_and_sequence_gaps():
    start()
    push(0)
    push(1)
    cid,frames=tap.stage("u","a")
    archive.persist("u","a",cid,frames)
    rows=archive.read_batch("u","a",cid,1)
    def adapt(x):
        return scalp_ticks(x,contract=ID,stock_tokens={"AXISBANK":456},capture_id=cid,max_lag_ms=1000)
    with pytest.raises(EconomicsError,match="Prior"):
        adapt(rows[1:])
    with pytest.raises(EconomicsError,match="discontinuity"):
        adapt(rows[:2]+rows[3:])
    rows[-1]["tick"]["mode"]="ltp"
    with pytest.raises(EconomicsError,match="Full"):
        adapt(rows)


@pytest.mark.asyncio
async def test_manager_reuses_existing_ticker_and_stop_flushes(monkeypatch):
    ticker=SimpleNamespace(is_active=True,connected=True,status=lambda:{"subscribed":[123,456]})
    monkeypatch.setattr(manager,"_tickers",{"u":ticker})
    monkeypatch.setattr(manager,"_ticker_accounts",{"u":"a"})
    account=SimpleNamespace(id="a",connected=True,is_paper=False)
    monkeypatch.setattr(manager._accounts,"get_active",lambda uid:account if uid=="u" else None)
    monkeypatch.setattr(manager._accounts,"get",lambda uid,aid:account if (uid,aid)==("u","a") else None)
    s=await manager.start_pcr_capture("u","a",[123,456])
    assert s["new_subscriptions"]==0
    with pytest.raises(ValueError):
        await manager.start_pcr_capture("u","b",[123])
    push(0)
    r=await manager.flush_pcr_capture("u","a")
    assert r["saved"]==2
    push(1)
    stopped=await manager.stop_pcr_capture("u","a")
    assert stopped["newly_saved_frames"]==2
    assert archive.read_batch("u","a",s["capture_id"],3)[0]["sequence"]==3
    assert manager._tickers["u"] is ticker


def test_subscription_removal_stops_ingress_without_discard():
    start()
    push(0)
    tap.subscription_removed("u",[789])
    assert not tap.status("u","a")["invalidated"]
    tap.subscription_removed("u",[123])
    push(1)
    assert tap.status("u","a")["invalidated"]
    assert tap.status("u","a")["buffered"]==2


def test_scheduled_scalp_samples_first_option_per_stock_second():
    from app.services.pcr_transient_scalp import decision_window
    rows=[]
    for i in range(4):
        stock,option=ticks(i)
        for j,tick in enumerate((stock,option,option,option)):
            rows.append(dict(sequence=len(rows)+1,epoch=1,callback_monotonic_ms=100+i*1000+j,
                             callback_unix_ms=T+100+i*1000+j,tick=tick))
    fixed=decision_window(rows,456,123)
    assert len(fixed)==10
    def adapt(batch):
        return scalp_ticks(batch,contract=ID,stock_tokens={"AXISBANK":456},
                           capture_id="f"*32,max_lag_ms=1000,per_cash_second=True)
    observed=adapt(fixed)
    assert [t.spot for t in observed]==[100,101,102]
    assert [t.receipt_ms for t in observed]==[T+101,T+1101,T+2101]
    assert not decision_window(rows[:8],456,123)
    with pytest.raises(EconomicsError,match="discontinuity"):
        adapt(fixed[:2]+fixed[3:])
    from app.engines.pcr.scalp_research import Rules, discover
    rules=Rules(1,100,1,25000,14,2,3000,3000,1000,3000,.05,0,1,5000,"fixed_target",1,.5,True)
    decision=discover(observed,rules=rules,session_allowed=lambda *_:True)
    assert decision["status"]=="candidate" and decision["qualified"] is False
    assert not discover(observed,rules=replace(rules,scenario_exit_price=10),
                        session_allowed=lambda *_:True)["checks"]["scenario_entry_cap"]
