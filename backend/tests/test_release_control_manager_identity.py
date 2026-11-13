"""Release Control must recognize exactly the same owned manager kinds as CLI."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.api.v1.endpoints import deploy_webhook, release_control

PIN = 'a' * 40


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / 'Sterling'
    (root / 'scripts').mkdir(parents=True)
    state = root / '.runtime' / 'stack'
    state.mkdir(parents=True)
    monkeypatch.setattr(deploy_webhook, 'STATE', state)
    return root


def spawn(root: Path, filename: str, *, directory='scripts', cwd=None):
    path = root / directory
    path.mkdir(parents=True, exist_ok=True)
    script = path / filename
    script.write_text("import time\ntime.sleep(30)\n")
    proc = subprocess.Popen(
        [sys.executable, str(script), 'run', '--skip-build'],
        cwd=cwd or root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return proc


def end(proc):
    if proc.poll() is None:
        proc.terminate()
    proc.wait(timeout=5)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux /proc identity')
@pytest.mark.parametrize('filename', ['sterling_stack.py',
                                      f'.sterling-web-{PIN}.py',
                                      f'.sterling-web-{"b"*64}.py'])
def test_owned_canonical_and_pinned_processes_pass(checkout, filename):
    proc = spawn(checkout, filename)
    try:
        assert release_control._verified_manager({'manager_pid': proc.pid})
    finally:
        end(proc)
    assert not release_control._verified_manager({'manager_pid': proc.pid})


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux /proc identity')
@pytest.mark.parametrize('filename,directory', [
    ('.sterling-web-not-hex.py', 'scripts'),
    ('.sterling-web-1234.py', 'scripts'),
    (f'.sterling-web-{PIN}.py', 'elsewhere'),
    ('sterling_stack.py', 'elsewhere'),
])
def test_invalid_or_wrong_checkout_manager_is_rejected(checkout, filename, directory):
    proc = spawn(checkout, filename, directory=directory)
    try:
        assert not release_control._verified_manager({'manager_pid': proc.pid})
    finally:
        end(proc)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux /proc identity')
def test_wrong_cwd_is_rejected(checkout, tmp_path):
    proc = spawn(checkout, f'.sterling-web-{PIN}.py', cwd=tmp_path)
    try:
        assert not release_control._verified_manager({'manager_pid': proc.pid})
    finally:
        end(proc)


@pytest.mark.skipif(sys.platform != 'linux', reason='Linux /proc identity')
def test_symlink_script_rejected(checkout):
    target = checkout / 'scripts' / 'real.py'
    target.write_text("import time\ntime.sleep(30)\n")
    alias = checkout / 'scripts' / f'.sterling-web-{PIN}.py'
    alias.symlink_to(target)
    proc = subprocess.Popen([sys.executable, str(alias), 'run'],
                            cwd=checkout, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        assert not release_control._verified_manager({'manager_pid': proc.pid})
    finally:
        end(proc)


@pytest.mark.parametrize('value', [None, '', 0, -1, 1, 1.0, '123', 2**31-1])
def test_untrusted_manager_pid_refused(checkout, value):
    assert not release_control._verified_manager({'manager_pid': value})
