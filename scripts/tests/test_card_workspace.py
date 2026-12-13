"""Synthetic filesystem metadata; no actual mount, unlock or user-data writes."""
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sterling_card_workspace as guard


@pytest.fixture
def card(tmp_path,monkeypatch):
    mount=tmp_path/"card"
    mount.mkdir()
    config={"mountpoint":str(mount),"filesystem_uuid":"configured-uuid"}
    original_stat=Path.stat
    root_device=Path("/").stat().st_dev
    def fake_stat(path,*args,**kwargs):
        result=original_stat(path,*args,**kwargs)
        if path==mount or path.is_relative_to(mount):
            return SimpleNamespace(st_dev=root_device+1,st_mode=result.st_mode)
        return result
    monkeypatch.setattr(Path,"stat",fake_stat)
    monkeypatch.setattr(Path,"is_mount",lambda p:p==mount)
    monkeypatch.setattr(guard.shutil,"disk_usage",
        lambda p:SimpleNamespace(free=guard.RESERVE_BYTES))
    monkeypatch.setattr(guard.subprocess,"check_output",
        lambda cmd,**kw:"configured-uuid" if cmd[-1]=="UUID" else "rw")
    return mount,config


def test_existing_and_future_card_paths(card):
    mount,config=card
    assert guard.require_workspace_paths(config,[mount,mount/"new"/"file"])==mount
    assert not (mount/"new").exists()


def test_root_and_redirected_paths_rejected(card,tmp_path):
    mount,config=card
    link=mount/"redirect"
    link.symlink_to(tmp_path,target_is_directory=True)
    for path in (tmp_path/"new",link/"file"):
        with pytest.raises(guard.StorageError,match="outside configured card"):
            guard.require_workspace_paths(config,[path])


def test_unmounted_card_rejected(card,monkeypatch):
    mount,config=card
    monkeypatch.setattr(Path,"is_mount",lambda p:False)
    with pytest.raises(guard.StorageError,match="unavailable"):
        guard.require_workspace_paths(config,[mount])


def test_capacity_reserve_before_allocation(card,monkeypatch):
    mount,config=card
    monkeypatch.setattr(guard.shutil,"disk_usage",
        lambda p:SimpleNamespace(free=guard.RESERVE_BYTES-1))
    with pytest.raises(guard.StorageError,match="reserve"):
        guard.require_workspace_paths(config,[mount/"new"])
    assert not (mount/"new").exists()


@pytest.mark.parametrize("uuid,options,expected",[
    ("other-uuid","rw","identity mismatch"),
    ("configured-uuid","ro","not writable"),
])
def test_wrong_identity_or_read_only_rejected(card,monkeypatch,uuid,options,expected):
    mount,config=card
    monkeypatch.setattr(guard.subprocess,"check_output",
        lambda cmd,**kw:uuid if cmd[-1]=="UUID" else options)
    with pytest.raises(guard.StorageError,match=expected):
        guard.require_workspace_paths(config,[mount])


def test_independent_root_destination_rejected(tmp_path):
    if tmp_path.stat().st_dev!=Path("/").stat().st_dev:
        pytest.skip("test scratch is not on root")
    with pytest.raises(guard.StorageError,match="root filesystem"):
        guard.require_independent_path(tmp_path/"new")
