"""Admin-managed broker login defaults, separate from execution identity.

All accounts/tokens are synthetic; no broker or live Telegram API requests.
"""
from __future__ import annotations

from fastapi import HTTPException
import pytest

from app.core.auth import UserContext
from app.services import db
from app.services.auth import user_store, account_policy
from app.services.exchanges.kite import accounts, login_preference
from app.services.exchanges.kite.models import KiteAccountCreate
from app.api.v1.endpoints import admin_connections, kite


@pytest.fixture
def profiles(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'kite-preference.sqlite'))
    assert db.init()
    monkeypatch.setattr(user_store,'_users',{})
    monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('administrator','synthetic-admin-password',role='admin',user_id='default')
    user_store.add('owner','synthetic-password',user_id='owner')
    user_store.add('other','synthetic-password',user_id='other')
    monkeypatch.setattr(accounts,'_accounts',{})
    monkeypatch.setattr(accounts,'_loaded',True)
    monkeypatch.setattr(accounts,'_assert_live_account_posture',lambda:None)
    first=accounts.add('owner',KiteAccountCreate(label='Admin-provisioned',api_key='k1',api_secret='s1'))
    second=accounts.add('owner',KiteAccountCreate(label='My broker',api_key='k2',api_secret='s2'))
    third=accounts.add('other',KiteAccountCreate(label='Other private',api_key='k3',api_secret='s3'))
    return first,second,third


def enable_owner():
    account_policy.set_features('default','owner',{'kite':True,'tv':False,'radio':False},0)
    account_policy.set_kite_login_access('default','owner',enabled=True,
                                         expires_at_ms=None,expected_revision=1)


def test_admin_can_pick_preferred_from_multiple_owner_accounts_without_changing_execution(profiles):
    first,second,third=profiles
    prior=accounts.get_active('owner')
    assert prior and prior.id==first.id
    p=login_preference.set_for_owner('owner',second.id,actor_id='default',expected_revision=0)
    assert p.account_id==second.id and p.revision==1
    assert accounts.get_active('owner').id==first.id
    assert accounts.get('owner',second.id).is_active is False
    assert accounts.get('other',third.id).is_active
    with db._conn() as c:
        events=c.execute("SELECT COUNT(*) FROM auth_audit_events WHERE action='broker.preferred_login.updated'").fetchone()[0]
        assert events==1


def test_cross_tenant_and_non_admin_changes_are_rejected(profiles):
    first,second,other=profiles
    with pytest.raises(ValueError,match='does not belong'):
        login_preference.set_for_owner('owner',other.id,actor_id='default',expected_revision=0)
    with pytest.raises(PermissionError,match='another Sterling'):
        login_preference.set_for_owner('owner',second.id,actor_id='other',expected_revision=0)
    with pytest.raises(PermissionError,match='administrator'):
        login_preference.set_for_owner('owner',first.id,actor_id='owner',expected_revision=0)
    assert login_preference.read('owner').account_id is None


def test_user_needs_explicit_kite_login_grant_to_change_preferred(profiles):
    first,second,third=profiles
    enable_owner()
    p=login_preference.set_for_owner('owner',second.id,actor_id='owner',expected_revision=0)
    assert p.account_id==second.id
    account_policy.set_kite_login_access('default','owner',enabled=False,
                                         expires_at_ms=None,expected_revision=2)
    with pytest.raises(PermissionError,match='administrator'):
        login_preference.set_for_owner('owner',first.id,actor_id='owner',expected_revision=1)
    assert login_preference.read('owner').account_id==second.id


def test_stale_revision_is_rejected_with_no_lost_update(profiles):
    first,second,third=profiles
    login_preference.set_for_owner('owner',first.id,actor_id='default',expected_revision=0)
    changed=login_preference.set_for_owner('owner',second.id,actor_id='default',expected_revision=1)
    assert changed.revision==2
    with pytest.raises(login_preference.PreferenceConflict,match='refresh'):
        login_preference.set_for_owner('owner',first.id,actor_id='default',expected_revision=1)
    assert login_preference.read('owner').account_id==second.id


def test_reassigned_account_cannot_still_be_seen_as_old_owner_default(profiles):
    first,second,third=profiles
    login_preference.set_for_owner('owner',second.id,actor_id='default',expected_revision=0)
    # Only exercise the persisted owner condition; no transfer or token/session mutation.
    with db._conn() as c:
        c.execute('UPDATE kite_accounts SET user_id=? WHERE id=?',('other',second.id))
    assert login_preference.read('owner').account_id is None
    with pytest.raises(ValueError,match='does not belong'):
        login_preference.set_for_owner('owner',second.id,actor_id='default',expected_revision=1)


@pytest.mark.asyncio
async def test_admin_preference_endpoint_cas_and_tenant_scope(profiles,monkeypatch):
    first,second,third=profiles
    monkeypatch.setattr(admin_connections,'_admin',lambda actor:None)
    admin=UserContext(user_id='default',role='admin')
    payload=admin_connections.BrokerDefaultLoginRequest(expected_user_id='owner',
        expected_updated_at_ms=second.updated_at_ms,expected_revision=0)
    result=await admin_connections.admin_set_preferred_login(second.id,payload,admin)
    assert result['account_id']==second.id and result['revision']==1
    assert accounts.get_active('owner').id==first.id
    with pytest.raises(HTTPException) as bad:
        await admin_connections.admin_set_preferred_login(third.id,payload,admin)
    assert bad.value.status_code==409
    with pytest.raises(HTTPException) as stale:
        await admin_connections.admin_set_preferred_login(second.id,payload,admin)
    assert stale.value.status_code==409


@pytest.mark.asyncio
async def test_user_preference_endpoint_needs_grant_and_cannot_select_other_user(profiles):
    first,second,third=profiles
    owner=UserContext(user_id='owner',role='user')
    with pytest.raises(HTTPException) as denied:
        await kite.set_preferred_login(kite.PreferredLoginRequest(account_id=first.id,expected_revision=0),owner)
    assert denied.value.status_code==403
    enable_owner()
    with pytest.raises(HTTPException) as cross:
        await kite.set_preferred_login(kite.PreferredLoginRequest(account_id=third.id,expected_revision=0),owner)
    assert cross.value.status_code==404
    good=await kite.set_preferred_login(kite.PreferredLoginRequest(account_id=second.id,expected_revision=0),owner)
    assert good['account_id']==second.id
    assert accounts.get_active('owner').id==first.id


def test_no_arbitrary_limit_on_registered_user_owned_broker_profiles(profiles):
    first,second,other=profiles
    for index in range(18):
        accounts.add('owner',KiteAccountCreate(label=f'Kite #{index+3}',
            api_key=f'key-{index+3}',api_secret=f'synthetic-secret-{index+3}'))
    assert len(accounts.list_accounts('owner'))==20
    assert len(accounts.list_accounts('other'))==1
    chosen=accounts.list_accounts('owner')[-1]
    preference=login_preference.set_for_owner('owner',chosen.id,actor_id='default',expected_revision=0)
    assert preference.account_id==chosen.id
    assert accounts.get_active('owner').id==first.id


@pytest.mark.asyncio
async def test_admin_cannot_create_or_assign_a_broker_profile_to_admin_identity(profiles,monkeypatch):
    first,second,other=profiles
    monkeypatch.setattr(admin_connections,'_admin',lambda actor:None)
    admin=UserContext(user_id='default',role='admin')
    request=admin_connections.BrokerCreate(user_id='default',label='Forbidden',
                                           api_key='synthetic-key',api_secret='synthetic-secret')
    with pytest.raises(HTTPException) as denied:
        await admin_connections.create_broker(request,admin)
    assert denied.value.status_code==422
    with pytest.raises(HTTPException) as also_denied:
        await admin_connections.assign_broker(first.id,
            admin_connections.BrokerAssignment(user_id='default',
                expected_user_id='owner',expected_updated_at_ms=first.updated_at_ms),admin)
    assert also_denied.value.status_code==422
    assert all(a.user_id!='default' for a in accounts.live_accounts())


@pytest.mark.asyncio
async def test_admin_registers_new_connection_for_regular_sterling_user(profiles,monkeypatch):
    monkeypatch.setattr(admin_connections,'_admin',lambda actor:None)
    admin=UserContext(user_id='default',role='admin')
    response=await admin_connections.create_broker(admin_connections.BrokerCreate(
        user_id='owner',label='Administrator provisioned',api_key='synthetic-key',
        api_secret='synthetic-secret'),admin)
    assert response.user_id=='owner'
    assert not response.connected
    assert accounts.get('owner',response.id) is not None
    assert accounts.get('other',response.id) is None
    assert accounts.get('default',response.id) is None


def test_polling_does_not_need_a_writer_lease(profiles, monkeypatch):
    expected = login_preference.read("owner")
    monkeypatch.setattr(accounts, "_init_table", lambda: pytest.fail("schema write while polling"))
    with db._conn() as writer:
        writer.execute("BEGIN IMMEDIATE")
        assert login_preference.read("owner") == expected
