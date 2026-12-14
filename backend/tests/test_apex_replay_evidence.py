import pytest
from app.engines.apex.capture import Frame
from app.engines.apex.scanner import Snapshot
from app.engines.apex.journal import Journal


def frame(seq):
    return Frame(seq,1000+seq,Snapshot({"instrument_token":12},seq,1))


def test_capacity_failure_does_not_create_research_journal(tmp_path,monkeypatch):
    from app.engines.apex import journal
    path=tmp_path/'new'/'journal.db'
    def refuse(*args,**kwargs): raise RuntimeError('STORAGE_CAPACITY')
    monkeypatch.setattr(journal,'require_capacity',refuse)
    with pytest.raises(RuntimeError,match='STORAGE_CAPACITY'): Journal(path)
    assert not path.parent.exists()


def test_capacity_failure_preserves_prior_frames(tmp_path,monkeypatch):
    from app.engines.apex import journal
    j,run=setup(tmp_path)
    j.append(run,'u','a',[frame(1)])
    def refuse(*args,**kwargs): raise RuntimeError('STORAGE_CAPACITY')
    monkeypatch.setattr(journal,'require_capacity',refuse)
    with pytest.raises(RuntimeError,match='STORAGE_CAPACITY'):
        j.append(run,'u','a',[frame(2)])
    j.close(run,'u','a')
    assert j.replay_frames(run,'u','a')==[(frame(1),None)]


def setup(tmp_path):
    j = Journal(tmp_path/"apex.db")
    run = j.create_run("u","a",{"settings":{"session_date":"2026-11-27"}})
    return j,run


def test_exact_admission_round_trip_and_scoped_paging(tmp_path):
    j,run = setup(tmp_path)
    j.append(run,"u","a",[frame(1),frame(2)],admission={1:True,2:False})
    j.append(run,"u","a",[frame(3)])
    with pytest.raises(ValueError,match="terminal"):
        j.replay_frames(run,"u","a")
    j.close(run,"u","a")
    assert j.replay_frames(run,"u","a",limit=1) == [(frame(1),True)]
    assert j.replay_frames(run,"u","a",after_sequence=1) == [(frame(2),False),(frame(3),None)]
    with pytest.raises(ValueError):
        j.replay_frames(run,"other","a")


def test_conflict_rolls_back_new_frame(tmp_path):
    j,run = setup(tmp_path)
    j.append(run,"u","a",[frame(1)],admission={1:True})
    with pytest.raises(ValueError,match="conflicting"):
        j.append(run,"u","a",[frame(2),frame(1)],admission={2:True,1:False})
    j.close(run,"u","a")
    assert j.replay_frames(run,"u","a") == [(frame(1),True)]


def test_invalid_admission_rejected(tmp_path):
    j,run = setup(tmp_path)
    for flags in ({},{1:1},{1:True,2:False}):
        with pytest.raises(ValueError,match="admission"):
            j.append(run,"u","a",[frame(1)],admission=flags)
