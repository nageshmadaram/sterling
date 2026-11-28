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


@pytest.mark.parametrize("corrupt", [False, True])
def test_import_preserves_source_and_requires_exact_restored_bytes(tmp_path, monkeypatch, corrupt):
    source, repo, scratch, password = _setup(tmp_path)
    snapshot_id = "a" * 64
    proof_paths = []
    monkeypatch.setattr(store, "_encrypted_scratch", store._private)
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
    if corrupt:
        with pytest.raises(RuntimeError, match="differs"):
            store.import_snapshot(source, repo, scratch, password)
        assert len(proof_paths) == 1
    else:
        result = store.import_snapshot(source, repo, scratch, password)
        assert result["restore_verified"] is True
        assert result["snapshot_id"] == snapshot_id
        assert result["source_retained"] is True
        assert len(proof_paths) == 2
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
