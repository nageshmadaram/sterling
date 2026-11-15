"""Real Git blobs, systemd records, process identity and web-only rollback."""
from pathlib import Path
import subprocess
import sys

import pytest
from scripts import validate_web_service_identity as identity

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = (ROOT/'scripts/deploy_login_only_compatible.sh').read_text()


def record(root, args='run --all --skip-build', manager=None):
    python = root/'backend/.venv/bin/python'
    manager = manager or root/'scripts/sterling_stack.py'
    return (f'{{ path={python} ; argv[]={python} {manager} {args} ; '
            'ignore_errors=no ; start_time=[Sun 2026-11-15 12:12:46 IST] ; '
            'stop_time=[n/a] ; pid=2893 ; code=(null) ; status=0/0 }')


@pytest.fixture
def host(tmp_path, monkeypatch):
    root = tmp_path/'Sterling'
    (root/'scripts').mkdir(parents=True)
    (root/'backend/.venv/bin').mkdir(parents=True)
    (root/'backend/.venv/bin/python').symlink_to(sys.executable)
    manager = root/'scripts/sterling_stack.py'
    manager.write_text('# reviewed manager fixture\n')
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    blob = identity.git(root, 'hash-object', '-w', str(manager))
    monkeypatch.setattr(identity, 'REVIEWED_MANAGERS', {'sterling_stack.py': blob})
    proc = tmp_path/'proc/2893'
    proc.mkdir(parents=True)
    (proc/'cmdline').write_bytes((f'{root}/backend/.venv/bin/python\0{manager}\0'
                                'run\0--all\0--skip-build\0').encode())
    (proc/'cwd').symlink_to(root)
    (proc/'exe').symlink_to(sys.executable)
    return root, tmp_path/'proc'


def test_actual_host_record_and_running_process(host):
    root, proc = host
    assert identity.validate(root, record(root), str(root), pid=2893, proc_root=proc) == 'run --all --skip-build'
    # The former guard rejects this exact valid representation.
    assert ' run --skip-build' not in record(root)


def test_original_no_all_form_remains_valid(host):
    root, _ = host
    assert identity.validate(root, record(root, 'run --skip-build'), str(root)) == 'run --skip-build'


@pytest.mark.parametrize('args', [
    'run --skip-build --all', 'run --all --skip-build --dev', 'run --all',
    'run --skip-build --hostname https://evil.example', 'up --skip-build',
    'run --all --skip-build --skip-build', 'run  --skip-build',
    'run --skip-build trailing', 'run --local --skip-build',
])
def test_unreviewed_arguments_rejected(host, args):
    root, _ = host
    with pytest.raises(ValueError):
        identity.validate(root, record(root, args), str(root))


@pytest.mark.parametrize('change', [
    lambda s: s + ' ' + s,
    lambda s: s.replace('ignore_errors=no', 'ignore_errors=yes'),
    lambda s: s.replace('path=', 'path=/usr/bin/env '),
    lambda s: s.replace('argv[]=', 'argv[]=/usr/bin/python3 '),
    lambda s: s.replace(' ; pid=2893', ' ; argv[]=extra ; pid=2893'),
    lambda s: s.replace('run --all', 'run\n--all'),
    lambda s: s.replace('run --all', 'run; --all'),
    lambda s: s.replace(' ; code=(null)', ' ; code=(null) } { command=evil'),
])
def test_wrappers_multiple_commands_and_malformed_records_rejected(host, change):
    root, _ = host
    with pytest.raises(ValueError):
        identity.validate(root, change(record(root)), str(root))


def test_wrong_checkout_manager_and_modified_blob_rejected(host):
    root, _ = host
    with pytest.raises(ValueError, match='checkout'):
        identity.validate(root, record(root), str(root/'backend'))
    for manager in [root/'scripts/unknown.py',
                    root/'other/sterling_stack.py']:
        manager.parent.mkdir(exist_ok=True)
        manager.write_text('# fixture\n')
        with pytest.raises(ValueError):
            identity.validate(root, record(root, manager=manager), str(root))
    manager = root/'scripts/sterling_stack.py'
    manager.write_text('# altered\n')
    with pytest.raises(ValueError, match='blob'):
        identity.validate(root, record(root), str(root))


def test_symlink_manager_rejected_even_when_content_matches(host):
    root, _ = host
    manager = root/'scripts/sterling_stack.py'
    manager.rename(root/'real.py')
    manager.symlink_to(root/'real.py')
    with pytest.raises(ValueError, match='path'):
        identity.validate(root, record(root), str(root))


@pytest.mark.parametrize('component', ['cmdline', 'cwd', 'exe'])
def test_running_process_must_match_loaded_unit(host, component):
    root, proc = host
    item = proc/'2893'/component
    item.unlink()
    if component == 'cmdline':
        item.write_bytes(b'python\0unreviewed.py\0')
    else:
        item.symlink_to(root/'backend')
    with pytest.raises(ValueError, match='running'):
        identity.validate(root, record(root), str(root), pid=2893, proc_root=proc)


def test_loaded_target_must_be_exact_commit_blob_and_preserve_flags(host):
    root, _ = host
    subprocess.run(['git', '-C', str(root), 'add', 'scripts'], check=True)
    subprocess.run(['git', '-C', str(root), '-c', 'user.name=Test', '-c',
                    'user.email=test@example.com', 'commit', '-qm', 'fixture'], check=True)
    target = identity.git(root, 'rev-parse', 'HEAD')
    manager = root/f'scripts/.sterling-web-{target}.py'
    manager.write_bytes((root/'scripts/sterling_stack.py').read_bytes())
    assert identity.validate(root, record(root, manager=manager), str(root), target=target,
                             expected_args='run --all --skip-build') == 'run --all --skip-build'
    with pytest.raises(ValueError, match='arguments'):
        identity.validate(root, record(root, manager=manager), str(root), target=target,
                          expected_args='run --skip-build')
    manager.write_text('# corrupt\n')
    with pytest.raises(ValueError, match='blob'):
        identity.validate(root, record(root, manager=manager), str(root), target=target)


@pytest.mark.parametrize('protected,own_pointer', [(0, True), (0, False), (1, True)])
def test_rollback_restores_only_own_changes_and_keeps_verified_boundary(tmp_path, protected, own_pointer):
    root = tmp_path
    (root/'scripts').mkdir()
    (root/'backend').mkdir()
    (root/'.runtime/stack').mkdir(parents=True)
    rollback = root/'rollback'
    rollback.mkdir()
    (root/'backend/.env').write_text('new enrollment')
    (rollback/'env').write_text('old enrollment')
    (root/'scripts/serve_frontend.mjs').write_text('new gateway')
    (rollback/'serve_frontend.mjs').write_text('old gateway')
    drop = root/'drop.conf'
    drop.write_text('new service')
    published = root/'old-release'
    target = 'a'*40
    current = root/f'.runtime/stack/releases/{target}' if own_pointer else root/'concurrent-release'
    current.mkdir(parents=True)
    published.mkdir()
    (root/'.runtime/stack/published').symlink_to(current)
    function = INSTALLER[INSTALLER.index('rollback(){'):INSTALLER.index('trap rollback EXIT')]
    prelude = f'''set -Eeuo pipefail
cd '{root}'
ROOT='{root}'
ROLLBACK='{rollback}'
DROP='{drop}'
PUBLISHED='{published}'
TARGET='{target}'
CHANGED=1
WEB_RESTARTED=1
LOCAL_PROTECTED={protected}
SUCCESS=0
systemctl(){{ printf '%s\\n' "$*" >> '{root}/service-calls'; }}
'''
    result = subprocess.run(['bash', '-c', prelude+function+'trap rollback EXIT\nexit 2\n'], capture_output=True)
    assert result.returncode == 2
    if protected:
        assert (root/'backend/.env').read_text() == 'new enrollment'
        assert (root/'scripts/serve_frontend.mjs').read_text() == 'new gateway'
        assert drop.exists()
        assert not (root/'service-calls').exists()
        assert (root/'.runtime/stack/published').readlink() == current
    else:
        assert (root/'backend/.env').read_text() == 'old enrollment'
        assert (root/'scripts/serve_frontend.mjs').read_text() == 'old gateway'
        assert not drop.exists()
        assert not (root/'scripts/navigation_session.mjs').exists()
        assert (root/'.runtime/stack/published').readlink() == (published if own_pointer else current)
        assert (root/'service-calls').read_text().splitlines() == [
            '--user daemon-reload', '--user restart sterling-web.service']


def test_installer_uses_pinned_validator_at_all_three_service_transitions():
    # Ordering is security relevant: no source execution before ref proof,
    # preserve args, validate the loaded override, then validate running process.
    assert INSTALLER.index('target SHA mismatched') < INSTALLER.index('SERVICE_VALIDATOR=')
    assert '"$MANAGER" "$WEB_ARGS"' in INSTALLER
    assert '--expected-args "$WEB_ARGS" --loaded-only' in INSTALLER
    assert '--expected-args "$WEB_ARGS" >/dev/null' in INSTALLER
    assert INSTALLER.index('web service changed during staging') < INSTALLER.index('CHANGED=1\nfor entry')
    assert 'restart sterling-backend' not in INSTALLER


@pytest.mark.parametrize('published,variant,accepted', [
    ('base', 'retained', True), ('workspace', 'retained', True),
    ('unknown', 'retained', False), ('workspace', 'lost-fix', False),
    ('workspace', 'unrelated-history', False),
])
def test_publication_guard_preserves_exact_reviewed_current_release(tmp_path, published, variant, accepted):
    root = tmp_path/'repo'
    root.mkdir()
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    paths = ['frontend/src/components/kite/AppearanceSettings.tsx',
             'frontend/src/appearance/appearance.test.tsx']
    def commit(text):
        for name in paths:
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=Test', '-c',
                        'user.email=test@example.com', 'commit', '-qm', text], check=True)
        return identity.git(root, 'rev-parse', 'HEAD')
    base = commit('baseline')
    workspace = commit('reviewed workspace settings')
    target = workspace
    if variant == 'lost-fix':
        target = commit('lost fix')
    elif variant == 'unrelated-history':
        target = base
    sha = {'base': base, 'workspace': workspace, 'unknown': 'f'*40}[published]
    release = root/f'.runtime/stack/releases/{sha}'
    release.mkdir(parents=True)
    (release/'index.html').write_text('built')
    (root/'.runtime/stack/published').symlink_to(release)
    guard = INSTALLER[INSTALLER.index('PUBLISHED="$('):INSTALLER.index('# Everything under backend/app')]
    result = subprocess.run(['bash', '-c', f'''set -Eeuo pipefail
cd '{root}'
ROOT='{root}'
BASE_SHA='{base}'
WORKSPACE_SHA='{workspace}'
TARGET='{target}'
fail(){{ exit 2; }}
{guard}
'''], capture_output=True)
    assert (result.returncode == 0) is accepted, result.stderr
