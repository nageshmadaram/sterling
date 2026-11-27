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
    assert result == {"recent_events":[],"recorded_frames":None}


def test_report_discards_result_if_active_account_changes_during_read(monkeypatch):
    active = ["old"]
    def report(run,owner,account):
        assert account == "old"
        active[0] = "new"
        return {"run":run,"recent_events":[{"kind":"PAPER_SIGNAL"}]}
    monkeypatch.setattr(worker,"_active_account_id",lambda owner:active[0])
    monkeypatch.setattr(worker,"_workers",{"u":{"account":"old","run":"r",
        "journal":NS(report=report)}})
    assert asyncio.run(worker.report("u")) == {"recent_events":[],"recorded_frames":None}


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
