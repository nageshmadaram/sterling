#!/usr/bin/env python3
"""Verify downloaded PCR v1 export pages without a broker or database.

Checks transfer integrity, not authenticity, completeness, or restore safety.
Pass pages of one account and evidence kind in export order.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

VERSION = 'pcr-archive-export-v1'
MAX_BYTES = 4 * 1024 * 1024
KEYS = {
    'snapshots': ('id',), 'receipts': ('id',),
    'streams': ('capture_id', 'first_seq'), 'recordings': ('capture_id',),
    'studies': ('id',), 'opportunities': ('id',),
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def record_key(record, kind):
    values = []
    for name in KEYS[kind]:
        value = record.get(name)
        if name == 'first_seq':
            if type(value) is not int or not 0 < value < 2**53:
                raise ValueError('Invalid stream sequence')
        elif not isinstance(value, str) or not re.fullmatch('[a-f0-9]{'+str(32 if name == 'capture_id' else 64)+'}', value):
            raise ValueError('Invalid archive record identity')
        values.append(value)
    return tuple(values)


def verify(paths, account, kind):
    if kind not in KEYS or not isinstance(account, str) or not 1 <= len(account) <= 128:
        raise ValueError('Explicit account and archive kind required')
    previous = None
    hashes = set()
    count = 0
    terminal = False
    pages = 0
    for path in paths:
        if terminal:
            raise ValueError('Unexpected page after terminal page')
        with Path(path).open('rb') as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Archive page exceeds byte limit')
        page = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
        if not isinstance(page, dict):
            raise ValueError('Invalid page object')
        checksum = page.pop('page_sha256', None)
        if checksum != digest(page) or checksum in hashes:
            raise ValueError('Page checksum mismatch or duplicate page')
        hashes.add(checksum)
        if (page.get('version') != VERSION or page.get('account_id') != account
                or page.get('kind') != kind or page.get('page_snapshot_only') is not True
                or page.get('backup_verified') is not False
                or page.get('retention') != 'preserve_all_refuse_at_quota'):
            raise ValueError('Archive page scope or provenance mismatch')
        records = page.get('records')
        cursor = page.get('next_cursor')
        if (not isinstance(records, list) or len(records) > 16
                or 'next_cursor' not in page
                or (cursor is not None and (not isinstance(cursor, str) or not 1 <= len(cursor) <= 1024 or not records))):
            raise ValueError('Invalid page coverage')
        for item in records:
            if not isinstance(item, dict) or not isinstance(item.get('record'), dict) or item.get('sha256') != digest(item['record']):
                raise ValueError('Record checksum mismatch')
            key = record_key(item['record'], kind)
            if previous is not None and key <= previous:
                raise ValueError('Duplicate or out-of-order archive record')
            previous = key
            count += 1
        terminal = cursor is None
        pages += 1
    if not pages:
        raise ValueError('No export pages supplied')
    return {'pages_verified': pages, 'records_verified': count,
            'terminal_page_seen': terminal, 'transfer_checksums_verified': True,
            'complete_archive_verified': False, 'backup_verified': False,
            'authenticity_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True)
    parser.add_argument('--kind', required=True, choices=tuple(KEYS))
    parser.add_argument('pages', nargs='+', type=Path)
    args = parser.parse_args()
    try:
        result = verify(args.pages, args.account, args.kind)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        parser.exit(1, f'Export verification failed: {exc}\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
