"""Hermetic native broker login tests; no operator DB or real provider network."""
from urllib.parse import parse_qs, urlsplit
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.auth import UserContext, get_current_user
from app.services import db
from app.services.brokers import store, providers
from app.services.auth import user_store
from app.api.v1.endpoints.brokers import router
from tests.feature_grants import grant_kite


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path / 'native_brokers_test.db'))
    monkeypatch.setattr(db, '_available', True)
    monkeypatch.setenv('STERLING_SECRET_KEY', 'native-fixture-encryption-' + 'a' * 48)
    monkeypatch.setenv('STERLING_BROKER_PUBLIC_ORIGIN', 'http://testserver')
    # Use an actual loopback allowed origin; TestClient still reaches callbacks
    # by their path, and never follows the final browser redirect externally.
    monkeypatch.setenv('STERLING_BROKER_PUBLIC_ORIGIN', 'http://127.0.0.1:5173')
    monkeypatch.setattr(user_store, '_users', {})
    monkeypatch.setattr(user_store, '_loaded', False)
    user_store.bootstrap()
    grant_kite('alice', 'bob')
    store.grant('default', 'alice', True, None, 0)
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    current = {'user': UserContext('alice')}
    app.dependency_overrides[get_current_user] = lambda: current['user']
    calls = []
    client_type = httpx.AsyncClient

    def remote(request):
        calls.append(request)
        if request.url.path.endswith('/authorization/token'):
            return httpx.Response(200, json={'access_token': 'synthetic-upstox-session'})
        if request.url.path.endswith('/validate-authcode'):
            return httpx.Response(200, json={'s': 'ok', 'access_token': 'synthetic-fyers-session'})
        if request.url.host == 'api.upstox.com' and request.url.path.endswith('/profile'):
            return httpx.Response(200, json={'status': 'success', 'data': {'user_id': 'CLIENT1'}})
        if request.url.host == 'api-t1.fyers.in' and request.url.path.endswith('/profile'):
            return httpx.Response(200, json={'s': 'ok', 'data': {'fy_id': 'CLIENT1'}})
        if request.url.host == 'api.dhan.co' and request.url.path.endswith('/profile'):
            return httpx.Response(200, json={'dhanClientId': 'CLIENT1'})
        raise AssertionError('Unexpected provider network path: ' + str(request.url))

    transport = {'handler': remote}

    def client(**kwargs):
        assert kwargs['trust_env'] is False and kwargs['follow_redirects'] is False
        return client_type(transport=httpx.MockTransport(lambda r: transport['handler'](r)), **kwargs)

    monkeypatch.setattr(providers.httpx, 'AsyncClient', client)
    return TestClient(app), current, calls, transport


def create(http, broker='upstox', client='CLIENT1'):
    response = http.post('/api/v1/brokers', json={'broker': broker, 'label': 'Research account',
        'expected_client': client, 'api_key': 'synthetic-app-key', 'api_secret': 'synthetic-app-secret'})
    assert response.status_code == 200, response.text
    return response.json()


def start(http, account):
    response = http.post('/api/v1/brokers/' + account['id'] + '/login', json={'revision': account['revision']})
    assert response.status_code == 200, response.text
    return response.json(), parse_qs(urlsplit(response.json()['login_url']).query)['state'][0]


@pytest.mark.parametrize('broker,code_key', [('upstox', 'code'), ('fyers', 'auth_code')])
def test_native_oauth_roundtrip_and_encrypted_owned_session(setup, broker, code_key):
    http, current, calls, _ = setup
    account = create(http, broker)
    login, state = start(http, account)
    assert urlsplit(login['login_url']).hostname in ('api.upstox.com', 'api-t1.fyers.in')
    callback = http.get('/api/v1/brokers/oauth/' + broker + '/callback', params={'state': state, code_key: 'one-use-code'}, follow_redirects=False)
    assert callback.status_code == 303 and callback.headers['location'].endswith('broker_result=connected')
    listing = http.get('/api/v1/brokers').json()
    assert listing['owner_id'] == 'alice'
    assert listing['connections'][0]['status'] == 'connected'
    assert listing['connections'][0]['research_only'] is True
    text = json.dumps(listing)
    for secret in ['synthetic-app-key', 'synthetic-app-secret', 'synthetic-upstox-session', 'synthetic-fyers-session']:
        assert secret not in text
    with db.connection() as c:
        row = c.execute('SELECT credentials_enc,token_enc FROM broker_connections').fetchone()
        assert row['credentials_enc'].startswith('fernet:') and row['token_enc'].startswith('fernet:')
        assert 'synthetic' not in row['credentials_enc'] + row['token_enc']
    assert len(calls) == 2
    replay = http.get('/api/v1/brokers/oauth/' + broker + '/callback', params={'state': state, code_key: 'one-use-code'}, follow_redirects=False)
    assert replay.headers['location'].endswith('broker_result=failed')
    assert len(calls) == 2
    assert http.get('/api/v1/brokers').json()['connections'][0]['status'] == 'connected'
    current['user'] = UserContext('bob')
    assert http.get('/api/v1/brokers').json()['connections'] == []
    assert http.post('/api/v1/brokers/' + account['id'] + '/verify', json={'revision': 3}).status_code == 403


def test_cookie_and_state_are_both_required_before_exchange(setup):
    http, _, calls, _ = setup
    account = create(http)
    _, state = start(http, account)
    cookie_name = 'sterling_broker_' + state[:16]
    cookie = http.cookies.get(cookie_name)
    http.cookies.clear()
    result = http.get('/api/v1/brokers/oauth/upstox/callback', params={'state': state, 'code': 'authorization-code'}, follow_redirects=False)
    assert result.headers['location'].endswith('broker_result=failed') and calls == []
    http.cookies.set(cookie_name, cookie, path='/api/v1/brokers/oauth')
    result = http.get('/api/v1/brokers/oauth/upstox/callback', params={'state': state, 'code': 'authorization-code'}, follow_redirects=False)
    assert result.headers['location'].endswith('broker_result=connected')


def test_mismatched_client_never_saves_session(setup):
    http, _, _, _ = setup
    account = create(http, 'dhan', 'DIFFERENT')
    result = http.post('/api/v1/brokers/' + account['id'] + '/token', json={'revision': account['revision'], 'access_token': 'synthetic-dhan-session'})
    assert result.status_code == 403
    assert http.get('/api/v1/brokers').json()['connections'][0]['status'] == 'reconnect_required'
    with db.connection() as c:
        assert c.execute('SELECT token_enc FROM broker_connections').fetchone()[0] == ''


def test_dhan_profile_verified_and_revision_conflicts(setup):
    http, _, calls, _ = setup
    account = create(http, 'dhan')
    path = '/api/v1/brokers/' + account['id']
    result = http.post(path + '/token', json={'revision': 1, 'access_token': 'synthetic-dhan-session'})
    assert result.status_code == 200 and result.json()['status'] == 'connected'
    assert http.post(path + '/disconnect', json={'revision': 1}).status_code == 409
    revision = result.json()['revision']
    verified = http.post(path + '/verify', json={'revision': revision})
    assert verified.status_code == 200
    disconnected = http.post(path + '/disconnect', json={'revision': verified.json()['revision']})
    assert disconnected.status_code == 200
    assert len(calls) == 2
    assert all(r.url.path == '/v2/profile' for r in calls)


def test_grants_are_separate_from_kite_and_revocation_during_oauth_fails_closed(setup):
    http, current, calls, transport = setup
    current['user'] = UserContext('bob')
    assert http.post('/api/v1/brokers', json={'broker': 'dhan', 'label': 'No grant', 'expected_client': 'CLIENT1'}).status_code == 403
    current['user'] = UserContext('alice')
    account = create(http)
    _, state = start(http, account)
    original = transport['handler']

    def revoke(request):
        response = original(request)
        if request.url.path.endswith('/profile'):
            store.grant('default', 'alice', False, None, 1)
        return response

    transport['handler'] = revoke
    response = http.get('/api/v1/brokers/oauth/upstox/callback', params={'state': state, 'code': 'one-use-code'}, follow_redirects=False)
    assert response.headers['location'].endswith('broker_result=failed')
    assert len(calls) == 2
    row = store.list_owned('alice')[0]
    assert row['status'] != 'connected'
    # Clearing one's own credentials remains available after grant revocation.
    assert http.delete('/api/v1/brokers/' + account['id'], params={'revision': row['revision']}).status_code == 200


@pytest.mark.parametrize('user', [UserContext('default', role='admin'), UserContext('sim:alice', view='simulation', owner_uid='alice')])
def test_administrator_and_simulation_cannot_authenticate_broker(setup, user):
    http, current, calls, _ = setup
    current['user'] = user
    response = http.post('/api/v1/brokers', json={'broker': 'dhan', 'label': 'Denied', 'expected_client': 'CLIENT1'})
    assert response.status_code == 403 and calls == []


def test_validation_and_provider_errors_do_not_echo_credentials(setup):
    http, _, calls, transport = setup
    secret = 'do-not-reflect-this-private-session'
    result = http.post('/api/v1/brokers', json={'broker': secret, 'access_token': secret, 'api_secret': secret})
    assert result.status_code == 422 and secret not in result.text
    account = create(http, 'dhan')
    transport['handler'] = lambda request: httpx.Response(403, json={'message': secret, 'access_token': secret})
    result = http.post('/api/v1/brokers/' + account['id'] + '/token', json={'revision': 1, 'access_token': secret})
    assert result.status_code == 422 and secret not in result.text


def test_expired_attempt_and_newer_login_reject_old_callbacks(setup, monkeypatch):
    http, _, calls, _ = setup
    account = create(http)
    login, state = start(http, account)
    later = store.now_ms() + 600001
    monkeypatch.setattr(store, 'now_ms', lambda: later)
    result = http.get('/api/v1/brokers/oauth/upstox/callback', params={'state': state, 'code': 'old-code'}, follow_redirects=False)
    assert result.headers['location'].endswith('broker_result=failed') and calls == []


def test_strong_secret_required_and_storage_failure_is_visible(setup, monkeypatch):
    http, _, calls, _ = setup
    monkeypatch.delenv('STERLING_SECRET_KEY')
    result = http.post('/api/v1/brokers', json={'broker': 'dhan', 'label': 'No encryption', 'expected_client': 'CLIENT1'})
    assert result.status_code == 503 and calls == []
    monkeypatch.setattr(db, '_available', False)
    assert http.get('/api/v1/brokers').status_code == 503


def test_verification_rate_budget_and_permission_cas(setup):
    http, _, _, _ = setup
    account = create(http)
    for _ in range(10):
        row = store.owned('alice', account['id'])
        store.begin('alice', account['id'], row['revision'])
    with pytest.raises(store.BrokerError, match='Too many'):
        row = store.owned('alice', account['id'])
        store.begin('alice', account['id'], row['revision'])
    with pytest.raises(store.Conflict):
        store.grant('default', 'alice', False, None, 0)
    with pytest.raises(store.Denied):
        store.grant('bob', 'alice', True, None, 1)


def test_rotating_credentials_keeps_source_identity_but_disconnects_session(setup):
    http, _, _, _ = setup
    account = create(http)
    connected = store.save_session('alice', account['id'], 1, 'synthetic-upstox-token', 'CLIENT1')
    result = http.patch('/api/v1/brokers/' + account['id'], json={
        'revision': connected['revision'], 'label': 'Renamed research', 'api_secret': 'rotated-synthetic-secret'})
    assert result.status_code == 200, result.text
    assert result.json()['status'] == 'disconnected' and result.json()['id'] == account['id']
    row = store.owned('alice', account['id'], credentials=True)
    assert row['token'] is None and row['credentials']['api_secret'] == 'rotated-synthetic-secret'
    assert row['credentials']['api_key'] == 'synthetic-app-key'
    assert row['expected_client'] == 'CLIENT1'
    assert 'rotated-synthetic-secret' not in result.text
    assert http.patch('/api/v1/brokers/' + account['id'], json={'revision': 1, 'label': 'Stale'}).status_code == 409


def test_connection_edit_cannot_reassign_client_or_preserve_pending_callback(setup):
    http, _, calls, _ = setup
    account = create(http)
    login, state = start(http, account)
    assert http.patch('/api/v1/brokers/' + account['id'], json={
        'revision': login['revision'], 'expected_client': 'OTHER-CLIENT'}).status_code == 422
    changed = http.patch('/api/v1/brokers/' + account['id'], json={
        'revision': login['revision'], 'label': 'Updated name'})
    assert changed.status_code == 200 and changed.json()['status'] == 'disconnected'
    result = http.get('/api/v1/brokers/oauth/upstox/callback', params={'state': state, 'code': 'old-code'}, follow_redirects=False)
    assert result.headers['location'].endswith('broker_result=failed') and calls == []


def test_administrator_permission_roster_reads_persisted_users_without_process_cache(setup):
    http, current, _, _ = setup
    current['user'] = UserContext('default', role='admin')
    result = http.get('/api/v1/brokers/access/users')
    assert result.status_code == 200, result.text
    users = {u['id']: u for u in result.json()['users']}
    assert set(users) == {'alice', 'bob'}
    assert users['alice']['enabled'] is True and users['bob']['enabled'] is False
    assert users['alice']['revision'] == 1


@pytest.mark.parametrize('fault', ['weak-jwt', 'same-keys', 'unusable-admin'])
def test_native_authority_requires_full_live_posture_not_just_encryption(setup, monkeypatch, fault):
    http, _, calls, _ = setup
    if fault == 'weak-jwt':
        monkeypatch.setenv('STERLING_JWT_SECRET', 'weak')
    elif fault == 'same-keys':
        import os
        monkeypatch.setenv('STERLING_JWT_SECRET', os.environ['STERLING_SECRET_KEY'])
    else:
        with db.connection() as c:
            c.execute("UPDATE users SET password_hash='' WHERE id='default'")
    result = http.post('/api/v1/brokers', json={'broker': 'dhan', 'label': 'Native broker', 'expected_client': 'CLIENT1'})
    assert result.status_code == 503 and calls == []


def test_native_credentials_participate_in_existing_authority_and_integrity_guards(setup):
    from app.core.native_broker_authority import native_broker_authority_present
    from app.core.auth import _live_account_exists
    from app.core import security
    http, _, _, _ = setup
    assert native_broker_authority_present() is False
    account = create(http)
    assert native_broker_authority_present() and _live_account_exists()
    security.validate_live_security()
    with db.connection() as c:
        c.execute("UPDATE broker_connections SET token_enc='plaintext-bad-token' WHERE id=?", (account['id'],))
    with pytest.raises(RuntimeError, match='unencrypted'):
        security.validate_live_security()
    row = store.read_owned('alice', account['id'])
    # Removing one's own credentials does not require decrypting a corrupt row.
    assert http.delete('/api/v1/brokers/' + account['id'], params={'revision': row['revision']}).status_code == 200
    assert native_broker_authority_present() is False


def test_regrant_does_not_resurrect_revoked_sessions_or_callbacks(setup):
    http, _, calls, _ = setup
    dhan = create(http, 'dhan')
    connected = http.post('/api/v1/brokers/' + dhan['id'] + '/token',
        json={'revision': dhan['revision'], 'access_token': 'synthetic-dhan-token'}).json()
    upstox = create(http)
    pending, state = start(http, upstox)
    store.grant('default', 'alice', False, None, 1)
    store.grant('default', 'alice', True, None, 2)
    listing = http.get('/api/v1/brokers').json()['connections']
    assert all(c['status'] == 'disconnected' and c['credentials_saved'] for c in listing)
    with db.connection() as c:
        assert c.execute('SELECT COUNT(*) FROM broker_login_attempts').fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM broker_connections WHERE token_enc<>''").fetchone()[0] == 0
    result = http.get('/api/v1/brokers/oauth/upstox/callback',
        params={'state': state, 'code': 'pre-revocation-code'}, follow_redirects=False)
    assert result.headers['location'].endswith('broker_result=failed')
    assert len(calls) == 1  # Only the original Dhan profile; no stale exchange.
    for account, revision in ((dhan, connected['revision']), (upstox, pending['revision'])):
        with pytest.raises(store.Conflict):
            store.save_session('alice', account['id'], revision, 'stale-provider-token', 'CLIENT1')
