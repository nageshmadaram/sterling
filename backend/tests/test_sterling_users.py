import pytest
import sqlite3
from fastapi import HTTPException,Response
from app.core.auth import UserContext
from app.services import db
from app.services.auth import user_store
from app.services.exchanges.kite import accounts
from app.services.exchanges.kite.models import KiteAccountCreate
from app.api.v1.endpoints import sterling_users as api

@pytest.fixture
def admin(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'users.db'))
    db.init();user_store._init_table()
    monkeypatch.setattr(user_store,'_users',{})
    # bootstrap() creates the MFA tables in production; this fixture builds storage by hand.
    from app.services.auth import mfa
    mfa.migrate()
    user_store.add('primary','Synthetic-admin-password-123',role='admin',user_id='default')
    return UserContext(user_id='default',username='primary',role='admin')

@pytest.mark.asyncio
async def test_crud_no_secret_leak_revokes_sessions_and_retains_audit_identity(admin):
    created=await api.add_user(api.UserEdit(username='member',password='Synthetic-member-password-123'),admin)
    assert 'password' not in created and 'password_hash' not in created and created['password_set']
    member=user_store.get_by_id(created['id']);version=member.token_version
    updated=await api.update_user(member.id,api.UserEdit(username='changed',password='Synthetic-changed-password-123'),admin)
    assert updated['username']=='changed' and user_store.get_by_id(member.id).token_version==version+1
    result=await api.archive_user(member.id,api.UserArchiveRequest(confirm_username='changed'),admin)
    assert result['ok'] and result['archived'] and not user_store.get_by_id(member.id).is_active
    assert user_store.get_by_id(member.id).archived_at_ms is not None
    assert user_store.get_by_id(member.id).token_version==version+2
    response=Response();listing=await api.list_users(response,admin)
    assert len(listing['users'])==1 and 'password_hash' not in str(listing)
    assert response.headers['Cache-Control']=='no-store, private'

@pytest.mark.asyncio
async def test_user_cannot_manage_users_and_primary_cannot_be_deleted(admin):
    with pytest.raises(HTTPException) as denied:
        await api.list_users(Response(),UserContext(user_id='member',role='user'))
    assert denied.value.status_code==403
    with pytest.raises(HTTPException):await api.delete_user(admin.user_id,admin)
    with pytest.raises(HTTPException):await api.update_user(admin.user_id,api.UserEdit(username='Sterling',role='user'),admin)
    assert user_store.get_by_id(admin.user_id).is_active

@pytest.mark.asyncio
async def test_broker_account_owner_can_be_suspended_but_cannot_be_removed(admin):
    created=await api.add_user(api.UserEdit(username='brokeruser',password='Synthetic-member-password-123'),admin)
    accounts.add(created['id'],KiteAccountCreate(label='Broker',api_key='synthetic',api_secret='synthetic-secret'))
    suspended=await api.update_user(created['id'],api.UserEdit(username='brokeruser',active=False),admin)
    assert not suspended['active']
    with pytest.raises(HTTPException) as blocked:
        await api.archive_user(created['id'],api.UserArchiveRequest(confirm_username='brokeruser'),admin)
    assert blocked.value.status_code==409 and 'Broker account' in blocked.value.detail
    assert user_store.get_by_id(created['id']).archived_at_ms is None
    assert accounts.list_accounts(created['id'])


@pytest.mark.asyncio
async def test_archive_revokes_credentials_and_mfa_but_preserves_audit_identity(admin):
    created=await api.add_user(api.UserEdit(username='archivable',password='Synthetic-member-password-123'),admin)
    uid=created['id']
    with db._conn() as c:
        c.execute("INSERT INTO user_totp(user_id,secret_enc,active,updated_ms) VALUES(?,?,?,?)",
                  (uid,'synthetic-test-only',1,100))
        c.execute("INSERT INTO user_mfa_recovery(user_id,code_hash) VALUES(?,?)",(uid,'synthetic-test-only'))
        c.execute("INSERT INTO system_config(key,value) VALUES(?,?)",('kite_tg_targets:'+uid,'[{}]'))
        from app.services.notifications import web_push
        web_push.init(c)
        c.execute("""INSERT INTO push_devices
            (id,uid,label,subscription_enc,enabled,created_ms)
            VALUES(?,?,?,?,1,?)""",('synthetic-device',uid,'Synthetic phone','synthetic-encrypted',100))
    result=await api.archive_user(uid,api.UserArchiveRequest(confirm_username='archivable'),admin)
    assert result['archived'] and result['ok']
    with db._conn() as c:
        row=c.execute('SELECT is_active,password_hash,archived_at_ms,token_version FROM users WHERE id=?',(uid,)).fetchone()
        assert row['is_active']==0 and row['password_hash']=='' and row['archived_at_ms'] is not None
        assert not c.execute('SELECT 1 FROM user_totp WHERE user_id=?',(uid,)).fetchone()
        assert not c.execute('SELECT 1 FROM user_mfa_recovery WHERE user_id=?',(uid,)).fetchone()
        assert c.execute('SELECT value FROM system_config WHERE key=?',('kite_tg_targets:'+uid,)).fetchone()['value']=='[]'
        push=c.execute('SELECT enabled,subscription_enc FROM push_devices WHERE uid=?',(uid,)).fetchone()
        assert push['enabled']==0 and push['subscription_enc']==''
        assert c.execute("SELECT 1 FROM auth_audit_events WHERE target_id=? AND action='user.archive'",(uid,)).fetchone()
    assert user_store.get_by_id(uid) is not None  # stable journal ownership
    assert user_store.verify_credentials('archivable','Synthetic-member-password-123') is None
    assert all(u.id!=uid for u in user_store.all_users())
    with pytest.raises(HTTPException) as missing:
        await api.archive_user(uid,api.UserArchiveRequest(confirm_username='archivable'),admin)
    assert missing.value.status_code==404
    with pytest.raises(HTTPException) as restore:
        await api.update_user(uid,api.UserEdit(username='archivable',active=True),admin)
    assert restore.value.status_code==422
    # The retired identity stays immutable, while a replacement account can
    # reuse the old username without inheriting grants or audit ownership.
    replacement=await api.add_user(api.UserEdit(
        username='archivable',password='Synthetic-replacement-password-123'),admin)
    assert replacement['id']!=uid
    assert user_store.get_by_id(uid).archived_at_ms is not None
    # A second worker may still cache the old pre-archive account. Login must
    # resolve the newly created account from SQLite, not the stale old name.
    from dataclasses import replace
    former=user_store.get_by_id(uid)
    user_store._users[uid]=replace(former,username='archivable',is_active=True,
                                   archived_at_ms=None,password_hash='synthetic-old-hash')
    recovered=user_store.verify_credentials('archivable','Synthetic-replacement-password-123')
    assert recovered and recovered.id==replacement['id']
    assert all(row.id!=uid for row in user_store.all_users())


@pytest.mark.asyncio
async def test_admin_cannot_remove_another_admin_or_self(admin):
    with pytest.raises(HTTPException) as blocked:
        await api.archive_user('default',api.UserArchiveRequest(confirm_username='primary'),admin)
    assert blocked.value.status_code==409
    assert user_store.get_by_id('default').is_active

@pytest.mark.asyncio
async def test_create_commits_identity_and_initial_access_together(admin):
    from app.services.auth import account_policy, configuration_policy
    body=api.UserCreate(username='configured-member',password='Synthetic-member-password-123',
        features={'kite':True,'radio':True,'tv':False},
        configuration={'brokers':{'visible':True,'grants':[{'action':'create','resource_id':'own','expires_at_ms':None}]},
                       'telegram':{'visible':True,'grants':[{'action':'recipients','resource_id':'own','expires_at_ms':None}]}})
    created=await api.add_user(body,admin)
    policy=account_policy.read(created['id'])
    assert policy.revision==1 and policy.features=={'kite':True,'radio':True,'tv':False}
    settings=configuration_policy.read(created['id'])
    assert settings['sections']['brokers']['visible']
    configuration_policy.require(created['id'],'brokers','create')
    configuration_policy.require(created['id'],'telegram','recipients')
    with pytest.raises(PermissionError):configuration_policy.require(created['id'],'integrations','test')
    with db._conn() as c:
        event=c.execute("SELECT * FROM auth_audit_events WHERE target_id=? AND action='user.add'",(created['id'],)).fetchone()
        assert event and 'Synthetic-member-password' not in str(dict(event))
        assert c.execute('SELECT COUNT(*) FROM auth_event_outbox WHERE user_id=?',(created['id'],)).fetchone()[0]==1

@pytest.mark.asyncio
async def test_invalid_initial_access_leaves_no_user_or_cache_entry(admin):
    body=api.UserCreate(username='invalid-config',password='Synthetic-member-password-123',
        features={'kite':True,'radio':False,'tv':False},
        configuration={'telegram':{'visible':True,'grants':[{'action':'reveal','resource_id':'own','expires_at_ms':None}]}})
    with pytest.raises(HTTPException) as rejected:await api.add_user(body,admin)
    assert rejected.value.status_code==422
    assert user_store.get_by_username('invalid-config') is None
    with db._conn() as c:assert not c.execute("SELECT 1 FROM users WHERE username='invalid-config'").fetchone()

@pytest.mark.asyncio
async def test_failed_initial_grant_rolls_back_identity_and_policy(admin):
    with db._conn() as c:c.execute("CREATE TRIGGER test_grant_failure BEFORE INSERT ON user_feature_grants BEGIN SELECT RAISE(ABORT,'synthetic disk write failure'); END")
    with pytest.raises(HTTPException):
        await api.add_user(api.UserCreate(username='rolled-back',password='Synthetic-member-password-123',features={'kite':True,'radio':True,'tv':True}),admin)
    assert user_store.get_by_username('rolled-back') is None
    with db._conn() as c:
        assert not c.execute("SELECT 1 FROM users WHERE username='rolled-back'").fetchone()
        assert c.execute("SELECT COUNT(*) FROM auth_audit_events WHERE action='user.add'").fetchone()[0]==0


def test_http_create_accepts_initial_access_and_new_user_can_authenticate(admin):
    from fastapi.testclient import TestClient
    from app.core import tokens
    from main import create_app
    stored=user_store.get_by_id(admin.user_id)
    token=tokens._mint(stored.id,stored.username,stored.role,stored.token_version,'access',900)
    client=TestClient(create_app(),headers={'Authorization':'Bearer '+token})
    response=client.post('/api/v1/auth/users',json={'username':'http-member','password':'Synthetic-member-password-123','role':'user','active':True,'features':{'kite':False,'radio':True,'tv':True},'configuration':{'integrations':{'visible':True,'grants':[{'action':'test','resource_id':'own','expires_at_ms':None}]}}})
    assert response.status_code==200,response.text
    assert 'Synthetic-member-password' not in response.text
    user=user_store.verify_credentials('http-member','Synthetic-member-password-123')
    assert user and user.id==response.json()['id']
    from app.services.auth import account_policy,configuration_policy
    assert account_policy.read(user.id).features=={'kite':False,'radio':True,'tv':True}
    configuration_policy.require(user.id,'integrations','test')


@pytest.mark.asyncio
async def test_admin_user_directory_returns_tiers_without_secrets(admin):
    basic=await api.add_user(api.UserCreate(
        username='basic-member', password='Synthetic-member-password-123',
        features={'kite':False,'radio':True,'tv':True},
        visibility={'kite':False,'radio':True,'tv':True}),admin)
    plus=await api.add_user(api.UserCreate(
        username='plus-member', password='Synthetic-member-password-123',
        features={'kite':True,'radio':True,'tv':True},
        configuration={'brokers':{'visible':True,'grants':[
            {'action':'create','resource_id':'own','expires_at_ms':None},
            {'action':'update','resource_id':'own','expires_at_ms':None}
        ]}}),admin)
    response=Response()
    users=(await api.list_users(response,admin))['users']
    by_id={user['id']:user for user in users}
    assert by_id[admin.user_id]['account_type']=='administrator'
    assert by_id[basic['id']]['account_type']=='sterling_basic'
    assert by_id[plus['id']]['account_type']=='sterling_pro_plus'
    assert 'password_hash' not in str(users)
    assert response.headers['Cache-Control']=='no-store, private'


@pytest.mark.asyncio
async def test_archive_migration_blocks_legacy_resurrection_and_is_idempotent(admin):
    created=await api.add_user(api.UserEdit(
        username='legacy-guard',password='Synthetic-member-password-123'),admin)
    uid=created['id']
    assert (await api.archive_user(uid,api.UserArchiveRequest(confirm_username='legacy-guard'),admin))['archived']
    # Re-running the additive migration must neither reset archived_at_ms nor
    # drop the guards when a worker restarts.
    user_store._init_table()
    with db._conn() as c:
        assert c.execute('SELECT archived_at_ms FROM users WHERE id=?',(uid,)).fetchone()['archived_at_ms'] is not None
    writes=[
        ('UPDATE users SET is_active=1 WHERE id=?',(uid,)),
        ('UPDATE users SET password_hash=? WHERE id=?',('synthetic-hash',uid)),
        ('DELETE FROM users WHERE id=?',(uid,)),
        ('INSERT OR REPLACE INTO users(id,username,password_hash,role,is_active,token_version,created_at_ms,updated_at_ms) '
         'VALUES(?,?,?,?,?,?,?,?)',(uid,'legacy-guard','synthetic-hash','user',1,1,1,1)),
    ]
    for statement,params in writes:
        with pytest.raises(sqlite3.IntegrityError):
            with db._conn() as c:
                c.execute(statement,params)
    with db._conn() as c:
        row=c.execute('SELECT is_active,password_hash,archived_at_ms FROM users WHERE id=?',(uid,)).fetchone()
        assert row and row['is_active']==0 and row['password_hash']==''
        assert row['archived_at_ms'] is not None


@pytest.mark.asyncio
async def test_archive_blocks_unknown_order_without_mutating_journal(admin):
    created=await api.add_user(api.UserEdit(
        username='pending-intent',password='Synthetic-member-password-123'),admin)
    uid=created['id']
    with db._conn() as c:
        c.execute("""INSERT INTO kite_order_intents (
           intent_key,uid,account_id,strategy_id,generation_id,signal_id,
           exchange,symbol,side,quantity,tag,state,created_ms,updated_ms)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
           ('synthetic-intent',uid,'removed-connection','test','g1','s1',
            'NFO','SYNTHETIC','SELL',1,'synthetic-unique-tag','UNKNOWN',1,1))
    with pytest.raises(HTTPException) as blocked:
        await api.archive_user(uid,api.UserArchiveRequest(confirm_username='pending-intent'),admin)
    assert blocked.value.status_code==409
    assert 'Unresolved broker order' in blocked.value.detail
    with db._conn() as c:
        assert c.execute("SELECT state FROM kite_order_intents WHERE uid=?",(uid,)).fetchone()['state']=='UNKNOWN'
        row=c.execute('SELECT is_active,archived_at_ms FROM users WHERE id=?',(uid,)).fetchone()
        assert row['is_active']==1 and row['archived_at_ms'] is None


@pytest.mark.asyncio
async def test_archive_rolls_back_identity_when_grant_revocation_fails(admin):
    created=await api.add_user(api.UserEdit(
        username='rollback-archive',password='Synthetic-member-password-123'),admin)
    uid=created['id']
    with db._conn() as c:
        c.execute("""CREATE TRIGGER injected_revoke_failure
            BEFORE UPDATE ON user_feature_grants
            BEGIN SELECT RAISE(ABORT,'synthetic grant storage error'); END""")
    with pytest.raises(HTTPException) as failed:
        await api.archive_user(uid,api.UserArchiveRequest(confirm_username='rollback-archive'),admin)
    assert failed.value.status_code==503
    with db._conn() as c:
        row=c.execute('SELECT username,is_active,password_hash,archived_at_ms FROM users WHERE id=?',(uid,)).fetchone()
        assert row['username']=='rollback-archive'
        assert row['is_active']==1 and row['password_hash'] and row['archived_at_ms'] is None
        assert not c.execute("SELECT 1 FROM auth_audit_events WHERE target_id=? AND action='user.archive'",(uid,)).fetchone()
    assert user_store.get_by_id(uid).is_active


@pytest.mark.asyncio
async def test_legacy_delete_still_suspends_without_archiving(admin):
    created=await api.add_user(api.UserEdit(
        username='old-pwa-user',password='Synthetic-member-password-123'),admin)
    uid=created['id']
    result=await api.delete_user(uid,admin)
    assert result['ok'] and not result['user']['active']
    assert result.get('archived') is not True
    with db._conn() as c:
        row=c.execute('SELECT archived_at_ms,password_hash FROM users WHERE id=?',(uid,)).fetchone()
        assert row['archived_at_ms'] is None
        assert row['password_hash']
    assert any(u.id==uid for u in user_store.all_users())
    restored=await api.update_user(uid,api.UserEdit(username='old-pwa-user',active=True),admin)
    assert restored['active']


def test_http_legacy_delete_and_archive_have_distinct_semantics(admin):
    from fastapi.testclient import TestClient
    from app.core import tokens
    from main import create_app
    stored=user_store.get_by_id(admin.user_id)
    token=tokens._mint(stored.id,stored.username,stored.role,stored.token_version,'access',900)
    client=TestClient(create_app(),headers={'Authorization':'Bearer '+token})
    created=client.post('/api/v1/auth/users',json={
        'username':'http-removal','password':'Synthetic-member-password-123',
        'role':'user','active':True})
    assert created.status_code==200,created.text
    uid=created.json()['id']
    legacy=client.delete('/api/v1/auth/users/'+uid)
    assert legacy.status_code==200 and legacy.json()['user']['active'] is False
    assert legacy.json().get('archived') is not True
    assert user_store.get_by_id(uid).archived_at_ms is None

    # Exact username is a second server-side confirmation. A stale or
    # malformed client cannot accidentally archive a different identity.
    wrong=client.post('/api/v1/auth/users/'+uid+'/archive',
                      json={'confirm_username':'wrong-account'})
    assert wrong.status_code==409
    assert user_store.get_by_id(uid).archived_at_ms is None
    archived=client.post('/api/v1/auth/users/'+uid+'/archive',
                         json={'confirm_username':'http-removal'})
    assert archived.status_code==200,archived.text
    assert archived.json()['archived'] is True
    assert user_store.get_by_id(uid).archived_at_ms is not None
