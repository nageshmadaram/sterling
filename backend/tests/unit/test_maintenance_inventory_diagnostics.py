"""Read-only diagnostic must not downgrade unknown broker exposure to safe."""
from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

spec=importlib.util.spec_from_file_location(
    'diagnose_kite_inventory',
    Path(__file__).resolve().parents[3]/'scripts/diagnose_kite_inventory.py',
)
assert spec and spec.loader
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_session_statuses_are_anonymized_and_do_not_infer_broker_readiness():
    records=[
        {'is_paper':0,'is_active':1,'api_key':'private','api_secret_enc':'cipher',
         'access_token_enc':'cipher','token_expires_at_ms':2000,'last_login_at_ms':100},
        {'is_paper':0,'is_active':1,'api_key':'private','api_secret_enc':'cipher',
         'access_token_enc':'','token_expires_at_ms':None,'last_login_at_ms':None},
        {'is_paper':0,'is_active':1,'api_key':'','api_secret_enc':'',
         'access_token_enc':'cipher','token_expires_at_ms':6000,'last_login_at_ms':None},
        {'is_paper':1,'is_active':1,'api_key':'','api_secret_enc':'',
         'access_token_enc':'','token_expires_at_ms':None,'last_login_at_ms':None},
    ]
    counts=module.summarize_accounts(records,now_ms=5000)
    assert counts['active_live_profiles']==3
    assert counts['token_expired_by_local_clock']==1
    assert counts['missing_stored_access_token']==1
    assert counts['missing_api_credentials']==1
    assert counts['token_within_stored_window_broker_unverified']==1
    assert counts['paper_skipped']==1
    assert 'private' not in str(counts) and 'cipher' not in str(counts)


def test_reads_exact_canonical_database_from_coverage_without_modification(tmp_path):
    db_path=tmp_path/'live.db'
    with sqlite3.connect(db_path) as db:
        db.execute('CREATE TABLE kite_accounts (is_paper INT,is_active INT, api_key TEXT, '
                   'api_secret_enc TEXT, access_token_enc TEXT,token_expires_at_ms INT,last_login_at_ms INT)')
        db.execute("INSERT INTO kite_accounts VALUES (0,1,'secret','cipher','cipher',9000,1000)")
    before=db_path.read_bytes()
    coverage=tmp_path/'coverage.json'
    coverage.write_text(json.dumps([{'name':'canonical_intent_journal',
                                      'coverage':'COPIED','path':str(db_path)}]))
    result=module.summarize_coverage(coverage,now_ms=8000)
    assert result == {'active_live_profiles':1,'token_within_stored_window_broker_unverified':1}
    assert db_path.read_bytes()==before


def test_refuses_missing_canonical_ledger_without_creating_one(tmp_path):
    coverage=tmp_path/'coverage.json'
    missing=tmp_path/'absent.db'
    coverage.write_text(json.dumps([{'name':'canonical_intent_journal',
                                      'coverage':'COPIED','path':str(missing)}]))
    import pytest
    with pytest.raises(ValueError,match='unavailable'):
        module.summarize_coverage(coverage)
    assert not missing.exists()


def test_next_ist_0600_reset_boundary():
    from datetime import datetime, timezone, timedelta
    zone=timezone(timedelta(hours=5,minutes=30))
    at=datetime(2026,11,13,5,30,tzinfo=zone)
    expect=datetime(2026,11,13,6,tzinfo=zone)
    assert module.token_expiry_ms(int(at.timestamp()*1000))==int(expect.timestamp()*1000)
    after=datetime(2026,11,13,9,tzinfo=zone)
    tomorrow=datetime(2026,11,14,6,tzinfo=zone)
    assert module.token_expiry_ms(int(after.timestamp()*1000))==int(tomorrow.timestamp()*1000)
