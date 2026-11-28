"""Verify Snapback's separate durable position store is part of recovery."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app.core import backup_coverage, backup_manifest, recovery_store
from app.core.maintenance_release import require_snapback_rollback_coverage


@pytest.fixture
def stores(tmp_path, monkeypatch):
    root = tmp_path / "host"
    root.mkdir()
    monkeypatch.setenv("STERLING_STATE_ROOT", str(root))
    for key in ("STERLING_BACKUP_DATABASES", "STERLING_EVIDENCE_DB",
                "STERLING_OBSERVATIONS_DB_PATH", "STERLING_DB_PATH",
                "STERLING_KITE_ENGINE_DB", "STERLING_INTENT_DB",
                "STERLING_SNAPBACK_LIVE_DB"):
        monkeypatch.delenv(key, raising=False)
    evidence = root / "data/snapback_observations.db"
    runtime = root / "data/sterling_paper.db"
    snapback = root / "data/snapback/live_positions.db"
    for path in (evidence, runtime, snapback):
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE history(id INTEGER)")
            conn.execute("INSERT INTO history VALUES (1)")
    return root, evidence, runtime, snapback


def test_present_snapback_store_is_discovered(stores):
    root, evidence, runtime, snapback = stores
    assert snapback in backup_manifest.declared_databases(root)
    assert set(recovery_store._capture_databases(root)) == {evidence, runtime, snapback}
    rows = {s.artifact.name: s for s in backup_coverage.coverage_report(root)}
    assert rows["snapback_live_positions"].coverage == backup_coverage.Coverage.GAP


def test_explicit_backup_list_cannot_omit_snapback(stores, monkeypatch):
    root, evidence, runtime, snapback = stores
    monkeypatch.setenv("STERLING_BACKUP_DATABASES", str(runtime))
    assert snapback in recovery_store._capture_databases(root)


def test_explicit_missing_snapback_fails_closed(stores, monkeypatch):
    root, _, _, snapback = stores
    monkeypatch.setenv("STERLING_SNAPBACK_LIVE_DB", str(snapback.parent / "missing.db"))
    with pytest.raises(FileNotFoundError):
        recovery_store._capture_databases(root)


def test_unprovisioned_default_can_be_absent(stores):
    root, _, _, snapback = stores
    snapback.unlink()
    assert snapback not in recovery_store._capture_databases(root)


def test_rollback_requires_exact_snapback_source_and_manifest(stores, tmp_path):
    _, _, _, snapback = stores
    backup = tmp_path / "backup"
    backup.mkdir()
    manifest = SimpleNamespace(row_counts={}, schema_signatures={}, file_checksums={})
    coverage = backup / "coverage.json"
    coverage.write_text("[]")
    with pytest.raises(RuntimeError, match="omits verified"):
        require_snapback_rollback_coverage(backup, manifest)
    backup_manifest.snapshot_database(snapback, backup / snapback.name)
    manifest.row_counts[snapback.name] = {"history": 1}
    manifest.schema_signatures[snapback.name] = {}
    manifest.file_checksums[snapback.name] = "checksum"
    row = dict(name="snapback_live_positions", coverage="COPIED",
               kind="database", path=str(snapback.parent / "foreign" / snapback.name))
    coverage.write_text(json.dumps([row]))
    with pytest.raises(RuntimeError, match="omits verified"):
        require_snapback_rollback_coverage(backup, manifest)
    row["path"] = str(snapback)
    coverage.write_text(json.dumps([row]))
    require_snapback_rollback_coverage(backup, manifest)
