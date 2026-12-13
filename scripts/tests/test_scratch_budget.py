"""Allocated-byte admission checks; no cleanup of user data."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sterling_scratch_budget import allocated_bytes, require_scratch_budget


def test_missing_workspace_does_not_allocate(tmp_path):
    root=tmp_path/"absent"
    assert allocated_bytes(root)==0
    assert not root.exists()


def test_allocated_blocks_count_hardlinks_once_and_do_not_follow_links(tmp_path):
    root=tmp_path/"scratch"
    root.mkdir()
    outside=tmp_path/"outside"
    outside.mkdir()
    (outside/"data").write_bytes(b"x"*65536)
    original=root/"file"
    original.write_bytes(b"x"*32768)
    (root/"hardlink").hardlink_to(original)
    redirect=root/"redirect"
    redirect.symlink_to(outside,target_is_directory=True)
    expected=sum(p.lstat().st_blocks*512 for p in (root,original,redirect))
    assert allocated_bytes(root)==expected
    assert require_scratch_budget(root,expected+1)==expected
    with pytest.raises(ValueError,match="budget exhausted"):
        require_scratch_budget(root,expected)
    assert original.read_bytes()==b"x"*32768
    assert (outside/"data").read_bytes()==b"x"*65536


@pytest.mark.parametrize("limit",[0,-1,True])
def test_invalid_budget_rejected(tmp_path,limit):
    with pytest.raises(ValueError,match="positive scratch budget"):
        require_scratch_budget(tmp_path,limit)


def test_symlink_or_regular_file_cannot_be_scratch_root(tmp_path):
    f=tmp_path/"file"
    f.touch()
    link=tmp_path/"link"
    link.symlink_to(tmp_path,target_is_directory=True)
    for path in (f,link):
        with pytest.raises(ValueError):
            allocated_bytes(path)
