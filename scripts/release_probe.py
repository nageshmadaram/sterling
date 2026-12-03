"""Generate a time-limited proof for read-only public release identity checks.

This is never a browser credential or a trading API authorization. Fail closed
when the local secret has not been provisioned by the running gateway.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re
import stat
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
KEY = Path(os.environ.get('STERLING_RELEASE_PROBE_KEY') or
           ROOT / '.runtime/stack/release-probe.key')
PATHS = frozenset(('/__sterling_web_health', '/sterling-build.json'))


def probe_headers(url: str) -> dict[str, str]:
    pathname = urlsplit(url).path
    if pathname not in PATHS:
        return {}
    fd = os.open(KEY, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
            raise ValueError('Unsafe Sterling probe key')
        key_hex = os.read(fd, 129).decode('ascii').strip()
        if not re.fullmatch('[a-f0-9]{64}', key_hex):
            raise ValueError('Invalid Sterling probe key')
    finally:
        os.close(fd)
    timestamp = str(int(time.time()))
    digest = hmac.new(bytes.fromhex(key_hex), f'{timestamp}\nGET\n{pathname}'.encode(), hashlib.sha256).hexdigest()
    # Match the deployed supervisor's authenticated read-only probe. Generic
    # urllib fingerprints can be rejected by Cloudflare before reaching the
    # origin (observed HTTP 403 / 1010). This does not relax HMAC validation.
    return {
        'User-Agent': 'Sterling-Launcher/1',
        'x-sterling-launcher': '1',
        'X-Sterling-Release-Probe': f'{timestamp}.{digest}',
    }
