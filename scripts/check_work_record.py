#!/usr/bin/env python3
"""Validate PR descriptions and final commit release fields without database access."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PENDING_PATH = 'docs/ai/pending-tracking-updates.md'
SAVED_ID = re.compile(r'[a-f0-9]{12}')
PENDING_ID = re.compile(r'pending:[a-z0-9]+(?:-[a-z0-9]+)*')


def values(body, field):
    return [value.strip() for value in re.findall(
        r'^' + re.escape(field) + r':[ \t]*([^\r\n]*)\r?$', body, re.M)]


def concrete(value):
    return isinstance(value, str) and bool(value.strip()) and not value.strip().startswith('<') and value.strip().lower() not in ('todo', 'tbd', 'n/a', 'pending')


def validate_pending(reference, body, document):
    errors = []
    if values(body, 'Tracking status') != ['unavailable']:
        errors.append('Pending tracking requires Tracking status: unavailable')
    if values(body, 'Tracking record') != [PENDING_PATH]:
        errors.append(f'Pending tracking requires Tracking record: {PENDING_PATH}')
    if document is None:
        return errors + [f'Pending tracking record must be saved in {PENDING_PATH}']
    try:
        records = [json.loads(block) for block in re.findall(
            r'^```sterling-work-record\r?\n(.*?)\r?\n```[ \t]*\r?$', document, re.M | re.S)]
    except json.JSONDecodeError:
        return errors + ['Pending tracking contains an invalid sterling-work-record JSON block']
    matches = [record for record in records if isinstance(record, dict) and record.get('id') == reference]
    if len(matches) != 1:
        return errors + ['Pending tracking requires exactly one matching sterling-work-record block']
    record = matches[0]
    for field in ('title', 'branch', 'goal', 'scope', 'blocker', 'reconciliation'):
        if not concrete(record.get(field)):
            errors.append(f'Pending tracking {field}: requires a concrete value')
    for field in ('plan', 'verification', 'validation'):
        entries = record.get(field)
        if not isinstance(entries, list) or not entries or not all(concrete(entry) for entry in entries):
            errors.append(f'Pending tracking {field}: requires a nonempty list of concrete steps/results')
    if record.get('status') == 'reconciled':
        if not isinstance(record.get('todo_id'), str) or not SAVED_ID.fullmatch(record['todo_id']):
            errors.append('Reconciled tracking requires the real saved 12-character todo_id')
    elif record.get('status') != 'pending' or 'todo_id' in record:
        errors.append('Unavailable tracking must have status pending and no fabricated todo_id')
    return errors


def validate(body, pending_document=None):
    errors = []
    for field in ('Todo ID', 'User summary', 'User detail', 'Why it matters', 'Verification', 'Validation', 'Delivery status'):
        entries = values(body, field)
        if not entries or not all(concrete(value) for value in entries):
            errors.append(f'{field}: requires a concrete value')
        if field in ('User summary', 'User detail', 'Why it matters') and any(len(v) > 280 for v in entries):
            errors.append(f'{field}: exceeds release UI limit of 280 characters')
    if len(re.findall(r'^User detail:', body, re.M)) > 4:
        errors.append('Use at most four User detail fields; put full detail below')
    references = values(body, 'Todo ID')
    if len(references) != 1:
        errors.append('Exactly one Todo ID is required')
    elif PENDING_ID.fullmatch(references[0]):
        errors.extend(validate_pending(references[0], body, pending_document))
    elif not SAVED_ID.fullmatch(references[0]):
        errors.append('Todo ID must be a saved 12-character KITE ID or pending:<slug> with a durable unavailable-tracker record')
    if not re.search(r'^Verification:.*\b1[.)]\s', body, re.M):
        errors.append('Verification must include numbered steps (1. ...) with expected results')
    return errors


def read_pending_document(source):
    if source == 'worktree':
        return (ROOT / PENDING_PATH).read_text(encoding='utf-8')
    revision = ':' if source == 'index' else 'HEAD:'
    return subprocess.check_output(['git', '-C', str(ROOT), 'show', revision + PENDING_PATH],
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
        body = subprocess.check_output(['git', 'log', '-1', '--format=%B'], text=True)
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
