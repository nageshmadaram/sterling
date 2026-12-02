"""Release proof is scoped, short lived, and unavailable to anonymous clients."""
import hashlib
import hmac
import os
from pathlib import Path
import re
import stat
import time
from urllib.parse import urlsplit
import pytest

from scripts import release_probe


def test_release_probe_hmac_matches_exact_uri_and_no_other_endpoints(tmp_path, monkeypatch):
    key = tmp_path/'private.key'
    key.write_text('e'*64+'\n')
    key.chmod(0o600)
    monkeypatch.setattr(release_probe, 'KEY', key)
    url='https://www.sterlinghq.me/__sterling_web_health'
    header=release_probe.probe_headers(url)
    assert header['User-Agent'] == 'Sterling-Launcher/1'
    assert header['x-sterling-launcher'] == '1'
    signature=header['X-Sterling-Release-Probe']
    stamp, digest = signature.split('.')
    assert abs(time.time()-int(stamp)) < 3
    assert hmac.compare_digest(digest, hmac.new(bytes.fromhex('e'*64),
        f'{stamp}\nGET\n/__sterling_web_health'.encode(),hashlib.sha256).hexdigest())
    assert re.fullmatch(r'\d{10}\.[a-f0-9]{64}', signature)
    assert release_probe.probe_headers('https://www.sterlinghq.me/administration') == {}
    assert release_probe.probe_headers('https://www.sterlinghq.me/api/v1/kite/orders') == {}
    assert release_probe.probe_headers('https://www.sterlinghq.me/sterling-changelog.json') == {}


def test_release_probe_rejects_untrusted_or_missing_key(tmp_path,monkeypatch):
    key = tmp_path/'private.key'
    monkeypatch.setattr(release_probe,'KEY',key)
    url='https://www.sterlinghq.me/sterling-build.json'
    with pytest.raises(OSError):release_probe.probe_headers(url)
    key.write_text('a'*64)
    key.chmod(0o644)
    with pytest.raises(ValueError,match='Unsafe'):release_probe.probe_headers(url)
    key.chmod(0o600)
    assert 'X-Sterling-Release-Probe' in release_probe.probe_headers(url)
    key.unlink()
    target=tmp_path/'other.key';target.write_text('b'*64);target.chmod(0o600)
    key.symlink_to(target)
    with pytest.raises(OSError):release_probe.probe_headers(url)
