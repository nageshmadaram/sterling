"""Offline scanner integration tests; no broker, live account or runtime writes."""
import asyncio
from datetime import date, datetime
from decimal import Decimal as D
from threading import Event
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from app.engines.apex.capture import Frame
from app.engines.apex.live_signals import SignalEngine
from app.engines.apex.scanner import Contract, Snapshot
from app.services import apex_signals as scanner, apex_signal_history as history
from app.services.apex_commit_barrier import SignalCommitBarrier

DAY = date(2026, 11, 30)
NOW = datetime(2026, 11, 30, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
STAMP = int(NOW.timestamp()*1000)
SCOPE = scanner.scope_key("u", "a")


def row():
    return {"timestamp_ms":STAMP,"last_quote_ms":STAMP,
            "outcome_state":"OBSERVING","target_reached":0}


def test_real_scanner_quantum_hides_speculative_signal(monkeypatch, tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    path = history._path()
    barrier = SignalCommitBarrier(path, DAY)
    contract = Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
                        date(2026,12,29),D("100"),D(".05"),1000)
    engine = SignalEngine(NS(contracts=[contract],stock_tokens={"TEST":456}),DAY,
        on_signal=lambda r:barrier.record(SCOPE,r),
        on_progress=lambda sid,r:barrier.progress(SCOPE,sid,r))
    state = {"engine":engine,"commit_barrier":barrier,"account":"a","date":DAY,
             "phase":"RUNNING","captured":True,"stop":asyncio.Event(),
             "task":NS(done=lambda:False)}
    health = {"started":True,"connected":True,"epoch":2}
    monkeypatch.setattr(scanner,"_states",{"u":state})
    monkeypatch.setattr(scanner,"_now",lambda:NOW)
    monkeypatch.setattr(scanner,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(scanner,"_account",lambda owner:NS(id="a",connected=True,is_paper=False))
    monkeypatch.setattr(scanner,"_connection_reason",lambda acct:None)
    monkeypatch.setattr(scanner.accounts,"is_sim_account",lambda acct:False)
    monkeypatch.setattr(scanner.ticker,"apex_capture_status",lambda *a:health)
    monkeypatch.setattr(scanner,"SCAN_PROCESS_BUDGET_NS",10**10)
    frames = []
    for i in range(3):
        t = STAMP-2000+i*1000
        spot={"instrument_token":456,"mode":"full","tradable":True,
              "exchange_timestamp":t//1000,"last_price":100+i*.05}
        opt={"instrument_token":123,"mode":"full","tradable":True,
             "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
             "depth":{"buy":[{"price":str(D("10")+D(".60")*i),"quantity":1000}],
                      "sell":[{"price":str(D("10.05")+D(".60")*i),"quantity":1000}]}}
        frames.extend([Frame(2*i+1,t,Snapshot(spot,t,2)),
                       Frame(2*i+2,t,Snapshot(opt,t+1,2))])
    started, release = Event(), Event()
    commit = barrier._commit
    def delayed(operations):
        started.set()
        if not release.wait(5):
            raise RuntimeError("fixture timeout")
        return commit(operations)
    monkeypatch.setattr(barrier,"_commit",delayed)

    async def run():
        task = asyncio.create_task(scanner._consume_scan_batch("u",state,frames,health))
        try:
            assert await asyncio.to_thread(started.wait,2)
            assert not barrier.publishable
            assert scanner.status("u")["data"] is None
            assert history.read(SCOPE,DAY)[1] == 0
        finally:
            release.set()
        assert await task
        assert barrier.publishable
        assert history.read(SCOPE,DAY)[1] == 1
        assert scanner.status("u")["data"]["generated"] == 1
        assert engine.diagnostics["persistence_batch_operations"] == 1
        engine.reset()
        await scanner._flush_signal_batch(state)
        assert history.read(SCOPE,DAY)[0][0]["outcome_state"] == "COVERAGE_INTERRUPTED"
    asyncio.run(run())


def test_atomic_failure_latches_unpublishable_and_rolls_back(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    barrier = SignalCommitBarrier(history._path(),DAY)
    sid = barrier.record(SCOPE,row())
    barrier.progress("wrong-scope",sid,{"last_quote_ms":STAMP+1,
                     "outcome_state":"STOP_OBSERVED","target_reached":0})
    with pytest.raises(OSError,match="commit failed"):
        asyncio.run(barrier.flush())
    assert barrier.failed and not barrier.publishable
    assert history.read(SCOPE,DAY)[1] == 0
    with pytest.raises(OSError):
        barrier.record(SCOPE,row())


def test_cancellation_waits_for_commit_but_does_not_publish(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT", str(tmp_path))
    barrier = SignalCommitBarrier(history._path(),DAY)
    barrier.record(SCOPE,row())
    started, release = Event(), Event()
    commit = barrier._commit
    def delayed(operations):
        started.set()
        if not release.wait(5):
            raise RuntimeError("fixture timeout")
        return commit(operations)
    monkeypatch.setattr(barrier,"_commit",delayed)
    async def run():
        task = asyncio.create_task(barrier.flush())
        try:
            assert await asyncio.to_thread(started.wait,2)
            task.cancel()
            await asyncio.sleep(0)
            assert not barrier.publishable
            assert not task.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(run())
    assert barrier.failed and not barrier.publishable
    # The SQLite transaction can commit despite coroutine cancellation;
    # its durable observation is retained, never retried or shown as active.
    assert history.read(SCOPE,DAY)[1] == 1


def test_staging_limit_fails_closed_before_disk_write(monkeypatch,tmp_path):
    import app.services.apex_commit_barrier as module
    monkeypatch.setattr(module,"MAX_SCANNER_OPERATIONS",1)
    path = tmp_path/"ledger.sqlite"
    barrier = SignalCommitBarrier(path,DAY)
    barrier.record(SCOPE,row())
    with pytest.raises(OSError,match="staging failed"):
        barrier.record(SCOPE,row())
    assert not barrier.publishable and barrier.failed
    assert not path.exists()
