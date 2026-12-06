from app.services import pcr_history_recovery as recovery

T=1796103000000

def record(n,kind="chain",stamp=None):
    t=T+n*35000 if stamp is None else stamp
    return {"id":f"{n:064x}","kind":kind,"asof_ms":t,"frame":{"contracts":[{"expiry":"2026-12-29"}]},
            "receipt":{"requested_ms":t-5,"payload_available_ms":t+1,"ready_ms":t+2,"persisted_ms":t+3}}

def test_triplets_do_not_bridge_session_boundaries_or_reuse():
    items=[record(i) for i in range(7)]
    items+= [record(8,stamp=T+86400000),record(9,stamp=T+86400000+35000)]
    assert [len(x) for x in recovery.triplets(items)]==[3,3,1,2]
    assert [r["id"] for g in recovery.triplets(items) for r in g]==[r["id"] for r in items]

def test_receipts_and_curve_selection_reject_lookahead():
    r=record(0)
    assert recovery.receipt_valid(r)
    assert not recovery.receipt_valid({**r,"receipt":None})
    assert not recovery.receipt_valid({**r,"receipt":{**r["receipt"],"ready_ms":T-10}})
    curves=[record(1,"curve",T+31000),record(2,"curve",T+1000),record(3,"curve",T-1000)]
    assert recovery.curve_for(curves,T+2,"2026-12-29")["id"]==curves[1]["id"]
    assert recovery.curve_for(curves,T+2,"2026-12-31") is None


def test_recovery_retains_provenance_and_skips_missing_receipts(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    import json
    plan=SimpleNamespace(account_id="a",underlying="NIFTY",exchange="NFO",expiry="2026-12-29",
        mode="continuation",secondary=None,lifecycle=None,monitor_id=None,btst=None,forward_method="parity",
        expiry_ms=T+28*86400000,scenario_seconds=60,lots=1,cost_rupees=10.,target_rupees=50.,
        loss_budget=500.,max_spread_points=1.,annual_rate=.06,max_skew_ms=1000,up_bps=10.,
        down_bps=-10.,iv_shift_pp=0.,min_spot_bps=1.,min_imbalance=.1,planning_stop_rupees=None,
        model_dump_json=lambda **kw:json.dumps({"mode":"continuation","account_id":"a"}))
    grant={"signal_history":{"retention_allowed":True,"publish_allowed":True,"storage_root":"/archive",
        "min_free_bytes":1024**3,"max_db_bytes":2*1024**3}}
    data=[record(i) for i in range(6)]
    data[4]["receipt"]=None
    persisted=[];preflights=[];checks=[]
    monkeypatch.setattr(recovery,"read_inputs",lambda *args:data)
    monkeypatch.setattr(recovery.monitor,"check_frame",lambda *args:None)
    def decision(frames,curve,**kw):
        assert len(frames)==3 and curve is None and kw["now"]==data[2]["receipt"]["ready_ms"]
        assert kw["forward_method"]=="parity"
        return {"status":"wait","reason":"fixture positioning gate","card":None}
    monkeypatch.setattr(recovery.monitor,"evaluate",decision)
    monkeypatch.setattr(recovery.history,"preflight",lambda *a:preflights.append(a[-1]))
    monkeypatch.setattr(recovery,"_storage",lambda *a:None)
    @contextmanager
    def connection():yield object()
    monkeypatch.setattr(recovery.store,"connection",connection)
    monkeypatch.setattr(recovery.ledger,"_persist",lambda c,o,a,p:persisted.append((o,a,p)))
    result=recovery.recover("u","a",grant,[plan],lambda:grant,lambda c:checks.append(c),
        start=T-1000,end=T+300000,now=T+500000,allowed=lambda *a:True)
    assert result["windows"]==2 and result["skipped_windows"]==1 and result["retained_decisions"]==1
    assert result["candidates"]==0 and result["wait"]==1 and preflights==[1] and len(checks)==1
    owner,account,payload=persisted[0]
    req=payload["reply"]["request"];decision=payload["reply"]["result"]
    assert (owner,account)==("u","a") and payload["subtype"]=="historical_reconstruction"
    assert req["decision_ids"]==[x["id"] for x in data[:3]] and req["curve_id"] is None
    assert "job_id" not in req and "evaluation_ordinal" not in req and req["rules"]["mode"]=="continuation"
    assert decision["version"]=="pcr-historical-reconstruction-v1" and decision["actual_net_pnl"] is None
    assert not decision["live_entry_authorized"] and not decision["performance_verified"]
