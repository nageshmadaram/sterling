#!/usr/bin/env python3
"""Read-only public vs loopback access probes; never change Sterling runtime state.

Run on the Sterling host: python3 scripts/diagnose_public_routes.py
No credentials, response bodies, raw tunnel lines or process argv are displayed.
A diagnostic failure is evidence, not permission to restart or rotate a tunnel.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = 'https://www.sterlinghq.me'
LOCAL = 'http://127.0.0.1:5180'
ROUTES = (
    ('public /', PUBLIC + '/', 'login'),
    ('public /login', PUBLIC + '/login', 'login'),
    ('public /tma', PUBLIC + '/tma', 'login'),
    ('public /health', PUBLIC + '/health', 'health'),
    ('public protected API', PUBLIC + '/api/v1/tma/data', 'private'),
    ('public signed liveness', PUBLIC + '/__sterling_web_health', 'liveness'),
    ('local /health', LOCAL + '/health', 'health'),
    ('local /tma', LOCAL + '/tma', 'login'),
    ('local signed liveness', LOCAL + '/__sterling_web_health', 'liveness'),
)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise OSError('Diagnostic helper unavailable')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _safe_header(headers, name: str) -> str:
    value = headers.get(name, '-') if headers else '-'
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9-]{1,100}', value) else '-'


def _evaluate_contract(kind: str, status: int, data: bytes) -> str:
    if kind == 'private':
        return 'PASS' if status == 401 else 'FAIL'
    if status != 200:
        return 'FAIL'
    if kind == 'login':
        return 'PASS' if (b'id="password-form"' in data and b'id="root"' not in data
                          and b'/assets/' not in data) else 'FAIL'
    try:
        body = json.loads(data)
    except (ValueError, TypeError, UnicodeDecodeError):
        return 'FAIL'
    if not isinstance(body, dict):
        return 'FAIL'
    if kind == 'health':
        return 'PASS' if body == {'status': 'ok'} else 'FAIL'
    if kind == 'liveness':
        return 'PASS' if body.get('ready') is True and body.get('service') == 'sterling-web' else 'FAIL'
    return 'FAIL'


def probe(item, opener=OPENER, probe_header_fn=None):
    label, url, kind = item
    headers = {'User-Agent': 'Sterling-Launcher/1', 'x-sterling-launcher': '1'}
    signed = False
    if probe_header_fn:
        try:
            extra = probe_header_fn(url)
            if extra:
                headers.update(extra)
                signed = True
        except (OSError, ValueError):
            pass  # Signed liveness will fail closed if the local secret is absent.
    request = urllib.request.Request(url, headers=headers)
    started = time.monotonic()
    try:
        with opener.open(request, timeout=8) as response:
            status = response.status
            data = response.read(250_000)
            response_headers = response.headers
    except urllib.error.HTTPError as exc:
        status, data, response_headers = exc.code, b'', exc.headers
    except Exception as exc:
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        number = getattr(cause, 'errno', None)
        description = type(cause).__name__ + (f'(errno={number})' if isinstance(number, int) else '')
        return {'label': label, 'status': description, 'contract': 'UNKNOWN',
                'seconds': round(time.monotonic()-started, 2), 'ray': '-', 'mitigated': '-', 'signed': signed}
    return {'label': label, 'status': f'HTTP {status}',
            'contract': _evaluate_contract(kind, status, data),
            'seconds': round(time.monotonic()-started, 2),
            'ray': _safe_header(response_headers, 'CF-Ray'),
            'mitigated': _safe_header(response_headers, 'CF-Mitigated'),
            'signed': signed}


def _sanitized_tunnel_summary():
    log = ROOT / '.runtime/stack/cloudflare.log'
    if not log.exists():
        print('Supervisor tunnel log: absent')
        return
    try:
        with log.open('rb') as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - 65536))
            lines = stream.read(65536).decode('utf-8', 'replace').splitlines()
        if size > 65536:
            lines = lines[1:]
        stack = _module(ROOT / 'scripts/sterling_stack.py', 'sterling_route_diagnostic_stack')
        counts = Counter(filter(None, (stack.cloudflared_diagnostic_event(s) for s in lines[-100:])))
        if counts:
            for label, count in sorted(counts.items()):
                print(f'  {label}: {count} (last 100 available lines)')
        else:
            print('No categorized tunnel events in last 100 available lines')
    except (OSError, ValueError):
        print('Supervisor tunnel log: unavailable')


def _process_identities():
    try:
        result = subprocess.run(['ps', '-eo', 'pid=,ppid=,comm='], capture_output=True,
                                text=True, check=True, timeout=4)
        candidates = []
        for line in result.stdout.splitlines():
            fields = line.split(maxsplit=2)
            if len(fields) == 3 and fields[2] in ('cloudflared', 'node', 'nodejs'):
                candidates.append(' '.join(fields))
        for row in candidates[:30]:
            print('  PID PPID COMM:', row)
        if not candidates:
            print('  No cloudflared/node process identities found')
    except (OSError, ValueError, subprocess.SubprocessError):
        print('  Process identities unavailable')


def main():
    try:
        signer = _module(ROOT / 'scripts/release_probe.py', 'sterling_route_diagnostic_signer').probe_headers
    except (OSError, ValueError, AttributeError):
        signer = None
    print("Probe UTC:", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    for round_number in (1, 2):
        print(f'\n=== READ-ONLY ROUTE PROBES: ROUND {round_number} ===')
        with ThreadPoolExecutor(max_workers=5) as pool:
            rows = list(pool.map(lambda item: probe(item, probe_header_fn=signer), ROUTES))
        for entry in rows:
            print(f"{entry['label']:24} {entry['status']:33} contract={entry['contract']:7} "
                  f"{entry['seconds']:5.2f}s ray={entry['ray']} "
                  f"mitigated={entry['mitigated']} signed={entry['signed']}")
        if round_number == 1:
            time.sleep(5)
    print('\n=== SANITIZED TUNNEL EVENT COUNTS ===')
    _sanitized_tunnel_summary()
    print('\n=== PROCESS IDENTITIES (NO COMMAND-LINE ARGUMENTS) ===')
    _process_identities()
    disk = shutil.disk_usage('/')
    print(f"\nRoot disk: {100*(disk.used/disk.total):.1f}% used; {disk.free/(1024**3):.1f} GiB free")
    print('Diagnostic only; no restarts, rotations, deployment, broker requests or writes.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
