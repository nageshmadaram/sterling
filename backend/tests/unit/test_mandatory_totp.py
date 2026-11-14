"""Regression contract for per-account MFA with real isolated SQLite state."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import tokens
from app.services import db
from app.services.auth import mfa, user_store


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = str(tmp_path / 'mfa_test.db')
    monkeypatch.setattr(db, '_DB_PATH', path)
    monkeypatch.setattr(db, '_available', True)
    db.init()
    user_store.clear()
    user_store.bootstrap()
    from app.api.v1.endpoints.auth import router
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    with TestClient(app) as client:
        yield client
    user_store.clear()


def test_enrollment_blocks_session_until_confirmed(client):
    user = user_store.get_by_username('admin')
    initial = client.post('/api/v1/auth/login', data={
        'username': user.username, 'password': 'pytest-only-operator-passphrase-2026'})
    assert initial.status_code == 200, initial.text
    challenge = initial.json()
    assert challenge['requires_totp'] and challenge['setup_required']
    assert 'access_token' not in challenge and 'refresh_token' not in challenge
    denied = client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + challenge['challenge_token']})
    assert denied.status_code == 401
    enrolled = client.post('/api/v1/auth/mfa/enroll/start', json={'challenge_token': challenge['challenge_token']})
    assert enrolled.status_code == 200, enrolled.text
    secret = enrolled.json()['secret']
    assert secret not in enrolled.json()['otpauth_uri'].split('secret=')[0]
    with db._conn() as c:
        raw = c.execute('SELECT secret_enc FROM user_totp WHERE user_id=?', (user.id,)).fetchone()[0]
    assert raw.startswith('fernet:') and secret not in raw
    confirmed = client.post('/api/v1/auth/mfa/enroll/confirm', json={
        'challenge_token': challenge['challenge_token'], 'code': mfa.totp_for_test(secret)})
    assert confirmed.status_code == 200, confirmed.text
    assert len(confirmed.json()['recovery_codes']) == 8
    access = confirmed.json()['session']['access_token']
    assert tokens.decode(access, 'access')['mfa'] is True
    assert client.post('/api/v1/auth/mfa/enroll/confirm', json={
        'challenge_token': challenge['challenge_token'], 'code': mfa.totp_for_test(secret)}).status_code == 401
    refresh = confirmed.json()['session']['refresh_token']
    renewed = client.post('/api/v1/auth/refresh', json={'refresh_token': refresh})
    assert renewed.status_code == 200
    assert tokens.decode(renewed.json()['access_token'], 'access')['mfa'] is True


def test_legacy_refresh_token_cannot_bypass_mfa(client):
    user = user_store.get_by_username('admin')
    legacy = tokens.mint_refresh(user.id, user.username, user.role, user.token_version)
    result = client.post('/api/v1/auth/refresh', json={'refresh_token': legacy})
    assert result.status_code == 401


def test_invalid_challenge_never_returns_full_access(client):
    result = client.post('/api/v1/auth/mfa/verify', json={'challenge_token': 'forged', 'code': '123456'})
    assert result.status_code == 401
    assert 'access_token' not in result.text


def _activate(user):
    ticket = mfa.challenge(user)
    secret = mfa.begin_enrollment(ticket)['secret']
    _, codes = mfa.enroll(ticket, mfa.totp_for_test(secret))
    return secret, codes


def test_accounts_have_distinct_secrets_and_recovery_codes(client):
    admin = user_store.get_by_username('admin')
    member = user_store.add('member', 'strong-member-password-123')
    first, codes_a = _activate(admin)
    second, codes_b = _activate(member)
    assert first != second
    assert set(codes_a).isdisjoint(codes_b)
    assert mfa.status(admin.id)['enrolled'] and mfa.status(member.id)['enrolled']


def test_recovery_code_is_one_time_and_challenge_is_one_time(client):
    user = user_store.get_by_username('admin')
    _, codes = _activate(user)
    ticket = mfa.challenge(user)
    result = mfa.verify(ticket, codes[0])
    assert result.id == user.id
    with pytest.raises(mfa.MFAError):
        mfa.verify(ticket, codes[0])
    with pytest.raises(mfa.MFAError):
        mfa.verify(mfa.challenge(user), codes[0])


def test_unverified_bearer_cannot_pass_strict_authentication(client):
    from fastapi import HTTPException
    from app.core.auth import _context_from_access_token
    user = user_store.get_by_username('admin')
    legacy = tokens.mint_access(user.id, user.username, user.role, user.token_version)
    with pytest.raises(HTTPException) as exc:
        _context_from_access_token(legacy, require_mfa=True)
    assert exc.value.status_code == 401


def test_bad_codes_lock_account_before_a_valid_code_can_succeed(client):
    user = user_store.get_by_username('admin')
    secret, _ = _activate(user)
    ticket = mfa.challenge(user)
    for _ in range(5):
        with pytest.raises(mfa.MFAError):
            mfa.verify(ticket, 'badcode')
    with pytest.raises(mfa.MFAError, match='locked'):
        mfa.verify(ticket, mfa.totp_for_test(secret))


def test_admin_reset_requires_fresh_own_totp_and_revokes_target(client, monkeypatch):
    admin = user_store.get_by_username('admin')
    member = user_store.add('reset-member', 'strong-member-password-123')
    admin_secret, _ = _activate(admin)
    _activate(member)
    old_version = member.token_version
    with pytest.raises(mfa.MFAError):
        mfa.reset_by_admin(admin.id, member.id, 'invalid')
    assert mfa.status(member.id)['enrolled']
    future = ((mfa._now() // 30000) + 2) * 30000
    monkeypatch.setattr(mfa, '_now', lambda: future)
    fresh_code = mfa.totp_for_test(admin_secret, now=future // 1000)
    mfa.reset_by_admin(admin.id, member.id, fresh_code)
    assert not mfa.status(member.id)['enrolled']
    assert member.token_version == old_version + 1
    with db._conn() as c:
        row = c.execute('SELECT event FROM user_mfa_audit WHERE subject_id=? ORDER BY id DESC LIMIT 1', (member.id,)).fetchone()
    assert row['event'] == 'reset'


def test_persisted_revocation_is_visible_without_reloading_worker(client):
    user = user_store.get_by_username('admin')
    _activate(user)
    assert user_store.session_is_current(user.id, user.token_version)
    with db._conn() as c:
        c.execute('UPDATE users SET token_version=token_version+1 WHERE id=?', (user.id,))
    assert not user_store.session_is_current(user.id, user.token_version)
    with db._conn() as c:
        c.execute('UPDATE users SET token_version=? WHERE id=?', (user.token_version, user.id))
        c.execute('DELETE FROM user_totp WHERE user_id=?', (user.id,))
    assert not user_store.session_is_current(user.id, user.token_version)


def test_refresh_does_not_extend_absolute_mfa_session(client):
    import time
    user = user_store.get_by_username('admin')
    _activate(user)
    original_auth = int(time.time()) - 3600
    prior = tokens.mint_refresh(user.id, user.username, user.role, user.token_version,
                                mfa_verified=True, auth_time=original_auth)
    result = client.post('/api/v1/auth/refresh', json={'refresh_token': prior})
    assert result.status_code == 200, result.text
    after = tokens.decode(result.json()['refresh_token'], expected_typ='refresh')
    assert after['auth_time'] == original_auth
    assert after['exp'] <= original_auth + tokens.MAX_MFA_SESSION_S
    assert tokens.decode(result.json()['access_token'], expected_typ='access')['auth_time'] == original_auth
    with pytest.raises(tokens.TokenError, match='expired'):
        tokens.mint_refresh(user.id, user.username, user.role, user.token_version,
                            mfa_verified=True, auth_time=int(time.time()) - tokens.MAX_MFA_SESSION_S - 1)


def test_password_change_invalidates_pending_mfa_challenge_on_all_workers(client):
    user = user_store.get_by_username('admin')
    ticket = mfa.challenge(user)
    setup = mfa.begin_enrollment(ticket)
    # Simulate another worker updating password/session version directly in DB.
    with db._conn() as c:
        c.execute('UPDATE users SET token_version=token_version+1 WHERE id=?', (user.id,))
    with pytest.raises(mfa.MFAError, match='challenge'):
        mfa.enroll(ticket, mfa.totp_for_test(setup['secret']))
    assert not mfa.status(user.id)['enrolled']


def test_administrator_mfa_audit_is_authorized_and_never_discloses_seeds(client, monkeypatch):
    user = user_store.get_by_username('admin')
    secret, _ = _activate(user)
    member = user_store.add('audit-member', 'Synthetic-password-123', role='user')
    member_secret, _ = _activate(member)
    admin_token = tokens.mint_access(user.id, user.username, user.role,
                                     user.token_version, mfa_verified=True)
    member_token = tokens.mint_access(member.id, member.username, member.role,
                                      member.token_version, mfa_verified=True)
    path = f'/api/v1/auth/users/{member.id}/mfa/audit'
    monkeypatch.setattr(db, 'under_test', lambda: False)
    assert client.get(path).status_code == 401
    assert client.get(path, headers={'Authorization': 'Bearer ' + member_token}).status_code == 403
    response = client.get(path, headers={'Authorization': 'Bearer ' + admin_token})
    assert response.status_code == 200, response.text
    assert response.headers['Cache-Control'] == 'no-store, private'
    assert response.json()['events']
    assert response.json()['events'][0]['event'] == 'enrolled'
    assert secret not in response.text and member_secret not in response.text
    assert 'secret_enc' not in response.text and 'code_hash' not in response.text


def test_telegram_admin_controller_form_requires_completed_mfa(client):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1.endpoints import telegram_operator
    user = user_store.get_by_username('admin')
    _activate(user)
    access = tokens.mint_access(user.id, user.username, user.role,
                                user.token_version, mfa_verified=True)
    app = FastAPI()
    app.include_router(telegram_operator.router)
    with TestClient(app) as operator_client:
        assert operator_client.get('/tma/operator/data').status_code == 401
        assert operator_client.get('/tma/operator/data', headers={'X-Telegram-Init-Data': 'forged'}).status_code == 401
        authorized = operator_client.get('/tma/operator/data', headers={'Authorization': 'Bearer ' + access})
        assert authorized.status_code == 200, authorized.text
        assert authorized.json()['username'] == user.username
        content = operator_client.get('/tma/operator').text
        assert 'id="mfa-gate"' in content
        assert '/api/v1/auth/mfa/verify' in content
        assert '/api/v1/auth/mfa/enroll/confirm' in content
        assert 'const headers=()' in content


def test_expired_database_challenge_rejected_even_with_signed_ticket(client):
    user = user_store.get_by_username('admin')
    ticket = mfa.challenge(user)
    # The signed JWT remains valid. Server-side persisted challenge expiry must
    # independently fail closed (no production clock change).
    with db._conn() as c:
        c.execute('UPDATE user_mfa_challenges SET expires_ms=? WHERE user_id=?',
                  (mfa._now() - 1, user.id))
    with pytest.raises(mfa.MFAError, match='Invalid or expired'):
        mfa.begin_enrollment(ticket)
    response = client.post('/api/v1/auth/mfa/enroll/start', json={'challenge_token': ticket})
    assert response.status_code == 401
    assert 'secret' not in response.text


def test_totp_step_cannot_be_replayed_with_a_different_valid_challenge(client, monkeypatch):
    user = user_store.get_by_username('admin')
    secret, _ = _activate(user)
    future = ((mfa._now() // 30000) + 3) * 30000
    monkeypatch.setattr(mfa, '_now', lambda: future)
    first, second = mfa.challenge(user), mfa.challenge(user)
    code = mfa.totp_for_test(secret, now=future // 1000)
    assert mfa.verify(first, code).id == user.id
    with pytest.raises(mfa.MFAError, match='code not accepted'):
        mfa.verify(second, code)


def test_uppercase_recovery_code_remains_one_time_and_does_not_bypass_lock(client):
    user = user_store.get_by_username('admin')
    _, recovery = _activate(user)
    upper = recovery[0].upper()
    assert mfa.verify(mfa.challenge(user), upper).id == user.id
    with pytest.raises(mfa.MFAError, match='code not accepted'):
        mfa.verify(mfa.challenge(user), upper)
    ticket = mfa.challenge(user)
    for _ in range(5):
        with pytest.raises(mfa.MFAError):
            mfa.verify(ticket, 'invalid')
    with pytest.raises(mfa.MFAError, match='locked'):
        mfa.verify(mfa.challenge(user), recovery[1])


def test_logout_revokes_access_refresh_and_websocket_tokens(client):
    from app.api.v1.endpoints.stream import _verified_ws_identity
    from app.core.auth import _context_from_access_token
    from fastapi import HTTPException

    user = user_store.get_by_username('admin')
    _, recovery = _activate(user)
    token_response = client.post('/api/v1/auth/mfa/verify', json={
        'challenge_token': mfa.challenge(user), 'code': recovery[0]})
    assert token_response.status_code == 200, token_response.text
    creds = token_response.json()
    access, refresh = creds['access_token'], creds['refresh_token']
    assert tokens.decode(access, expected_typ='access')['mfa'] is True
    assert client.post('/api/v1/auth/logout', headers={
        'Authorization': f'Bearer {access}'}).status_code == 200
    assert client.get('/api/v1/auth/me', headers={
        'Authorization': f'Bearer {access}'}).status_code == 401
    assert client.post('/api/v1/auth/refresh', json={
        'refresh_token': refresh}).status_code == 401
    with pytest.raises(HTTPException) as http_error:
        _context_from_access_token(access, require_mfa=True)
    assert http_error.value.status_code == 401
    with pytest.raises(Exception):
        _verified_ws_identity(access)


def test_admin_reset_invalidates_member_access_and_refresh(client, monkeypatch):
    admin = user_store.get_by_username('admin')
    member = user_store.add('member-for-reset-proof', 'strong-member-password-123')
    admin_secret, _ = _activate(admin)
    _, member_recovery = _activate(member)
    ticket = mfa.challenge(member)
    session = client.post('/api/v1/auth/mfa/verify', json={
        'challenge_token': ticket, 'code': member_recovery[0]})
    assert session.status_code == 200, session.text
    access, refresh = (session.json()[k] for k in ('access_token', 'refresh_token'))
    future = ((mfa._now() // 30000) + 2) * 30000
    monkeypatch.setattr(mfa, '_now', lambda: future)
    mfa.reset_by_admin(admin.id, member.id, mfa.totp_for_test(admin_secret, now=future // 1000))
    assert client.get('/api/v1/auth/me', headers={
        'Authorization': f'Bearer {access}'}).status_code == 401
    assert client.post('/api/v1/auth/refresh', json={
        'refresh_token': refresh}).status_code == 401
    assert not mfa.status(member.id)['enrolled']
