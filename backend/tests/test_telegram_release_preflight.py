"""Read-only release guard; must never modify broker state or leases."""
from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from app.services import db
from app.services.auth import user_store

SCRIPT=Path(__file__).resolve().parents[2]/'scripts/check_telegram_release_preflight.py'
spec=importlib.util.spec_from_file_location('tg_release_preflight',SCRIPT)
assert spec and spec.loader
checker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


@pytest.fixture
def canonical(tmp_path,monkeypatch):
    path=tmp_path/'telegram-rollback-test.db'
    monkeypatch.setattr(db,'_DB_PATH',str(path))
    assert db.init()
    user_store._init_table()
    return path


def test_refuses_unknown_candidate_and_never_treats_script_as_release_approval(canonical):
    result=checker.check('0'*40,canonical)
    assert not result['static_preflight_passed']
    assert not result['production_approved']
    assert any('candidate' in item.lower() for item in result['blockers'])
    assert result['storage']['schema_verified']


def test_prior_release_missing_poll_owner_contract_is_incompatible(canonical):
    result=checker.check(checker.PR639_HEAD,canonical)
    assert not result['source_contract_verified']
    assert any('telegram_poll_ownership.py' in x for x in result['blockers'])
    assert not result['production_approved']


def test_blocks_abandoned_legacy_delivery_reservation(canonical):
    with sqlite3.connect(canonical) as c:
        c.execute('INSERT INTO telegram_alert_legacy_leases VALUES(?,?,?)',
                  ('owner','stale-worker',1))
    report=checker._read_storage(canonical)
    info,blockers=report
    assert info['legacy_sends_in_flight']==1
    assert any('unfinished durable leases' in blocker for blocker in blockers)
    with sqlite3.connect(canonical) as c:
        assert c.execute('SELECT COUNT(*) FROM telegram_alert_legacy_leases').fetchone()[0]==1


def test_blocks_polling_claims_without_force_expiring(canonical):
    with sqlite3.connect(canonical) as c:
        c.execute('''INSERT INTO telegram_poll_owners VALUES(?,?,?,?,?)''',
                  ('f'*64,'other-host',3,1234,1000))
    info,blockers=checker._read_storage(canonical)
    assert info['active_poll_owners']==1
    assert any('polling owner rows remain' in blocker for blocker in blockers)
    with sqlite3.connect(canonical) as c:
        assert c.execute('SELECT owner_id FROM telegram_poll_owners').fetchone()[0]=='other-host'


def test_activated_migration_is_counted_without_disclosing_user_details(canonical):
    user_store.add('customer','Synthetic-password-123',user_id='customer')
    with sqlite3.connect(canonical) as c:
        c.execute('''INSERT INTO telegram_user_alert_routes
          (user_id,mode,revision) VALUES('customer','user_bot',7)''')
    info,blockers=checker._read_storage(canonical)
    assert info['active_cutovers']==1 and info['schema_verified']
    assert not blockers
    assert 'customer' not in str(info)


def test_missing_schema_and_symlink_fail_closed(tmp_path):
    bad=tmp_path/'unknown.db'
    with sqlite3.connect(bad) as c:
        c.execute('CREATE TABLE unrelated_data(id INTEGER)')
    info,problems=checker._read_storage(bad)
    assert not info['schema_verified'] and problems
    alias=tmp_path/'alias.db'
    alias.symlink_to(bad)
    info,problems=checker._read_storage(alias)
    assert not info['exists'] and problems


def test_reader_does_not_mutate_file(canonical):
    before=canonical.stat().st_mtime_ns
    info,issues=checker._read_storage(canonical)
    assert info['schema_verified'] and not issues
    assert canonical.stat().st_mtime_ns==before
