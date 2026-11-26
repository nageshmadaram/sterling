"""The familiar launcher must not create a second manager beside user services."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.fixture
def launcher(tmp_path):
    root = tmp_path / "Sterling with spaces"
    root.mkdir()
    shutil.copy2(Path(__file__).parents[2] / "sterling.sh", root / "sterling.sh")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    control = binaries / "systemctl"
    control.write_text(f"#!{sys.executable}\n" + '''import json,os,sys
from pathlib import Path
args=sys.argv[1:]
if 'show' in args:
    if os.environ.get('BUS_DOWN'):sys.exit(1)
    unit=next(x for x in args if x.endswith('.service'))
    if '--property=LoadState' in args:
        print('not-found' if os.environ.get('NO_UNITS') or
              (os.environ.get('PARTIAL') and unit=='sterling-web.service') else 'loaded')
    else:
        root=os.environ.get('OTHER_ROOT',os.environ['TEST_ROOT'])
        print(root+('/backend' if unit=='sterling-backend.service' else ''))
elif 'start' in args:
    Path(os.environ['SERVICE_CALL']).write_text(json.dumps(args))
    sys.exit(int(os.environ.get('START_EXIT','0')))
else:sys.exit(99)
''')
    control.chmod(0o755)
    python = root / "backend/.venv/bin/python"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$LEGACY_CALL"\n')
    python.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "PATH": str(binaries) + os.pathsep + os.environ['PATH'],
           "HOME": str(home), "XDG_CONFIG_HOME": str(home / '.config'),
           "TEST_ROOT": str(root), "SERVICE_CALL": str(tmp_path / 'service-call'),
           "LEGACY_CALL": str(tmp_path / 'legacy-call')}
    # Never inherit fixture controls from the surrounding developer environment.
    for key in ['BUS_DOWN', 'NO_UNITS', 'PARTIAL', 'OTHER_ROOT', 'START_EXIT']:
        env.pop(key, None)
    return root, env


def run(launcher, *args, **changes):
    root, env = launcher
    return subprocess.run(['/bin/sh', str(root / 'sterling.sh'), *args],
                          env={**env, **changes}, capture_output=True, text=True)


def test_up_uses_matching_services_without_starting_another_manager(launcher):
    result = run(launcher, 'up')
    assert result.returncode == 0, result.stderr
    env = launcher[1]
    assert json.loads(Path(env['SERVICE_CALL']).read_text()) == [
        '--user', 'start', 'sterling-backend.service', 'sterling-web.service']
    assert not Path(env['LEGACY_CALL']).exists()


@pytest.mark.parametrize('changes', [{'OTHER_ROOT': '/another/checkout'},
                                    {'PARTIAL': '1'}, {'START_EXIT': '7'}])
def test_managed_failure_never_falls_back_to_another_manager(launcher, changes):
    result = run(launcher, 'up', **changes)
    assert result.returncode != 0
    assert not Path(launcher[1]['LEGACY_CALL']).exists()
    if 'START_EXIT' not in changes:
        assert not Path(launcher[1]['SERVICE_CALL']).exists()


def test_managed_up_does_not_silently_ignore_custom_flags(launcher):
    result = run(launcher, 'up', '--local')
    assert result.returncode != 0
    assert not Path(launcher[1]['SERVICE_CALL']).exists()
    assert not Path(launcher[1]['LEGACY_CALL']).exists()


def test_unavailable_bus_cannot_bypass_configured_service(launcher):
    configured = Path(launcher[1]['XDG_CONFIG_HOME']) / 'systemd/user/sterling-backend.service'
    configured.parent.mkdir(parents=True)
    configured.write_text('[Service]\n')
    result = run(launcher, 'up', BUS_DOWN='1')
    assert result.returncode != 0
    assert not Path(launcher[1]['LEGACY_CALL']).exists()


def test_standalone_installation_retains_legacy_up(launcher):
    result = run(launcher, 'up', '--local', NO_UNITS='1')
    assert result.returncode == 0
    assert Path(launcher[1]['LEGACY_CALL']).read_text().splitlines()[-2:] == ['up', '--local']
    assert not Path(launcher[1]['SERVICE_CALL']).exists()


def test_status_retains_existing_read_only_command(launcher):
    result = run(launcher, 'status')
    assert result.returncode == 0
    assert Path(launcher[1]['LEGACY_CALL']).read_text().splitlines()[-1] == 'status'
    assert not Path(launcher[1]['SERVICE_CALL']).exists()
