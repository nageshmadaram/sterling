from app.services.pcr_capture_capacity import Capacity, blocker
from dataclasses import replace
import pytest

ROOM=Capacity(256,1024,1024,1000,1000,1000,1000)


def test_exact_result_budget_and_impossible_repeat():
    assert blocker(ROOM,8,32) is None
    assert blocker(ROOM,32,32)=="Opportunity archive has insufficient result slots for approved plan"
    assert blocker(replace(ROOM,opportunity_slots=7),8,1) is not None
    assert blocker(replace(ROOM,recording_slots=1),1,2)=="Recording manifest has insufficient slots for approved plan"


def test_byte_and_batch_exhaustion_remain_fail_closed():
    for name in ("opportunity_account_bytes","opportunity_total_bytes","stream_batch_slots",
                 "stream_account_bytes","stream_total_bytes"):
        assert blocker(replace(ROOM,**{name:0}),1,1) is not None


def test_unknown_future_payload_size_is_not_a_capacity_guarantee():
    assert blocker(replace(ROOM,stream_account_bytes=1),1,1) is None


def test_no_invalid_or_boolean_plan():
    for contracts,cycles in ((True,1),(1,True),(0,1),(1,33),(33,1)):
        with pytest.raises(ValueError):
            blocker(ROOM,contracts,cycles)


def test_physical_capacity_refusal_precedes_research_database_write(tmp_path,monkeypatch):
    from app.services import research_workspace as store
    path=tmp_path/'absent.db'
    monkeypatch.setattr(store.db,'_DB_PATH',str(path))
    def refuse(*args,**kwargs): raise RuntimeError('STORAGE_CAPACITY')
    monkeypatch.setattr(store,'require_capacity',refuse)
    with pytest.raises(store.ResearchUnavailable,match='headroom'):
        store.archive('owner','account',{'observation':'preserve'})
    assert not path.exists()
