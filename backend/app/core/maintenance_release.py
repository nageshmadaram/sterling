"""Maintenance restart evidence; never authorizes trading or changes controls.

Unlike go-live, maintenance may retain known externally held broker positions.
It requires no Sterling-managed exposure, a readable broker inventory without
automation, an existing durable global halt AND SAFE_MODE, and a proved backup
of the build actually running. Unknown live-broker evidence refuses restart;
only a verified, explicitly opted-in synthetic-only development sandbox can
exclude a broker-inventory read when no real broker accounts exist.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
import urllib.request


def _broker_free_dev_scope(accounts) -> bool:
    """Narrow simulation-only maintenance exception, never applicable to Kite.

    Environment labels and flags alone are NOT proof of a sandbox: an installed
    account can hold real broker exposure even when live entry is switched off.
    Inspect the entire durable account registry, including inactive profiles.
    """
    from app.core.config import settings

    if os.environ.get("STERLING_DEV_BROKER_FREE_MAINTENANCE") != "sandbox-only-v1":
        return False
    if str(settings.environment).strip().lower() != "development":
        return False
    if os.environ.get("STERLING_LIVE_EXECUTION", "").strip().lower() not in (
        "0", "false", "off", "no", "disabled"
    ):
        return False
    # Paper-labelled legacy broker accounts are not trusted simulation accounts.
    # Synthetic simulation identities alone have no Kite API credential/transport.
    return all(bool(getattr(account, "is_sim", False)) for account in accounts.all_accounts())


def _audit_broker_free_exception(*, running_sha: str, backup_sha: str) -> str:
    """Durable, secret-free audit before using an exceptional maintenance result.

    Failure to append means the exception cannot authorize a restart.
    """
    from app.core.state_paths import state_root

    root = state_root()
    root.mkdir(parents=True, exist_ok=True)
    path = root / "development_release_overrides.jsonl"
    record = {
        "event": "BROKER_FREE_SIMULATION_MAINTENANCE_GATE_PASS",
        "rule": "live_broker_inventory",
        "scope": "development/synthetic-simulation-only",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "running_sha": running_sha,
        "backup_sha": backup_sha,
        "live_execution": "explicitly_off",
        "production_approval": False,
    }
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "a", encoding="utf-8") as out:
            out.write(json.dumps(record, sort_keys=True) + chr(10))
            out.flush()
            os.fsync(out.fileno())
    except Exception:
        # fdopen owns fd; refusal is propagated to the caller.
        raise
    return str(path)


def blockers(*, exposure, safe_mode, global_control, proof, backup_sha, running_sha,
             broker_free_development=False):
    failures = []
    if exposure.open_positions != 0 or exposure.unresolved_intents != 0:
        failures.append('Sterling managed exposure is present or unknown')
    external = exposure.external
    if external is None or external.readable is not True or not external.accounts:
        if not broker_free_development:
            failures.append('Live broker inventory is unknown')
        elif external is not None and (
            getattr(external, 'positions', ()) or external.automation or external.owned_automation
        ):
            failures.append('Synthetic-only sandbox has unexpected broker exposure')
    elif external.automation or external.owned_automation:
        failures.append('Broker automation still requires monitoring')
    if safe_mode.active is not True:
        failures.append('Existing SAFE_MODE must remain engaged')
    if (global_control.get('operator_state') != 'HALTED'
            or global_control.get('initialized') != 1):
        failures.append('A readable initialized durable global halt is required')
    if proof.passed is not True or proof.failures:
        failures.append('Isolated backup restore proof failed')
    if not running_sha or running_sha == 'UNKNOWN' or backup_sha != running_sha:
        failures.append('Rollback backup is not the running backend build')
    return failures


def require_snapback_rollback_coverage(backup: Path, manifest) -> None:
    """Do not authorize restart from a backup that omits a provisioned store."""
    from app.services.snapback_live_positions import db_path

    current = db_path()
    if not current.exists() and not current.is_symlink():
        if (os.environ.get("STERLING_SNAPBACK_LIVE_DB") or "").strip():
            raise RuntimeError("Configured Snapback position database is missing")
        return
    current = current.resolve(strict=True)
    if not current.is_file():
        raise RuntimeError("Snapback position database is not a regular file")
    rows = json.loads((backup / "coverage.json").read_text(encoding="utf-8"))
    matches = [row for row in rows if row.get("name") == "snapback_live_positions"]
    if (len(matches) != 1 or matches[0].get("coverage") != "COPIED"
            or matches[0].get("kind") != "database"
            or not matches[0].get("path")
            or Path(matches[0]["path"]).resolve(strict=False) != current
            or current.name not in manifest.row_counts
            or current.name not in manifest.schema_signatures
            or current.name not in manifest.file_checksums
            or not (backup / current.name).is_file()):
        raise RuntimeError("Rollback backup omits verified Snapback position database coverage")


def check(backup: Path, destination: Path, *, read_only: bool = False, progress=None):
    from app.core.backup_manifest import prove_restore, read_backup_manifest
    from app.services import db
    from app.services.exchanges.kite import accounts
    from app.services.exposure_snapshot import exposure_snapshot
    from app.services.live_runtime import _safe_mode_service

    if progress is not None:
        progress("Checking running backend identity")
    if not read_only:
        if not db.init():
            raise RuntimeError('Runtime database unavailable')
        accounts.bootstrap()
    with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=10) as response:
        live = json.load(response)
    if live.get('alive') is not True:
        raise RuntimeError('Existing backend is not healthy')
    manifest = read_backup_manifest(backup / 'manifest.json')
    if read_only:
        require_snapback_rollback_coverage(backup, manifest)
    if progress is not None:
        progress("Verifying isolated rollback restoration")
    proof = prove_restore(backup, destination=destination)
    if read_only:
        if progress is not None:
            progress("Opening existing runtime database read-only; no migrations")
        db.begin_maintenance_inspection()
        accounts.bootstrap()
    if progress is not None:
        progress("Checking current local and live broker exposure")
    exposure = exposure_snapshot(include_broker=True)
    control = db.get_execution_control(uid='default', account_id='default')
    safe = _safe_mode_service().read()
    simulation_only = _broker_free_dev_scope(accounts)
    reasons = blockers(exposure=exposure, safe_mode=safe, global_control=control,
                       proof=proof, backup_sha=manifest.release_sha,
                       running_sha=live.get('backend_sha'),
                       broker_free_development=simulation_only)
    audit_path = None
    exception_used = simulation_only and (
        exposure.external is None
        or exposure.external.readable is not True
        or not exposure.external.accounts
    ) and not reasons
    if exception_used:
        # Audit must complete before maintenance can report authorization.
        audit_path = _audit_broker_free_exception(
            running_sha=live['backend_sha'], backup_sha=manifest.release_sha
        )
    return {'maintenance_restart_allowed': not reasons, 'blockers': reasons,
            'dev_simulation_only_exception': bool(exception_used),
            'dev_exception_audit_file': audit_path,
            'running_sha': live.get('backend_sha'), 'backup_sha': manifest.release_sha,
            'backup': str(backup), 'restore_passed': proof.passed,
            'restore_failures': list(proof.failures),
            'local_positions': exposure.open_positions,
            'unresolved_intents': exposure.unresolved_intents,
            'broker_positions': exposure.external_positions,
            'safe_mode_active': safe.active,
            'operator_state': control.get('operator_state'),
            'authorizes_new_entries': False}
