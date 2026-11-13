"""Release Control: privilege-scoped observations and an inert fetch trigger.

Only the separately supervised Sterling presentation manager may fetch, compile
or publish. This API never executes Git, starts/stops processes, changes active
backend code, rotates tunnels, or changes broker/live-entry authority.
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response
from app.core.auth import UserContext, get_current_user
from app.core.configuration_access import require_configuration
from app.api.v1.endpoints import deploy_webhook

router = APIRouter(prefix='/deployment/control', tags=['release-control'])
_SHA = re.compile(r'[0-9a-f]{40}\Z')
_MAX_RECORD_BYTES = 100_000
_COOLDOWN_MS = 30_000
_GITHUB_MAIN = 'https://api.github.com/repos/nageshmadaram/sterling/commits/main'
_GITHUB_LOCK = threading.Lock()
_GITHUB_CACHE: dict[str, object] = {'expires_at': 0.0, 'sha': None, 'checked_at_ms': None}


def _sha(value: object) -> str | None:
    return value.lower() if isinstance(value, str) and _SHA.fullmatch(value.lower()) else None


def _state() -> Path:
    return deploy_webhook.STATE


def _record(path: Path) -> tuple[dict, int | None]:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_RECORD_BYTES:
            return {}, None
        value = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(value, dict):
            return {}, None
        age = max(0, int(time.time()*1000) - int(path.stat().st_mtime*1000))
        return value, age
    except (OSError, ValueError, UnicodeError, TypeError):
        return {}, None


def _verified_manager(state: dict) -> bool:
    """Verify the same checkout-owned canonical or SHA-pinned web supervisor.

    The systemd web unit may deliberately run .sterling-web-<SHA>.py. A saved
    PID or an arbitrary 'run' command is not enough. This is only process
    identity; neither release/source parity nor broker readiness is implied.
    """
    pid = state.get('manager_pid')
    if type(pid) is not int or pid <= 1 or not Path('/proc').is_dir():
        return False
    try:
        root = _state().parents[1].resolve(strict=True)
        proc = Path('/proc') / str(pid)
        if proc.stat().st_uid != os.getuid():
            return False
        if (proc / 'stat').read_text().rsplit(') ', 1)[-1].startswith('Z'):
            return False
        argv = [(part.decode('utf-8', 'replace')) for part
                in (proc / 'cmdline').read_bytes().split(b'\0') if part]
        if (len(argv) < 3 or not Path(argv[0]).name.startswith('python')
                or 'run' not in argv[2:]):
            return False
        script = Path(argv[1])
        if not script.is_absolute() or script.is_symlink() or not script.is_file():
            return False
        if script.parent.resolve(strict=True) != (root / 'scripts').resolve(strict=True):
            return False
        if (proc / 'cwd').resolve(strict=True) != root:
            return False
        if (script.name != 'sterling_stack.py'
                and not re.fullmatch(r'\.sterling-web-(?:[0-9a-f]{40}|[0-9a-f]{64})\.py',
                                     script.name)):
            return False
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def _origin(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        u = urlsplit(value)
        if (u.scheme != 'https' or not u.hostname or u.username or u.password
                or u.port is not None or u.path not in ('', '/') or u.query or u.fragment):
            return None
        if u.hostname.lower() in {'localhost', '127.0.0.1', '::1'}:
            return None
        return 'https://' + u.hostname.lower()
    except ValueError:
        return None


def _latest_github_main() -> str | None:
    """Bounded fixed-host query, cached to protect GitHub API budgets."""
    with _GITHUB_LOCK:
        if time.monotonic() < float(_GITHUB_CACHE['expires_at']):
            return _GITHUB_CACHE['sha']  # type: ignore[return-value]
        result = None
        # A private Sterling repository needs the administrator-managed GitHub
        # App installation's read-only token. Never return or persist the token.
        try:
            from app.services import github_app_connection, github_delivery
            token = github_app_connection.token(write=False)
            if token:
                value = github_delivery._request(_GITHUB_MAIN, token=token, timeout=3, limit=32_768)
                result = _sha(value.get('sha')) if isinstance(value, dict) else None
        except Exception:
            # Unavailable credentials/network must never become a release proof.
            pass
        if result is None:
            try:
                request = urllib.request.Request(_GITHUB_MAIN, headers={
                    'Accept': 'application/vnd.github+json',
                    'User-Agent': 'Sterling-Release-Control/1',
                    'X-GitHub-Api-Version': '2022-11-28',
                })
                with urllib.request.urlopen(request, timeout=3) as response:
                    raw = response.read(32_769)
                    if response.status == 200 and len(raw) <= 32_768:
                        value = json.loads(raw)
                        result = _sha(value.get('sha')) if isinstance(value, dict) else None
            except (OSError, ValueError, TimeoutError):
                pass
        _GITHUB_CACHE.update(sha=result, expires_at=time.monotonic()+(60 if result else 30),
                             checked_at_ms=int(time.time()*1000))
        return result


def _permissions(user: UserContext, action: str | None = None) -> dict:
    return require_configuration(user, 'releases', action)


def _snapshot(user: UserContext, *, github_main: str | None) -> dict:
    state, age = _record(_state() / 'status.json')
    manifest, _ = _record(_state() / 'published.json')
    request, _ = _record(_state() / 'control-request.json')
    manager = _verified_manager(state)
    fresh = manager and age is not None and age <= 15_000
    reference = state.get('release_ref') if fresh else None
    target = _sha(state.get('release_target_commit')) if fresh else None
    published = _sha(manifest.get('sha')) or (_sha(state.get('release_commit')) if fresh else None)
    backend = _sha(state.get('backend_runtime_sha')) if fresh else None
    identity_age_ok = fresh and type(state.get('release_identity_checked_at_ms')) is int and int(time.time()*1000) - state['release_identity_checked_at_ms'] <= 30_000
    public = _sha(state.get('cloudflare_release_commit')) if identity_age_ok and state.get('public_ready', {}).get('cloudflare') is True else None
    request_at = request.get('at_ms') if type(request.get('at_ms')) is int else None
    consumed_at = state.get('release_trigger_consumed_at_ms') if fresh and type(state.get('release_trigger_consumed_at_ms')) is int else None
    checked_at = state.get('release_check_completed_at_ms') if fresh and type(state.get('release_check_completed_at_ms')) is int else None
    if not request_at:
        refresh_phase = 'not_requested'
    elif not fresh:
        refresh_phase = 'unverified'
    elif not consumed_at or consumed_at < request_at:
        refresh_phase = 'queued'
    elif not checked_at or checked_at < consumed_at:
        refresh_phase = 'processing'
    else:
        refresh_phase = ('checked' if state.get('release_check_result') == 'ready' else 'blocked'
                         if state.get('release_check_result') == 'blocked' else 'unverified')
    error = str(state.get('release_failure_reason') or state.get('release_error') or '') if fresh else ''
    # The error field from an external process is not trusted presentation data.
    error_code = error if re.fullmatch(r'[A-Z][A-Z0-9_]{2,79}', error) else None
    pending = bool(target and published and target != published)
    blocked = bool(state.get('release_stale') or error) if fresh else False
    if not fresh:
        verdict, guidance = 'unverified', 'Release manager status is stale or its process identity cannot be verified.'
    elif blocked:
        verdict, guidance = 'blocked', 'Publication is blocked; inspect backend compatibility, disk space and build evidence.'
    elif pending or (github_main and target and github_main != target):
        verdict, guidance = 'behind', 'A newer commit is available but is not verified as publicly published.'
    elif github_main and target == published == public == github_main and backend and state.get('backend_ready') is True:
        verdict, guidance = 'consistent', 'Fetched and public frontend identities match GitHub main; the backend is ready but may run a different SHA.'
    else:
        verdict, guidance = 'unverified', 'A required GitHub, frontend, public, or backend identity remains unverified.'
    can_request = False
    if fresh and reference == 'origin/main':
        try:
            _permissions(user, 'refresh')
            can_request = True
        except HTTPException:
            pass
    return {
        'observed_at_ms': int(time.time()*1000),
        'status_age_ms': age,
        'github_main_sha': github_main,
        'github_checked_at_ms': _GITHUB_CACHE['checked_at_ms'] if github_main else None,
        'fetched_main_sha': target,
        'published_frontend_sha': published,
        'public_frontend_sha': public,
        'running_backend_sha': backend,
        'manager_running': manager,
        'manager_fresh': bool(fresh),
        'manager_tracks_main': bool(fresh and reference == 'origin/main'),
        'backend_ready': bool(state.get('backend_ready')) if fresh else None,
        'gateway_running': bool(state.get('gateway_running')) if fresh else None,
        'public_verified': bool(state.get('public_ready', {}).get('cloudflare')) if fresh else None,
        'public_url': _origin(state.get('app_url')) if fresh and state.get('public_ready', {}).get('cloudflare') else None,
        'backend_ui_skew': state.get('backend_ui_skew') if fresh and state.get('backend_ui_skew') in ('ok', 'backend_older', 'backend_newer', 'unknown') else 'unknown',
        'failure_code': error_code,
        'release_state': verdict,
        'guidance': guidance,
        'refresh_allowed': can_request,
        'refresh_request_at_ms': request_at,
        'refresh_consumed_at_ms': consumed_at,
        'refresh_checked_at_ms': checked_at,
        'refresh_phase': refresh_phase,
        'refresh_effect': 'request_only',
        'backend_restart_available': False,
        'broker_live_execution_changed': False,
    }


@router.get('/status')
async def release_status(response: Response, user: UserContext = Depends(get_current_user)):
    _permissions(user)
    response.headers['Cache-Control'] = 'no-store, private'
    # GitHub App token renewal and HTTPS must never block the broker API event loop.
    latest = await asyncio.to_thread(_latest_github_main)
    return _snapshot(user, github_main=latest)


def _enqueue_safe_fetch() -> int:
    """One cross-worker serialized request with no claim of completion."""
    root = _state()
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'control-request.lock').open('a+b') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise HTTPException(429, 'A release refresh request is already being processed.') from None
        last, _ = _record(root / 'control-request.json')
        now_ms = int(time.time() * 1000)
        if type(last.get('at_ms')) is int and now_ms - last['at_ms'] < _COOLDOWN_MS:
            raise HTTPException(429, 'A refresh was already requested recently; check status.')
        if not deploy_webhook._signal_stack_fetch():
            raise HTTPException(503, 'Release manager could not be signalled.')
        # A wake-up is not a successful fetch, build, deployment or backend upgrade.
        temp = root / ('control-request.'+str(os.getpid())+'.tmp')
        with temp.open('x', encoding='utf-8') as out:
            json.dump({'at_ms': now_ms}, out)
        os.chmod(temp, 0o600)
        temp.replace(root / 'control-request.json')
        return now_ms


@router.post('/refresh')
async def request_release_refresh(response: Response, user: UserContext = Depends(get_current_user)):
    _permissions(user, 'refresh')
    response.headers['Cache-Control'] = 'no-store, private'
    state, age = _record(_state() / 'status.json')
    if not _verified_manager(state) or age is None or age > 15_000:
        raise HTTPException(503, 'Release manager is not verified and fresh; no action taken.')
    if state.get('release_ref') != 'origin/main':
        raise HTTPException(409, 'This manager does not track origin/main; no action taken.')
    try:
        now_ms = await asyncio.to_thread(_enqueue_safe_fetch)
    except HTTPException:
        raise
    except OSError:
        raise HTTPException(503, 'Release refresh could not be requested.') from None
    return {
        'accepted': True,
        'requested_at_ms': now_ms,
        'outcome': 'queued_not_deployed',
        'message': 'Refresh requested. The existing manager must fetch, build, validate and publish independently.',
    }
