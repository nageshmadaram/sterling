"""Independent mirror retry and safety tests; Restic transport is mocked."""
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import backup_manifest, recovery_mirror as mirror, recovery_store as store, state_paths


@pytest.fixture
def setup(tmp_path, monkeypatch):
    primary, independent, scratch, state = (
        tmp_path / name for name in ("primary", "independent", "scratch", "state")
    )
    for path in (primary, independent, scratch, state):
        path.mkdir(mode=0o700)
    password = tmp_path / "password"
    password.write_text("test-only")
    password.chmod(0o600)
    receipts = state / "data/manifests/recovery_receipts"
    receipts.mkdir(parents=True)
    sid, mid = "a" * 64, "b" * 64
    aid, bid = "c" * 64, "d" * 64
    now = datetime.now(timezone.utc).isoformat()
    receipt = {"snapshot_id": sid, "repository": str(primary), "restore_verified": True,
               "release_sha": "e" * 40, "backup_id": "backup-1",
               "created_at": now, "verified_at": now}
    (receipts / (sid + ".json")).write_text(json.dumps(receipt))
    source = {"id": sid, "tree": "f" * 64, "paths": ["/capture/backup-1"],
              "time": now, "tags": ["sterling-recovery"]}
    destination = {**source, "id": mid}
    calls = []
    copied = []
    failure = []

    monkeypatch.setattr(state_paths, "state_root", lambda: state)
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)
    monkeypatch.setattr(mirror, "_verify_mounts", lambda *args: None)

    def restic(repo, pw, *args):
        assert pw == password
        calls.append(args[0])
        if args[0] == "cat":
            return json.dumps({"id": aid if repo == primary else bid, "version": 2})
        if args[0] == "snapshots":
            return json.dumps([source] if repo == primary else copied)
        if args[0] == "copy":
            assert repo == independent and args[-1] == sid
            copied.append(destination)
            return ""
        raise AssertionError(args)

    def materialize(snapshot, repo, work, pw):
        calls.append("proof")
        assert snapshot == mid and repo == independent and pw == password
        if failure:
            raise RuntimeError("restore failed")
        path = work / "restored"
        path.mkdir()
        return {"snapshot_id": mid, "restore_verified": True, "backup": str(path)}

    monkeypatch.setattr(store, "_restic", restic)
    monkeypatch.setattr(store, "materialize_snapshot", materialize)
    monkeypatch.setattr(backup_manifest, "read_backup_manifest",
                        lambda path: SimpleNamespace(**receipt))

    def run(**kwargs):
        return mirror.mirror_pending(primary, independent, scratch, password,
                                     primary_id=aid, independent_id=bid,
                                     primary_device="/dev/primary", independent_device="/dev/other",
                                     **kwargs)
    return SimpleNamespace(run=run, calls=calls, copied=copied, failure=failure,
                           destination=destination, sid=sid, mid=mid,
                           ledger=receipts.parent / "recovery_mirror_receipts", scratch=scratch)


def test_mirror_is_idempotent(setup):
    assert setup.run()[0]["status"] == "MIRRORED"
    assert setup.run()[0]["status"] == "ALREADY_VERIFIED"
    assert setup.calls.count("copy") == setup.calls.count("proof") == 1
    assert not list(setup.scratch.glob("sterling-mirror-*"))


def test_failed_proof_retries_existing_copy_not_live_capture(setup):
    setup.failure.append(True)
    with pytest.raises(RuntimeError, match="restore failed"):
        setup.run()
    assert not list(setup.ledger.glob("*.json"))
    setup.failure.clear()
    assert setup.run()[0]["status"] == "MIRRORED"
    assert setup.calls.count("copy") == 1
    assert setup.calls.count("proof") == 2


def test_previously_verified_manual_baseline_requires_exact_identity(setup):
    setup.copied.append(setup.destination)
    assert setup.run(baseline=(setup.sid, setup.mid))[0]["status"] == "OPERATOR_VERIFIED_BASELINE"
    assert "copy" not in setup.calls and "proof" not in setup.calls
    assert not list(setup.ledger.glob("*.json"))


def test_wrong_baseline_is_rejected(setup):
    setup.copied.append(setup.destination)
    with pytest.raises(ValueError, match="baseline tree differs"):
        setup.run(baseline=(setup.sid, "9" * 64))


def test_missing_recorded_mirror_is_not_a_pass(setup):
    setup.run()
    setup.copied.clear()
    with pytest.raises(ValueError, match="Recorded independent recovery identity differs"):
        setup.run()


def test_ambiguous_mirror_is_rejected(setup):
    setup.copied.extend([setup.destination, {**setup.destination, "id": "9" * 64}])
    with pytest.raises(ValueError, match="Ambiguous"):
        setup.run()


def test_same_mount_cannot_be_independent(tmp_path):
    with pytest.raises(ValueError, match="separate repository mounts"):
        mirror._verify_mounts(tmp_path, tmp_path, "/dev/same", "/dev/same")


def test_physical_disks_resolve_partition_and_encryption(monkeypatch):
    tree = {"blockdevices":[{"type":"crypt","maj:min":"253:0","children":[
        {"type":"part","maj:min":"179:1","children":[{"type":"disk","maj:min":"179:0"}]}]}]}
    monkeypatch.setattr(mirror.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout=json.dumps(tree)))
    assert mirror._physical_disks("/dev/dm-0") == frozenset({"179:0"})


@pytest.mark.parametrize("tree", [
    {"blockdevices":[]},
    {"blockdevices":[{"type":"part","maj:min":"179:1"}]},
    {"blockdevices":[{"type":"disk","maj:min":None}]},
])
def test_unverified_block_ancestry_is_refused(monkeypatch, tree):
    monkeypatch.setattr(mirror.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout=json.dumps(tree)))
    with pytest.raises(ValueError, match="Unverified recovery"):
        mirror._physical_disks("/dev/dm-0")


@pytest.mark.parametrize("destination,scratch,error", [
    ("sd","nvme","repositories share a physical disk"),
    ("nvme","sd","proof scratch shares a primary or production physical disk"),
    ("nvme","nvme",None),
    ("production","nvme","Independent repository shares a production physical disk"),
    ("nvme","production","proof scratch shares a primary or production physical disk"),
])
def test_mirror_requires_physical_independence(monkeypatch, destination, scratch, error):
    paths = {name: SimpleNamespace(stat=lambda n=n: SimpleNamespace(st_dev=n))
             for n,name in enumerate(("primary","independent","scratch","state"),1)}
    devices = {id(paths[name]): "/dev/"+name for name in paths}
    disks = {"/dev/primary":"sd","/dev/independent":destination,
             "/dev/scratch":scratch,"/dev/state":"production"}
    monkeypatch.setattr(mirror,"_mount_source",lambda path: devices[id(path)])
    monkeypatch.setattr(mirror,"_physical_disks",lambda device: frozenset({disks[device]}))

    def verify():
        mirror._verify_mounts(paths["primary"], paths["independent"],
                              "/dev/primary", "/dev/independent",
                              paths["scratch"], paths["state"])
    if error:
        with pytest.raises(ValueError,match=error):
            verify()
    else:
        verify()


def test_loop_backed_encrypted_images_resolve_to_same_physical_disk(monkeypatch):
    def run(args, **kwargs):
        device = args[-1]
        if device == "/dev/mmcblk0p1":
            tree = {"type":"part","maj:min":"179:1","children":[
                {"type":"disk","maj:min":"179:0"}]}
        else:
            idx = 3 if device == "/dev/dm-1" else 25
            tree = {"type":"crypt","maj:min":f"253:{idx}","children":[
                {"type":"loop","maj:min":f"7:{idx}"}]}
        return SimpleNamespace(stdout=json.dumps({"blockdevices":[tree]}))

    monkeypatch.setattr(mirror.subprocess, "run", run)
    monkeypatch.setattr(mirror, "_loop_backing_device", lambda _: "/dev/mmcblk0p1")
    assert mirror._physical_disks("/dev/dm-1") == frozenset({"179:0"})
    assert mirror._physical_disks("/dev/dm-0") == frozenset({"179:0"})


def test_loop_ancestry_cycle_rejected(monkeypatch):
    tree = {"blockdevices":[{"type":"loop","maj:min":"7:25"}]}
    monkeypatch.setattr(mirror.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout=json.dumps(tree)))
    monkeypatch.setattr(mirror, "_loop_backing_device", lambda _: "/dev/loop25")
    with pytest.raises(ValueError, match="cyclic"):
        mirror._physical_disks("/dev/loop25")


@pytest.mark.parametrize("raw", ["", "relative.img", "/removed.img (deleted)", "/missing.img"])
def test_unverified_loop_backing_file_rejected(monkeypatch, raw):
    monkeypatch.setattr(Path, "read_text", lambda self: raw)
    monkeypatch.setattr(Path, "is_file", lambda self: False)
    with pytest.raises(ValueError, match="Unverified recovery loop backing"):
        mirror._loop_backing_device("7:25")


def test_loop_backing_file_uses_host_filesystem(monkeypatch, tmp_path):
    image = tmp_path / "encrypted volume.img"
    image.touch()
    monkeypatch.setattr(Path, "read_text", lambda self: str(image) + "\n")
    monkeypatch.setattr(mirror, "_mount_source", lambda p: "/dev/mmcblk0p1" if p == image else "")
    assert mirror._loop_backing_device("7:25") == "/dev/mmcblk0p1"
