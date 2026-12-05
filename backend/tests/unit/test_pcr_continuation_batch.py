from copy import deepcopy
from datetime import datetime
import pytest
from app.engines.pcr import continuation_batch as batch
from app.engines.pcr.sampled_replay import ReplayError

T=int(datetime.fromisoformat("2026-12-03T10:00:00+05:30").timestamp()*1000)

def frames(n=10):
    return [{"provider":"kite","underlying":"NIFTY","exchange":"NFO","asof_ms":T+i*1000} for i in range(n)]

def evaluate(rows):
    return batch.evaluate(rows,window_size=5,expiry="2026-12-08",min_spot_bps=10,min_imbalance=.1,
                          session_allowed=lambda t,e: True)

def trial(baseline=True,challenger=True,pnl=100):
    return {"decision":{"baseline_candidate":baseline,"challenger_candidate":challenger,
                        "side":"call" if baseline else None,"strike":100,"checks":{}},
            "shared_outcome":None if not baseline else {"status":"incomplete" if pnl is None else "completed",
                "net_pnl":pnl,"reason":"fixture"}}

def test_matched_filter_excludes_losing_window(monkeypatch):
    results=iter([trial(pnl=100),trial(challenger=False,pnl=-80)])
    monkeypatch.setattr(batch,"experiment",lambda *a,**kw:next(results))
    r=evaluate(frames())
    assert r["baseline"]["observed_net_pnl"]==20
    assert r["challenger"]["observed_net_pnl"]==100
    assert r["matched_observed_delta"]==80 and r["complete_comparison"]
    assert not r["qualified"]

def test_censored_candidate_never_becomes_zero(monkeypatch):
    results=iter([trial(pnl=100),trial(pnl=None)])
    monkeypatch.setattr(batch,"experiment",lambda *a,**kw:next(results))
    r=evaluate(frames())
    assert r["baseline"]["incomplete"]==1 and r["baseline"]["all_candidate_net_pnl"] is None
    assert r["challenger"]["all_candidate_net_pnl"] is None
    assert not r["complete_comparison"]

def test_window_partition_and_tail(monkeypatch):
    seen=[]
    def fake(rows,**kw):
        seen.append([r["asof_ms"] for r in rows])
        return trial(baseline=False,challenger=False)
    monkeypatch.setattr(batch,"experiment",fake)
    rows=frames(12)+[{**r,"asof_ms":r["asof_ms"]+86400000} for r in frames(6)]
    r=evaluate(rows)
    assert len(seen)==3 and len(set(sum(seen,[])))==15
    assert r["unused_tail_captures"]==3 and r["no_candidate"]==3
    assert r["baseline"]["observed_net_pnl"] is None

def test_rejected_context_counted(monkeypatch):
    def bad(*a,**kw):raise ReplayError("bad evidence")
    monkeypatch.setattr(batch,"experiment",bad)
    r=evaluate(frames(5))
    assert r["context_rejected"]==1 and r["windows"][0]["baseline"] is None

def test_order_scope_and_empty():
    a=frames()
    with pytest.raises(ReplayError):evaluate(list(reversed(a)))
    b=deepcopy(a);b[5]["underlying"]="OTHER"
    with pytest.raises(ReplayError):evaluate(b)
    assert evaluate([])["captures"]==0 and not evaluate([])["qualified"]
