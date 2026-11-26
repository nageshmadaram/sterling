"""Offline checks for the read-only OAuth maintenance evidence observer."""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from types import SimpleNamespace


SCRIPT = Path(__file__).resolve().parents[1] / "inspect_oauth_maintenance_evidence.py"
spec = spec_from_file_location("inspect_oauth_maintenance_evidence", SCRIPT)
assert spec is not None and spec.loader is not None
observer = module_from_spec(spec)
spec.loader.exec_module(observer)


def test_path_config_reads_only_whitelisted_absolute_paths(tmp_path):
    env = tmp_path / "secrets.env"
    env.write_text(
        "STERLING_BACKUP_ROOT=/tmp/test-backups\n"
        "STERLING_GITHUB_CLIENT_SECRET=private-secret-do-not-print\n"
        "STERLING_SECRET_KEY=more-private\n"
        "STERLING_SAFE_MODE_FILE=$(rm -rf /)\n"
        "STERLING_STATE_ROOT=../../escape\n"
    )
    assert observer._read_path_settings(env) == {
        "STERLING_BACKUP_ROOT": "/tmp/test-backups"
    }


def test_state_file_indicates_persistent_storage_trigger_not_active_fault(tmp_path):
    safe = tmp_path / "safe_mode.json"
    safe.write_text(json.dumps({
        "state": "SAFE_MODE",
        "triggers": ["STORAGE_UNAVAILABLE"],
        "reason": "OperationalError: disk I/O error",
    }))
    result = observer._safe_state(safe)
    assert result == {
        "available": True, "engaged": True,
        "storage_trigger_recorded": True, "io_reason_recorded": True,
    }
    assert "OperationalError" not in str(result)
    safe.unlink()
    assert observer._safe_state(safe) == {"available": False}


def test_backup_selection_uses_manifest_creation_not_folder_name(tmp_path):
    root = tmp_path / "backups"
    first, second = root / "aaa", root / "zzz"
    first.mkdir(parents=True)
    second.mkdir()
    for p in (first, second):
        (p / "main.db").write_bytes(b"fixture")
    (first / "manifest.json").write_text(json.dumps({
        "created_at": "2026-11-20T15:00:00+00:00",
        "release_sha": "a" * 40,
        "restore_test_status": "PASSED",
    }))
    (second / "manifest.json").write_text(json.dumps({
        "created_at": "2026-11-19T15:00:00+00:00",
        "release_sha": "b" * 40,
        "restore_test_status": "UNTESTED",
    }))
    latest, manifest = observer._latest_backup(root)
    assert latest == first
    assert manifest["restore_test_status"] == "PASSED"
    assert observer._backup_bytes(first) is not None


def test_report_does_not_claim_maintenance_approval(monkeypatch, tmp_path):
    root = tmp_path / "Sterling"
    root.mkdir()
    (root / "sterling.sh").write_text("# dummy")
    (root / "backend").mkdir()
    (root / "backups" / "snapback").mkdir(parents=True)
    monkeypatch.setattr(observer, "_runtime", lambda _: {
        "available": True, "backend_sha": "a" * 40,
        "backend_ready": True, "frontend_sha": "b" * 40,
    })
    monkeypatch.setattr(observer, "_storage_journal", lambda: {"available": False})
    output = observer.inspect(root, tmp_path / "user")
    assert output["backup"]["found"] is False
    assert output["backup"]["restore_status"] == "UNKNOWN"
    assert "maintenance_restart_allowed" not in output
    assert "broker_session" not in json.dumps(output)
    assert "broker_funds" not in json.dumps(output)
    assert "market_freshness" not in json.dumps(output)
