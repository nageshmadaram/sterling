#!/usr/bin/env python3
"""Read-only, fail-closed identity proof for the reviewed web-only installer."""
import argparse
import os
from pathlib import Path
import re
import subprocess

BASE_SHA = '5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4'
# Explicit reviewed sources, never any arbitrary commit present in the clone.
REVIEWED_MANAGERS = {
    'sterling_stack.py': '2e5bc03f564e3b0fc2cd45f51c93de09917c91b5',
    '.sterling-web-91dad760b7c22e70ea8bf7b15589b8df9ae6baad.py':
        '63b2bac5d4ebbd1614574bda3cde49883744697e',
}
ALLOWED_ARGS = ('run --skip-build', 'run --all --skip-build')


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True,
                                   timeout=10).strip()


def validate(root, record, working_directory, *, target=None, expected_args=None,
             pid=None, proc_root=Path('/proc')):
    root = Path(root)
    # These paths are written verbatim to systemd. Do not interpret escapes,
    # specifiers, shell syntax, whitespace, or symlinked checkout components.
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(root)) or root.resolve() != root:
        raise ValueError('unsafe checkout path')
    if working_directory != str(root) or (root/'scripts').is_symlink():
        raise ValueError('service checkout differs')
    python = str(root/'backend/.venv/bin/python')
    if not os.access(python, os.X_OK):
        raise ValueError('checkout interpreter unavailable')
    pattern = (r'\{ path=([^;\n{}]+) ; argv\[\]=([^;\n{}]+) ; ignore_errors=no ; '
               r'start_time=\[[^\]\n{}]*\] ; stop_time=\[[^\]\n{}]*\] ; '
               r'pid=[0-9]+ ; code=(?:\(null\)|exited|killed|dumped) ; '
               r'status=[0-9]+/[A-Za-z0-9]+ \}')
    match = re.fullmatch(pattern, record)
    if not match or match[1] != python:
        raise ValueError('unrecognized systemd executable record')
    argv = match[2].split(' ')
    if len(argv) < 4 or argv[0] != python:
        raise ValueError('unrecognized service arguments')
    manager = Path(argv[1])
    arguments = ' '.join(argv[2:])
    if arguments not in ALLOWED_ARGS or (expected_args and arguments != expected_args):
        raise ValueError('unreviewed service arguments')
    if manager.parent != root/'scripts' or manager.is_symlink() or not manager.is_file():
        raise ValueError('untrusted manager path')
    if target:
        if not re.fullmatch('[0-9a-f]{40}', target):
            raise ValueError('invalid target identity')
        if manager.name != f'.sterling-web-{target}.py':
            raise ValueError('loaded manager is not target')
        expected_blob = git(root, 'rev-parse', f'{target}:scripts/sterling_stack.py')
    else:
        expected_blob = REVIEWED_MANAGERS.get(manager.name)
        if not expected_blob:
            raise ValueError('manager source is not reviewed')
    if git(root, 'hash-object', str(manager)) != expected_blob:
        raise ValueError('manager Git blob differs')
    if pid is not None:
        if not re.fullmatch('[1-9][0-9]*', str(pid)):
            raise ValueError('invalid running service PID')
        process = proc_root/str(pid)
        actual_argv = (process/'cmdline').read_bytes().split(b'\0')
        if actual_argv != [arg.encode() for arg in argv] + [b'']:
            raise ValueError('running service command differs')
        if (process/'cwd').resolve() != root:
            raise ValueError('running service checkout differs')
        if (process/'exe').resolve() != Path(python).resolve():
            raise ValueError('running interpreter differs')
    return arguments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root')
    parser.add_argument('--target')
    parser.add_argument('--expected-args')
    parser.add_argument('--loaded-only', action='store_true')
    args = parser.parse_args()
    def prop(name):
        return subprocess.check_output(['systemctl', '--user', 'show',
            'sterling-web.service', '-p', name, '--value'], text=True, timeout=6).strip()
    try:
        print(validate(args.root, prop('ExecStart'), prop('WorkingDirectory'),
            target=args.target, expected_args=args.expected_args,
            pid=None if args.loaded_only else prop('MainPID')))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f'Web service identity rejected: {error}')


if __name__ == '__main__':
    main()
