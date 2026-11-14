#!/usr/bin/env python3
"""Fail-closed release idempotency proof for the already-published compatible media UI.

Pure verification, no writes, restarts, cloud configuration, broker calls, or
checkout mutations. Target main may have *newer backend auth code* that cannot
be hot-deployed. Returning ALREADY_DEPLOYED does not claim latest main is live.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import urllib.request

BACKEND_SHA = '56e9300fa23a6b33861dcb99431a8c5e3cf7f077'
PUBLISHED_SHA = 'ca2098cd95601a402bebb12292644f029884dd80'
APPROVED_REF = 'refs/remotes/origin/release/compatible-presentation-backend56-20261112'
WEB_HOST = 'https://www.sterlinghq.me'
SHA_RE = re.compile(r'^[a-f0-9]{40}$')
RUNTIME_TEMPLATES = ('backend/app/media_templates/tv.html',
                     'backend/app/media_templates/radio.html',
                     'scripts/serve_frontend.mjs')


def git(*args: str) -> str:
    return subprocess.check_output(('git', *args), text=True, timeout=12, stderr=subprocess.DEVNULL).strip()


def get_json(url: str) -> dict:
    try:
        from release_probe import probe_headers  # invoked as scripts/*.py
    except ModuleNotFoundError:
        from scripts.release_probe import probe_headers  # imported as module in tests
    req = urllib.request.Request(url, headers={
        'User-Agent':'Sterling-Already-Deployed-Proof/1','Accept':'application/json',
        **probe_headers(url)})
    with urllib.request.urlopen(req, timeout=8) as response:
        if response.status != 200 or int(response.headers.get('Content-Length') or 0) > 2_000_000:
            raise ValueError('untrusted response status or content length')
        data = json.load(response)
    if not isinstance(data, dict):
        raise ValueError('not a JSON object')
    return data


def status_valid(s: dict, running_sha: str) -> bool:
    return (
        s.get('backend_runtime_sha') == running_sha == BACKEND_SHA
        and s.get('release_commit') == PUBLISHED_SHA
        and s.get('release_target_commit') == PUBLISHED_SHA
        and s.get('local_release_commit') == PUBLISHED_SHA
        and s.get('cloudflare_release_commit') == PUBLISHED_SHA
        and s.get('manager_source_sha') == PUBLISHED_SHA
        and s.get('release_ref') == APPROVED_REF
        and s.get('release_auto_fetch') is False
        and s.get('release_stale') is False
        and s.get('release_check_result') == 'ready'
        and s.get('manager_running') is True
        and s.get('backend_process_verified') is True
        and s.get('backend_listening') is True
        and s.get('backend_ready') is True
        and s.get('gateway_running') is True
        and s.get('backend_ui_skew') in {'ok','backend_older'}
        and s.get('mode') == 'named'
        and s.get('cloudflare_url') == WEB_HOST
        and s.get('url_consistency') == 'consistent'
        and (s.get('public_errors') or {}).get('cloudflare','') == ''
    )


def health_valid(health: dict, build: dict) -> bool:
    return (health.get('service') == 'sterling-web'
            and health.get('ready') is True
            and health.get('release_commit') == PUBLISHED_SHA
            and build.get('sha') == PUBLISHED_SHA)


def source_compatible(running_sha: str, target_sha: str) -> bool:
    """Immutable source and on-disk media prove this is a no-op, not a rollback."""
    if running_sha != BACKEND_SHA or not SHA_RE.fullmatch(target_sha):
        return False
    if git('rev-parse','--verify',f'{APPROVED_REF}^{{commit}}') != PUBLISHED_SHA:
        return False
    if git('cat-file','-t',PUBLISHED_SHA) != 'commit':
        return False
    if git('merge-base',running_sha,PUBLISHED_SHA) != running_sha:
        return False
    if git('merge-base',running_sha,target_sha) != running_sha:
        return False
    # The published UI may carry future test-only additions but must not
    # deploy changed backend application sources over the running process.
    if git('diff','--name-only',running_sha,PUBLISHED_SHA,'--','backend/app'):
        return False
    # No-op cannot hide a newer frontend release from a caller. Only
    # specifically reviewed, non-served E2E test/config additions may differ.
    frontend_paths = git('diff','--name-only',PUBLISHED_SHA,target_sha,'--','frontend')
    for path in frontend_paths.splitlines():
        if not (path.startswith('frontend/e2e/') or
                path == 'frontend/playwright.mfa-acceptance.config.ts'):
            return False
    if git('diff','--name-only',PUBLISHED_SHA,target_sha,'--',
           'backend/app/media_templates','scripts/serve_frontend.mjs'):
        return False
    for path in RUNTIME_TEMPLATES:
        file = pathlib.Path(path)
        if file.is_symlink() or not file.is_file():
            return False
        if git('hash-object','--',path) != git('rev-parse','--verify',f'{PUBLISHED_SHA}:{path}'):
            return False
    return True


def already_deployed(running_sha: str, target_sha: str) -> bool:
    if not source_compatible(running_sha,target_sha):
        return False
    s = json.loads(subprocess.check_output(('./sterling.sh','status'),timeout=12,text=True))
    if not isinstance(s,dict) or not status_valid(s,running_sha):
        return False
    for origin in ('http://127.0.0.1:5180',WEB_HOST):
        if not health_valid(get_json(origin+'/__sterling_web_health'),
                            get_json(origin+'/sterling-build.json')):
            return False
    return True


if __name__ == '__main__':
    if len(sys.argv)!=3:
        raise SystemExit(2)
    try:
        proven=already_deployed(sys.argv[1],sys.argv[2])
    except (OSError,ValueError,TypeError,subprocess.SubprocessError,TimeoutError):
        proven=False
    if not proven:
        # 1 means 'not established': let the original fail-closed release gate
        # decide next steps. Never paper over a failed identity verification.
        raise SystemExit(1)
    print('ALREADY_DEPLOYED: compatible TV/Radio UI '+PUBLISHED_SHA)
    print('NO_OP: no Git checkout update, staging, web/backend restart or Cloudflare rotation')
    print('PENDING: newer origin/main authentication backend source is not deployed')
