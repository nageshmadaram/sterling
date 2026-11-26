"""Independent backup must not treat two logical SD volumes as two devices."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "independent", Path(__file__).parents[1] / "sterling_independent_backup.py"
)
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def test_loop_source_resolves_outer_physical_disk(tmp_path, monkeypatch):
    image = tmp_path / "vault.luks"
    image.write_bytes(b"image")
    monkeypatch.setattr(backup, "mount_source",
                        lambda p: "/dev/sdcard" if p == image else "/dev/dm-0")
    monkeypatch.setattr(backup, "block_chain", lambda d: (
        [("/dev/dm-0", "crypt"), ("/dev/loop3", "loop")]
        if d == "/dev/dm-0" else [("/dev/mmcblk0", "disk")]
    ))
    monkeypatch.setattr(backup, "command", lambda *args: str(image))
    assert backup.physical_disks(tmp_path) == {"/dev/mmcblk0"}
    with pytest.raises(ValueError, match="physical device"):
        backup.physical_disks(tmp_path, destination=True)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    src = tmp_path / "source" / "backup"
    dst = tmp_path / "destination"
    src.mkdir(parents=True)
    dst.mkdir()
    (src / "release.json").write_text("release")
    (src / "manifest.json").write_text("manifest")
    monkeypatch.setattr(backup, "RESERVE", 0)
    monkeypatch.setattr(backup, "physical_disks",
                        lambda p, **kw: {"destination" if kw.get("destination") else "source"})
    return src, dst


def manifest(src):
    return SimpleNamespace(
        restore_test_status="PASSED",
        release_sha="a"*40,
        file_checksums={"release.json": backup.digest(src / "release.json")},
    )


def test_independent_copy_preserves_original(paths):
    src, dst = paths
    before = backup.inventory(src)
    result = backup.copy_verified(
        src, dst,
        prove=lambda *a, **kw: SimpleNamespace(passed=True),
        read_manifest=lambda p: manifest(src),
    )
    assert backup.inventory(result) == before == backup.inventory(src)


def test_same_disk_refused(paths, monkeypatch):
    src, dst = paths
    monkeypatch.setattr(backup, "physical_disks", lambda *a, **kw: {"same"})
    with pytest.raises(ValueError, match="share physical"):
        backup.copy_verified(src, dst, prove=None, read_manifest=None)


def test_failed_restore_never_publishes_copy(paths):
    src, dst = paths
    with pytest.raises(ValueError, match="restore verification"):
        backup.copy_verified(
            src, dst, prove=lambda *a, **kw: SimpleNamespace(passed=False),
            read_manifest=lambda p: manifest(src),
        )
    assert not (dst / src.name).exists()
    assert (src / "manifest.json").is_file()


def test_nonempty_wal_refused(paths):
    src, dst = paths
    (src / "state.db-wal").write_bytes(b"uncheckpointed")
    with pytest.raises(ValueError, match="nonempty SQLite"):
        backup.copy_verified(src, dst, prove=None, read_manifest=None)


def test_symlink_refused(paths):
    src, dst = paths
    (src / "link").symlink_to(src / "release.json")
    with pytest.raises(ValueError, match="non-regular"):
        backup.copy_verified(src, dst, prove=None, read_manifest=None)


def test_card_dependency_is_required():
    unit = (Path(__file__).parents[2] /
            "deploy/systemd/sterling-card-storage.conf").read_text()
    assert "Requires=sterling-storage-card.service" in unit
    assert "After=sterling-storage-card.service" in unit
    assert "ExecStartPre=" in unit
