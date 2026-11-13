"""A separate admin CAS grant is required for user-managed Kite authentication."""
import sqlite3

import pytest
from fastapi import HTTPException
from app.core.auth import UserContext
from app.core.kite_login_access import require_login
from app.services import db
from app.services.auth import account_policy, user_store


@pytest.fixture
def tenants(tmp_path, monkeypatch):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path / 'user-login-access-test.db'))
    assert db.init()
    monkeypatch.setattr(user_store, '_users', {})
    monkeypatch.setattr(user_store, '_loaded', True)
    user_store._init_table()
    user_store.add('admin', 'Synthetic-password-123', role='admin', user_id='default')
    user_store.add('owner', 'Synthetic-password-123', user_id='owner')
    user_store.add('customer', 'Synthetic-password-123', user_id='customer')
    account_policy.set_features('default', 'owner', {'kite':True,'tv':False,'radio':False}, 0)
    account_policy.set_features('default', 'customer', {'kite':True,'tv':False,'radio':False}, 0)
    return None


def test_default_deny_and_explicit_grant_is_independent_of_workspace(tenants):
    assert not account_policy.kite_login_access('owner').enabled
    with pytest.raises(HTTPException) as denied:
        require_login(UserContext(user_id='owner', role='user'))
    assert denied.value.status_code == 403
    saved=account_policy.set_kite_login_access('default','owner',enabled=True, expires_at_ms=None, expected_revision=1)
    assert saved.enabled and saved.revision == 2
    assert require_login(UserContext(user_id='owner', role='user')).enabled
    with pytest.raises(HTTPException) as customer:
        require_login(UserContext(user_id='customer', role='user'))
    assert customer.value.status_code == 403
    with pytest.raises(HTTPException) as admin:
        require_login(UserContext(user_id='default', role='admin'))
    assert admin.value.status_code == 403


def test_revision_expiration_revocation_and_audit(tenants,monkeypatch):
    now=2000000000000
    monkeypatch.setattr(user_store,'_now_ms',lambda:now)
    access=account_policy.set_kite_login_access('default','owner',enabled=True,expires_at_ms=now+60000,expected_revision=1)
    assert access.enabled
    with pytest.raises(account_policy.PolicyConflict):
        account_policy.set_kite_login_access('default','owner',enabled=False,expires_at_ms=None,expected_revision=1)
    monkeypatch.setattr(user_store,'_now_ms',lambda:now+60001)
    assert not account_policy.kite_login_access('owner').enabled
    monkeypatch.setattr(user_store,'_now_ms',lambda:now+1000)
    revoked=account_policy.set_kite_login_access('default','owner',enabled=False,expires_at_ms=None,expected_revision=2)
    assert not revoked.enabled and revoked.revision == 3
    with db._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM auth_audit_events WHERE action='kite_login.updated'").fetchone()[0] == 2
        assert c.execute('SELECT COUNT(*) FROM auth_event_outbox WHERE user_id=?',('owner',)).fetchone()[0] >= 3


def test_wrong_actor_cross_tenant_and_simulation_denied(tenants):
    with pytest.raises(PermissionError):
        account_policy.set_kite_login_access('customer','owner',enabled=True,expires_at_ms=None,expected_revision=1)
    with pytest.raises(ValueError):
        account_policy.set_kite_login_access('default','default',enabled=True,expires_at_ms=None,expected_revision=0)
    account_policy.set_kite_login_access('default','owner',enabled=True,expires_at_ms=None,expected_revision=1)
    with pytest.raises(HTTPException) as simulated:
        require_login(UserContext(user_id='owner',role='user',view='sim'))
    assert simulated.value.status_code == 403


def test_policy_audit_failure_rolls_back_grant(tenants):
    with db._conn() as c:
        c.execute("CREATE TRIGGER synthetic_fail_kite_login_audit BEFORE INSERT ON auth_audit_events BEGIN SELECT RAISE(ABORT, 'fail'); END")
    with pytest.raises(account_policy.PolicyUnavailable):
        account_policy.set_kite_login_access('default','owner',enabled=True,expires_at_ms=None,expected_revision=1)
    assert not account_policy.kite_login_access('owner').enabled
