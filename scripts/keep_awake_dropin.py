#!/usr/bin/env python3
"""Unwrap a sterling-backend drop-in whose ExecStart runs inside systemd-inhibit.

The inhibitor moves to sterling-keep-awake.service; the backend command itself
is kept exactly. Prints the new drop-in on stdout.

Exit codes: 0 rewritten, 3 already migrated (nothing to do), 2 not recognised
(the file is left for a person to read; nothing is guessed).
"""
import re
import shlex
import sys

KEEP_AWAKE = 'sterling-keep-awake.service'
INHIBIT_OPTIONS = {'--what', '--who', '--why', '--mode'}
PREFIX = re.compile(r'^[-@+!:]*')


class NotRecognised(ValueError):
    pass


class AlreadyMigrated(Exception):
    pass


def _inner_command(value):
    """Return the command systemd-inhibit wraps, as a systemd ExecStart value."""
    prefix = PREFIX.match(value).group(0)
    try:
        tokens = shlex.split(value[len(prefix):])
    except ValueError as exc:
        raise NotRecognised(f'cannot parse ExecStart: {exc}') from exc
    if not tokens or not tokens[0].endswith('systemd-inhibit'):
        raise NotRecognised('ExecStart does not start with systemd-inhibit')
    i = 1
    while i < len(tokens) and tokens[i].startswith('-'):
        name = tokens[i].split('=', 1)[0]
        if name not in INHIBIT_OPTIONS:
            raise NotRecognised(f'unexpected systemd-inhibit option {tokens[i]!r}')
        i += 1 if '=' in tokens[i] else 2
    command = tokens[i:]
    if not command:
        raise NotRecognised('systemd-inhibit wraps no command')
    if 'systemd-inhibit' in command[0]:
        raise NotRecognised('nested systemd-inhibit')
    return prefix + shlex.join(command)


def rewrite(text):
    lines = text.splitlines()
    found = False
    out = []
    for line in lines:
        key, sep, value = line.partition('=')
        if sep and key.strip() == 'ExecStart' and 'systemd-inhibit' in value:
            found = True
            out.append('ExecStart=' + _inner_command(value.strip()))
        else:
            out.append(line)
    if not found:
        if any(KEEP_AWAKE in line for line in lines):
            raise AlreadyMigrated()
        raise NotRecognised('no ExecStart wrapped in systemd-inhibit')
    # A drop-in must reset ExecStart before replacing it.
    first = next(i for i, l in enumerate(out) if l.startswith('ExecStart=') and l != 'ExecStart=')
    if not any(l.strip() == 'ExecStart=' for l in out[:first]):
        out.insert(first, 'ExecStart=')
    if not any(KEEP_AWAKE in l for l in out):
        note = ['# Sleep, idle and lid-switch locks are held by ' + KEEP_AWAKE + ', so a',
                '# refused logind lock can no longer stop the backend from starting.',
                '[Unit]', 'Wants=' + KEEP_AWAKE, '']
        out = note + out
    return '\n'.join(out) + '\n'


def main(argv):
    if len(argv) != 2:
        print('usage: keep_awake_dropin.py <drop-in.conf>', file=sys.stderr)
        return 2
    with open(argv[1], encoding='utf-8') as fh:
        text = fh.read()
    try:
        sys.stdout.write(rewrite(text))
    except AlreadyMigrated:
        return 3
    except NotRecognised as exc:
        print(f'not recognised: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
