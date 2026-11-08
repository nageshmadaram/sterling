"""Maintenance restart evidence; never authorizes trading or changes controls.

Unlike go-live, maintenance may retain known externally held broker positions.
It requires no Sterling-managed exposure, a readable broker inventory without
automation, an existing durable global halt AND SAFE_MODE, and a proved backup
of the build actually running. Unknown evidence always refuses the restart.
"""
from __future__ import annotations

import json
from pathlib import Path
import urllib.request


def blockers(*, exposure, safe_mode, global_control, proof, backup_sha, running_sha):
    failures = []
    if exposure.open_positions != 0 or exposure.unresolved_intents != 0:
        failures.append('Sterling managed exposure is present or unknown')
    external = exposure.external
    if external is None or external.readable is not True or not external.accounts:
        failures.append('Live broker inventory is unknown')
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


def check(backup: Path, destination: Path):
    from app.core.backup_manifest import prove_restore, read_backup_manifest
    from app.services import db
    from app.services.exchanges.kite import accounts
    from app.services.exposure_snapshot import exposure_snapshot
    from app.services.live_runtime import _safe_mode_service

    if not db.init():
        raise RuntimeError('Runtime database unavailable')
    accounts.bootstrap()
    with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=10) as response:
        live = json.load(response)
    if live.get('alive') is not True:
        raise RuntimeError('Existing backend is not healthy')
    manifest = read_backup_manifest(backup / 'manifest.json')
    proof = prove_restore(backup, destination=destination)
    exposure = exposure_snapshot(include_broker=True)
    control = db.get_execution_control(uid='default', account_id='default')
    safe = _safe_mode_service().read()
    reasons = blockers(exposure=exposure, safe_mode=safe, global_control=control,
                       proof=proof, backup_sha=manifest.release_sha,
                       running_sha=live.get('backend_sha'))
    return {'maintenance_restart_allowed': not reasons, 'blockers': reasons,
            'running_sha': live.get('backend_sha'), 'backup_sha': manifest.release_sha,
            'backup': str(backup), 'restore_passed': proof.passed,
            'restore_failures': list(proof.failures),
            'local_positions': exposure.open_positions,
            'unresolved_intents': exposure.unresolved_intents,
            'broker_positions': exposure.external_positions,
            'safe_mode_active': safe.active,
            'operator_state': control.get('operator_state'),
            'authorizes_new_entries': False}
