#!/usr/bin/env python3
"""Validate PR descriptions and final commit release fields without database access."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / 'backend'))
from app.services.work_record import (PENDING_PATH, PENDING_ID, SAVED_ID,
    values, concrete, validate_pending, validate)


def read_pending_document(source):
    if source == 'worktree':
        return (ROOT / PENDING_PATH).read_text(encoding='utf-8')
    revision = ':' if source == 'index' else 'HEAD:'
    return subprocess.check_output(['git', '-C', str(ROOT), 'show', revision + PENDING_PATH],
                                   text=True, stderr=subprocess.PIPE)


def mainline_commit_message():
    """Validate the actual feature head behind a normal two-parent PR merge.

    GitHub writes a generic merge message when a PR enters main. That wrapper
    is not the reviewed work record. Preserve strict validation against the
    merged second parent; a squash/direct commit must carry its own fields.
    Missing Git objects and octopus parents fail closed.
    """
    parent_line = subprocess.check_output(
        ['git', '-C', str(ROOT), 'rev-list', '--parents', '-n', '1', 'HEAD'],
        text=True, stderr=subprocess.PIPE).strip().split()
    if len(parent_line) not in (1, 2, 3):
        raise RuntimeError('Unexpected merge history for work-record validation')
    revision = parent_line[2] if len(parent_line) == 3 else parent_line[0]
    return subprocess.check_output(
        ['git', '-C', str(ROOT), 'show', '-s', '--format=%B', revision],
        text=True, stderr=subprocess.PIPE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', type=Path)
    parser.add_argument('--tracking-source', choices=('worktree', 'index', 'head'),
                        help='Pending record snapshot: defaults to index with --file, otherwise head; worktree is explicit local review only')
    args = parser.parse_args()
    if args.file:
        body = args.file.read_text()
    elif os.environ.get('GITHUB_EVENT_NAME') == 'pull_request':
        body = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())['pull_request']['body'] or ''
    else:
        body = mainline_commit_message()
    source = args.tracking_source or ('index' if args.file else 'head')
    document, load_errors = None, []
    if any(PENDING_ID.fullmatch(reference) for reference in values(body, 'Todo ID')):
        try:
            document = read_pending_document(source)
        except (OSError, UnicodeError, subprocess.CalledProcessError):
            load_errors.append(f'Pending tracking record unavailable from {source}: {PENDING_PATH}')
    errors = load_errors + validate(body, document)
    if errors:
        print('\n'.join(errors))
        return 1
    print('Work record complete. Pending references require live reconciliation; tracker existence, UI checks and deployment are not certified by this check.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
