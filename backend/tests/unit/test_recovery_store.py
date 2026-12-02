"""Narrow adapter contract tests. Real Restic and restore integration are separate."""
import json
from pathlib import Path
import shutil

import pytest

from app.core import recovery_store as store


def _setup(tmp_path):
    source = tmp_path / "legacy" / "2026-11-27"
    source.mkdir(parents=True)
    (source / "manifest.json").write_text("{}")
    (source / "sterling_paper.db").write_bytes(b"historical records")
    (source / "empty").mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    password = tmp_path / "password"
    password.write_text("test-only")
    password.chmod(0o600)
    return source, repo, scratch, password


@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("corrupt", [False, True])
def test_import_preserves_source_and_requires_exact_restored_bytes(tmp_path, monkeypatch, corrupt, fresh):
    source, repo, scratch, password = _setup(tmp_path)
    snapshot_id = "a" * 64
    proof_paths = []
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)
    monkeypatch.setattr(store, "_require_capacity", lambda *a, **k: None)
    monkeypatch.setattr(store, "_proof", lambda path, work: proof_paths.append(path))

    def restic(repository, password_file, *args):
        assert repository == repo and password_file == password
        if args[0] == "cat":
            return '{"version":2}'
        if args[0] == "backup":
            return json.dumps({"message_type": "summary", "snapshot_id": snapshot_id[:8]})
        if args[0] == "snapshots":
            return json.dumps([{"id": snapshot_id, "paths": [str(source)]}])
        if args[0] == "restore":
            restored = Path(args[-1]) / source.relative_to("/")
            shutil.copytree(source, restored)
            if corrupt:
                (restored / "sterling_paper.db").write_bytes(b"wrong")
            return ""
        raise AssertionError(args)

    monkeypatch.setattr(store, "_restic", restic)
    phases = []

    def run_import():
        if fresh:
            return store._import_snapshot(source, repo, scratch, password,
                                          fresh_capture=True, progress=phases.append)
        return store.import_snapshot(source, repo, scratch, password,
                                     progress=phases.append)

    if corrupt:
        with pytest.raises(RuntimeError, match="differs"):
            run_import()
        assert len(proof_paths) == (0 if fresh else 1)
    else:
        result = run_import()
        assert result["restore_verified"] is True
        assert result["snapshot_id"] == snapshot_id
        assert result["source_retained"] is True
        assert len(proof_paths) == (1 if fresh else 2)
        assert "restored database and release integrity proof" in " ".join(phases)
    assert ("historical source restore proof" in " ".join(phases)) is not fresh
    assert "Restic isolated materialization" in " ".join(phases)
    assert (source / "sterling_paper.db").read_bytes() == b"historical records"
    assert not list(scratch.iterdir())


def test_symlink_is_not_a_backup_member(tmp_path):
    source, *_ = _setup(tmp_path)
    (source / "link").symlink_to(source / "manifest.json")
    with pytest.raises(ValueError, match="Non-regular"):
        store._inventory(source)


def test_overlapping_storage_is_refused(tmp_path):
    source, repo, scratch, password = _setup(tmp_path)
    with pytest.raises(ValueError, match="overlap"):
        store.import_snapshot(source, repo, source, password)


def test_insecure_password_permissions_are_refused(tmp_path):
    source, repo, scratch, password = _setup(tmp_path)
    password.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        store.import_snapshot(source, repo, scratch, password)


def test_partial_configuration_never_falls_back(monkeypatch):
    for key in ("STERLING_RECOVERY_REPOSITORY", "STERLING_RECOVERY_SCRATCH",
                "STERLING_RECOVERY_PASSWORD_FILE"):
        monkeypatch.delenv(key, raising=False)
    assert store.configured_recovery() is None
    monkeypatch.setenv("STERLING_RECOVERY_REPOSITORY", "/not-configured")
    with pytest.raises(ValueError, match="Incomplete"):
        store.configured_recovery()


def test_concurrent_capture_refused(tmp_path):
    with store.capture_lock(tmp_path):
        with pytest.raises(RuntimeError, match="Another"):
            with store.capture_lock(tmp_path):
                pytest.fail("second lock unexpectedly acquired")


@pytest.fixture
def discovery(tmp_path, monkeypatch):
    from app.core import backup_coverage, backup_manifest

    monkeypatch.delenv("STERLING_BACKUP_DATABASES", raising=False)
    state = tmp_path / "state"
    state.mkdir()
    runtime = state / "sterling_paper.db"
    evidence = state / "observations.db"
    engine = state / "kite_engine.db"
    intent = state / "intents.db"
    acceptance = state / "acceptance.sqlite3"
    for path in (runtime, evidence):
        path.touch()
    declarations = [runtime, evidence, engine, intent]
    artifacts = [
        (backup_coverage.RequiredArtifact(
            path.name, backup_coverage.ArtifactKind.DATABASE,
            lambda root: None, "test database",
            required_before_live=required,
        ), path)
        for path, required in (
            (runtime, True), (evidence, True), (engine, False),
            (intent, False), (acceptance, False),
        )
    ]
    monkeypatch.setattr(backup_manifest, "declared_databases",
                        lambda root: tuple(declarations))
    monkeypatch.setattr(backup_coverage, "resolve_artifacts",
                        lambda root: tuple(artifacts))
    return state, declarations, artifacts, runtime, evidence, engine, intent, acceptance


def test_discovery_allows_absent_registered_optional_databases(discovery):
    state, _, _, runtime, evidence, *_ = discovery
    assert store._capture_databases(state) == (runtime, evidence)


def test_discovery_includes_new_registry_database(discovery):
    state, _, _, runtime, evidence, engine, intent, acceptance = discovery
    for path in (engine, intent, acceptance):
        path.touch()
    assert store._capture_databases(state) == (
        runtime, evidence, engine, intent, acceptance
    )


def test_discovery_explicit_list_still_includes_present_registry(discovery, monkeypatch):
    state, declarations, _, runtime, evidence, engine, _, acceptance = discovery
    declarations[:] = [runtime]
    monkeypatch.setenv("STERLING_BACKUP_DATABASES", str(runtime))
    engine.touch()
    acceptance.touch()
    assert store._capture_databases(state) == (runtime, evidence, engine, acceptance)


def test_discovery_rejects_explicit_missing_optional(discovery, monkeypatch):
    state, declarations, _, runtime, _, engine, *_ = discovery
    declarations[:] = [runtime, engine]
    monkeypatch.setenv("STERLING_BACKUP_DATABASES", f"{runtime}:{engine}")
    with pytest.raises(FileNotFoundError, match="Required recovery database missing"):
        store._capture_databases(state)


def test_discovery_rejects_missing_required_database(discovery):
    state, _, _, runtime, *_ = discovery
    runtime.unlink()
    with pytest.raises(FileNotFoundError, match="Required recovery database missing"):
        store._capture_databases(state)


def test_discovery_rejects_unknown_missing_declaration(discovery):
    state, declarations, *_ = discovery
    declarations.append(state / "unknown.db")
    with pytest.raises(FileNotFoundError, match="Required recovery database missing"):
        store._capture_databases(state)


def test_discovery_rejects_unresolved_database_registry(discovery):
    state, _, artifacts, *_ = discovery
    artifact, _ = artifacts[-1]
    artifacts[-1] = (artifact, None)
    with pytest.raises(ValueError, match="Cannot resolve database artifact"):
        store._capture_databases(state)


def test_discovery_rejects_basename_collision(discovery):
    state, declarations, _, runtime, *_ = discovery
    other = state / "other" / runtime.name
    other.parent.mkdir()
    other.touch()
    declarations.append(other)
    with pytest.raises(ValueError, match="basename collision"):
        store._capture_databases(state)


def test_discovery_rejects_nonregular_optional_path(discovery):
    state, _, _, _, _, engine, *_ = discovery
    engine.mkdir()
    with pytest.raises(ValueError, match="not a regular file"):
        store._capture_databases(state)


def test_discovery_rejects_dangling_optional_symlink(discovery):
    state, _, _, _, _, engine, *_ = discovery
    engine.symlink_to(state / "missing.db")
    with pytest.raises(FileNotFoundError, match="Required recovery database missing"):
        store._capture_databases(state)


@pytest.mark.parametrize("fail_final", [False, True])
@pytest.mark.parametrize("split_proof", [False, True])
def test_fresh_capture_receipt_requires_final_proof(tmp_path, monkeypatch, fail_final, split_proof):
    from types import SimpleNamespace
    from app.core import backup_manifest, backup_coverage, state_paths

    _, repo, scratch, password = _setup(tmp_path)
    state = tmp_path / "state"
    state.mkdir()
    database = state / "sterling_paper.db"
    database.touch()
    monkeypatch.setattr(state_paths, "state_root", lambda: state)
    monkeypatch.setattr(backup_coverage, "resolve_artifacts", lambda root: ())
    monkeypatch.setattr(store, "_capture_databases", lambda root: (database,))
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)
    monkeypatch.setattr(store, "_require_capacity", lambda *a, **k: None)
    monkeypatch.delenv("STERLING_RECOVERY_PROOF_SCRATCH", raising=False)
    proof_root = scratch
    if split_proof:
        proof_root = tmp_path / "proof-volume"
        proof_root.mkdir(mode=0o700)
        monkeypatch.setenv("STERLING_RECOVERY_PROOF_SCRATCH", str(proof_root))
    manifest = SimpleNamespace(row_counts={database.name: {}})
    receipts = []
    phases = []
    proof_paths = []

    def capture(*, backup_root, root, databases):
        assert root == state and databases == (database,)
        source = backup_root / "capture"
        source.mkdir()
        (source / "manifest.json").write_text("{}")
        (source / database.name).write_bytes(b"captured database")
        return SimpleNamespace(directory=source, manifest=manifest,
                               missing=(), gaps=())

    def restic(repository, password_file, *args):
        if args[0] == "cat":
            return '{"version":2}'
        if args[0] == "backup":
            return json.dumps({"message_type": "summary", "snapshot_id": "b" * 8})
        if args[0] == "snapshots":
            source = next(scratch.glob("sterling-capture-*/capture"))
            return json.dumps([{"id": "b" * 64, "paths": [str(source)]}])
        if args[0] == "restore":
            source = next(scratch.glob("sterling-capture-*/capture"))
            shutil.copytree(source, Path(args[-1]) / source.relative_to("/"))
            return ""
        raise AssertionError(args)

    def proof(path, work):
        proof_paths.append(path)
        assert proof_root in work.parents
        assert proof_root in path.parents
        if fail_final:
            raise RuntimeError("integrity failure")

    monkeypatch.setattr(backup_manifest, "create_full_backup", capture)
    monkeypatch.setattr(store, "_restic", restic)
    monkeypatch.setattr(store, "_proof", proof)
    monkeypatch.setattr(store, "write_receipt",
                        lambda *args: receipts.append(args))

    if fail_final:
        with pytest.raises(RuntimeError, match="staging retained.*integrity failure"):
            store.capture_snapshot(repo, scratch, password, progress=phases.append)
        assert not receipts
        assert list(scratch.glob("sterling-capture-*/capture/manifest.json"))
    else:
        result = store.capture_snapshot(repo, scratch, password, progress=phases.append)
        assert result["restore_verified"] is True
        assert result["temporary_capture_removed"] is True
        assert len(receipts) == 1
        assert not list(scratch.glob("sterling-capture-*"))
    assert len(proof_paths) == 1
    assert "restored database and release integrity proof" in " ".join(phases)
    assert "historical source restore proof" not in " ".join(phases)


def test_capacity_combines_allocations_on_same_filesystem(tmp_path, monkeypatch):
    from types import SimpleNamespace
    a=tmp_path/"capture"
    b=tmp_path/"proof"
    a.mkdir()
    b.mkdir()
    monkeypatch.setattr(store.shutil,"disk_usage",lambda p:SimpleNamespace(free=100))
    with pytest.raises(RuntimeError,match="RECOVERY_CAPACITY"):
        store._require_capacity(((a,50),(b,45)),reserve=10)
    store._require_capacity(((a,40),(b,45)),reserve=10)


def test_insufficient_capacity_never_creates_staging(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from app.core import backup_coverage,state_paths,backup_manifest
    _,repo,scratch,password=_setup(tmp_path)
    state=tmp_path/"state"
    state.mkdir()
    database=state/"sterling_paper.db"
    database.write_bytes(b"data")
    monkeypatch.setattr(state_paths,"state_root",lambda:state)
    monkeypatch.setattr(backup_coverage,"resolve_artifacts",lambda root:())
    monkeypatch.setattr(store,"_capture_databases",lambda root:(database,))
    monkeypatch.setattr(store,"_encrypted_scratch",store._private)
    monkeypatch.delenv("STERLING_RECOVERY_PROOF_SCRATCH",raising=False)
    monkeypatch.setattr(store.shutil,"disk_usage",lambda p:SimpleNamespace(free=0))
    def forbidden(**kw):
        pytest.fail("capture must not begin without reserve")
    monkeypatch.setattr(backup_manifest,"create_full_backup",forbidden)
    with pytest.raises(RuntimeError,match="RECOVERY_CAPACITY"):
        store.capture_snapshot(repo,scratch,password)
    assert not list(scratch.glob("sterling-capture-*"))


def test_proof_scratch_rejects_overlap(tmp_path,monkeypatch):
    _,repo,scratch,password=_setup(tmp_path)
    state=tmp_path/"state"
    state.mkdir()
    nested=scratch/"proof"
    nested.mkdir(mode=0o700)
    monkeypatch.setattr(store,"_encrypted_scratch",store._private)
    monkeypatch.setenv("STERLING_RECOVERY_PROOF_SCRATCH",str(nested))
    with pytest.raises(ValueError,match="overlap"):
        store._proof_scratch(repo,scratch,state,password)


@pytest.mark.parametrize("stats", [
    {}, {"total_size": None}, {"total_size": 0}, {"total_size": -1},
    {"total_size": True}, {"total_size": "1024"}, [],
])
def test_materialization_rejects_unknown_restore_size(tmp_path, monkeypatch, stats):
    source, repo, scratch, password = _setup(tmp_path)
    sid = "a" * 64
    state = tmp_path / "state"
    state.mkdir()
    from app.core import state_paths
    monkeypatch.setattr(state_paths, "state_root", lambda: state)
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)

    def restic(repository, password_file, *args):
        if args[0] == "snapshots":
            return json.dumps([{"id": sid, "paths": [str(source)],
                                "tags": ["sterling-recovery"]}])
        if args[0] == "stats":
            assert args == ("stats", "--mode", "restore-size", "--json", sid)
            return json.dumps(stats)
        raise AssertionError(args)

    monkeypatch.setattr(store, "_restic", restic)
    with pytest.raises(RuntimeError, match="RECOVERY_CAPACITY"):
        store.materialize_snapshot(sid, repo, scratch, password)
    assert not list(scratch.iterdir())


@pytest.mark.parametrize("enough", [False, True])
def test_materialization_reserves_restore_and_proof_space(tmp_path, monkeypatch, enough):
    source, repo, scratch, password = _setup(tmp_path)
    sid = "a" * 64
    state = tmp_path / "state"
    state.mkdir()
    from app.core import state_paths
    monkeypatch.setattr(state_paths, "state_root", lambda: state)
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)
    calls = []
    logical = 4096

    def restic(repository, password_file, *args):
        calls.append(args[0])
        if args[0] == "snapshots":
            return json.dumps([{"id": sid, "paths": [str(source)],
                                "tags": ["sterling-recovery"]}])
        if args[0] == "stats":
            assert args == ("stats", "--mode", "restore-size", "--json", sid)
            return json.dumps({"total_size": logical})
        if args[0] == "restore":
            shutil.copytree(source, Path(args[-1]) / source.relative_to("/"))
            return ""
        raise AssertionError(args)

    def capacity(requirements):
        calls.append("capacity")
        assert requirements == ((scratch, 2 * logical),)
        assert not list(scratch.iterdir())
        if not enough:
            raise RuntimeError("RECOVERY_CAPACITY: insufficient scratch")

    monkeypatch.setattr(store, "_restic", restic)
    monkeypatch.setattr(store, "_require_capacity", capacity)
    monkeypatch.setattr(store, "_proof", lambda *args: calls.append("proof"))
    if not enough:
        with pytest.raises(RuntimeError, match="RECOVERY_CAPACITY"):
            store.materialize_snapshot(sid, repo, scratch, password)
        assert calls == ["snapshots", "stats", "capacity"]
        assert not list(scratch.iterdir())
    else:
        result = store.materialize_snapshot(sid, repo, scratch, password)
        assert result["restore_verified"] is True
        assert result["snapshot_id"] == sid
        assert calls == ["snapshots", "stats", "capacity", "restore", "proof"]


def test_managed_recovery_lock_serializes_threads_and_allows_nested_owner():
    from concurrent.futures import ThreadPoolExecutor

    def try_other():
        with pytest.raises(RuntimeError, match="Another managed recovery job"):
            with store.recovery_job_lock():
                pytest.fail("concurrent recovery unexpectedly acquired")

    with store.recovery_job_lock():
        with store.recovery_job_lock():
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(try_other).result(timeout=5)
    with store.recovery_job_lock():
        pass


def test_managed_recovery_lock_serializes_processes_and_releases_on_error():
    import os
    import subprocess
    import sys

    code = (
        "import errno, os, socket\n"
        "with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as guard:\n"
        "    try:\n"
        "        guard.bind('\\x00sterling-recovery-job-v1-' + str(os.getuid()))\n"
        "    except OSError as exc:\n"
        "        raise SystemExit(3 if exc.errno == errno.EADDRINUSE else 4)\n"
    )
    with pytest.raises(ValueError, match="test failure"):
        with store.recovery_job_lock():
            result = subprocess.run([sys.executable, "-c", code], timeout=5)
            assert result.returncode == 3
            raise ValueError("test failure")
    result = subprocess.run([sys.executable, "-c", code], timeout=5)
    assert result.returncode == 0
