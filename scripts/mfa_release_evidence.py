#!/usr/bin/env python3
"""Read-only, fail-closed MFA release reconciliation evidence.

This is a report, never a replacement for Sterling's immutable publisher,
backend maintenance gate or independent live-trading authorization.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SHA = re.compile(r"^[0-9a-f]{40}$")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def git(*args: str) -> str | None:
    try:
        completed = subprocess.run(['git', '-C', str(ROOT), *args], check=False,
                                   capture_output=True, timeout=12)
        return completed.stdout.decode('utf-8').strip() if completed.returncode == 0 else None
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None


def runtime_status() -> dict:
    try:
        output = subprocess.check_output([str(ROOT/'sterling.sh'), 'status'],
                                         cwd=ROOT, timeout=15)
        result = json.loads(output)
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def probe_json(origin: str, path: str) -> dict:
    try:
        try:
            from release_probe import probe_headers
        except ModuleNotFoundError:
            from scripts.release_probe import probe_headers
        url = origin + path
        request = urllib.request.Request(url,
                                         headers={'User-Agent': 'Sterling-MFA-Release-Evidence/1',
                                                  **probe_headers(url)})
        with OPENER.open(request, timeout=6) as response:
            if response.status != 200:
                return {}
            data = json.loads(response.read(8192))
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError, urllib.error.URLError):
        return {}


def changed_paths(base: str, head: str) -> list[str] | None:
    if not SHA.fullmatch(base) or not SHA.fullmatch(head):
        return None
    # The Git command intentionally produces no stdout. Check the exit status
    # separately; unknown ancestry must never certify a release.
    try:
        check = subprocess.run(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', base, head],
                               check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=12)
        if check.returncode != 0:
            return None
        data = subprocess.run(['git', '-C', str(ROOT), 'diff', '--name-only', '--no-renames', '-z', base, head],
                              check=True, capture_output=True, timeout=15).stdout
        return [item.decode('utf-8') for item in data.split(b'\0') if item]
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None


def evaluate(candidate: str | None, status: dict, backend_health: dict,
             local_health: dict, public_health: dict,
             local_build: dict, public_build: dict, paths: list[str] | None) -> dict:
    """Produce only evidence-backed decisions; unknown values remain blocked."""
    def sha(value: object) -> str | None:
        return value if isinstance(value, str) and SHA.fullmatch(value) else None

    backend = sha(backend_health.get('backend_sha'))
    observed_backend = sha(status.get('backend_runtime_sha'))
    local = sha(local_health.get('release_commit'))
    public = sha(public_health.get('release_commit'))
    local_asset = sha(local_build.get('sha'))
    public_asset = sha(public_build.get('sha'))
    source = sha(candidate)
    backend_files = sorted(path for path in (paths or []) if path.startswith('backend/'))

    evidence = {
        'candidate_sha': source,
        'reported_backend_sha': observed_backend,
        'verified_backend_sha': backend,
        'local_gateway_sha': local,
        'public_gateway_sha': public,
        'local_asset_sha': local_asset,
        'public_asset_sha': public_asset,
        'gateway_ready_local': local_health.get('ready') is True,
        'gateway_ready_public': public_health.get('ready') is True,
        'changed_paths_total': len(paths) if paths is not None else None,
        'changed_backend_paths': backend_files if paths is not None else None,
        'source_ancestry_verified': paths is not None,
        'reported_release_stale': status.get('release_stale'),
        'reported_release_failure_reason': status.get('release_failure_reason') or status.get('release_error'),
        'live_trading_authority': 'NOT_AUTHORIZED',
        'maintenance_gate': 'NOT_CHECKED_BY_THIS_AUDIT',
        'key_recovery': 'NOT_CHECKED_BY_THIS_AUDIT',
        'physical_device_acceptance': 'NOT_CHECKED_BY_THIS_AUDIT',
    }
    blockers = []
    if not source or paths is None:
        blockers.append('CANDIDATE_OR_IMMUTABLE_SOURCE_UNKNOWN')
    if not backend or backend != observed_backend or backend_health.get('alive') is not True:
        blockers.append('BACKEND_HEALTH_IDENTITY_UNVERIFIED')
    if not all((local, public, local_asset, public_asset,
                evidence['gateway_ready_local'], evidence['gateway_ready_public'])):
        blockers.append('PUBLIC_OR_LOCAL_PUBLISHED_IDENTITY_UNAVAILABLE')
    elif len({local, public, local_asset, public_asset}) != 1:
        blockers.append('LOCAL_PUBLIC_ASSET_IDENTITY_MISMATCH')
    if paths is not None and backend_files:
        blockers.append('BACKEND_SOURCE_CHANGED_CONTROLLED_MAINTENANCE_REQUIRED')
    if source and (backend != source or public != source):
        blockers.append('CANDIDATE_NOT_RUNNING_AT_ALL_REQUIRED_SURFACES')
    if status.get('release_stale') is True:
        blockers.append('SUPERVISOR_RELEASE_STALE_UNRESOLVED')
    # A parity report cannot authorize an unreviewed source, broker order,
    # schema migration, or removal of SAFE_MODE/HALT.
    evidence['blockers'] = sorted(set(blockers))
    evidence['runtime_consistent'] = bool(
        backend and backend == observed_backend and
        local and local == public == local_asset == public_asset and
        evidence['gateway_ready_local'] and evidence['gateway_ready_public']
    )
    evidence['release_source_parity'] = 'VERIFIED' if not blockers and evidence['runtime_consistent'] else 'BLOCKED'
    return evidence


def archive(result: dict, directory: Path) -> Path:
    directory = directory.expanduser().absolute()
    if any(part.is_symlink() for part in (directory, *directory.parents)):
        raise OSError('evidence destination contains a symlink')
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not directory.is_dir():
        raise OSError('evidence destination is not a regular directory')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    sha = (result.get('candidate_sha') or 'UNKNOWN')[:12]
    path = directory / f'mfa-release-{stamp}-{sha}.json'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump({'observed_at_utc': datetime.now(timezone.utc).isoformat(), **result},
                      output, indent=2, sort_keys=True)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-ref', default='origin/main')
    parser.add_argument('--archive-dir', type=Path, help='Archive a redacted SHA-only report (0600); never secrets')
    args = parser.parse_args(argv)
    candidate = git('rev-parse', '--verify', args.expected_ref)
    status = runtime_status()
    backend = status.get('backend_runtime_sha') or ''
    public_url = status.get('cloudflare_url')
    # Only inspect the known canonical public host, not arbitrary externally
    # supplied status URLs. Never transmit credentials with these GET requests.
    if public_url != 'https://www.sterlinghq.me':
        public_url = ''
    result = evaluate(candidate, status,
                      probe_json('http://127.0.0.1:8000', '/api/v1/health/live'),
                      probe_json('http://127.0.0.1:5180', '/__sterling_web_health'),
                      probe_json(public_url, '/__sterling_web_health') if public_url else {},
                      probe_json('http://127.0.0.1:5180', '/sterling-build.json'),
                      probe_json(public_url, '/sterling-build.json') if public_url else {},
                      changed_paths(backend, candidate) if candidate else None)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.archive_dir:
        print('ARCHIVED_EVIDENCE:', archive(result, args.archive_dir))
    return 0 if result['release_source_parity'] == 'VERIFIED' else 2


if __name__ == '__main__':
    sys.exit(main())
