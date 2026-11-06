#!/usr/bin/env python3
"""Validate PR descriptions and final commit release fields without database access."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def validate(body):
    errors = []
    for field in ('Todo ID', 'User summary', 'User detail', 'Why it matters', 'Verification', 'Validation', 'Delivery status'):
        values = re.findall(r'^' + re.escape(field) + r':\s*(\S[^\n]*)$', body, re.M)
        if not values or any(v.strip().startswith('<') for v in values) or any(v.strip().lower() in ('todo', 'tbd', 'n/a', '<fill in>') for v in values):
            errors.append(f'{field}: requires a concrete value')
        if field in ('User summary', 'User detail', 'Why it matters') and any(len(v) > 280 for v in values):
            errors.append(f'{field}: exceeds release UI limit of 280 characters')
    if len(re.findall(r'^User detail:', body, re.M)) > 4:
        errors.append('Use at most four User detail fields; put full detail below')
    if not re.search(r'^Todo ID: [a-f0-9]{12}\s*$', body, re.M):
        errors.append('Todo ID must be the 12-character ID saved in KITE > To-do')
    if not re.search(r'^Verification:.*\b1[.)]\s', body, re.M):
        errors.append('Verification must include numbered steps (1. ...) with expected results')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', type=Path)
    args = parser.parse_args()
    if args.file:
        body = args.file.read_text()
    elif os.environ.get('GITHUB_EVENT_NAME') == 'pull_request':
        body = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())['pull_request']['body'] or ''
    else:
        body = subprocess.check_output(['git', 'log', '-1', '--format=%B'], text=True)
    errors = validate(body)
    if errors:
        print('\n'.join(errors))
        return 1
    print('Work record complete. Live tracker existence and UI checks require contributor verification.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
