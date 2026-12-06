from types import SimpleNamespace
import pytest
from app.services import pcr_scalp_progress as p


def test_fixed_decision_window_and_freshness(monkeypatch):
    c=SimpleNamespace(underlying="AXISBANK",symbol="EXACTCE",expiry="2026-12-29",side="call",token=1)
    grant=SimpleNamespace(contracts=[c],stock_tokens=[("AXISBANK",2)])
    ticks=[SimpleNamespace(contract=c,stream_id="s",sequence=i,source_ms=1000+i*1000,
        receipt_ms=1100+i*1000,spot=100+i,bid=10+i*.5,ask=10.1+i*.5) for i in range(5)]
    monkeypatch.setattr(p,"scalp_ticks",lambda *a,**kw:ticks)
    calls=[]
    def discover(window,**kw):
        calls.append(window)
        return {"status":"candidate","decision_receipt_ms":3100,"entry_cap":12,"quantity":100,
                "decision_ask_vwap":11.2,"bid_velocity_points_per_second":.5,
                "bid_acceleration_points_per_second2":.2}
    monkeypatch.setattr(p,"discover",discover)
    args=dict(grant=grant,rules={1:SimpleNamespace(max_source_lag_ms=1000)},capture_id="a"*32,allowed=lambda *_:True)
    assert p.project([],now=3200,**args)[0]["state"]=="collecting"
    x=p.project([{}],now=3200,**args)[0]
    assert x["state"]=="provisional" and x["signal"]["callback_ms"]==3100
    assert calls[0]==ticks[:3]
    assert p.project([{}],now=7000,**args)[0]=={**x,"state":"expired","signal":None}
    assert p.project([{}],now=3000,**args)[0]["state"]=="expired"


def test_binding_identity_cannot_remove_replacement(monkeypatch):
    monkeypatch.setattr(p,"_active",{})
    a=p.bind("u","a","a"*32,{},object(),{})
    with pytest.raises(p.store.ResearchError):
        p.bind("u","a","b"*32,{},object(),{})
    p.unbind("u",a)
    b=p.bind("u","a","b"*32,{},object(),{})
    p.unbind("u",a)
    assert p._active["u"] is b
    p.unbind("u",b)
    assert not p._active


def test_disconnect_does_not_release_active_read_slot(monkeypatch):
    import asyncio
    import threading
    async def run():
        monkeypatch.setattr(p,"_active",{})
        monkeypatch.setattr(p,"_reading",set())
        g={}
        grant=SimpleNamespace(contracts=[],stock_tokens=[])
        b=p.bind("u","a","a"*32,g,grant,{})
        entered,release=threading.Event(),threading.Event()
        def read(*_):
            entered.set()
            if not release.wait(2):raise RuntimeError("test worker timeout")
            return []
        monkeypatch.setattr(p.pcr_stream_archive,"read_capture",read)
        monkeypatch.setattr(p.ticker,"pcr_capture_status",lambda *_:{
            "capture_id":b.capture_id,"connected":True,"invalidated":False,
            "transient":False,"epoch":1,"dropped":0,"invalid":0})
        async def check():pass
        kw=dict(policy=g,check=check,allowed=lambda *_:True)
        task=asyncio.create_task(p.current("u","a",**kw))
        try:
            assert await asyncio.to_thread(entered.wait,1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
            assert "u" in p._reading
            assert await p.current("u","a",**kw)==p.empty("a")
        finally:
            release.set()
        for _ in range(100):
            if not p._reading:break
            await asyncio.sleep(.01)
        assert not p._reading
    asyncio.run(run())
