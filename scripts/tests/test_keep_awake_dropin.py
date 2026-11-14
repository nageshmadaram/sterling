import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from keep_awake_dropin import AlreadyMigrated, NotRecognised, rewrite  # noqa: E402

HOST_DROPIN = textwrap.dedent('''\
    [Service]
    ExecStart=
    ExecStart=/usr/bin/systemd-inhibit --what=sleep:idle:handle-lid-switch --who=sterling "--why=market-hours trading" --mode=block /home/u/Sterling/backend/sterling_supervisor.sh
    ''')


def test_backend_command_is_kept_exactly_and_inhibitor_removed():
    out = rewrite(HOST_DROPIN)
    exec_lines = [l for l in out.splitlines() if l.startswith('ExecStart=')]
    assert exec_lines == ['ExecStart=', 'ExecStart=/home/u/Sterling/backend/sterling_supervisor.sh']
    assert 'systemd-inhibit' not in '\n'.join(exec_lines)
    assert 'Wants=sterling-keep-awake.service' in out


def test_reset_line_is_added_when_missing_and_other_settings_survive():
    text = '[Service]\nEnvironment=A=1\nExecStart=/usr/bin/systemd-inhibit --what sleep --mode=block /x/run.sh --flag "two words"\n'
    out = rewrite(text)
    lines = out.splitlines()
    assert 'Environment=A=1' in lines
    i = lines.index('ExecStart=')
    assert lines[i + 1] == "ExecStart=/x/run.sh --flag 'two words'"


def test_second_run_is_a_no_op():
    with pytest.raises(AlreadyMigrated):
        rewrite(rewrite(HOST_DROPIN))


@pytest.mark.parametrize('text', [
    '[Service]\nExecStart=/x/run.sh\n',
    '[Service]\nExecStart=/usr/bin/systemd-inhibit --what=sleep --mode=block\n',
    '[Service]\nExecStart=/usr/bin/systemd-inhibit --list-only /x/run.sh\n',
])
def test_unrecognised_drop_ins_are_refused_not_guessed(text):
    with pytest.raises(NotRecognised):
        rewrite(text)


def _run_keep_awake(tmp_path, refuse_full):
    """Run the keep-awake loop against a fake systemd-inhibit and record calls."""
    calls = tmp_path / 'calls'
    fake = tmp_path / 'systemd-inhibit'
    fake.write_text(textwrap.dedent(f'''\
        #!/usr/bin/env bash
        echo "$*" >> {calls}
        case "$1" in
          --what=sleep:idle:handle-lid-switch) [ -e {tmp_path}/allow ] && exit 0 || exit 1 ;;
          *) touch {tmp_path}/allow; exit 0 ;;
        esac
        '''))
    fake.chmod(0o755)
    if not refuse_full:
        (tmp_path / 'allow').touch()
    env = dict(os.environ, STERLING_INHIBIT_BIN=str(fake), STERLING_INHIBIT_RETRY_SECONDS='0')
    proc = subprocess.run(['bash', str(ROOT / 'scripts/sterling_keep_awake.sh')],
                          env=env, capture_output=True, text=True, timeout=20)
    return proc, calls.read_text().splitlines()


def test_keep_awake_holds_full_lock_when_allowed(tmp_path):
    proc, calls = _run_keep_awake(tmp_path, refuse_full=False)
    assert proc.returncode == 0
    assert len(calls) == 1 and calls[0].startswith('--what=sleep:idle:handle-lid-switch')


def test_keep_awake_holds_sleep_lock_and_retries_when_lid_lock_refused(tmp_path):
    proc, calls = _run_keep_awake(tmp_path, refuse_full=True)
    assert proc.returncode == 0
    assert [c.split()[0] for c in calls] == [
        '--what=sleep:idle:handle-lid-switch', '--what=sleep:idle', '--what=sleep:idle:handle-lid-switch']
    assert 'refused' in proc.stdout


def test_keep_awake_unit_never_gates_the_backend():
    unit = (ROOT / 'deploy/systemd/sterling-keep-awake.service').read_text()
    backend = (ROOT / 'deploy/systemd/sterling-backend.service').read_text()
    assert 'WantedBy=sterling-backend.service' in unit and 'StartLimitIntervalSec=0' in unit
    assert 'Requires=sterling-keep-awake' not in backend and 'systemd-inhibit' not in backend.split('[Service]')[1]
