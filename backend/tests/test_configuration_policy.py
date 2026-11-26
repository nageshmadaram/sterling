"""Delegation and legacy API denial: disposable DBs, synthetic providers only."""
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from fastapi import FastAPI

from app.core.auth import UserContext, get_current_user
from app.services import db
from app.services.auth import account_policy, configuration_policy as policy, user_store
from app.api.v1.endpoints import settings_capabilities, kite, kite_telegram, kite_login_credentials, truedata
from app.services.exchanges.kite.models import KiteAccountCreateRequest, KiteAccountUpdate


@pytest.fixture
def identities(tmp_path, monkeypatch):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path / 'configuration.db'))
    assert db.init()
    user_store._init_table()
    monkeypatch.setattr(user_store, '_users', {})
    user_store.add('primary', 'Synthetic-password-123', role='admin', user_id='default')
    user_store.add('member', 'Synthetic-password-123', user_id='member')
    user_store.add('other', 'Synthetic-password-123', user_id='other')
    return UserContext(user_id='default', role='admin'), UserContext(user_id='member')


def grant(section='brokers', action='update', resource='own', **kwargs):
    revision = policy.read('member')['revision']
    return policy.replace_section('default', 'member', section, visible=True,
        grants=[{'action': action, 'resource_id': resource, 'expires_at_ms': None}], expected_revision=revision, **kwargs)


def test_default_hidden_and_independent_sections(identities):
    assert all(not s['visible'] for s in policy.read('member')['sections'].values())
    grant()
    policy.require('member', 'brokers', 'update', 'assigned')
    for section in ('telegram', 'integrations'):
        with pytest.raises(PermissionError):
            policy.require('member', section, 'update')
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'create')
    with pytest.raises(PermissionError):
        policy.require('other', 'brokers', 'update')
    assert not account_policy.read('member').features['kite']


def test_scopes_expiry_revocation_and_no_reveal(identities):
    grant(resource='one')
    policy.require('member', 'brokers', 'update', 'one')
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'update', 'two')
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'reveal', 'one')
    with db._conn() as c:
        c.execute("UPDATE user_configuration_grants SET expires_at_ms=1 WHERE user_id='member'")
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'update', 'one')
    grant()
    policy.replace_section('default', 'member', 'brokers', visible=False, grants=[], expected_revision=2)
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'update', 'one')
    # Even administrators cannot use the old raw reveal route without challenge infrastructure.
    with pytest.raises(PermissionError, match='MFA'):
        policy.require('default', 'brokers', 'reveal')


def test_only_current_designated_admin_can_delegate(identities):
    with pytest.raises(PermissionError):
        policy.replace_section('member', 'member', 'brokers', visible=True, grants=[], expected_revision=0)
    with pytest.raises(ValueError):
        policy.replace_section('default', 'default', 'brokers', visible=False, grants=[], expected_revision=0)
    grant()
    with pytest.raises(account_policy.PolicyConflict):
        policy.replace_section('default', 'member', 'brokers', visible=False, grants=[], expected_revision=0)
    with db._conn() as c:
        c.execute("UPDATE users SET is_active=0 WHERE id='member'")
    with pytest.raises(PermissionError):
        policy.require('member', 'brokers', 'update')


@pytest.mark.parametrize('action,resource', [('reveal','own'),('update','*'),('update','global'),('create','one')])
def test_ineligible_scope_rejected(identities, action, resource):
    with pytest.raises(ValueError):
        grant(action=action, resource=resource)
    assert policy.read('member')['revision'] == 0


def test_audit_failure_rolls_back_and_features_share_revision(identities):
    account_policy.set_features('default', 'member', {'kite': True, 'tv': False, 'radio': False}, 0)
    grant()
    assert account_policy.read('member').revision == 2
    with db._conn() as c:
        c.execute("CREATE TRIGGER reject_configuration_audit BEFORE INSERT ON auth_audit_events BEGIN SELECT RAISE(ABORT,'synthetic'); END")
    with pytest.raises(account_policy.PolicyUnavailable):
        policy.replace_section('default', 'member', 'brokers', visible=False, grants=[], expected_revision=2)
    assert policy.read('member')['revision'] == 2
    policy.require('member', 'brokers', 'update')
    with db._conn() as c:
        assert c.execute('SELECT COUNT(*) FROM auth_event_outbox').fetchone()[0] == 2
        events = json.dumps([dict(r) for r in c.execute('SELECT * FROM auth_audit_events')])
    assert 'Synthetic-password' not in events


@pytest.mark.asyncio
async def test_legacy_broker_writes_rejected_before_provider_lookup(identities, monkeypatch):
    admin, member = identities
    def forbidden(*args, **kwargs):
        raise AssertionError('Unauthorized request touched broker store')
    monkeypatch.setattr(kite.kite_accounts, 'get', forbidden)
    monkeypatch.setattr(kite.kite_accounts, 'add', forbidden)
    for operation in (
        lambda: kite.add_account(KiteAccountCreateRequest(label='A', api_key='synthetic', api_secret='synthetic'), member),
        lambda: kite.update_account('one', KiteAccountUpdate(label='Changed'), member),
        lambda: kite.delete_account('one', False, member),
        lambda: kite.reveal_account_credentials('one', Response(), member),
        lambda: kite.reveal_account_credentials('one', Response(), admin),
        lambda: kite_login_credentials.save_credentials('one', kite_login_credentials.LoginCredentials(username='AA001', password='synthetic'), Response(), member),
        lambda: kite_login_credentials.remove_credentials('one', member),
    ):
        with pytest.raises(HTTPException) as denied:
            await operation()
        assert denied.value.status_code == 403


def allow_kite_login(user_id='member', enabled=True):
    """The administrator's single per-user switch for Kite credentials and login."""
    from app.services.auth import account_policy
    current = account_policy.read(user_id)
    if enabled and not current.features['kite']:
        account_policy.set_features('default', user_id, {**current.features, 'kite': True}, current.revision)
    account_policy.set_kite_login_access('default', user_id, enabled=enabled, expires_at_ms=None,
                                         expected_revision=account_policy.read(user_id).revision)


@pytest.mark.asyncio
async def test_kite_login_switch_alone_governs_own_broker_credentials(identities, monkeypatch):
    """One administrator switch: on -> the user manages their own credentials;
    off -> add, edit and remove are all refused, whatever broker grants exist."""
    _, member = identities
    grant(resource='one')  # a legacy broker grant on its own is not enough
    def forbidden(*args, **kwargs):
        raise AssertionError('Unauthorized request touched broker store')
    monkeypatch.setattr(kite.kite_accounts, 'get', forbidden)
    monkeypatch.setattr(kite.kite_accounts, 'add', forbidden)
    for operation in (
        lambda: kite.add_account(KiteAccountCreateRequest(label='A', api_key='synthetic', api_secret='synthetic'), member),
        lambda: kite.update_account('one', KiteAccountUpdate(label='Changed'), member),
        lambda: kite.delete_account('one', False, member),
    ):
        with pytest.raises(HTTPException) as denied:
            await operation()
        assert denied.value.status_code == 403

    allow_kite_login()
    # Switched on: no broker grant is needed, and accounts are still looked up
    # under the caller's own id, so another user's account is simply not found.
    seen = []
    monkeypatch.setattr(kite.kite_accounts, 'get', lambda uid, aid: seen.append(uid) or None)
    for account_id in ('one', 'two'):
        with pytest.raises(HTTPException) as not_owned:
            await kite.update_account(account_id, KiteAccountUpdate(label='Changed'), member)
        assert not_owned.value.status_code == 404
        with pytest.raises(HTTPException) as not_owned:
            await kite.delete_account(account_id, False, member)
        assert not_owned.value.status_code == 404
    assert set(seen) == {'member'}

    allow_kite_login(enabled=False)
    with pytest.raises(HTTPException) as revoked:
        await kite.update_account('one', KiteAccountUpdate(label='Changed'), member)
    assert revoked.value.status_code == 403


@pytest.mark.asyncio
async def test_telegram_scopes_do_not_allow_shared_token_or_test(identities, monkeypatch):
    _, member = identities
    grant(section='telegram', action='recipients', resource='target')
    calls = []
    monkeypatch.setattr(kite_telegram.store, 'update', lambda *a, **kw: calls.append(kw) or None)
    with pytest.raises(HTTPException) as missing:
        await kite_telegram.update_target('target', kite_telegram.TargetPatch(chat_id='123'), member)
    assert missing.value.status_code == 404
    assert len(calls) == 1
    with pytest.raises(HTTPException) as token:
        await kite_telegram.update_target('target', kite_telegram.TargetPatch(bot_token='synthetic'), member)
    assert token.value.status_code == 403 and len(calls) == 1
    with pytest.raises(HTTPException) as send:
        await kite_telegram.test_target('target', member)
    assert send.value.status_code == 403
    with pytest.raises(HTTPException):
        await kite_telegram.create_target(kite_telegram.TargetIn(label='A', bot_token='synthetic', chat_id='123'), member)


@pytest.mark.asyncio
async def test_provider_configuration_default_denied(identities):
    _, member = identities
    with pytest.raises(HTTPException) as denied:
        await truedata.list_credentials(member)
    assert denied.value.status_code == 403


def test_http_contract_and_simulation_cannot_inherit_authority(identities):
    admin, member = identities
    app = FastAPI()
    app.include_router(settings_capabilities.router, prefix='/api/v1')
    app.dependency_overrides[get_current_user] = lambda: member
    client = TestClient(app)
    response = client.get('/api/v1/settings/capabilities')
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store, private'
    assert not response.json()['sections']['brokers']['visible']
    body = {'section': 'brokers', 'visible': True, 'grants': [], 'expected_revision': 0}
    assert client.put('/api/v1/auth/users/member/configuration-access', json=body).status_code == 403
    app.dependency_overrides[get_current_user] = lambda: admin
    assert client.put('/api/v1/auth/users/member/configuration-access', json=body).status_code == 200
    assert client.put('/api/v1/auth/users/member/configuration-access', json=body).status_code == 409
    assert client.put('/api/v1/auth/users/member/configuration-access', json={**body, 'role': 'admin'}).status_code == 422
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id='SIM', role='admin', view='simulation', owner_uid='default')
    assert client.get('/api/v1/settings/capabilities').status_code == 403


def test_unavailable_policy_does_not_fall_back_to_owner_or_role(identities, monkeypatch):
    monkeypatch.setattr(db, '_available', False)
    with pytest.raises(account_policy.PolicyUnavailable):
        policy.require('default', 'brokers', 'update')


@pytest.mark.asyncio
async def test_revocation_during_broker_safety_probe_prevents_the_write(identities, monkeypatch):
    _, member = identities
    grant(resource='one')
    account = SimpleNamespace(id='one', is_paper=False)
    monkeypatch.setattr(kite.kite_accounts, 'get', lambda *a: account)
    async def probe(*args, **kwargs):
        policy.replace_section('default', 'member', 'brokers', visible=False, grants=[], expected_revision=1)
    monkeypatch.setattr(kite, '_require_account_detachable', probe)
    writes = []
    monkeypatch.setattr(kite.kite_accounts, 'update', lambda *a: writes.append(a))
    with pytest.raises(HTTPException) as denied:
        await kite.update_account('one', KiteAccountUpdate(api_key='synthetic-replacement'), member)
    assert denied.value.status_code == 403
    assert not writes


@pytest.mark.asyncio
async def test_all_provider_credential_writes_are_default_denied(identities, monkeypatch):
    _, member = identities
    from app.services.providers.truedata.models import TrueDataCredentialCreate, TrueDataCredentialUpdate
    writes = []
    monkeypatch.setattr(truedata.truedata_service, 'add', lambda *a: writes.append(a))
    for operation in (
        lambda: truedata.add_credentials(TrueDataCredentialCreate(label='A', username='synthetic', password='synthetic'), member),
        lambda: truedata.update_credentials('one', TrueDataCredentialUpdate(label='A'), member),
        lambda: truedata.delete_credentials('one', member),
        lambda: truedata.update_settings(truedata.TrueDataSettingsModel(data_source='yahoo'), member),
        lambda: truedata.run_diagnostics(None, member),
    ):
        with pytest.raises(HTTPException) as denied:
            await operation()
        assert denied.value.status_code == 403
    assert not writes


def test_github_viewers_connect_their_own_accounts_but_cannot_edit_shared_merge_app(identities, monkeypatch):
    from app.api.v1.endpoints import pull_request_report as report
    from app.services import github_delivery as g
    admin, member = identities
    shared_calls=[]
    own_calls=[]
    monkeypatch.setattr(report.app_connection, 'configure', lambda *a: shared_calls.append(a))
    monkeypatch.setattr(report.app_connection, 'disconnect', lambda: shared_calls.append('shared-disconnect'))
    monkeypatch.setattr(report.user_oauth, 'status', lambda uid: {
        'connected': True, 'configured': True, 'can_connect': True,
        'login': 'synthetic-' + uid, 'error': None})
    monkeypatch.setattr(report.user_oauth, 'start', lambda uid:
        ('https://github.com/login/oauth/authorize?client_id=Iv1.synthetic&state=mock',
         'nonce' + 'x' * 39))
    monkeypatch.setattr(report.user_oauth, 'disconnect', lambda uid:
        own_calls.append(uid) or {'connected': False})
    monkeypatch.setattr(g,'runtime_snapshot',lambda:{})
    monkeypatch.setattr(g,'repository_snapshot',lambda uid:{'owner':uid})
    app=FastAPI();app.include_router(report.router,prefix='/api/v1')
    actor=[member];app.dependency_overrides[get_current_user]=lambda:actor[0]
    body={'client_id':'Iv1.sharedClient','private_key':'synthetic-key'}
    with TestClient(app) as client:
        assert client.get('/api/v1/ops/github-connection').json()['access_allowed'] is False
        assert client.post('/api/v1/ops/github-connection/start').status_code==403
        # Administrator grants viewing, NOT configuration of a shared secret.
        grant(section='integrations',action='create')
        grant(section='integrations',action='update',resource='github')
        grant(section='integrations',action='merge',resource='github')
        # Even broad integration grants do not unlock Releases.
        assert client.get('/api/v1/ops/github-connection').json()['access_allowed'] is False
        assert client.post('/api/v1/ops/github-connection/start').status_code==403
        policy.replace_section('default','member','releases',visible=True,grants=[],
                               expected_revision=policy.read('member')['revision'])
        status=client.get('/api/v1/ops/github-connection')
        assert status.headers['cache-control']=='no-store, private'
        assert status.json()['connected'] and not status.json()['can_configure'] and not status.json()['can_merge']
        assert status.json()['login']=='synthetic-member'
        assert client.get('/api/v1/ops/delivery-view').json()['github']=={'owner':'member'}
        assert client.post('/api/v1/ops/github-connection/start').status_code==200
        assert client.delete('/api/v1/ops/github-connection').status_code==200
        assert own_calls==['member']
        # Role strings and broad integration grants cannot authorize shared
        # App private keys, merge authority or another user's credentials.
        for impersonated in [member, UserContext(user_id='member', role='admin'),
                             UserContext(user_id='sim:default',role='admin',
                                         view='simulation',owner_uid='default')]:
            actor[0]=impersonated
            assert client.put('/api/v1/ops/github-connection/config',json=body).status_code==403
            assert client.put('/api/v1/ops/github-connections/member',json=body).status_code==403
        actor[0]=admin
        assert client.put('/api/v1/ops/github-connection/config',json=body).status_code==200
        assert client.post('/api/v1/ops/github-connection/start').status_code==200
        assert client.post('/api/v1/ops/github-connection/poll').status_code==410
        assert client.delete('/api/v1/ops/github-connection').status_code==200
        assert shared_calls==[('Iv1.sharedClient','synthetic-key')]
        assert own_calls==['member','default']
        actor[0]=member
        policy.replace_section('default','member','releases',visible=False,grants=[],
                               expected_revision=policy.read('member')['revision'])
        assert client.get('/api/v1/ops/delivery-view').status_code==403
        assert client.post('/api/v1/ops/github-connection/start').status_code==403
        assert client.delete('/api/v1/ops/github-connection').status_code==403
        assert client.get('/api/v1/ops/github-connection').json()['access_allowed'] is False


def test_github_configuration_routes_use_scoped_policy_and_unrelated_ops_keep_feature_guard():
    from app.core.feature_access import route_policy
    for path in ["/api/v1/ops/github-connection", "/api/v1/ops/github-connection/config", "/api/v1/ops/github-connection/start", "/api/v1/ops/github-connection/poll", "/api/v1/ops/github-connections/member"]:
        assert route_policy(path, "PUT") == "configuration"
    assert route_policy("/api/v1/ops/delivery-view", "GET") == "configuration"
    assert route_policy("/api/v1/ops/unknown", "POST") == "kite"


def test_github_merge_is_a_separate_revocable_grant(identities):
    grant(section="integrations",action="update")
    with pytest.raises(PermissionError):policy.require("member","integrations","merge","github")
    grant(section="integrations",action="merge",resource="github")
    policy.require("member","integrations","merge","github")
    with pytest.raises(PermissionError):policy.require("member","integrations","merge","other")
    policy.replace_section("default","member","integrations",visible=False,grants=[],expected_revision=policy.read("member")["revision"])
    with pytest.raises(PermissionError):policy.require("member","integrations","merge","github")


def test_merge_permission_migration_preserves_legacy_grants_without_enabling_merge(identities):
    grant(section="integrations",action="update")
    with db._conn() as c:
        original=c.execute("SELECT sql FROM sqlite_master WHERE name='user_configuration_grants'").fetchone()['sql']
        c.execute("ALTER TABLE user_configuration_grants RENAME TO current_grants")
        c.execute(original.replace(",'merge'", ""))
        c.execute("INSERT INTO user_configuration_grants SELECT * FROM current_grants")
        c.execute("DROP TABLE current_grants")
        policy.migrate(c)
        policy.migrate(c)
    policy.require("member","integrations","update")
    with pytest.raises(PermissionError):policy.require("member","integrations","merge","github")


def test_merge_endpoint_requires_separate_grant_and_denies_revoked_calls(identities,monkeypatch):
    from app.api.v1.endpoints import pull_request_report as report
    from app.services import github_merge
    admin,member=identities
    calls=[]
    monkeypatch.setattr(github_merge,'merge',lambda *args:calls.append(args) or {'status':'merged','merge_sha':'b'*40})
    monkeypatch.setattr(github_merge,'public_preview',lambda *args:{'can_merge':True})
    app=FastAPI();app.include_router(report.router,prefix='/api/v1')
    actor=[member];app.dependency_overrides[get_current_user]=lambda:actor[0]
    data={'expected_head_sha':'a'*40,'manual_ci':True,'reason':'CI execution unavailable today'}
    with TestClient(app) as client:
        assert client.post('/api/v1/ops/github-merge/542',json=data).status_code==403
        grant(section='integrations',action='update')
        assert client.get('/api/v1/ops/github-merge/542').status_code==403
        grant(section='integrations',action='merge',resource='github')
        assert client.post('/api/v1/ops/github-merge/542',json={**data,'force':True}).status_code==422
        assert client.post('/api/v1/ops/github-merge/542',json=data).status_code==403
        assert not calls
        actor[0]=admin
        assert client.post('/api/v1/ops/github-merge/542',json=data).status_code==200
        assert calls==[('default',542,'a'*40,True,'CI execution unavailable today')]
        actor[0]=member
        policy.replace_section('default','member','integrations',visible=False,grants=[],expected_revision=policy.read('member')['revision'])
        assert client.post('/api/v1/ops/github-merge/542',json=data).status_code==403
        assert len(calls)==1
