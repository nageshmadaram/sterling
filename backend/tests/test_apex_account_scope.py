import asyncio
from types import SimpleNamespace as NS

from app.services import apex_worker as worker


def test_other_account_runtime_is_hidden(monkeypatch):
    state = {"account":"old","task":NS(done=lambda:False)}
    monkeypatch.setattr(worker,"_workers",{"u":state})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"new")
    status = worker.status("u")
    assert status["phase"] == "ACCOUNT_CHANGED"
    assert status["runtime"] is None and status["run"] is None
    assert not status["configured"]


def test_report_does_not_return_old_account_worker(monkeypatch):
    monkeypatch.setattr(worker,"_workers",{"u":{"account":"old"}})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"new")
    monkeypatch.setattr(worker,"_apex_env",lambda suffix:None)
    result = asyncio.run(worker.report("u"))
    assert result == {"recent_events":[],"recorded_frames":None,"account_scope":worker.scope_key("u","new"),"history_state":"JOURNAL_UNAVAILABLE"}


def test_report_discards_result_if_active_account_changes_during_read(monkeypatch):
    active = ["old"]
    def report(run,owner,account):
        assert account == "old"
        active[0] = "new"
        return {"run":run,"recent_events":[{"kind":"PAPER_SIGNAL"}]}
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:active[0])
    monkeypatch.setattr(worker,"_workers",{"u":{"account":"old","run":"r",
        "journal":NS(report=report)}})
    assert asyncio.run(worker.report("u")) == {"recent_events":[],"recorded_frames":None,"account_scope":None,"history_state":"ACCOUNT_CHANGED"}


def test_validation_discards_result_after_active_account_switch(monkeypatch):
    active = ["old"]
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:active[0])
    monkeypatch.setattr(worker,"_apex_env",lambda suffix:"unused")
    def read(*args):
        assert args[-2:]==("u","old")
        active[0]="new"
        return {"status":"DESCRIPTIVE_PASS","private":"old"}
    monkeypatch.setattr(worker,"read_validation",read)
    result = asyncio.run(worker.validation("u"))
    assert result["status"]=="ACCOUNT_CHANGED" and "private" not in result


def test_validation_refuses_active_worker(monkeypatch):
    monkeypatch.setattr(worker,"_workers",{"u":{"task":NS(done=lambda:False)}})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    monkeypatch.setattr(worker,"read_validation",lambda *a: (_ for _ in ()).throw(AssertionError("must not replay")))
    result = asyncio.run(worker.validation("u"))
    assert result["status"]=="BUSY"
    assert result["account_scope"]==worker.scope_key("u","a")


def test_validation_refuses_worker_transition(monkeypatch):
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_locks",{})
    monkeypatch.setattr(worker,"_validations",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    async def exercise():
        async with worker._locks.setdefault("u",asyncio.Lock()):
            result = await worker.validation("u")
            assert result["failures"]==["PAPER_WORKER_TRANSITION_IN_PROGRESS"]
    asyncio.run(exercise())


def test_cancelled_validation_retains_start_fence_until_thread_finishes(monkeypatch):
    from threading import Event
    import pytest
    started,release = Event(),Event()
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_locks",{})
    monkeypatch.setattr(worker,"_validations",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    monkeypatch.setattr(worker,"_apex_env",lambda suffix:"unused")
    def read(*args):
        started.set()
        if not release.wait(5):
            raise AssertionError("test did not release validation")
        return {"status":"DESCRIPTIVE_PASS"}
    monkeypatch.setattr(worker,"read_validation",read)
    async def exercise():
        request = asyncio.create_task(worker.validation("u"))
        try:
            assert await asyncio.to_thread(started.wait,5)
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
            assert not worker._validations["u"].done()
            with pytest.raises(ValueError,match="validation is still running"):
                await worker.start("u")
            result = await worker.validation("u")
            assert result["failures"]==["VALIDATION_IN_PROGRESS"]
            task = worker._validations["u"]
            release.set()
            await task
            await asyncio.sleep(0)
            assert "u" not in worker._validations
        finally:
            release.set()
    asyncio.run(exercise())


def test_stop_waits_for_start_and_request_cancellation_does_not_cancel_worker(monkeypatch):
    import pytest
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_locks",{})
    monkeypatch.setattr(worker,"status",lambda owner:{"phase":"CLOSED"})
    async def exercise():
        stopping,finish = asyncio.Event(),asyncio.Event()
        async def paper():
            await stopping.wait()
            await finish.wait()
        lock = worker._locks.setdefault("u",asyncio.Lock())
        async with lock:
            request = asyncio.create_task(worker.stop("u"))
            await asyncio.sleep(0)
            assert not request.done()
            task = asyncio.create_task(paper())
            worker._workers["u"] = {"stop":stopping,"task":task}
        try:
            await asyncio.wait_for(stopping.wait(),1)
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
            assert not task.cancelled() and not task.done()
        finally:
            finish.set()
            await task
    asyncio.run(exercise())


def test_report_attaches_authoritative_account_scope(monkeypatch):
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    monkeypatch.setattr(worker,"_workers",{"u":{"account":"a","run":"r",
        "journal":NS(report=lambda *args:{"run":"r","recent_events":[]})}})
    result = asyncio.run(worker.report("u"))
    assert result["account_scope"] == worker.scope_key("u","a")


def test_status_reports_market_phase_without_starting_worker(monkeypatch):
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:None)
    monkeypatch.setattr(worker,"session_phase",lambda *args,**kwargs:"closed")
    result = worker.status("u")
    assert result["phase"] == "IDLE" and result["market_phase"] == "closed"
    assert result["runtime"] is None and not result["configured"]


def test_start_blockers_are_redacted_and_distinguish_broker_market_and_configuration(monkeypatch):
    monkeypatch.setattr(worker,"_configured",lambda:True)
    monkeypatch.setattr(worker,"_read_config",lambda owner:{"account":"a","discovery":{"source":"kite"}})
    monkeypatch.setattr(worker,"_active_account",lambda owner:NS(id="a",is_paper=False,connected=False))
    assert worker._start_blockers("u","a","closed") == ["BROKER_DISCONNECTED"]
    monkeypatch.setattr(worker,"_active_account",lambda owner:NS(id="a",is_paper=False,connected=True))
    assert worker._start_blockers("u","a","closed") == ["CONTINUOUS_MARKET_SESSION_REQUIRED"]
    assert worker._start_blockers("u","a","continuous") == []
    monkeypatch.setattr(worker,"_read_config",lambda owner:{"account":"different-private-account"})
    assert worker._start_blockers("u","a","continuous") == ["CONFIGURED_ACCOUNT_MISMATCH"]


def test_status_exposes_transition_and_validation_fences(monkeypatch):
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_locks",{})
    monkeypatch.setattr(worker,"_validations",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    monkeypatch.setattr(worker,"_start_blockers",lambda *args:[])
    async def exercise():
        async with worker._locks.setdefault("u",asyncio.Lock()):
            status = worker.status("u")
            assert status["transitioning"] and status["start_blockers"] == ["PAPER_WORKER_TRANSITION_IN_PROGRESS"]
        pending = asyncio.get_running_loop().create_future()
        worker._validations["u"] = pending
        status = worker.status("u")
        assert status["validating"] and status["start_blockers"] == ["VALIDATION_IN_PROGRESS"]
        pending.cancel()
    asyncio.run(exercise())


def test_report_distinguishes_missing_account_journal_and_empty_history(monkeypatch,tmp_path):
    from app.engines.apex.journal import Journal
    monkeypatch.setattr(worker,"_workers",{})
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:None)
    assert asyncio.run(worker.report("u"))["history_state"]=="ACTIVE_ACCOUNT_REQUIRED"
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:"a")
    path = tmp_path/"empty.sqlite"
    monkeypatch.setattr(worker,"_apex_env",lambda suffix:str(path))
    assert asyncio.run(worker.report("u"))["history_state"]=="JOURNAL_UNAVAILABLE"
    assert not path.exists()
    Journal(path)
    assert asyncio.run(worker.report("u"))["history_state"]=="NO_RECORDED_RUN"


def test_cancelled_startup_journal_creation_finalizes_abandoned_run():
    from threading import Event
    import pytest
    started, release = Event(), Event()
    closed = []
    def create(*args):
        started.set()
        if not release.wait(5):
            raise AssertionError("creation was not released")
        return "run"
    journal=NS(create_run=create,close=lambda *args:closed.append(args))
    async def exercise():
        request=asyncio.create_task(worker._create_run_cancellation_safe(journal,"u","a",{}))
        try:
            assert await asyncio.to_thread(started.wait,5)
            request.cancel()
            await asyncio.sleep(0)
            assert not request.done()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await request
            assert closed==[("run","u","a","FAILED")]
        finally:
            release.set()
    asyncio.run(exercise())


def test_static_universe_cannot_start_outside_continuous_session(monkeypatch):
    import pytest
    monkeypatch.setattr(worker, "_workers", {})
    monkeypatch.setattr(worker, "_locks", {})
    monkeypatch.setattr(worker, "_validations", {})
    monkeypatch.setattr(worker, "_configured", lambda: True)
    monkeypatch.setattr(worker, "_read_config", lambda owner: {"account": "a", "settings": {}})
    monkeypatch.setattr(worker, "_active_account", lambda owner: NS(id="a", is_paper=False, connected=True))
    monkeypatch.setattr(worker, "session_phase", lambda *args, **kwargs: "closed")
    monkeypatch.setattr(worker, "_load", lambda *args: pytest.fail("Closed market must not prepare a run"))
    assert worker._start_blockers("u", "a", "closed") == ["CONTINUOUS_MARKET_SESSION_REQUIRED"]
    with pytest.raises(ValueError, match="requires continuous market session"):
        asyncio.run(worker.start("u"))
    assert worker._workers == {}
