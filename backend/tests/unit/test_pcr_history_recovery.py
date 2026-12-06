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
