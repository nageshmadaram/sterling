import json
from pathlib import Path
import pytest
from verify_pcr_export import digest, verify


def page(path, n, cursor=None, *, account='a', net=1.0):
    record = {'id': format(n, '064x'), 'payload': {'net': net, 'note': '₹'}}
    value = {'version': 'pcr-archive-export-v1', 'account_id': account,
             'kind': 'opportunities', 'records': [{'record': record, 'sha256': digest(record)}],
             'next_cursor': cursor, 'page_snapshot_only': True, 'backup_verified': False,
             'retention': 'preserve_all_refuse_at_quota'}
    value['page_sha256'] = digest(value)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    return path


def test_exact_response_keeps_float_and_unicode(tmp_path):
    a = page(tmp_path/'a.json', 1, 'next')
    b = page(tmp_path/'b.json', 2, net=-1.5e-7)
    result = verify([a, b], 'a', 'opportunities')
    assert result['records_verified'] == 2 and result['terminal_page_seen']
    assert result['transfer_checksums_verified'] and not result['backup_verified']
    assert not result['complete_archive_verified'] and not result['authenticity_verified']


def test_numeric_reencoding_is_detected(tmp_path):
    a = page(tmp_path/'a.json', 1)
    a.write_text(a.read_text().replace('1.0', '1'))
    with pytest.raises(ValueError, match='checksum'):
        verify([a], 'a', 'opportunities')


def test_scope_and_order(tmp_path):
    a = page(tmp_path/'a.json', 2, 'next')
    b = page(tmp_path/'b.json', 1)
    with pytest.raises(ValueError, match='scope'):
        verify([a], 'other', 'opportunities')
    with pytest.raises(ValueError, match='out-of-order'):
        verify([a, b], 'a', 'opportunities')
    with pytest.raises(ValueError, match='terminal'):
        verify([b, a], 'a', 'opportunities')


def test_missing_terminal_is_not_complete(tmp_path):
    a = page(tmp_path/'a.json', 1, 'next')
    assert not verify([a], 'a', 'opportunities')['terminal_page_seen']


def test_duplicate_keys_and_duplicate_pages(tmp_path):
    a = page(tmp_path/'a.json', 1, 'next')
    with pytest.raises(ValueError, match='duplicate page'):
        verify([a, a], 'a', 'opportunities')
    a.write_text(a.read_text().replace('"account_id": "a"', '"account_id": "a", "account_id": "a"'))
    with pytest.raises(ValueError, match='Duplicate JSON key'):
        verify([a], 'a', 'opportunities')
