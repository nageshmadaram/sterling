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
        if args[0] == "stats":
            return json.dumps({"total_size": 1024})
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
                           ledger=receipts.parent / "recovery_mirror_receipts", scratch=scratch,
                           primary=primary, independent=independent, password=password,
                           aid=aid, bid=bid, source=source, receipt=receipt, receipts=receipts)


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


def test_capacity_failure_prevents_copy_and_proof(setup, monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("RECOVERY_CAPACITY")
    monkeypatch.setattr(store, "_require_capacity", refuse)
    with pytest.raises(RuntimeError, match="RECOVERY_CAPACITY"):
        setup.run()
    assert "copy" not in setup.calls and "proof" not in setup.calls
    assert not list(setup.ledger.glob("*.json"))


def test_existing_copy_requires_restore_capacity(setup, monkeypatch):
    setup.copied.append(setup.destination)
    def refuse(*args, **kwargs):
        raise RuntimeError("RECOVERY_CAPACITY")
    monkeypatch.setattr(store, "_require_capacity", refuse)
    with pytest.raises(RuntimeError, match="RECOVERY_CAPACITY"):
        setup.run()
    assert "copy" not in setup.calls and "proof" not in setup.calls


@pytest.mark.parametrize("size", [None, 0, -1, True, "1024"])
def test_unverifiable_restore_size_blocks_copy(setup, monkeypatch, size):
    original = store._restic
    def restic(repo, password, *args):
        if args[0] == "stats":
            return json.dumps({"total_size": size})
        return original(repo, password, *args)
    monkeypatch.setattr(store, "_restic", restic)
    with pytest.raises(ValueError, match="size unavailable"):
        setup.run()
    assert "copy" not in setup.calls and "proof" not in setup.calls


@pytest.fixture
def retention(setup, monkeypatch):
    from app.core import recovery_retention as retention
    # Three newer snapshots are always protected; only the old exact alias
    # without a receipt is eligible for removal.
    candidate = {**setup.source, "id": "1" * 64, "time": "2020-01-01T00:00:00+00:00"}
    rows = {setup.sid: setup.source, candidate["id"]: candidate}
    for digit in "23":
        rows[digit * 64] = {**setup.source, "id": digit * 64, "tree": digit * 64}
    setup.copied.append(setup.destination)
    original = store._restic
    removed = []
    def restic(repo, password, *args):
        if args[0] == "snapshots" and repo == setup.primary:
            return json.dumps(list(rows.values()))
        if args[0] == "forget":
            assert repo == setup.primary and "--prune" not in args
            removed.extend(args[2:])
            for sid in args[2:]:
                rows.pop(sid)
            return "{}"
        return original(repo, password, *args)
    monkeypatch.setattr(store, "_restic", restic)
    proofs = []
    def restore(repo, sid, scratch, password, receipt):
        proofs.append((repo, sid))
        return {"historical.db": ("file", 10, "same-checksum")}
    monkeypatch.setattr(retention, "_restore_identity", restore)
    def run(apply=False):
        return retention.retain_duplicates(setup.primary, setup.independent, setup.scratch,
            setup.password, primary_id=setup.aid, independent_id=setup.bid,
            primary_device="/dev/primary", independent_device="/dev/other", apply=apply)
    return SimpleNamespace(run=run, rows=rows, removed=removed, proofs=proofs,
                           candidate=candidate, module=retention, setup=setup)


def test_retention_default_only_plans(retention):
    assert retention.run()[0]["status"] == "CANDIDATE_NOT_VERIFIED"
    assert not retention.removed and not retention.proofs


def test_retention_proves_both_repositories_before_forget_and_is_idempotent(retention):
    result = retention.run(apply=True)[0]
    assert result["status"] == "REMOVED_DUPLICATE_REFERENCES"
    assert result["prune_performed"] is False
    assert retention.proofs == [(retention.setup.primary, retention.setup.sid),
                                (retention.setup.independent, retention.setup.mid)]
    assert retention.removed == [retention.candidate["id"]]
    assert retention.setup.sid in retention.rows
    assert list(retention.setup.receipts.glob("*.json"))
    assert retention.run(apply=True) == []


@pytest.mark.parametrize("change", ["tree", "paths", "pin", "receipt"])
def test_retention_preserves_unique_pinned_and_receipted_snapshots(retention, change):
    row = retention.candidate
    if change == "tree": row["tree"] = "9" * 64
    if change == "paths": row["paths"] = ["/different/capture"]
    if change == "pin": row["tags"] += ["retain"]
    if change == "receipt":
        receipt = {**retention.setup.receipt, "snapshot_id": row["id"]}
        (retention.setup.receipts / (row["id"] + ".json")).write_text(json.dumps(receipt))
    assert retention.run(apply=True) == []
    assert not retention.removed


def test_retention_missing_independent_copy_blocks_deletion(retention):
    retention.setup.copied.clear()
    with pytest.raises(RuntimeError, match="No exact independent"):
        retention.run(apply=True)
    assert not retention.removed


@pytest.mark.parametrize("failure", ["proof", "bytes", "changed"])
def test_retention_failed_or_changed_proof_never_deletes(retention, monkeypatch, failure):
    calls = []
    def restore(*args):
        calls.append(args[0])
        if failure == "proof": raise RuntimeError("restore failed")
        if failure == "changed": retention.candidate["tags"] = ["sterling-recovery", "retain"]
        return {"file": len(calls) if failure == "bytes" else 1}
    monkeypatch.setattr(retention.module, "_restore_identity", restore)
    with pytest.raises(RuntimeError):
        retention.run(apply=True)
    assert not retention.removed


def test_retention_forget_failure_leaves_durable_failure_receipt(retention, monkeypatch):
    original = store._restic
    def restic(repo, password, *args):
        if args[0] == "forget": raise RuntimeError("forget failed")
        return original(repo, password, *args)
    monkeypatch.setattr(store, "_restic", restic)
    with pytest.raises(RuntimeError, match="forget failed"):
        retention.run(apply=True)
    ledger = retention.setup.receipts.parent / "recovery_retention_receipts"
    receipt = json.loads(next(ledger.glob("*.json")).read_text())
    assert receipt["status"] == "FAILED_OR_PARTIAL_REQUIRES_RECONCILIATION"
    assert not retention.removed


@pytest.mark.parametrize("failure", ["none", "capacity", "proof", "escape", "manifest"])
def test_retention_actual_restore_boundary(setup, monkeypatch, tmp_path, failure):
    from app.core import recovery_retention as retention
    allocations = []
    def capacity(requirements):
        allocations.extend(requirements)
        if failure == "capacity": raise RuntimeError("RECOVERY_CAPACITY")
    monkeypatch.setattr(store, "_require_capacity", capacity)
    def materialize(sid, repo, work, password):
        backup = (tmp_path / "outside") if failure == "escape" else work / "backup"
        backup.mkdir()
        (backup / "historical.db").write_bytes(b"unique historical observations")
        return {"snapshot_id": sid, "backup": str(backup),
                "restore_verified": failure != "proof"}
    monkeypatch.setattr(store, "materialize_snapshot", materialize)
    if failure == "manifest":
        monkeypatch.setattr(backup_manifest, "read_backup_manifest",
            lambda path: SimpleNamespace(**{**setup.receipt,"backup_id":"different"}))
    if failure == "none":
        inventory = retention._restore_identity(setup.primary, setup.sid, setup.scratch,
                                                setup.password, setup.receipt)
        assert inventory["historical.db"][1] == len(b"unique historical observations")
    else:
        with pytest.raises(RuntimeError):
            retention._restore_identity(setup.primary, setup.sid, setup.scratch,
                                         setup.password, setup.receipt)
    assert allocations == [(setup.scratch, 2048)]
    assert not list(setup.scratch.glob("sterling-retention-*"))


@pytest.mark.parametrize("enabled,mirror_failed", [(False,False),(True,False),(True,True)])
def test_automatic_retention_only_after_successful_explicit_mirror_hook(monkeypatch, enabled, mirror_failed):
    import sys
    from app.core import recovery_retention as retention
    events = []
    def mirror_run(*args, **kwargs):
        events.append("mirror")
        if mirror_failed: raise RuntimeError("mirror failed")
        return []
    def retain(*args, **kwargs):
        assert kwargs["apply"] is True
        events.append("retention")
        return []
    monkeypatch.setattr(mirror, "mirror_pending", mirror_run)
    monkeypatch.setattr(retention, "retain_duplicates", retain)
    argv = ["mirror"]
    for name in ("primary", "independent", "scratch", "password", "primary-id",
                 "independent-id", "primary-device", "independent-device"):
        argv += ["--" + name, "test-value"]
    if enabled: argv.append("--retain-duplicates")
    monkeypatch.setattr(sys, "argv", argv)
    if mirror_failed:
        with pytest.raises(RuntimeError, match="mirror failed"): mirror.main()
    else:
        assert mirror.main() == 0
    assert events == (["mirror", "retention"] if enabled and not mirror_failed else ["mirror"])
