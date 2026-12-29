#!/usr/bin/env python3
"""Start, supervise and publish the Sterling web stack without changing trading controls."""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import io
import tarfile
import json
import os
import platform
import queue
import re
import shutil
import socket
import signal
import subprocess
import sys
import threading
import time


def error_code(error):
    """Retain actionable OS error numbers without logging credential-bearing text."""
    number = getattr(error, 'errno', None)
    return f'{type(error).__name__}(errno={number})' if isinstance(number, int) else type(error).__name__

def release_failure_reason(error):
    """Public, token-free explanation of an automatic UI publication blocker."""
    # Never stringify a subprocess error: argv and URLs may contain secrets.
    if isinstance(error, ReleaseStorageBlocked):
        return 'DISK_RESERVE_BELOW_2_GIB'
    if isinstance(error, BackendSkewBlocked):
        return ('BACKEND_COMPATIBILITY_UNVERIFIED_CHECK_BACKEND'
                if 'unknown' in str(error) else
                'BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND')
    if isinstance(error, subprocess.TimeoutExpired):
        return 'PUBLISH_OPERATION_TIMEOUT'
    if isinstance(error, subprocess.CalledProcessError):
        command=error.cmd
        args=command if isinstance(command,(list,tuple)) else []
        if args[:3]==['npm','run','build']:
            return 'FRONTEND_BUILD_FAILED_CHECK_RELEASE_BUILD_LOG'
        if args[:2]==['npm','ci']:
            return 'DEPENDENCY_INSTALL_FAILED_CHECK_RELEASE_BUILD_LOG'
        if len(args)>=4 and args[0]=='git' and 'fetch' in args:
            return 'MAIN_FETCH_FAILED'
        return 'PUBLISH_SUBPROCESS_FAILED'
    return error_code(error)
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT/'.runtime/stack'
# Immutable identity of the supervisor code imported at process startup.
# A later edit to scripts/sterling_stack.py must not authorize a release.
_LOADED_MANAGER_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
PUBLIC_RE = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com\b')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


_NOTIFICATION_DISPATCH_LOCK = threading.Lock()


def fetch(url, timeout=8):
    # Resolve the companion beside this supervisor. A backend process may
    # already own a different ``scripts`` package, so package-name imports can
    # select backend/scripts or fail even though the reviewed helper exists.
    import importlib.util
    spec=importlib.util.spec_from_file_location(
        '_sterling_release_probe',Path(__file__).with_name('release_probe.py'))
    if spec is None or spec.loader is None:
        raise OSError('Release probe helper unavailable')
    headers={'User-Agent':'Sterling-Launcher/1','x-sterling-launcher':'1'}
    try:
        probe=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        headers.update(probe.probe_headers(url))
    except (OSError, ValueError):
        # Missing signing proof cannot reveal the public SHA. Release parity
        # remains unknown and is therefore blocked; plain readiness still works.
        pass
    request=urllib.request.Request(url,headers=headers)
    with OPENER.open(request,timeout=timeout) as response:
        return response.status,response.read(2_000_000).decode('utf-8',errors='replace')


def public_ready(origin, *, on_error=None):
    """Prove public visitors only see the login document, not the app shell.

    The edge must publish login HTML, an opaque liveness response, and deny a
    private API. The public / and Telegram entrypoints must redirect to the
    login experience, never serve the full trading SPA before authentication.
    """
    def failed(code):
        if on_error is not None:on_error(code)
        return False
    if not isinstance(origin, str) or not origin.startswith('https://'):
        return failed('PUBLIC_ORIGIN_INVALID')
    routes=[('APP','/'),('LOGIN','/login'),('TELEGRAM','/tma'),
            ('HEALTH','/health'),('PRIVATE_API','/api/v1/tma/data')]
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            tasks=[(role,pool.submit(fetch,origin+path)) for role,path in routes]
            for role,task in tasks:
                try:
                    status,body=task.result()
                except urllib.error.HTTPError as error:
                    if role=='PRIVATE_API' and error.code==401:continue
                    return failed(f'{role}_HTTP_{error.code}')
                except Exception as error:
                    cause=error.reason if isinstance(error,urllib.error.URLError) else error
                    code=('TIMEOUT' if isinstance(cause,TimeoutError) else
                          error_code(cause if isinstance(cause,BaseException) else error))
                    return failed(f'{role}_{code}')
                if status!=200:return failed(f'{role}_HTTP_{status}')
                if role in ('APP','LOGIN','TELEGRAM'):
                    # urllib follows the gateway's same-origin 302 redirects.
                    # This verifies the final HTML is the small public login,
                    # not the trading application's index.html.
                    if ('id="password-form"' not in body or
                            'id="root"' in body or '/assets/' in body):
                        return failed(f'{role}_LOGIN_BOUNDARY_INVALID')
                if role=='HEALTH':
                    try:
                        payload=json.loads(body)
                        if not isinstance(payload,dict):return failed('HEALTH_PAYLOAD_INVALID')
                    except (TypeError,ValueError):return failed('HEALTH_PAYLOAD_INVALID')
                    if payload.get('status')!='ok':return failed('HEALTH_NOT_READY')
                    if set(payload)-{'status'}:return failed('HEALTH_LEAKS_INTERNAL_METADATA')
                if role=='PRIVATE_API':return failed('PRIVATE_API_AUTH_REQUIRED')
        return True
    except Exception as error:
        return failed(f'PUBLIC_{error_code(error)}')


def probe_public_endpoint(origin):
    errors=[]
    return public_ready(origin,on_error=errors.append), errors[-1] if errors else ''


def public_error_label(code):
    return _clean_terminal_value(code)


def cloudflared_diagnostic_event(line):
    """Classify cloudflared output without persisting raw text, URLs or credentials.

    Tunnel connectivity failures have different operator remediations. Never
    interpolate any untrusted message fragment into the persisted event.
    """
    lower = line.lower()
    if 'registered tunnel connection' in lower:
        return 'Tunnel connection registered'
    if not re.search(r'\b(err|error|fail|failed|failure)\b', lower):
        return ''
    if 'quic' in lower or ('udp' in lower and '7844' in lower):
        return 'Tunnel QUIC UDP/7844 connection failed'
    if 'http2' in lower or 'dial tcp' in lower or ('tcp' in lower and '7844' in lower):
        return 'Tunnel HTTP2 TCP/7844 connection failed'
    if any(term in lower for term in ('dns', 'lookup', 'nxdomain', 'no such host')):
        return 'Tunnel DNS lookup failed'
    if 'origin' in lower and ('connect' in lower or '127.0.0.1' in lower):
        return 'Tunnel origin connection failed'
    return 'Tunnel transport error'


def tunnel_unavailable(origin, port):
    """An application failure is not a reason to replace a healthy hostname."""
    try:
        _,local=fetch(f'http://127.0.0.1:{port}/__sterling_web_health')
        if not json.loads(local).get('ready'):return False
    except Exception:return False
    try:
        _,remote=fetch(origin+'/__sterling_web_health')
        return json.loads(remote).get('service') != 'sterling-web'
    except Exception:return True


def should_rotate_failed_tunnel(hostname, failures, started_at, now):
    """Recover sustained transport outages while preserving transient Quick Tunnel URLs.

    Call only after the local gateway is ready *and* the public origin is
    unavailable (tunnel_unavailable); an application-side error never qualifies.
    Named tunnels retain their stable hostname. Quick tunnels change origin on
    replacement, so require 21 consecutive failures (at 15-second probes) and >5 minutes of tunnel age
    before replacing an otherwise live cloudflared process.
    """
    elapsed = now - started_at
    if hostname:
        return failures >= 4 and elapsed > 90
    return failures >= 21 and elapsed > 300


def _gateway_listener_pids(port):
    """Return listener PIDs from ss. Unknown ownership is NOT permission to kill."""
    if not shutil.which('ss'):
        return []
    try:
        result=subprocess.run(['ss','-H','-ltnp',f'sport = :{int(port)}'],
                              capture_output=True,text=True,timeout=4,check=True)
    except (OSError,subprocess.SubprocessError,ValueError):
        return []
    if not result.stdout:
        return []
    return sorted({int(value) for value in re.findall(r'\bpid=(\d+),',result.stdout)})


def _is_own_orphan_gateway(pid):
    """Only reclaim an old Node gateway running this SAME checkout as this UID."""
    if not sys.platform.startswith('linux') or pid<=1 or pid==os.getpid():
        return False
    try:
        proc=Path(f'/proc/{pid}')
        if proc.stat().st_uid!=os.getuid():
            return False
        argv=[piece.decode('utf-8','replace') for piece in
              (proc/'cmdline').read_bytes().split(b'\x00') if piece]
        cwd=(proc/'cwd').resolve()
        script=(cwd/argv[1]).resolve() if len(argv)>1 else None
        return (script==(ROOT/'scripts/serve_frontend.mjs').resolve() and cwd==ROOT.resolve()
                and any(Path(argv[0]).name==name for name in ('node','nodejs')))
    except (OSError,ValueError,IndexError):
        return False


def _verify_gateway_child(child, port):
    """Do not publish a healthy stale gateway when our new Node child failed.

    Require the real port listener to belong to the exact spawned process;
    a 200 response from an unrelated/leftover process is not readiness.
    """
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        if child.poll() is not None:
            raise RuntimeError(
                f'New Sterling gateway exited without binding {port}; '
                'read .runtime/stack/web.log for EADDRINUSE.'
            )
        owners=_gateway_listener_pids(port)
        if owners and owners!=[child.pid]:
            raise RuntimeError(
                f'Port {port} was taken by an unexpected listener during gateway startup.'
            )
        if owners==[child.pid] and _is_own_orphan_gateway(child.pid):
            try:
                _,payload=fetch(f'http://127.0.0.1:{port}/__sterling_web_health',2)
                if json.loads(payload).get('service')=='sterling-web' and json.loads(payload).get('ready'):
                    return
            except (OSError,ValueError,urllib.error.URLError):
                pass
        time.sleep(.15)
    raise RuntimeError(
        f'Gateway process {child.pid} never proved ownership and health '
        f'on port {port}; do not publish stale web content.'
    )


def _reclaim_gateway(port):
    """Shut down ONLY an identifiable orphan web process, never the broker."""
    pids=_gateway_listener_pids(port)
    if len(pids)!=1 or not _is_own_orphan_gateway(pids[0]):
        raise RuntimeError(
            f'Web port {port} is occupied by an unverified process; '
            'inspect ss -ltnp before starting Sterling. Broker backend was not stopped.'
        )
    pid=pids[0]
    os.kill(pid,signal.SIGTERM)
    for _ in range(50):
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',int(port)))!=0:
                return pid
        time.sleep(.2)
    raise RuntimeError(
        f'Old Sterling web PID {pid} did not release port {port}; '
        'do not force-kill or stop the broker backend.'
    )


def _manager_script_identity(pid):
    """Prove that a live manager belongs to this checkout, including SHA pins.

    systemd may intentionally start scripts/.sterling-web-<40/64-hex>.py from
    a reviewed commit instead of the mutable canonical launcher. Require the
    same UID, exact checkout/cwd, a regular non-symlink script in scripts/,
    a Python 'run' invocation, and a non-zombie process. Never trust a cached
    PID or an arbitrary script merely containing 'sterling' in its name.
    This is process identity only, NOT backend or release compatibility proof.
    """
    try:
        pid=int(pid)
        if pid<=1 or not sys.platform.startswith('linux'):return None
        proc=Path(f'/proc/{pid}')
        if proc.stat().st_uid!=os.getuid():return None
        if (proc/'stat').read_text().rsplit(') ',1)[-1].startswith('Z'):return None
        argv=[part.decode('utf-8','replace') for part in
              (proc/'cmdline').read_bytes().split(b'\x00') if part]
        if len(argv)<3 or not Path(argv[0]).name.startswith('python') or 'run' not in argv[2:]:
            return None
        script=Path(argv[1])
        if not script.is_absolute() or script.is_symlink() or not script.is_file():
            return None
        if script.parent.resolve(strict=True)!=(ROOT/'scripts').resolve(strict=True):
            return None
        if (proc/'cwd').resolve(strict=True)!=ROOT.resolve(strict=True):
            return None
        if script.name=='sterling_stack.py':
            identity={'kind':'canonical','sha':''}
        else:
            match=re.fullmatch(r'\.sterling-web-([0-9a-f]{40}|[0-9a-f]{64})\.py',script.name)
            if not match:return None
            identity={'kind':'pinned','sha':match.group(1)}
        os.kill(pid,0)
        return identity
    except (OSError,ValueError,TypeError):
        return None


def alive(pid):
    """Accept only a verified canonical or immutable SHA-pinned web manager."""
    return _manager_script_identity(pid) is not None


def _systemd_web_owns_manager(pid):
    """Prevent a CLI 'up' from racing systemd's automatic restart of the web service."""
    try:
        result=subprocess.run(['systemctl','--user','show','sterling-web.service',
                               '--property=MainPID','--property=ActiveState'],
                              capture_output=True,text=True,timeout=4,check=False)
        if result.returncode!=0:return False
        values=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
        return values.get('ActiveState')=='active' and int(values.get('MainPID','0'))==int(pid)
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):
        return False


def _managed_web_owns_port(state):
    """A healthy manager is reusable only when its Node child owns 5180."""
    try:
        port=int(state.get('web_port',5180))
        pid=int((state.get('children') or {}).get('web') or 0)
        return pid>1 and _gateway_listener_pids(port)==[pid] and _is_own_orphan_gateway(pid)
    except (TypeError,ValueError):
        return False


def _stop_old_managed_presentation(pid):
    """Replace only a verified manager, never systemd's process or the broker."""
    if not alive(pid):
        return
    # systemd will respawn its manager if a separate CLI kills it, causing
    # two competing owners of 5180 and false gateway-ready reporting.
    if _systemd_web_owns_manager(pid):
        raise RuntimeError('Systemd owns the web manager; use the reviewed sterling-web.service lifecycle')
    # Re-check immediately before signaling; saved status.json is not authority.
    if _manager_script_identity(pid) is None:
        raise RuntimeError('Presentation manager ownership unverified')
    os.kill(pid,signal.SIGTERM)
    # The previous launcher may wait for web/tunnel close independently.
    # Never escalate to SIGKILL if it has not drained yet.
    deadline=time.monotonic()+75
    while alive(pid) and time.monotonic()<deadline:
        time.sleep(.2)
    if alive(pid):
        raise RuntimeError(
            'Existing Sterling manager did not stop; refusing a second '
            'stack. Trading backend remains unchanged.'
        )


def _terminal_color_enabled():
    """ANSI color is for a real terminal, never logs, pipes, or NO_COLOR users."""
    return bool(sys.stdout.isatty() and 'NO_COLOR' not in os.environ
                and os.environ.get('TERM', '') != 'dumb')


def _terminal_style(value, color, enabled):
    palette={'brand':'\x1b[1;96m','green':'\x1b[1;92m',
             'yellow':'\x1b[1;93m','magenta':'\x1b[1;95m',
             'muted':'\x1b[2m','bold':'\x1b[1m'}
    return f'{palette[color]}{value}\x1b[0m' if enabled else value


def _clean_terminal_value(value):
    return re.sub(r'[\x00-\x1f\x7f-\x9f]', '', str(value or ''))


def print_up_dashboard(state, *, reused, gateway_ready=False):
    """One prominent overview; report verified tunnel URLs, never guessed links."""
    color=_terminal_color_enabled()
    fmt=lambda text,tone: _terminal_style(text,tone,color)
    phase=state.get('phase','starting')
    ready=bool(gateway_ready)  # Local process ownership is independent of tunnel state.
    # Do not print cached URLs unless the running manager confirmed them.
    healthy=state.get('public_ready') or {}
    urls=state.get('urls') or {}
    def public_origin(provider):
        if not gateway_ready or not healthy.get(provider):
            return None
        origin=urls.get(provider,'')
        try:
            parsed=urlsplit(origin)
            if (parsed.scheme=='https' and parsed.hostname and
                    parsed.username is None and parsed.password is None
                    and not parsed.query and not parsed.fragment):
                return _clean_terminal_value(origin)
        except (ValueError,TypeError):
            pass
        return None

    def line(name, url, state_label, tone, icon='●'):
        # Keep the actual URL as readable, copyable text (no hidden hyperlinks).
        label=fmt(f'  {name:<14}', 'bold')
        marker=fmt(f'{icon} {state_label:<14}',tone)
        target=fmt(_clean_terminal_value(url),'brand' if url.startswith('http') else 'muted')
        print(f'{label} {marker} {target}')

    print()
    print(fmt('  ╔══════════════════════════════════════════════════════════════════╗','brand'))
    print(fmt('  ║  ✦ S T E R L I N G     ·     ONE-COMMAND WORKSPACE             ║','brand'))
    print(fmt('  ╚══════════════════════════════════════════════════════════════════╝','brand'))
    mode=state.get('mode','quick')
    if mode=='local':
        print('  '+fmt('● LOCAL MODE — backend + gateway + dev (no tunnels)','green' if ready else 'yellow'))
    elif reused:
        message=('● MANAGED — Cloudflare verified' if ready and healthy.get('cloudflare') else '◉ MANAGED — connecting Cloudflare')
        print('  '+fmt(message,'green' if ready else 'yellow'))
    else:
        print('  '+fmt('◉ STARTING — Cloudflare and dev','yellow'))
    print()
    local=_clean_terminal_value(state.get('local_url') or 'http://127.0.0.1:5180')
    development=_clean_terminal_value(state.get('dev_url') or 'http://127.0.0.1:5174')
    line('LOCAL APP',local,'READY' if ready else 'STARTING',
         'green' if ready else 'yellow')
    if mode!='local':
        for name,provider in [('CLOUDFLARE','cloudflare')]:
            found=public_origin(provider)
            discovered=_clean_terminal_value(state.get(f'{provider}_url',''))
            if found:
                line(name,found,'VERIFIED','green')
            elif (state.get('public_errors') or {}).get(provider):
                line(name,public_error_label(state['public_errors'][provider]),'UNAVAILABLE','yellow','!')
                if discovered.startswith('https://'):print(f'                  {discovered} (unverified)')
            elif discovered.startswith('https://'):
                line(name,discovered+' (unverified)','VERIFYING','yellow','◌')
            else:
                line(name,'Tunnel URL not yet discovered','CONNECTING','yellow','◌')
    # The published gateway and the dev URL share one compiled frontend unless
    # the operator explicitly opts in to an isolated local Vite worktree.
    hot_reload=state.get('dev_mode')=='hot_reload'
    line('DEV · HOT RELOAD' if hot_reload else 'DEV · UNIFIED',development,
         'LOCAL WORKTREE' if hot_reload else 'PUBLISHED BUILD',
         'magenta' if hot_reload else 'green')
    print()
    if mode=='local':
        print('  '+fmt('LOCAL   ','green')+
              'committed frontend served on the gateway port')
    else:
        print('  '+fmt('PUBLIC  ','green')+
              'committed frontend · same release on local and Cloudflare')
    print('  '+fmt('DEV     ','magenta' if hot_reload else 'green')+
          ('uncommitted edits appear only on the development URL' if hot_reload
           else 'same immutable release on 5174, 5180 and Cloudflare'))
    if state.get('dev_error'):
        print('  '+fmt('! DEV URL unavailable: '+_clean_terminal_value(state['dev_error']),'yellow'))
    release=_clean_terminal_value(state.get('release_commit',''))
    if release:
        print('  '+fmt('RELEASE ','brand')+
              f'{_clean_terminal_value(state.get("release_ref","main"))} · {release[:12]}')
    if state.get('release_stale'):
        reason=state.get('release_failure_reason','')
        detail=('Backend/UI compatibility blocked the latest publication.'
                if reason.startswith('BACKEND_') else
                'Latest publication failed; previous committed release retained.')
        print('  '+fmt('! '+detail,'yellow'))
        if reason:
            print('  '+fmt('  Reason: '+_clean_terminal_value(reason),'yellow'))
    if state.get('backend_ui_skew')=='backend_older':
        print('  '+fmt('! Backend has an older commit identity; check the frontend-only '
                       'source proof. Do not restart trading to publish UI.','magenta'))
    if not gateway_ready and reused:
        print('  '+fmt('! Local gateway ownership not verified; inspect ./sterling.sh status','yellow'))
    print('  '+fmt('DETAILS ','muted')+'./sterling.sh urls   ·   ./sterling.sh status')
    print()


def print_up_progress(state):
    """Emit transitions during startup, rather than leave a frozen dashboard."""
    stage=_clean_terminal_value(state.get('startup_stage',state.get('phase','starting')))
    local='READY' if _managed_web_owns_port(state) else stage.upper()
    print(f"  LOCAL APP  {local}  {_clean_terminal_value(state.get('local_url',''))}",flush=True)
    for provider in ('cloudflare',):
        origin=_clean_terminal_value(state.get(f'{provider}_url',''))
        verified=state.get('public_ready',{}).get(provider)
        error=(state.get('public_errors') or {}).get(provider)
        if error:
            print(f'  {provider.upper()}  UNAVAILABLE  {public_error_label(error)}',flush=True)
        elif origin.startswith('https://'):
            print(f"  {provider.upper()}  {'VERIFIED' if verified else 'VERIFYING'}  {origin}",flush=True)
    if state.get('phase')=='stopped':
        print('  Launcher stopped; inspect ./sterling.sh status and .runtime/stack/manager.log',flush=True)


def wait_for_up_status(manager_pid, *, seconds=60, notify=None):
    """Bounded readiness wait, never turning an unverified HTTPS URL green."""
    deadline=time.monotonic()+max(0,min(float(seconds),120))
    latest=read_state()
    previous=None
    while time.monotonic()<deadline:
        state=read_state()
        if state.get('manager_pid')!=manager_pid:
            time.sleep(.2)
            continue
        latest=state
        signature=(state.get('phase'),state.get('startup_stage'),
                   state.get('cloudflare_url'),
                   tuple(sorted((state.get('public_ready') or {}).items())),
                   tuple(sorted((state.get('public_errors') or {}).items())),
                   (state.get('children') or {}).get('web'))
        if notify is not None and signature!=previous:
            notify(state)
        previous=signature
        if state.get('phase')=='stopped' or not alive(manager_pid):
            break
        if state.get('mode')=='local' and _managed_web_owns_port(state):
            break
        providers=('cloudflare',)
        if (_managed_web_owns_port(state) and
                all(state.get('public_ready',{}).get(provider) or
                    state.get('public_errors',{}).get(provider) for provider in providers)):
            break
        time.sleep(.2)
    return latest


def read_state():
    try:return json.loads((STATE/'status.json').read_text())
    except (OSError,ValueError):return {}


def _backend_listener_present():
    """Only a confirmed vacant loopback port permits a broker backend start.

    An HTTP timeout alone does not mean the trading engine has stopped.
    """
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            return probe.connect_ex(('127.0.0.1',8000)) == 0
    except OSError:
        return True  # uncertain port state: fail closed


def _backend_http_ready():
    try:
        status,payload=fetch('http://127.0.0.1:8000/health',2)
        return status==200 and json.loads(payload).get('status')=='ok'
    except (OSError,ValueError,urllib.error.URLError):
        return False


def _is_own_backend_process(pid, *, proc_root=Path('/proc')):
    """Identify this checkout's engine without taking control of its supervisor."""
    if not sys.platform.startswith('linux') or pid <= 1:
        return False
    try:
        proc=proc_root/str(pid)
        if proc.stat().st_uid != os.getuid():
            return False
        argv=[part.decode('utf-8','replace') for part in
              (proc/'cmdline').read_bytes().split(b'\x00') if part]
        if (proc/'cwd').resolve(strict=True) != (ROOT/'backend').resolve(strict=True):
            return False
        if not argv or not re.fullmatch(r'python(?:\d+(?:\.\d+)?)?',Path(argv[0]).name):
            return False
        return (argv[1:4] == ['-m','uvicorn','main:app'] or
                (len(argv)>2 and Path(argv[1]).name=='uvicorn' and argv[2]=='main:app'))
    except (OSError,ValueError,RuntimeError):
        return False


def _verified_backend_listener_pids():
    """A missing or ambiguous process observation is never ownership proof."""
    pids=_gateway_listener_pids(8000)
    return pids if len(pids)==1 and _is_own_backend_process(pids[0]) else []


_TRANSIENT_BACKEND_ERRORS={'BACKEND_OWNERSHIP_UNVERIFIED','EXTERNAL_SUPERVISOR_RECOVERY_PENDING'}


def desired_publisher_config():
    """Return the presentation-only ref and fetch mode selected by the operator."""
    release_ref=os.environ.get('STERLING_PUBLISH_REF') or 'origin/main'
    setting=os.environ.get('STERLING_PUBLISH_FETCH')
    auto_fetch=(release_ref=='origin/main' and
                (setting is None or setting.strip().lower() in {'1','true','on','yes'}))
    return release_ref,auto_fetch


def publisher_config_loaded(state):
    """Missing legacy fields are NOT proof of an enrolled remote publisher."""
    release_ref,auto_fetch=desired_publisher_config()
    return (state.get('release_ref')==release_ref and
            state.get('release_auto_fetch') is auto_fetch)


def _served_frontend_revision(origin, *, timeout=1.5):
    """Read the exact SHA served by this origin; never trust a saved manifest.

    The public gateway exposes a release SHA only to a short-lived, locally
    signed read-only proof. Stale aliases and missing proof return ''.
    """
    try:
        status,raw=fetch(origin.rstrip('/')+'/__sterling_web_health',timeout)
        data=json.loads(raw) if status==200 else {}
        sha=data.get('release_commit')
        if (data.get('service')=='sterling-web' and data.get('ready') is True
                and isinstance(sha,str) and re.fullmatch(r'[a-f0-9]{40,64}',sha)):
            return sha
    except (OSError,ValueError,TypeError,urllib.error.URLError):
        pass
    return ''


def live_presentation_status(state, running):
    """Never report remembered public verification as live after manager exit.

    A cached successful HTTPS check means nothing when the Node listener is
    gone. Preserve last-known hostnames as historical metadata, but expose
    verified URLs/callback guidance only for a supervised, owned gateway.
    """
    gateway=bool(running and state.get('phase')!='stopped' and _managed_web_owns_port(state))
    backend_listening=_backend_listener_present()
    backend_ready=bool(backend_listening and _backend_http_ready())
    verified=state.get('public_ready') or {}
    # A saved HTTPS probe can remain true for up to one probe interval after
    # the backend stops. Never show usable public app, Telegram desk or Kite
    # callback URLs if the broker API fails a fresh local health check.
    live_verified={'cloudflare':bool(verified.get('cloudflare'))} if gateway and backend_ready else {}
    urls=state.get('urls') or {}
    manager_identity=_manager_script_identity(state.get('manager_pid')) if running else None
    reported = {
        **state,
        'manager_running':bool(running),
        'manager_script_kind':manager_identity['kind'] if manager_identity else 'unverified',
        'manager_source_sha':manager_identity['sha'] if manager_identity else '',
        'gateway_running':gateway,
        'backend_listening':backend_listening,
        'backend_ready':backend_ready,
        'publisher_config_loaded':bool(running and publisher_config_loaded(state)),
        'publisher_activation_required':bool(running and not publisher_config_loaded(state)),
        'public_ready':live_verified,
        'urls':{name:value for name,value in urls.items() if live_verified.get(name)},
        'mini_app_url':state.get('mini_app_url','') if live_verified.get('cloudflare') else '',
        'callback_url':state.get('callback_url','') if live_verified.get('cloudflare') else '',
    }
    # Read actual response bytes, not just an old manager-state claim.
    local_rev=(_served_frontend_revision(reported.get('local_url',''))
               if gateway else '')
    dev_rev=(_served_frontend_revision(reported.get('dev_url',''))
             if gateway and reported.get('dev_url') else '')
    cloud_rev=(_served_frontend_revision((reported.get('urls') or {}).get('cloudflare',''),
                                         timeout=2.5)
               if live_verified.get('cloudflare') else '')
    reported['local_release_commit']=local_rev
    reported['dev_release_commit']=dev_rev
    reported['cloudflare_release_commit']=cloud_rev
    if reported.get('dev_mode')=='hot_reload':
        consistency='isolated_hot_reload'
    elif not gateway:
        consistency='gateway_unavailable'
    elif not local_rev or not dev_rev:
        consistency='unverified'
    elif local_rev!=dev_rev or (cloud_rev and cloud_rev!=local_rev):
        consistency='mismatch'
    elif reported.get('mode')!='local' and not cloud_rev:
        consistency='unverified'
    else:
        consistency='consistent'
    reported['url_consistency']=consistency
    reported['urls_consistent']=consistency=='consistent'
    if backend_ready and reported.get('backend_error')=='EXTERNAL_SUPERVISOR_RECOVERY_PENDING':
        reported.pop('backend_error')
    if running and isinstance(state.get('manager_pid'),int) and state['manager_pid']>1:
        pids=_verified_backend_listener_pids() if backend_ready else []
        reported['backend_process_verified']=bool(pids)
        reported['backend_listener_pids']=pids
        if pids and reported.get('backend_error') in _TRANSIENT_BACKEND_ERRORS:
            reported.pop('backend_error')
    # A publisher can spend minutes building while its saved backend SHA
    # remains stale. Report the cached observation separately and obtain the
    # current identity from the verified loopback listener on every status read.
    reported['backend_cached_sha']=state.get('backend_runtime_sha','')
    live_sha=backend_runtime_sha() if reported.get('backend_process_verified') is True and backend_ready else ''
    reported['backend_runtime_sha']=live_sha
    reported['backend_ui_skew']=backend_ui_skew(local_rev,live_sha)
    return reported


def save_state(data):
    temp=STATE/'status.tmp';temp.write_text(json.dumps(data,indent=2));os.chmod(temp,0o600);temp.replace(STATE/'status.json')


def clean_env():
    return {k:v for k,v in os.environ.items() if not k.startswith('BASH_FUNC_')}


def safe_hostname(value, provider):
    """Validate externally configured HTTPS domains without allowing injection."""
    if not value:
        return ''
    parsed=urlsplit(value)
    if (parsed.scheme!='https' or not parsed.hostname or parsed.path not in {'','/'}
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.port is not None):
        raise ValueError(f'{provider} hostname must be a bare HTTPS origin')
    if parsed.hostname in {'localhost','127.0.0.1','::1'}:
        raise ValueError(f'{provider} hostname must be public')
    return f'https://{parsed.netloc}'.rstrip('/')



def cloudflared():
    configured=os.environ.get('STERLING_CLOUDFLARED_BIN')
    if configured:
        binary=Path(configured).resolve()
        if not binary.is_file():raise RuntimeError('Configured cloudflared binary missing')
        return str(binary)
    installed=shutil.which('cloudflared')
    if installed:return installed
    binary=ROOT/'.tools/cloudflared'
    if binary.exists():return str(binary)
    arch={'x86_64':'amd64','aarch64':'arm64'}.get(platform.machine())
    if sys.platform!='linux' or not arch:raise RuntimeError('Install cloudflared for this platform first')
    # Use the official release and its published SHA-256 digest, never an unsigned temporary binary.
    _,raw=fetch('https://api.github.com/repos/cloudflare/cloudflared/releases/latest',20)
    assets=json.loads(raw)['assets']
    asset=next(a for a in assets if a['name']==f'cloudflared-linux-{arch}')
    digest=asset.get('digest','')
    if not digest.startswith('sha256:'):raise RuntimeError('Official release has no SHA-256 digest')
    binary.parent.mkdir(exist_ok=True);tmp=binary.with_suffix('.download')
    hasher=hashlib.sha256()
    try:
        with OPENER.open(asset['browser_download_url'],timeout=60) as response, tmp.open('wb') as target:
            while chunk:=response.read(1024*1024):target.write(chunk);hasher.update(chunk)
        if hasher.hexdigest()!=digest.split(':',1)[1]:raise RuntimeError('Cloudflared checksum mismatch')
        os.chmod(tmp,0o700);tmp.replace(binary)
    finally:tmp.unlink(missing_ok=True)
    return str(binary)


class ReleaseStorageBlocked(RuntimeError):
    """A frontend build must not compete with the live broker for disk space."""


class BackendSkewBlocked(RuntimeError):
    """The running backend does not contain the UI commit about to be promoted."""


def backend_runtime_sha():
    """Commit the local backend loaded at startup, or '' if it cannot say."""
    try:
        status,raw=fetch('http://127.0.0.1:8000/api/v1/health/live',2)
        sha=json.loads(raw).get('backend_sha') if status==200 else ''
    except (OSError,ValueError,AttributeError,urllib.error.URLError):
        return ''
    return sha if isinstance(sha,str) and re.fullmatch(r'[a-f0-9]{40,64}',sha) else ''


def backend_ui_skew(ui_sha, backend_sha):
    """Prove that the running backend contains the target UI commit.

    Divergent Git histories and missing commit objects are UNKNOWN, not proof
    of an older backend. The existing-release publisher must retain the last
    good UI when compatibility cannot be established.
    """
    if not (ui_sha and backend_sha):return 'unknown'
    if ui_sha==backend_sha:return 'ok'

    def is_ancestor(older,newer):
        try:
            rc=subprocess.run(['git','-C',str(ROOT),'merge-base','--is-ancestor',older,newer],
                              timeout=12,check=False,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode
        except (OSError,subprocess.SubprocessError):
            return None
        return {0:True,1:False}.get(rc)

    if is_ancestor(ui_sha,backend_sha) is True:return 'ok'
    if is_ancestor(backend_sha,ui_sha) is True:return 'backend_older'
    return 'unknown'



# Do not confuse Git commit chronology with effective backend code identity.
# This deliberately narrow exception admits only presentation-only changes.
# Any unknown commit, backend source delta, core client transport delta,
# unreviewed manager source delta, or changed nonpresentation file fails closed.
# Reviewed PR #615 MFA gateway repair: exact original/new Git blob IDs for
# scripts/serve_frontend.mjs. This is not an arbitrary Node-gateway exception.
_REVIEWED_MFA_GATEWAY_OLD_BLOB = '77ba39803a20cbb6843adda7b135cbf283e3e443'
_REVIEWED_MFA_GATEWAY_NEW_BLOB = 'ab7fe5143b30c89ecfc7dc6886c0d7c7227dd63e'


def _verified_running_mfa_gateway():
    """Proof the running gateway forwards the enrollment challenge to FastAPI.

    An intentionally invalid challenge, no bearer, and a specific upstream
    error prove the signed challenge route is reachable; the old gateway
    rejected it before reaching FastAPI. Static blob proof alone is not enough.
    """
    request=urllib.request.Request(
        'http://127.0.0.1:5180/api/v1/auth/mfa/enroll/start',
        data=b'{"challenge_token":"reviewed-release-probe-invalid"}',
        headers={'Content-Type':'application/json',
                 'User-Agent':'Sterling-Release-Compatibility/1'},
        method='POST',
    )
    try:
        with OPENER.open(request,timeout=5):
            return False  # Invalid challenge must never be accepted.
    except urllib.error.HTTPError as error:
        if error.code!=401:
            return False
        try:
            payload=json.loads(error.read(1024))
        except (ValueError,UnicodeDecodeError,TypeError):
            return False
        return (isinstance(payload,dict) and
                payload.get('detail')=='Invalid or expired authentication challenge')
    except (OSError,TimeoutError,urllib.error.URLError):
        return False


_FRONTEND_CONTRACT_PATHS = (
    'frontend/vite.config.ts',
    'frontend/buildBackendFingerprint.ts',
    'frontend/src/utils/api.ts',
    'frontend/src/appearance/preferences.ts',
)
_NONRUNTIME_RELEASE_FILES = frozenset({
    # Contributor policy and offline review validators never run in the backend.
    'AGENTS.md',
    'CLAUDE.md',
    'scripts/check_work_record.py',
    'scripts/tests/test_work_record.py',
    'scripts/install_work_record_hook.py',
    '.travis.yml',
    'scripts/travis_pr_gate.py',
    'scripts/tests/test_travis_pr_gate.py',
    # Native-only artifacts are not installed or executed by the web publisher
    # or backend. Do not admit mobile services or arbitrary mobile paths.
    'mobile/app/(tabs)/_layout.tsx',
    'mobile/package.json',
    'mobile/package-lock.json',
    '.gitignore',  # Ignore rules affect staging, not the running backend.
    'scripts/sterling_stack.py',
    'scripts/promote_prebuilt_ui.sh',
    'scripts/deploy_presentation.sh',  # Operator-only reviewed wrapper, not a live runtime.
    'scripts/check_presentation_noop.py',  # Source-checked, read-only publisher no-op verification.
    'scripts/tests/test_presentation_noop.py',  # Offline, fail-closed no-op regressions.
    'scripts/deploy_backend_compatible_media.sh',  # Approved pinned media-only rollout.
    'scripts/activate_reviewed_presentation.sh',  # Reviewed web-only manager activation.
    'scripts/stage_immutable_ui.py',  # Isolated commit-only frontend staging.
    'scripts/tests/test_stage_immutable_ui.py',  # Offline staging regressions.
    'scripts/tests/test_snapback_secret_scan_redaction.py',  # Offline CI scanner regression, no runtime import.
    'DEPLOYMENT.md',  # Runbook only.
    'scripts/snapback_secret_scan.sh',
    # Exact operator/release utilities and offline checks from the December
    # routine deployment rollout; not backend imports or gateway contracts.
    # Unknown scripts, service units and runtime changes remain blocked.
    'scripts/cleanup_merged_branches.py',
    'scripts/deploy.sh',
    'scripts/routine_deploy_worker.sh',  # Serialized Git bootstrap; no backend import.
    'scripts/publish.sh',  # Committed development publication only; not a backend import.
    'scripts/dev-worktree.sh',  # Isolated checkout creation; no running-service changes.
    'scripts/deploy_apex_history_20261203.sh',
    'scripts/maintenance_reuse.py',
    'scripts/operator_progress.py',
    'scripts/recover_frozen_identity_and_deploy.sh',
    'scripts/release_checkpoint.py',
    'scripts/release_probe.py',
    'scripts/sterling-safe-mode',
    'scripts/sterling_release.py',
    'scripts/sterlingctl',
    'scripts/tests/test_frozen_restore_deploy_contract.py',
    'scripts/tests/test_operator_progress.py',
    'scripts/tests/test_release_probe.py',
    'scripts/tests/test_routine_deployment_recovery.py',
    'scripts/tests/test_sterling_release_v2.py',
    'scripts/tests/test_web_release_reliability.py',
    'scripts/verify_release_ops_candidate.sh',
    'scripts/web_entrypoint.py',
    'scripts/web_release_lock.sh',
    'scripts/tests/test_frontend_only_promotion.py',
    'scripts/tests/test_identical_tree_compatibility.py',  # Offline Git-tree proof regressions.
    'scripts/tests/mfa_gateway.test.mjs',  # PR #615's isolated Node gateway regression only.
})
# Exact reviewed research bridge blobs, invoked separately by the deployment worker.
# These are not loaded by the web publisher or broker backend. Never exempt
# the whole tools tree or implicitly approve a later executable revision.
_REVIEWED_RESEARCH_BRIDGE_BLOBS = {
    'tools/instabox-qa/BRIDGE.md': '2ce3cd1bcc6312f6338213dba3e6795d588ee070',
    'tools/instabox-qa/requests/current.json': '71bc3f17d540318a999c157f46723f939679583f',
    'tools/instabox-qa/scripts/bridge.py': '0b056bf9b6e93e64b8d8d53edfa2871d2b896f37',
    'tools/instabox-qa/scripts/replay-job.py': '8167210dc10b006e33a6a3843f355ccfa3f74700',
    'tools/instabox-qa/tests/test_bridge.py': '656e23ca0c6200608c33464c4133a34975c96696',
    'tools/instabox-qa/tests/test_replay_job.py': '9a002406ac822385bfb67f17e72bf6706b8bf8b1',
}
# Exact reviewed test files only: never exempt backend/tests wholesale or
# ignore backend configuration, dependencies, application code or new paths.
_BACKEND_NONRUNTIME_TEST_FILES = frozenset({
    'backend/tests/e2e_live/machine.py',
    'backend/tests/test_backend_ui_skew.py',
    'backend/tests/test_pull_request_report.py',
    'backend/tests/unit/simulation/test_tenancy_api.py',
    'backend/tests/unit/test_route_auth_coverage.py',
    'backend/tests/unit/test_snapback_ops_scheduler.py',  # Offline scheduler fixture; no runtime import.
    'backend/tests/test_telegram_login_upgrade.py',  # Offline Telegram/login unit tests only.
})
# Media documents are authenticated by the unchanged FastAPI endpoint, but
# their HTML is re-read from disk on every authorized GET. The two reviewed
# presentation templates can therefore be updated without restarting trading.
# This does NOT exempt the media endpoint, authorization, Python, or any other
# backend source from immutable backend identity checks.
_BACKEND_PRESENTATION_TEMPLATES = frozenset({
    'backend/app/media_templates/tv.html',
    'backend/app/media_templates/radio.html',
})


_MEDIA_CSS_MIRRORS = frozenset({
    'sterling-iptv/sterling-iptv.html',
    'sterling-radio/sterling-radio.html',
})


def frontend_only_release_compatible(ui_sha, backend_sha):
    """Recheck immutable source and *live* gateway proof every publication attempt.

    Do not cache a failed or successful result: the first startup check may
    run before the Node gateway is serving, and an already verified gateway
    may subsequently go offline. Caching either result would strand the
    publication or skip required runtime evidence. No working-tree source is
    trusted, and every rejection remains fail-closed.
    """
    def reject(reason):
        print(f'Frontend-only compatibility BLOCKED: {reason}',flush=True)
        return False

    if not all(isinstance(sha,str) and re.fullmatch(r'[a-f0-9]{40}',sha)
               for sha in (ui_sha,backend_sha)):
        return reject('MISSING_OR_INVALID_COMMIT_ID')
    ancestry=backend_ui_skew(ui_sha,backend_sha)
    if ancestry!='backend_older':
        return reject('UNVERIFIED_GIT_ANCESTRY_'+ancestry.upper())

    def git(*args):
        try:
            result=subprocess.run(['git','-C',str(ROOT),*args],
                                  capture_output=True,timeout=15,check=False)
        except (OSError,subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode==0 else None

    # Compare every backend blob and mode except the exact reviewed test files.
    # This retains configuration, dependencies, assets and future unknown paths;
    # checking just backend/app would silently miss deployment dependencies.
    def backend_snapshot(sha):
        listing=git('ls-tree','-r','-z','--full-tree',sha,'--','backend')
        if not listing or not listing.endswith(b'\0'):
            return None
        snapshot={}
        try:
            for record in listing[:-1].split(b'\0'):
                metadata,raw_path=record.split(b'\t',1)
                mode,kind,object_id=metadata.split()
                path=raw_path.decode('utf-8','strict')
                if path in _BACKEND_NONRUNTIME_TEST_FILES:
                    if kind!=b'blob' or mode not in {b'100644',b'100755'}:
                        return None  # A test exemption cannot introduce a link.
                    continue
                if path in _BACKEND_PRESENTATION_TEMPLATES:
                    if kind!=b'blob' or mode!=b'100644':
                        return None  # Templates must remain regular non-executable files.
                    continue
                snapshot[path]=(mode,kind,object_id)
        except (ValueError,UnicodeError):
            return None
        if 'backend/main.py' not in snapshot or not any(
                path.startswith('backend/app/') for path in snapshot):
            return None
        return snapshot

    old_backend=backend_snapshot(backend_sha)
    new_backend=backend_snapshot(ui_sha)
    if old_backend is None or new_backend is None:
        return reject('GIT_OBJECT_UNAVAILABLE_backend')
    if old_backend!=new_backend:
        return reject('SOURCE_OR_CONTRACT_CHANGED_backend')

    # The running backend reads these HTML documents afresh per authenticated
    # request, with its existing media-cookie checks and CSP nonce injection.
    # A matching Git tree is insufficient if some OTHER backend owns port 8000.
    media_changed=any(
        git('rev-parse','--verify',f'{backend_sha}:{path}')!=
        git('rev-parse','--verify',f'{ui_sha}:{path}')
        for path in _BACKEND_PRESENTATION_TEMPLATES
    )
    if media_changed and (not _verified_backend_listener_pids() or not _backend_http_ready()):
        return reject('MEDIA_BACKEND_OWNERSHIP_UNVERIFIED')
    # Require the *actual* on-disk documents to be the exact committed release
    # blobs before admitting their SHA difference. Otherwise a new UI could
    # advertise assets/scripts absent from the still-served media documents.
    # No runtime service restart, symlink, generated HTML, or mtime proof.
    for path in sorted(_BACKEND_PRESENTATION_TEMPLATES):
        old_blob=git('rev-parse','--verify',f'{backend_sha}:{path}')
        new_blob=git('rev-parse','--verify',f'{ui_sha}:{path}')
        if old_blob==new_blob:
            continue
        if not old_blob or not new_blob:
            return reject('MEDIA_TEMPLATE_BLOB_UNAVAILABLE_'+path)
        target=git('show',f'{ui_sha}:{path}')
        actual_path=ROOT/path
        if target is None or actual_path.is_symlink() or not actual_path.is_file():
            return reject('MEDIA_TEMPLATE_NOT_INSTALLED_'+path)
        try:
            actual=actual_path.read_bytes()
        except OSError:
            return reject('MEDIA_TEMPLATE_UNREADABLE_'+path)
        if actual!=target:
            return reject('MEDIA_TEMPLATE_NOT_AT_TARGET_'+path)

    # The exact frontend API transport and build contracts must also match.
    required=_FRONTEND_CONTRACT_PATHS
    for item in required:
        old=git('rev-parse','--verify',f'{backend_sha}:{item}')
        new=git('rev-parse','--verify',f'{ui_sha}:{item}')
        if not old or not new:
            return reject('GIT_OBJECT_UNAVAILABLE_'+item)
        if old!=new:
            return reject('SOURCE_OR_CONTRACT_CHANGED_'+item)

    changed=git('diff','--name-only','--no-renames','-z',
                backend_sha,ui_sha,'--')
    if changed is None:
        return reject('GIT_DIFF_UNAVAILABLE')
    if not changed:
        # A merge commit can change commit identity without
        # changing any committed source or file mode.
        old_tree = git('rev-parse', '--verify',
                       f'{backend_sha}^{{tree}}')
        new_tree = git('rev-parse', '--verify',
                       f'{ui_sha}^{{tree}}')

        if not old_tree or not new_tree or old_tree != new_tree:
            return reject('EMPTY_DIFF_TREE_UNVERIFIED')

        if not _verified_backend_listener_pids():
            return reject('IDENTICAL_TREE_BACKEND_OWNERSHIP_UNVERIFIED')

        if not _backend_http_ready():
            return reject('IDENTICAL_TREE_BACKEND_NOT_READY')

        print(
            f'Immutable source compatibility VERIFIED: '
            f'{backend_sha[:12]} -> {ui_sha[:12]} '
            f'(identical complete Git trees)',
            flush=True,
        )
        return True
    try:
        paths=changed.decode('utf-8','strict').split('\0')
    except UnicodeDecodeError:
        return reject('INVALID_GIT_PATH_ENCODING')
    if not paths or paths[-1]!='':
        return reject('MALFORMED_GIT_DIFF')
    paths.pop()

    # Only the exact reviewed release-manager code loaded into this process
    # can authorize the one-shot publication path.
    if 'scripts/sterling_stack.py' in paths:
        manager=git('show',f'{ui_sha}:scripts/sterling_stack.py')
        if manager is None:
            return reject('REVIEWED_MANAGER_SOURCE_UNAVAILABLE')
        if hashlib.sha256(manager).hexdigest()!=_LOADED_MANAGER_SHA256:
            return reject('LOADED_MANAGER_SOURCE_MISMATCH')

    for path in paths:
        if not path:
            return reject('EMPTY_CHANGED_PATH')
        if path=='scripts/serve_frontend.mjs':
            # Exact immutable source identity and live forwarding proof are
            # mandatory. Any new gateway change continues to fail closed.
            original=git('rev-parse','--verify',f'{backend_sha}:{path}')
            reviewed=git('rev-parse','--verify',f'{ui_sha}:{path}')
            if (not original or not reviewed or
                    original.decode().strip()!=_REVIEWED_MFA_GATEWAY_OLD_BLOB or
                    reviewed.decode().strip()!=_REVIEWED_MFA_GATEWAY_NEW_BLOB):
                return reject('UNREVIEWED_GATEWAY_CHANGE')
            if not _verified_running_mfa_gateway():
                return reject('MFA_GATEWAY_RUNTIME_UNVERIFIED')
            continue
        if path in _REVIEWED_RESEARCH_BRIDGE_BLOBS:
            entry=git('ls-tree','--full-tree',ui_sha,'--',path)
            expected=_REVIEWED_RESEARCH_BRIDGE_BLOBS[path].encode()
            if not entry or entry.rstrip(b'\n') not in {
                    b'100644 blob '+expected+b'\t'+path.encode(),
                    b'100755 blob '+expected+b'\t'+path.encode()}:
                return reject('UNREVIEWED_RESEARCH_BRIDGE_BLOB_'+path)
            continue
        if path in _BACKEND_PRESENTATION_TEMPLATES:
            # Verified above against immutable Git blobs and installed HTML.
            continue
        if path in _MEDIA_CSS_MIRRORS:
            # These are offline standalone exports, not served by the protected
            # media endpoint or the frontend-only publisher (which extracts
            # solely frontend/). Their CSS/JS/markup can legitimately change
            # together. Require a committed regular blob, never a symlink;
            # their correctness belongs to export/browser regression tests.
            entry=git('ls-tree','--full-tree',ui_sha,'--',path)
            if not entry or not entry.startswith(b'100644 blob ') or (
                    entry.rstrip(b'\n').split(b'\t',1)[-1]!=path.encode()):
                return reject('UNVERIFIED_OFFLINE_MEDIA_EXPORT_'+path)
            continue
        if not (path.startswith('frontend/') or path.startswith('docs/')
                or path.startswith('.github/')
                or path in _NONRUNTIME_RELEASE_FILES
                or path in _BACKEND_NONRUNTIME_TEST_FILES):
            # Git-controlled paths are safe to print, but keep output short.
            return reject('UNAPPROVED_SOURCE_PATH_'+path[:160])
    if not any(path.startswith('frontend/') for path in paths):
        # The running backend may already contain the current frontend tree
        # while the public release pointer is older. Permit only identical
        # complete frontend trees together with exactly reviewed nonruntime
        # changes; all backend/API/source checks above still apply.
        old_tree=git('rev-parse','--verify',f'{backend_sha}:frontend')
        new_tree=git('rev-parse','--verify',f'{ui_sha}:frontend')
        if not old_tree or not new_tree or old_tree!=new_tree:
            return reject('NO_FRONTEND_SOURCE_DELTA')
    print(f'Frontend-only compatibility VERIFIED: {backend_sha[:12]} -> '
          f'{ui_sha[:12]} ({len(paths)} changed paths)',flush=True)
    return True

# Keep a reserve for the broker, logs, databases and protective-order state.
# This is a minimum preflight reserve, not a guarantee about npm's peak usage.
MIN_FRONTEND_RELEASE_FREE_BYTES = 2 * 1024 ** 3


def configure_card_build_env():
    # A retained standalone checkout is not a managed installation. Once the
    # host card marker exists, never fall back to HOME or /tmp on failure.
    marker=Path.home()/'.config/sterling/storage-card.json'
    if not marker.exists() and not marker.is_symlink():
        return
    import importlib.util
    spec=importlib.util.spec_from_file_location('_sterling_card_build_env',ROOT/'scripts/sterling_card_build_env.py')
    if spec is None or spec.loader is None:
        raise ValueError('card environment helper unavailable')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.configure(ROOT)


def require_release_headroom():
    """Reject storage-consuming bootstrap, Git fetches and frontend builds.

    The check is needed before npm/pip/bootstrap, not only after the publisher
    is constructed. On an already-running trading host, conserving headroom
    takes precedence over updating the presentation layer.
    """
    try:
        configure_card_build_env()
        free_bytes=shutil.disk_usage(STATE).free
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        raise ReleaseStorageBlocked('Cannot verify disk headroom for UI update') from error
    if free_bytes < MIN_FRONTEND_RELEASE_FREE_BYTES:
        raise ReleaseStorageBlocked('Insufficient disk headroom for UI update')


def ensure_runtime(skip_build):
    python=ROOT/'backend/.venv/bin/python'
    if not python.exists():
        # Installation is potentially large. Do not exhaust the broker's
        # database/log reserve before the normal publisher check can run.
        require_release_headroom()
        subprocess.run([sys.executable,'-m','venv',str(ROOT/'backend/.venv')],check=True)
        require_release_headroom()
        subprocess.run([str(python),'-m','pip','install','-r',str(ROOT/'backend/requirements.txt')],check=True,stdout=subprocess.DEVNULL)
    if not shutil.which('node') or not shutil.which('npm'):raise RuntimeError('Node.js and npm are required')
    if not (ROOT/'frontend/node_modules').exists():
        require_release_headroom()
        subprocess.run(['npm','ci'],cwd=ROOT/'frontend',check=True,stdout=subprocess.DEVNULL)
    # Never compile the public app from ROOT/frontend: local edits and
    # untracked source are strictly for Vite dev on 5174.
    # CommittedFrontend publishes the isolated build from Git archive.
    return python


class CommittedFrontend:
    """Publish ONLY Git-owned frontend files, never a dirty working tree.

    The 5180 gateway dynamically reads the 'published' atomic symlink. This
    class does not modify Git refs, local edits or the long-lived Kite backend.
    """
    def __init__(self, ref='main'):
        if not re.fullmatch(
            r'(?:HEAD|main|origin/main|refs/(?:heads|remotes/origin)/[A-Za-z0-9._/-]+)',
            ref,
        ) or any(part in {'', '.', '..'} for part in ref.split('/')):
            raise ValueError('Invalid published Git ref')
        self.ref=ref
        self.stage=STATE/'committed-source'
        self.frontend=self.stage/'frontend'
        self.pointer=STATE/'published'
        self.releases=STATE/'releases'
        self.manifest=STATE/'published.json'
        self.lock_stamp=STATE/'committed-npm-lock.sha256'

    def resolve_commit(self):
        rev=subprocess.run(['git','-C',str(ROOT),'rev-parse','--verify',
                            f'{self.ref}^{{commit}}'],
                           capture_output=True,text=True,timeout=12,check=True)
        result=rev.stdout.strip()
        if not re.fullmatch(r'[a-f0-9]{40,64}',result):
            raise RuntimeError('Git did not return a commit SHA')
        return result

    def current(self):
        """Identify the release actually served, even if metadata is stale.

        The atomic published symlink is the only promotion authority. A prior
        crash may have switched it but failed to update published.json; never
        pretend the active build is missing, or bypass ancestry checks because
        its manifest is stale. Only recognize complete immutable SHA releases
        inside our own managed releases directory.
        """
        try:
            path=self.pointer.resolve(strict=True)
            sha=path.name
            if (re.fullmatch(r'[a-f0-9]{40,64}',sha) and
                    path.parent==self.releases.resolve() and
                    (path/'index.html').is_file()):
                return sha
        except (OSError,ValueError,RuntimeError):
            pass
        return ''

    def _require_release_headroom(self):
        """Fail closed before modifying the isolated build staging directory."""
        require_release_headroom()

    def _extract(self, sha):
        """Use git archive, not checkout: uncommitted files cannot enter build."""
        self.frontend.mkdir(parents=True,exist_ok=True)
        # Preserve installed npm dependencies only; every other build input
        # is restored from the same immutable Git commit.
        for child in self.frontend.iterdir():
            if child.name=='node_modules':
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        proc=subprocess.Popen(['git','-C',str(ROOT),'archive','--format=tar',
                               sha,'frontend'],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            with tarfile.open(fileobj=proc.stdout,mode='r|') as archive:
                for member in archive:
                    name=Path(member.name)
                    if (name.is_absolute() or '..' in name.parts or
                            (not member.isfile() and not member.isdir())):
                        raise RuntimeError('Unsafe frontend archive member')
                    target=(self.stage/name).resolve()
                    if not target.is_relative_to(self.stage.resolve()):
                        raise RuntimeError('Git archive path escaped release staging')
                    archive.extract(member,path=self.stage,filter='data')
        except Exception:
            proc.kill()
            proc.wait()
            raise
        if proc.wait(timeout=30):
            raise RuntimeError('Could not extract committed frontend')
        if not (self.frontend/'package-lock.json').is_file():
            raise RuntimeError('Committed frontend has no package-lock.json')

    def _dependencies(self):
        digest=hashlib.sha256((self.frontend/'package-lock.json').read_bytes()).hexdigest()
        try:cached=self.lock_stamp.read_text().strip()
        except OSError:cached=''
        if cached==digest and (self.frontend/'node_modules/.bin/vite').exists():
            return
        with (STATE/'release-build.log').open('a') as log:
            subprocess.run(['npm','ci','--no-audit','--no-fund'],
                           cwd=self.frontend,stdout=log,stderr=log,
                           timeout=600,check=True)
        self.lock_stamp.write_text(digest)

    @staticmethod
    def validate_built_release(built, sha):
        """Reject partial/mismatched assets before swapping public symlinks.

        Both metadata files are emitted by Vite from STERLING_BUILD_SHA. One
        bad archive/build must never cause all users to see an incorrect
        Changelog or a half-built frontend.
        """
        if not (built/'index.html').is_file():
            raise RuntimeError('Committed build did not produce index.html')
        for filename, field in [('sterling-build.json','sha'),
                                ('sterling-changelog.json','buildSha')]:
            path=built/filename
            if path.is_symlink() or not path.is_file():
                raise RuntimeError('Published build metadata is missing')
            try:
                data=json.loads(path.read_text())
                if not isinstance(data,dict) or data.get(field)!=sha:
                    raise ValueError('wrong SHA')
            except (OSError,ValueError,TypeError) as error:
                raise RuntimeError('Published build metadata does not match commit') from error

    def _replace_incomplete_unpublished_release(self, sha):
        """Reclaim only an incomplete release, never the active frontend.

        An interrupted/older publisher may have left an incomplete SHA-named
        destination. os.rename cannot replace that non-empty directory. Never
        remove a symlink, a complete immutable release, or a destination still
        referenced by the public gateway.
        """
        destination=self.releases/sha
        if destination.is_symlink():
            raise RuntimeError('Unsafe frontend release destination is a symlink')
        if not destination.exists():
            return
        if (not destination.is_dir() or
                (destination/'index.html').is_file()):
            raise RuntimeError('Existing frontend release cannot be overwritten')
        if (self.pointer.resolve()==destination.resolve() or
                destination.parent.resolve()!=self.releases.resolve()):
            raise RuntimeError('Incomplete frontend release is active or untrusted')
        shutil.rmtree(destination)

    def publish(self):
        sha=self.resolve_commit()
        previous_sha=self.current()
        if previous_sha==sha:return sha,False
        if self.ref=='origin/main' and previous_sha:
            # Refuse a force-push rewind or unrelated tree.
            ancestry=subprocess.run(['git','-C',str(ROOT),'merge-base',
                                    '--is-ancestor',previous_sha,sha],
                                   timeout=12,check=False,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if ancestry.returncode!=0:
                # A shared ancestor is insufficient: a force-push rewind or
                # divergent replacement must not downgrade the public release.
                raise RuntimeError('Remote main is not a descendant of published release')
        existing=self.releases/sha
        if not (existing/'index.html').is_file():
            # Disk exhaustion can corrupt broker persistence and logs. Refuse
            # even an isolated UI build until operational headroom is available.
            # Previous published assets and local edits remain untouched.
            self._require_release_headroom()
            # Remove only a leftover unpublished staging directory from an
            # interrupted run. Published release directories are immutable.
            self._extract(sha)
            self._dependencies()
            # Never carry a tracked or leftover dist into a new committed
            # build; Vite intentionally has emptyOutDir=false for other flows.
            old_dist=self.frontend/'dist'
            if old_dist.exists():shutil.rmtree(old_dist)
            # npm ci may have consumed the free reserve. Re-check before the
            # CPU/disk-intensive build; old public assets remain available.
            self._require_release_headroom()
            with (STATE/'release-build.log').open('a') as log:
                subprocess.run(['npm','run','build'],
                               cwd=self.frontend,
                               env={**clean_env(),'VITE_API_BASE_URL':'','STERLING_BUILD_SHA':sha},
                               stdout=log,stderr=log,
                               timeout=360,check=True)
            built=self.frontend/'dist'
            self.validate_built_release(built,sha)
            self._require_release_headroom()
            self.releases.mkdir(parents=True,exist_ok=True)
            staged=self.releases/(sha+'.tmp')
            if staged.exists():shutil.rmtree(staged)
            shutil.copytree(built,staged)
            # Keep already referenced content-hashed assets for open browser
            # sessions across a release, avoiding broken tabs after promotion.
            previous=self.pointer.resolve()
            old_assets=previous/'assets'
            new_assets=staged/'assets'
            if old_assets.is_dir():
                new_assets.mkdir(exist_ok=True)
                for item in old_assets.iterdir():
                    if item.is_file() and not (new_assets/item.name).exists():
                        # Published assets are immutable. Share retained files
                        # instead of allocating another copy on every release.
                        try:os.link(item,new_assets/item.name)
                        except OSError:shutil.copy2(item,new_assets/item.name)
            # A legacy or interrupted attempt can leave a non-empty, invalid
            # destination. Only reclaim it once the replacement is fully staged.
            # Never delete the directory the gateway is currently serving.
            self._replace_incomplete_unpublished_release(sha)
            staged.rename(existing)
        # Revalidate even cached builds: an index.html alone cannot attest
        # that release metadata matches the immutable target commit.
        self.validate_built_release(existing,sha)
        # Release the new UI only if the running backend includes it OR the
        # exact backend source tree and critical client contracts are unchanged.
        # A changed/unknown backend remains blocked; no environment override.
        compatibility_proof={'status':'not_checked','method':'first_release',
                             'frontend_sha':sha,'backend_sha':None}
        if previous_sha:
            backend_sha=backend_runtime_sha()
            compatibility=backend_ui_skew(sha,backend_sha)
            if compatibility!='ok':
                if compatibility!='backend_older' or not frontend_only_release_compatible(sha,backend_sha):
                    raise BackendSkewBlocked('backend compatibility '+compatibility)
                print(f'Frontend-only release {sha[:12]}: backend source and client '
                      'contract identical; preserving running backend.',flush=True)
            compatibility_proof={'status':'verified',
                                 'method':'git_ancestry' if compatibility=='ok' else 'immutable_source',
                                 'frontend_sha':sha,'backend_sha':backend_sha}
        compatibility_proof.update(verified_at_ms=int(time.time()*1000),
                                   publisher_source_sha256=_LOADED_MANAGER_SHA256)
        tmp=STATE/'published.next'
        tmp.unlink(missing_ok=True)
        tmp.symlink_to(existing,target_is_directory=True)
        tmp.replace(self.pointer)
        manifest={'sha':sha,'ref':self.ref,'updated_ms':int(time.time()*1000),
                  'compatibility_proof':compatibility_proof}
        pending=STATE/'published.json.tmp'
        pending.write_text(json.dumps(manifest))
        os.chmod(pending,0o600)
        pending.replace(self.manifest)
        # Retain the last two releases plus the new current release. Old
        # hashed files are already carried into new current for open tabs.
        previous=self.pointer.resolve()
        old=sorted((x for x in self.releases.iterdir()
                    if x.is_dir() and not x.name.endswith('.tmp')
                    and x!=previous),key=lambda x:x.stat().st_mtime,reverse=True)
        for path in old[2:]:shutil.rmtree(path)
        return sha,True


def externally_supervised_backend():
    """A configured service owns worker recovery, including intentional stops."""
    try:
        result=subprocess.run(
            ['systemctl','--user','show','sterling-backend.service',
             '--property=LoadState','--value'],
            capture_output=True,text=True,timeout=3,check=False)
        return result.returncode==0 and result.stdout.strip()=='loaded'
    except (OSError,subprocess.TimeoutExpired):
        # Unavailable systemd is normal on standalone installations.
        return False


def acquire_manager_lock(lock, *, foreground):
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        if not foreground:
            return False
        # A user-launched manager may predate the service. Stay as its recovery
        # standby instead of exiting successfully into Restart=always churn.
        print('Waiting for the existing presentation manager; backend unchanged.',flush=True)
        fcntl.flock(lock,fcntl.LOCK_EX)
        return True


def public_phase(verified):
    values=list(verified.values())
    return 'ready' if values and all(values) else 'degraded' if any(values) else 'reconnecting'


def verified_urls(state):
    ready=state.get('public_ready') or {}
    urls=dict(state.get('urls') or {})
    if ready.get('cloudflare'):
        urls.setdefault('cloudflare',state.get('cloudflare_url') or state.get('app_url',''))
    return {provider:url for provider,url in urls.items() if provider=='cloudflare' and ready.get(provider) and url}


def verified_origin(state):
    urls=verified_urls(state)
    return urls.get('cloudflare') or ''


class Stack:
    def __init__(self,args):
        self.args=args;self.children={};self.logs=[];self.urls=queue.Queue();self.stopping=False;self.rotate=False
        provider=getattr(args,'provider','cloudflare')
        mode='local' if provider=='local' else ('named' if args.hostname else 'quick')
        self.status={'manager_pid':os.getpid(),'manager_protocol':5,'phase':'starting','app_url':'','mini_app_url':'',
                     'mode':mode,
                     'web_port':args.port,'local_url':f'http://127.0.0.1:{args.port}',
                     'dev_url':f'http://127.0.0.1:{args.dev_port}' if getattr(args,'dev',False) else '',
                     'cloudflare_url':'','urls':{},'public_ready':{},
                     'dev_mode':'hot_reload' if getattr(args,'dev_hmr',False) else 'published_alias'}
        self.adopted_backend_pids=[];self.next_backend_restart=0
        self.backend_owned=False;self.last_publish=0;self.failures=0;self.published=False
        self.last_public_signature=None;self.last_dev_retry=0
        # The public web app follows the reviewed remote main by default.
        # Fetch touches only origin/main; it never merges into local branches,
        # deletes uncommitted files or restarts a trading process.
        self.publisher=CommittedFrontend(os.environ.get('STERLING_PUBLISH_REF') or 'origin/main')
        fetch_setting=os.environ.get('STERLING_PUBLISH_FETCH')
        self.auto_fetch=(self.publisher.ref=='origin/main' and
                         (fetch_setting is None or fetch_setting.strip().lower()
                          in {'1','true','on','yes'}))
        self.last_release_check=0;self.last_fetch=0
        self.release_poll_seconds=15
        self.status['release_ref']=self.publisher.ref
        self.status['release_auto_fetch']=self.auto_fetch
        self.status['release_poll_seconds']=self.release_poll_seconds
        self.status['release_commit']=self.publisher.current()
        self.status['release_target_commit']=''
        self.status['release_update_pending']=False
        self.status['release_error']=''
        self.status['release_failure_reason']=''
        self.release_results=queue.Queue()
        self.release_running=False
        self.backend_observation=('','unknown')
        self.status['backend_runtime_sha']=''
        self.status['backend_ui_skew']='unknown'

    def spawn(self,name,argv,**kwargs):
        log=(STATE/f'{name}.log').open('a');os.chmod(STATE/f'{name}.log',0o600);self.logs.append(log)
        proc=subprocess.Popen(argv,cwd=ROOT,env=clean_env(),stdout=log,stderr=log,start_new_session=True,**kwargs)
        self.children[name]=proc;return proc

    def stop_child(self,name):
        proc=self.children.pop(name,None)
        if proc is None or proc.poll() is not None:return
        if name == 'dev':
            # npm launches Vite as a child. Stop only the session we created.
            try: os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError: pass
        else:
            proc.terminate()
        try:proc.wait(15)
        except subprocess.TimeoutExpired:
            if name=='backend':return # Never force-kill broker protection during launcher shutdown.
            proc.kill();proc.wait(3)

    def launch_tunnel(self):
        self.stop_child('cloudflare');self.failures=0;self.published=False
        self.status.pop('external_tunnel',None)
        # A newly spawned tunnel must not inherit the previous hostname's
        # errors, verification, URLs or broker callback guidance.
        self.status.update(
            phase='connecting',
            public_ready={'cloudflare': False},
            public_errors={'cloudflare': ''},
            urls={},
            mini_app_url='',
            callback_url='',
            telegram_menu_updated=False,
            tunnel_transport_diagnostic='',
        )
        if not self.args.hostname:self.status.update(app_url='')
        command=[self.binary,'tunnel','--no-autoupdate']
        env=clean_env()
        protocol=env.get('STERLING_CLOUDFLARE_PROTOCOL','auto')
        if protocol not in {'auto','http2','quic'}:raise RuntimeError('Invalid Cloudflare transport protocol')
        if protocol!='auto':command+=['--protocol',protocol]
        if self.args.hostname:
            # Named tunnels keep the same hostname. Token is carried only in process environment.
            from_value=env.get('STERLING_CLOUDFLARE_TUNNEL_TOKEN','')
            if from_value:env['TUNNEL_TOKEN']=from_value
            command+=['run']
        else:command+=['--url',f'http://127.0.0.1:{self.args.port}']
        proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True)
        self.children['cloudflare']=proc
        def collect():
            with (STATE/'cloudflare.log').open('a') as log:
                os.chmod(STATE/'cloudflare.log',0o600)
                for line in proc.stdout:
                    # Store diagnostic events, never raw command/config/token output.
                    found=PUBLIC_RE.search(line)
                    if found:self.urls.put((proc.pid,found.group(0)));log.write(found.group(0)+'\n');log.flush()
                    else:
                        event=cloudflared_diagnostic_event(line)
                        if event:
                            self.status['tunnel_transport_diagnostic']=event
                            log.write(event+'\n')
                            log.flush()
        threading.Thread(target=collect,daemon=True).start()
        if self.args.hostname:
            self.status['app_url']=self.args.hostname.rstrip('/')
            self.status['cloudflare_url']=self.status['app_url']
        else:
            self.status['cloudflare_url']=''
        self.status['tunnel_started_at']=time.time()

    def start_dev(self):
        """Optional Vite hot-reload UI, bound to loopback, same single backend."""
        self.stop_child('dev')
        # Leave unidentified listeners alone: another checkout may own this port.
        dev_port = self.args.dev_port
        with socket.socket() as probe:
            occupied = probe.connect_ex(('127.0.0.1', dev_port)) == 0
        if occupied:
            self.status['dev_error'] = 'DEV_PORT_IN_USE'
            return
        self.status.pop('dev_error', None)
        env={**clean_env(),'PORT':str(dev_port),
             'API_TARGET':'http://127.0.0.1:8000'}
        log=(STATE/'dev.log').open('a');os.chmod(STATE/'dev.log',0o600)
        self.logs.append(log)
        if getattr(self.args,'dev_hmr',False):
            argv=['npm','run','dev','--','--host','127.0.0.1',
                  '--port',str(dev_port),'--strictPort']
            cwd=ROOT/'frontend'
        else:
            # Loopback 5174 and local/public gateway serve ONE immutable release.
            # This never modifies working files or broker execution state.
            env.update(STERLING_RELEASE_ALIAS_PORT=str(dev_port),
                       STERLING_WEB_PORT=str(self.args.port))
            argv=['node',str(ROOT/'scripts/serve_release_alias.mjs')]
            cwd=ROOT
        self.children['dev']=subprocess.Popen(
            argv,cwd=cwd,env=env,stdout=log,stderr=log,start_new_session=True)

    def publish(self):
        origin=verified_origin(self.status)
        if not origin:return False
        self.last_publish=time.monotonic()
        try:
            result=subprocess.run([str(self.python),str(ROOT/'scripts/publish_public_access.py'),origin,self.status['mode']],
                                   cwd=ROOT/'backend',env=clean_env(),capture_output=True,text=True,timeout=40)
        except (OSError,subprocess.SubprocessError) as error:
            print(f'Public access publication deferred ({type(error).__name__}); gateway unaffected.',flush=True)
            return False
        try:data=json.loads(result.stdout.strip().splitlines()[-1])
        except (ValueError,IndexError):data={}
        if result.returncode or not data.get('published'):return False
        self.status.update(phase=public_phase(self.status.get('public_ready',{})),mini_app_url=origin+'/tma',callback_url=origin+'/api/v1/kite/callback',
                           last_verified_at=time.time(),telegram_menu_updated=data.get('telegram_menu_updated',False))
        self.last_public_signature=(origin,'')
        self.published=True;self.last_publish=time.monotonic()
        print(f"App (local): {self.status['local_url']}\nCloudflare: {origin}\nTelegram desk: {origin}/tma",flush=True)
        self.notify_deployment(self.publisher.current())
        return True

    def notify_deployment(self, sha, force=False):
        """Start one observed delivery attempt, only for verified publication."""
        if os.environ.get('STERLING_DEPLOY_NOTIFY','1')=='0':
            self.status['deployment_notification']={'state':'disabled','sha':sha}
            return
        if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{40,64}',sha):return
        with _NOTIFICATION_DISPATCH_LOCK:
            child=getattr(self,'_notification_process',None)
            if child is not None and child.poll() is None:return
            checked=self.status.get('release_identity_checked_at_ms')
            fresh=type(checked) is int and 0 <= int(time.time()*1000)-checked <= 30_000
            if (not fresh or self.publisher.current()!=sha or self.status.get('local_release_commit')!=sha
                    or self.status.get('cloudflare_release_commit')!=sha
                    or not self.status.get('public_ready',{}).get('cloudflare')):
                self.status['deployment_notification']={'state':'awaiting_verification','sha':sha}
                return
            self._notification_started=time.monotonic()
            self._notification_next_attempt=self._notification_started+60
            self._notification_sha=sha
            self._notification_result=STATE/'deployment-notification-result.json'
            try:
                cmd=[str(self.python),str(ROOT/'scripts/notify_deployment.py'),sha]
                if force:cmd.append('--force')
                fd=os.open(self._notification_result,os.O_CREAT|os.O_WRONLY|os.O_TRUNC|getattr(os,'O_NOFOLLOW',0),0o600)
                with os.fdopen(fd,'w') as output:
                    self._notification_process=subprocess.Popen(cmd,cwd=ROOT/'backend',env=clean_env(),
                        stdout=output,stderr=subprocess.DEVNULL)
                self.status['deployment_notification']={'state':'pending','sha':sha,'attempted_ms':int(time.time()*1000)}
            except Exception:
                self._notification_process=None
                self.status['deployment_notification']={'state':'retrying','sha':sha,'error_code':'PROCESS_START_FAILED'}

    def poll_deployment_notification(self, now):
        """Retry missing announcements, including after one-shot promotion/restart."""
        child=getattr(self,'_notification_process',None)
        if child is not None:
            if child.poll() is None:
                if now-getattr(self,'_notification_started',now)>90:
                    child.terminate()  # this manager's own bounded notification worker only
                    self.status['deployment_notification']={'state':'retrying','sha':self._notification_sha,'error_code':'DELIVERY_TIMEOUT'}
                return
            try:
                value=json.loads(self._notification_result.read_text())
                if not isinstance(value,dict) or value.get('sha')!=self._notification_sha:raise ValueError()
            except (OSError,ValueError):value={}
            ok=value.get('sent') is True or value.get('reason')=='ALREADY_NOTIFIED'
            state=('sent' if value.get('sent') is True else 'already_notified') if ok else (
                'unconfigured' if value.get('reason')=='TELEGRAM_NOT_CONFIGURED' else 'retrying')
            self.status['deployment_notification']={'state':state,'sha':self._notification_sha,
                'checked_ms':int(time.time()*1000)}
            if ok:self._notification_ack_sha=self._notification_sha
            else:
                code=value.get('error_code')
                if isinstance(code,str) and re.fullmatch('[A-Z][A-Z0-9_]{2,60}',code):
                    self.status['deployment_notification']['error_code']=code
            self._notification_process=None
        sha=self.publisher.current()
        if sha!=getattr(self,'_notification_ack_sha',None) and (sha!=getattr(self,'_notification_sha',None) or now>=getattr(self,'_notification_next_attempt',0)):
            self.notify_deployment(sha)

    def refresh_committed_release(self, fetch_remote: bool):
        """Background build: do not block protection and tunnel checks."""
        try:
            if fetch_remote:
                # Fetching remote history also writes to the same host disk.
                require_release_headroom()
                # Explicitly advance the remote-tracking ref, not FETCH_HEAD
                # alone. No '+' / --force: an upstream rewind is refused.
                subprocess.run(['git','-C',str(ROOT),'fetch','--no-tags','origin',
                                'refs/heads/main:refs/remotes/origin/main'],
                               timeout=45,check=True,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            outcome=('ready',*self.publisher.publish())
        except BackendSkewBlocked as error:
            # Never restart a broker-owning backend to unblock visual changes.
            # This is not permission to stop or replace live order supervision.
            outcome=('failed',release_failure_reason(error),False)
        except Exception as error:
            outcome=('failed',release_failure_reason(error),False)
        self.observe_backend()
        self.release_results.put(outcome)

    def observe_backend(self):
        """Compare the backend's loaded commit with the UI actually served."""
        backend=backend_runtime_sha()
        self.backend_observation=(backend,backend_ui_skew(self.publisher.current(),backend))
        pids=_verified_backend_listener_pids()
        verified=bool(pids and _backend_http_ready())
        self.status['backend_process_verified']=verified
        self.status['backend_listener_pids']=pids if verified else []
        if verified:
            # A systemd restart changes the engine PID. Refresh the observed
            # process only; do not adopt authority to stop or replace it.
            if not self.backend_owned:
                self.adopted_backend_pids=pids
            if self.status.get('backend_error') in _TRANSIENT_BACKEND_ERRORS:
                self.status.pop('backend_error')

    def report_backend_skew(self):
        backend,skew=self.backend_observation
        if skew=='backend_older' and self.status.get('backend_ui_skew')!='backend_older':
            print(f'WARNING: backend {backend[:12]} is older than the published UI '
                  f'{self.publisher.current()[:12]}; settings writes may fail. '
                  'Verify frontend-only compatibility; do not restart trading for UI.',
                  flush=True)
        self.status['backend_runtime_sha']=backend
        self.status['backend_ui_skew']=skew

    def startup_stage(self, stage):
        self.status['startup_stage']=stage
        self.status['children']={name:proc.pid for name,proc in self.children.items()}
        save_state(self.status)

    def run(self):
        configure_card_build_env()
        self.startup_stage('preparing runtime')
        self.python=ensure_runtime(self.args.skip_build)
        if self.args.provider=='local':
            self.binary=None
        else:
            self.binary=cloudflared()
            if not self.binary:
                raise RuntimeError('cloudflared binary not found')
        self.startup_stage('waiting for backend')
        # Preserve any already-running backend; never start two trading engines.
        try:fetch('http://127.0.0.1:8000/docs',2)
        except Exception:
            with socket.socket() as probe:
                if probe.connect_ex(('127.0.0.1',8000)) != 0:self.start_backend()
        if not self.backend_owned:
            self.adopted_backend_pids=_gateway_listener_pids(8000)
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            try:fetch('http://127.0.0.1:8000/docs',2);break
            except Exception:time.sleep(1)
        else:raise RuntimeError('Backend did not become ready')
        self.startup_stage('building committed frontend')
        # Fail closed before opening public URLs if no committed build exists.
        try:
            revision,promoted=self.publisher.publish()
            self.status['release_commit']=revision
        except Exception as error:
            self.status['release_error']=error_code(error)
            self.status['release_failure_reason']=release_failure_reason(error)
            previous=self.publisher.current()
            if not previous:
                raise RuntimeError('No valid committed frontend build. Check release-build.log.') from error
            self.status['release_commit']=previous
            self.status['release_stale']=True
        self.observe_backend()
        self.report_backend_skew()
        self.startup_stage('starting gateway')
        self.start_web()
        self.startup_stage('connecting tunnels')
        if getattr(self.args,'dev',False):self.start_dev()
        if self.args.provider!='local':
            self.launch_tunnel()
        else:
            self.status.update(phase='ready',app_url=self.status['local_url'])
            print(f"Sterling running locally: {self.status['local_url']}",flush=True)
            if self.status['dev_url']:
                label="Dev hot-reload" if getattr(self.args,'dev_hmr',False) else "Unified release URL"
                print(f"{label}: {self.status['dev_url']}",flush=True)
        next_probe=0;retry_at=0
        while not self.stopping:
            # A missing listener alone does not prove a trading process is dead.
            # Never replace an adopted process that may still manage protection.
            if not _backend_listener_present() and time.monotonic() >= self.next_backend_restart:
                child = self.children.get('backend')
                if self.backend_owned and child and child.poll() is not None:
                    self.status['backend_exit_code'] = child.returncode
                    self.start_backend()
                elif not self.backend_owned:
                    if (self.adopted_backend_pids and
                            all(not Path(f'/proc/{pid}').exists() for pid in self.adopted_backend_pids)):
                        print('Adopted backend exited; starting recovery with entry reconciliation gates.', flush=True)
                        self.start_backend()
                    else:
                        self.status['backend_error'] = 'BACKEND_OWNERSHIP_UNVERIFIED'
                        self.next_backend_restart = time.monotonic() + 30
            if self.children['web'].poll() is not None:self.start_web()
            now=time.monotonic()
            while not self.release_results.empty():
                outcome,revision,promoted=self.release_results.get()
                self.release_running=False
                self.status['release_check_completed_at_ms']=int(time.time()*1000)
                self.status['release_check_result']='ready' if outcome=='ready' else 'blocked'
                self.report_backend_skew()
                if outcome=='ready':
                    self.status['release_commit']=revision
                    self.status['release_error']=''
                    self.status['release_failure_reason']=''
                    self.status['release_stale']=False
                    if promoted:
                        print(f'Committed frontend updated: {revision[:12]} on all public URLs',flush=True)
                        self.notify_deployment(revision)
                else:
                    # Failure reasons are sanitized and useful even when a new
                    # release cannot replace the last working frontend.
                    self.status['release_error']=revision
                    self.status['release_failure_reason']=revision
                    self.status['release_stale']=True
                    self.last_release_check=max(self.last_release_check,now+60)
                    print(f'Committed build failed ({revision}); retaining last good frontend.',flush=True)
                # origin/main is read-only here; no checkout or backend changes.
                try:self.status['release_target_commit']=self.publisher.resolve_commit()
                except (OSError,subprocess.SubprocessError):pass
                target=self.status.get('release_target_commit','')
                self.status['release_update_pending']=bool(target and target!=self.status['release_commit'])
            trigger_fetch=(STATE/'trigger-fetch').is_file()
            if trigger_fetch and not self.release_running:
                self.status['release_trigger_consumed_at_ms']=int(time.time()*1000)
                try:(STATE/'trigger-fetch').unlink(missing_ok=True)
                except OSError:pass
            if (trigger_fetch or now>=self.last_release_check) and not self.release_running:
                self.last_release_check=now+5
                # Adaptive fetch interval: fast when an update is pending,
                # slower when idle or stuck to reduce network I/O on the
                # production trading host.
                adaptive_interval=(10 if self.status.get('release_update_pending')
                                   else 60 if self.status.get('release_stale')
                                   else self.release_poll_seconds)
                should_fetch=trigger_fetch or (self.auto_fetch and now-self.last_fetch>=adaptive_interval)
                if should_fetch:self.last_fetch=now
                self.release_running=True
                threading.Thread(target=self.refresh_committed_release,
                                 args=(should_fetch,),daemon=True).start()
            if getattr(self.args,'dev',False) and self.children.get('dev') and self.children['dev'].poll() is not None and now>=self.last_dev_retry:
                self.status['dev_error']='VITE_PROCESS_EXITED_CHECK_DEV_LOG'
                self.last_dev_retry=now+45
                self.start_dev()
            # Auto-heal URL consistency: restart dev alias if it serves a
            # different revision than the gateway, and rotate the tunnel when
            # Cloudflare serves stale content after a release promotion.
            if not self.release_running and not self.status.get('release_stale'):
                expected=self.publisher.current()
                if expected and getattr(self.args,'dev',False) and self.status.get('dev_url'):
                    dev_rev=_served_frontend_revision(self.status['dev_url'])
                    if dev_rev and dev_rev!=expected and now>=self.last_dev_retry:
                        self.last_dev_retry=now+30
                        self.start_dev()
                if expected and self.status.get('public_ready',{}).get('cloudflare'):
                    cloud_url=(self.status.get('urls') or {}).get('cloudflare','')
                    if cloud_url:
                        cloud_rev=_served_frontend_revision(cloud_url,timeout=2.5)
                        local_rev=_served_frontend_revision(self.status.get('local_url',''))
                        if cloud_rev and local_rev and cloud_rev!=local_rev and not self.status.get('external_tunnel'):
                            print(f'Cloudflare serving {cloud_rev[:12]}, gateway has {local_rev[:12]}; rotating tunnel.',flush=True)
                            self.launch_tunnel()
            cf=self.children.get('cloudflare')
            if self.args.provider!='local' and (self.rotate or (cf and cf.poll() is not None)):
                if not self.rotate and cf and cf.poll() is not None and self.args.hostname and not clean_env().get('STERLING_CLOUDFLARE_TUNNEL_TOKEN'):
                    if self.status.get('public_ready',{}).get('cloudflare') or probe_public_endpoint(self.args.hostname)[0]:
                        self.stop_child('cloudflare')
                        self.status['external_tunnel']=True
                        cf=None
                if self.rotate or cf:
                    self.rotate=False
                    if now>=retry_at:self.launch_tunnel();retry_at=now+15
            if self.args.provider=='local':
                # Local mode: no tunnels to probe. Keep web and dev alive.
                self.status['children']={name:proc.pid for name,proc in self.children.items()}
                save_state(self.status)
                time.sleep(1)
                continue
            discovered=False
            while not self.urls.empty():
                pid,url=self.urls.get()
                cf_child=self.children.get('cloudflare')
                if cf_child and pid==cf_child.pid:
                    discovered|=(self.status.get('app_url')!=url)
                    self.status['app_url']=url
                    self.status['cloudflare_url']=url
            if discovered:
                # Discovery is useful even while HTTPS/DNS checks are pending.
                self.status['children']={name:proc.pid for name,proc in self.children.items()}
                save_state(self.status)
                # The first probe often ran before the tunnel printed its
                # hostname. Verify immediately instead of waiting 15 seconds.
                next_probe=now
            if now>=next_probe:
                next_probe=now+15
                primary=self.status.get('app_url','')
                primary_ready,primary_error=probe_public_endpoint(primary) if primary else (False,'')
                self.status['public_errors']={'cloudflare':primary_error}
                self.status['public_ready']={'cloudflare':primary_ready}
                self.status['urls']={'cloudflare':primary} if primary_ready else {}
                # Persist verified RELEASE identities, not merely a remembered
                # successful health probe. The admin Release Control reads this
                # without executing Git or invoking a service restart.
                self.status['cloudflare_release_commit']=(
                    _served_frontend_revision(primary, timeout=2.5) if primary_ready else '')
                self.status['local_release_commit']=(
                    _served_frontend_revision(self.status.get('local_url',''), timeout=1.5)
                    if self.children.get('web') and self.children['web'].poll() is None else '')
                self.status['release_identity_checked_at_ms']=int(time.time()*1000)
                # Surface freshly verified endpoints to ./sterling.sh up NOW,
                # before the optional Telegram-menu publication can block.
                self.status['children']={name:proc.pid for name,proc in self.children.items()}
                save_state(self.status)
                self.status['phase']=public_phase(self.status['public_ready'])
                if primary_ready:
                    self.failures=0
                    self.status['last_verified_at']=time.time()
                    chosen=verified_origin(self.status)
                    signature=(chosen,'')
                    if (signature!=self.last_public_signature or
                            (not self.status.get('telegram_menu_updated') and now-self.last_publish>60)):
                        self.publish()
                else:
                    # Do not rotate on backend failure. Only replace an
                    # unavailable public transport after repeated probes.
                    self.failures=(self.failures+1
                        if primary and tunnel_unavailable(primary,self.args.port) else 0)
                    if should_rotate_failed_tunnel(self.args.hostname,self.failures,self.status.get('tunnel_started_at',time.time()),time.time()):
                        self.launch_tunnel()
            if not self.status['app_url'] and self.status.get('tunnel_started_at') and time.time()-self.status['tunnel_started_at']>120:
                self.launch_tunnel()
            if (self.args.rotate_hours and
                    time.time()-self.status['tunnel_started_at']>=self.args.rotate_hours*3600):
                self.rotate=True
            self.poll_deployment_notification(now)
            self.status['children']={name:proc.pid for name,proc in self.children.items()}
            save_state(self.status)
            time.sleep(1)
        self.stop_child('dev')
        self.stop_child('cloudflare')
        self.stop_child('web')
        self.status.update(phase='stopped',public_ready={},urls={})
        save_state(self.status)


    def start_backend(self):
        self.next_backend_restart=time.monotonic()+30
        if externally_supervised_backend():
            self.status['backend_error']='EXTERNAL_SUPERVISOR_RECOVERY_PENDING'
            return
        self.status.pop('backend_error',None)
        log=(STATE/'backend.log').open('a');self.logs.append(log);os.chmod(STATE/'backend.log',0o600)
        self.children['backend']=subprocess.Popen([str(self.python),'-m','uvicorn','main:app','--host','127.0.0.1','--port','8000','--workers','1','--timeout-graceful-shutdown','20','--no-access-log'],cwd=ROOT/'backend',env=clean_env(),stdout=log,stderr=log,start_new_session=True)
        self.backend_owned=True

    def start_web(self):
        self.stop_child('web')
        # A crashed prior manager can leave behind the standalone Node
        # gateway. Reclaim it only when ss+proc prove exact same script,
        # checkout and user; never kill an unidentified port owner.
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',self.args.port))==0:
                old=_reclaim_gateway(self.args.port)
                self.status['gateway_reclaimed_pid']=old
        env={**clean_env(),'STERLING_WEB_PORT':str(self.args.port),
             'STERLING_STATIC_ROOT':str(self.publisher.pointer)}
        log=(STATE/'web.log').open('a');self.logs.append(log)
        child=subprocess.Popen(['node',str(ROOT/'scripts/serve_frontend.mjs')],
                               cwd=ROOT,env=env,stdout=log,stderr=log,start_new_session=True)
        self.children['web']=child
        try:
            _verify_gateway_child(child,self.args.port)
            self.status['web_ready_pid']=child.pid
            self.status.pop('web_error',None)
        except Exception as exc:
            self.status['web_error']=type(exc).__name__
            self.stop_child('web')
            raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['up','start','run','status','urls','rotate','stop','promote-ui'],nargs='?',default='start')
    parser.add_argument('--all',action='store_true',
        help='One-command local app + Cloudflare + release-identical dev URL')
    parser.add_argument('--port',type=int,default=5180);parser.add_argument('--skip-build',action='store_true')
    parser.add_argument('--provider',choices=['cloudflare','local'],default=None)
    parser.add_argument('--local',action='store_true',help='Local-only mode: no tunnels, just backend + gateway + dev')
    parser.add_argument('--hostname',default='')
    parser.add_argument('--dev',action='store_true')
    parser.add_argument('--dev-hmr',action='store_true',
                        help='Opt in to isolated Vite hot reload rather than unified release')
    parser.add_argument('--dev-port',type=int,default=5174)
    parser.add_argument('--rotate-hours',type=float,default=0)
    args=parser.parse_args()
    if not 1024 <= args.port <= 65535 or args.rotate_hours < 0:parser.error('Use a port from 1024–65535 and a non-negative rotation interval')
    STATE.mkdir(parents=True,exist_ok=True);os.chmod(STATE,0o700)
    if args.hostname:
        parsed=urlsplit(args.hostname)
        if parsed.scheme!='https' or not parsed.hostname or parsed.path not in {'','/'} or parsed.query or parsed.fragment or parsed.username:parser.error('--hostname must be an HTTPS origin')
    for line in (ROOT/'backend/.env').read_text().splitlines() if (ROOT/'backend/.env').exists() else []:
        key,sep,value=line.strip().partition('=')
        # Enrollment in backend/.env is authoritative for STATIC frontend publication.
        # A stale service-level dev ref must not defeat the operator's enrollment.
        if sep and key.startswith('STERLING_') and (
                key not in os.environ or key in {'STERLING_PUBLISH_REF','STERLING_PUBLISH_FETCH'}):
            os.environ[key]=value.strip().strip(chr(34)+chr(39))
    if args.command=='up':
        args.all=True
    if getattr(args,'local',False):
        args.provider='local'
        args.dev=True
    elif args.all:
        args.provider='cloudflare'
    else:
        configured=args.provider or os.environ.get('STERLING_TUNNEL_PROVIDER','cloudflare')
        args.provider='local' if configured=='local' else 'cloudflare'
    args.hostname=args.hostname or os.environ.get('STERLING_CLOUDFLARE_HOSTNAME','')
    args.dev_hmr=args.dev_hmr or os.environ.get('STERLING_DEV_HOT_RELOAD','').lower() in {'1','true','yes','on'}
    args.dev=args.all or args.dev or args.dev_hmr or os.environ.get('STERLING_DEV_FRONTEND','').lower() in {'1','true','yes','on'}
    try:
        args.hostname=safe_hostname(args.hostname,'Primary')
    except ValueError as error:
        parser.error(str(error))
    if args.provider=='local':
        args.hostname=''
    if args.dev and (args.dev_port in {5173,8000,args.port} or not 1024<=args.dev_port<=65535):
        parser.error('Development port conflicts with gateway, backend or legacy Kite callback port')
    state=read_state();running=alive(state.get('manager_pid')) and state.get('phase')!='stopped'
    if args.command=='promote-ui':
        # Operator-only, frontend-only recovery. No manager/backend stop/start
        # and no concurrent use of the manager's npm staging directory.
        # Refuse if the immutable release is not already fully built.
        publisher=CommittedFrontend('origin/main')
        sha=publisher.resolve_commit()
        previous=publisher.current()
        candidate=publisher.releases/sha
        if candidate.is_symlink() or not candidate.is_dir():
            raise RuntimeError('Target committed UI is not already staged; publication unchanged')
        publisher.validate_built_release(candidate,sha)
        if previous:
            # This one-shot recovery never honors an operator skew override.
            backend=backend_runtime_sha()
            skew=backend_ui_skew(sha,backend)
            print(f'Prebuilt UI compatibility: target={sha[:12]} '
                  f'backend={backend[:12] if backend else "UNKNOWN"} '
                  f'ancestry={skew}',flush=True)
            if skew!='ok' and not (skew=='backend_older' and frontend_only_release_compatible(sha,backend)):
                raise BackendSkewBlocked('backend compatibility '+skew)
        revision,promoted=publisher.publish()
        local=_served_frontend_revision(f'http://127.0.0.1:{args.port}',timeout=5)
        public=(state.get('urls') or {}).get('cloudflare','')
        remote=_served_frontend_revision(public,timeout=5) if public else ''
        print(json.dumps({
            'target_sha':sha,'published_sha':revision,'promoted':promoted,
            'backend_restarted':False,'frontend_only':True,
            'local_sha':local,'local_verified':local==sha,
            'cloudflare_sha':remote or None,'cloudflare_verified':bool(remote==sha),
        },indent=2))
        return
    if args.command=='status':
        print(json.dumps(live_presentation_status(state,running),indent=2))
        return
    if args.command=='urls':
        live=live_presentation_status(state,running)
        print(json.dumps({
            'manager_running':live['manager_running'],
            'gateway_running':live['gateway_running'],
            'backend_listening':live['backend_listening'],
            'backend_ready':live['backend_ready'],
            'local':live.get('local_url','http://127.0.0.1:5180'),
            'dev':live.get('dev_url',''),
            'cloudflare':(live.get('urls') or {}).get('cloudflare',''),
            'verified':live['public_ready'],
            'primary_telegram_desk':live['mini_app_url'],
            'kite_callback_guidance':live['callback_url'],
            'release_ref':live.get('release_ref',''),
            'release_commit':live.get('release_commit',''),
            'release_stale':live.get('release_stale',False),
            'release_error':live.get('release_error',''),
            'release_failure_reason':live.get('release_failure_reason',''),
            'release_target_commit':live.get('release_target_commit',''),
            'release_update_pending':live.get('release_update_pending',False),
            'dev_mode':live.get('dev_mode','unknown'),
            'local_release_commit':live.get('local_release_commit',''),
            'dev_release_commit':live.get('dev_release_commit',''),
            'cloudflare_release_commit':live.get('cloudflare_release_commit',''),
            'url_consistency':live.get('url_consistency','unverified'),
            'urls_consistent':live.get('urls_consistent',False),
            'dev_error':live.get('dev_error',''),
        },indent=2))
        return
    if args.command in {'stop','rotate'}:
        if not running:raise RuntimeError('Sterling stack manager is not running')
        os.kill(state['manager_pid'],signal.SIGTERM if args.command=='stop' else signal.SIGUSR1);print('Request accepted');return
    if args.command=='up' and running:
        # Re-running the one-command launcher is idempotent ONLY when the
        # manager actually loaded the desired frontend publisher settings.
        # A verified old gateway can otherwise keep serving refs/heads/dev
        # forever after the operator enrolled origin/main in backend/.env.
        expected_mode='local' if args.provider=='local' else ('named' if args.hostname else 'quick')
        # A missing release_ref/auto_fetch field is not an idempotent match.
        # Earlier supervisors may have published a local dev branch.
        release_matches=publisher_config_loaded(state)
        current=(state.get('manager_protocol',0)>=5 and
                 state.get('dev_mode')==('hot_reload' if getattr(args,'dev_hmr',False) else 'published_alias') and
                 state.get('mode')==expected_mode and
                 state.get('dev_url')==f'http://127.0.0.1:{args.dev_port}' and
                 state.get('web_port')==args.port and release_matches)
        if current and state.get('phase')!='stopped':
            # An adopted backend may disappear after launcher startup. The old
            # idempotent path kept reusing a manager that could no longer
            # serve /auth/me, even when an operator explicitly requested 'up'.
            # Recover the presentation manager only if loopback 8000 is vacant;
            # a slow but still-bound trading process must never be replaced.
            backend_missing=(state.get('phase')!='starting'
                             and not _backend_listener_present())
            if not backend_missing and (state.get('phase') not in {'ready','degraded'}
                                        or _managed_web_owns_port(state)):
                state=wait_for_up_status(state['manager_pid'],
                    seconds=os.environ.get('STERLING_UP_WAIT_SECONDS','60'),
                    notify=print_up_progress)
                print_up_dashboard(state,reused=True,
                                   gateway_ready=_managed_web_owns_port(state))
                return
            if backend_missing:
                print('Backend API not listening on 8000; recovering presentation '
                      'manager without stopping an existing trading backend.')
        # If a replacement requires a disk-consuming bootstrap, preflight
        # BEFORE stopping the old UI/tunnel. A nearly-full trading host should
        # retain its currently running presentation manager, not lose it to
        # an npm/pip installer that can never finish safely.
        if (not (ROOT/'backend/.venv/bin/python').exists() or
                not (ROOT/'frontend/node_modules').is_dir()):
            require_release_headroom()
        # An old-version or unhealthy manager is stopped *gracefully*.
        # The manager's shutdown leaves the broker process alone. There
        # can never be a second concurrent 8000 trading engine.
        print('Replacing old/unhealthy Sterling presentation manager; keeping broker backend.')
        _stop_old_managed_presentation(state['manager_pid'])
    inherited=os.environ.get('STERLING_STACK_LOCK_FD')
    lock=os.fdopen(int(inherited),'a') if inherited else (STATE/'manager.lock').open('a')
    if not inherited:
        if not acquire_manager_lock(lock,foreground=args.command=='run'):
            print('Sterling is already running. Use ./sterling.sh status');return
    if args.command in {'start','up'}:
        forwarded=[arg for arg in sys.argv[1:] if arg not in {'start','up'}]
        if args.command=='up' and not getattr(args,'local',False):
            forwarded.append('--all')
        log=(STATE/'manager.log').open('a');os.chmod(STATE/'manager.log',0o600)
        # Child inherits the singleton lock; no second launcher can race startup.
        manager=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'run',*forwarded],cwd=ROOT,env={**clean_env(),'STERLING_STACK_LOCK_FD':str(lock.fileno())},stdout=log,stderr=log,start_new_session=True,pass_fds=(lock.fileno(),))
        # The manager continues asynchronously; wait briefly for *verified*
        # URLs so the first dashboard is useful instead of stale startup data.
        updated=(wait_for_up_status(manager.pid,
                  seconds=os.environ.get('STERLING_UP_WAIT_SECONDS','60'),
                    notify=print_up_progress)
                 if args.command=='up' else {})
        if updated.get('manager_pid')!=manager.pid:
            updated={'phase':'starting','local_url':f'http://127.0.0.1:{args.port}',
                     'dev_url':f'http://127.0.0.1:{args.dev_port}',
                     'public_ready':{},'urls':{}}
        print_up_dashboard(updated,reused=False,
                           gateway_ready=_managed_web_owns_port(updated))
        return
    stack=Stack(args)
    signal.signal(signal.SIGTERM,lambda *_:setattr(stack,'stopping',True));signal.signal(signal.SIGINT,lambda *_:setattr(stack,'stopping',True));signal.signal(signal.SIGUSR1,lambda *_:setattr(stack,'rotate',True))
    save_state(stack.status)
    try:stack.run()
    finally:
        # Keep broker backend alive for exit, protection and reconciliation.
        # Stop only the locally-managed presentation/tunnel processes.
        for child in ('dev','cloudflare','web'):
            stack.stop_child(child)
        stack.status.update(phase='stopped',public_ready={},urls={})
        save_state(stack.status)


def record_launch_failure(error, log_path=None):
    """Write the reason a launch failed to the operator-only manager log.

    stderr reaches journald and stays code-only. Without this, a crash loop
    such as a second manager hitting EADDRINUSE on the gateway port printed
    only "RuntimeError" thirteen times. URLs are redacted: they can carry
    tunnel hostnames or tokens.
    """
    reason=re.sub(r'https?://\S+','<url>',str(error))[:300]
    path=Path(log_path) if log_path else STATE/'manager.log'
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('a') as log:
            log.write(f'Launch failure detail: {error_code(error)}: {reason}\n')
        os.chmod(path,0o600)
    except OSError:
        pass


if __name__=='__main__':
    try:main()
    except Exception as error:
        record_launch_failure(error)
        print(f'Sterling launch failed: {error_code(error)}. See .runtime/stack/manager.log.',file=sys.stderr);sys.exit(1)
