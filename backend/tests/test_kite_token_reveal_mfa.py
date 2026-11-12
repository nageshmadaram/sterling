"""Credential disclosure regression: no broker connection or real tokens."""
from __future__ import annotations

import base64
import hashlib
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.auth import UserContext
from app.api.v1.endpoints import kite
from app.services.exchanges.kite import token_reveal_mfa as mfa

@pytest.fixture(autouse=True)
def isolate_login_delegation(monkeypatch):
    # This module tests the token-reveal MFA subsystem with an isolated fake
    # SQLite connection (no real users/policy tables). Separate tests verify
    # default-deny administrator delegation and 403/503 authorization behavior.
    monkeypatch.setattr(kite, 'require_kite_login', lambda user: None)


@pytest.fixture
def store(tmp_path, monkeypatch):
    filename = str(tmp_path / 'mfa.sqlite3')

    @contextmanager
    def connect():
        c = sqlite3.connect(filename)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    monkeypatch.setattr(mfa.db, '_conn', connect)
    monkeypatch.setattr(mfa.db, 'is_available', lambda: True)
    monkeypatch.setenv('STERLING_SECRET_KEY', 'regression-test-only-secret-that-is-long-enough')
    clock = [1_800_000_000.0]
    monkeypatch.setattr(mfa.time, 'time', lambda: clock[0])
    return clock


def code(secret, now):
    return mfa._otp(secret, int(now // 30))


def test_rfc6238_sha1_time_59_seconds():
    secret = base64.b32encode(b'12345678901234567890').decode()
    assert mfa._otp(secret, 1) == '287082'


def test_enrollment_then_one_use_per_totp_step(store):
    clock = store
    assert mfa.status('owner') is False
    pair = mfa.enroll('owner')
    assert pair['secret'] and pair['expires_in_s'] == 600
    assert not mfa.status('owner')
    mfa.verify('owner', code(pair['secret'], clock[0]), confirm=True)
    assert mfa.status('owner')
    with pytest.raises(HTTPException) as same:
        mfa.verify('owner', code(pair['secret'], clock[0]))
    assert same.value.status_code == 403
    clock[0] += 30
    one = code(pair['secret'], clock[0])
    mfa.verify('owner', one)
    with pytest.raises(HTTPException) as replay:
        mfa.verify('owner', one)
    assert replay.value.status_code == 403
    with pytest.raises(HTTPException) as reenroll:
        mfa.enroll('owner')
    assert reenroll.value.status_code == 409


def test_wrong_owner_does_not_consume_others_codes(store):
    pair = mfa.enroll('owner')
    with pytest.raises(HTTPException) as bad:
        mfa.verify('attacker', code(pair['secret'], store[0]), confirm=True)
    assert bad.value.status_code == 409
    mfa.verify('owner', code(pair['secret'], store[0]), confirm=True)


def test_mfa_lock_survives_db_reopen_and_expiration(store):
    pair = mfa.enroll('owner')
    mfa.verify('owner', code(pair['secret'], store[0]), confirm=True)
    store[0] += 30
    for index in range(5):
        with pytest.raises(HTTPException) as failure:
            mfa.verify('owner', '999999' if code(pair['secret'], store[0]) != '999999' else '000000')
        assert failure.value.status_code == (429 if index == 4 else 403)
    with pytest.raises(HTTPException) as locked:
        mfa.verify('owner', code(pair['secret'], store[0]))
    assert locked.value.status_code == 429
    store[0] += 16 * 60
    mfa.verify('owner', code(pair['secret'], store[0]))


def test_enrollment_setup_expires_and_cannot_be_confirmed(store):
    pair = mfa.enroll('owner')
    store[0] += 601
    with pytest.raises(HTTPException) as expired:
        mfa.verify('owner', code(pair['secret'], store[0]), confirm=True)
    assert expired.value.status_code == 409
    assert not mfa.status('owner')


def test_cannot_open_token_for_other_owner_or_simulation(monkeypatch):
    monkeypatch.setattr(kite, 'require_configuration', lambda *args, **kwargs: None)
    own = SimpleNamespace(id='mine', user_id='own', is_active=True, is_sim=False, is_paper=False)
    monkeypatch.setattr(kite.kite_accounts, 'get', lambda uid, account: own if uid == 'own' and account == 'mine' else None)
    monkeypatch.setattr(kite.kite_accounts, 'get_active', lambda uid: own if uid == 'own' else None)
    monkeypatch.setattr(kite.kite_accounts, 'is_sim_account', lambda acc: acc.is_sim)
    assert kite._owner_token_account(UserContext(user_id='own'), 'mine') is own
    own.is_paper = True
    with pytest.raises(HTTPException) as paper:
        kite._owner_token_account(UserContext(user_id='own'), 'mine')
    assert paper.value.status_code == 404
    own.is_paper = False
    for user, account in [(UserContext(user_id='other'), 'mine'),
                          (UserContext(user_id='own'), 'not-mine'),
                          (UserContext(user_id='own', view='simulation'), 'mine')]:
        with pytest.raises(HTTPException) as refused:
            kite._owner_token_account(user, account)
        assert refused.value.status_code in (403, 404)


@pytest.mark.asyncio
async def test_token_reveal_needs_fresh_broker_validation(monkeypatch, store):
    from fastapi import Response
    monkeypatch.setattr(kite, 'require_configuration', lambda *args, **kwargs: None)
    own = SimpleNamespace(id='mine', user_id='owner', is_active=True,
                          is_sim=False, is_paper=False, kite_user_id='AA0595', access_token_enc='encrypted',
                          token_is_live=True, access_token='test-access-token',
                          token_expires_at=9999999999999)
    monkeypatch.setattr(kite.kite_accounts, 'get', lambda uid, account: own if uid == 'owner' and account == 'mine' else None)
    monkeypatch.setattr(kite.kite_accounts, 'get_active', lambda uid: own if uid == 'owner' else None)
    monkeypatch.setattr(kite.kite_accounts, 'is_sim_account', lambda acc: False)
    # Use endpoint with controlled health and rate-limit dependencies.
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit, 'check_login', lambda *args, **kwargs: None)
    pair = mfa.enroll('owner')
    mfa.verify('owner', code(pair['secret'], store[0]), confirm=True)
    store[0] += 30
    async def invalid():
        return {'user_id': 'OTHER'}
    async def acquire_invalid(*args, **kwargs):
        return SimpleNamespace(get_profile=invalid)
    monkeypatch.setattr(kite.kite_accounts, 'acquire_client', acquire_invalid)
    fingerprint = hashlib.sha256(b'encrypted').hexdigest()
    challenge = mfa.create_challenge('owner', 'mine', fingerprint)['challenge_id']
    with pytest.raises(HTTPException) as rejected:
        await kite.kite_access_token_reveal('mine', kite.KiteTokenRevealRequest(
            code=code(pair['secret'], store[0]), challenge_id=challenge),
            SimpleNamespace(), Response(), UserContext(user_id='owner'))
    assert rejected.value.status_code == 409
    # A failed broker check consumes both the specific challenge and the TOTP.
    async def valid():
        return {'user_id': 'AA0595'}
    async def acquire_valid(*args, **kwargs):
        return SimpleNamespace(get_profile=valid)
    monkeypatch.setattr(kite.kite_accounts, 'acquire_client', acquire_valid)
    with pytest.raises(HTTPException) as reused:
        await kite.kite_access_token_reveal('mine', kite.KiteTokenRevealRequest(
            code=code(pair['secret'], store[0]), challenge_id=challenge),
            SimpleNamespace(), Response(), UserContext(user_id='owner'))
    assert reused.value.status_code == 403
    store[0] += 30
    response = Response()
    fresh_challenge = mfa.create_challenge('owner', 'mine', fingerprint)['challenge_id']
    payload = await kite.kite_access_token_reveal('mine', kite.KiteTokenRevealRequest(
         code=code(pair['secret'], store[0]),challenge_id=fresh_challenge),
         SimpleNamespace(), response, UserContext(user_id='owner'))
    assert payload['access_token'] == 'test-access-token'
    assert response.headers['cache-control'].startswith('no-store')
    assert 'test-access-token' not in str(response.headers)


def test_challenge_is_bound_to_owner_account_version_and_expiry(store):
    pair=mfa.enroll('owner')
    mfa.verify('owner',code(pair['secret'],store[0]),confirm=True)
    version=hashlib.sha256(b'opaque-token-version').hexdigest()
    new=lambda: mfa.create_challenge('owner','mine',version)['challenge_id']
    challenge=new()
    with pytest.raises(HTTPException) as wrong_owner:
        mfa.consume_challenge('other','mine',challenge,version)
    assert wrong_owner.value.status_code==403
    with pytest.raises(HTTPException) as wrong_account:
        mfa.consume_challenge('owner','other',challenge,version)
    assert wrong_account.value.status_code==403
    with pytest.raises(HTTPException) as reused:
        mfa.consume_challenge('owner','mine',challenge,version)
    assert reused.value.status_code==403
    challenge=new()
    with pytest.raises(HTTPException) as rotated:
        mfa.consume_challenge('owner','mine',challenge,'0'*64)
    assert rotated.value.status_code==403
    challenge=new()
    store[0]+=61
    with pytest.raises(HTTPException) as expired:
        mfa.consume_challenge('owner','mine',challenge,version)
    assert expired.value.status_code==403
    challenge=new()
    mfa.consume_challenge('owner','mine',challenge,version)
    with pytest.raises(HTTPException) as replay:
        mfa.consume_challenge('owner','mine',challenge,version)
    assert replay.value.status_code==403


@pytest.mark.asyncio
async def test_reveal_never_renews_or_clears_the_broker_session(monkeypatch,store):
    from fastapi import Response
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit,'check_login',lambda *args,**kwargs:None)
    monkeypatch.setattr(kite,'require_configuration',lambda *args,**kwargs:None)
    acct=SimpleNamespace(id='id',user_id='owner',is_sim=False,
        access_token_enc='enc-test',token_is_live=True,kite_user_id='AA0595',is_paper=False,
        access_token='secret-only-in-reveal',token_expires_at=9999999999999)
    monkeypatch.setattr(kite.kite_accounts,'get',lambda uid,account:acct if (uid,account)==('owner','id') else None)
    monkeypatch.setattr(kite.kite_accounts,'get_active',lambda uid:acct if uid=='owner' else None)
    monkeypatch.setattr(kite.kite_accounts,'is_sim_account',lambda a:False)
    renew=__import__('unittest.mock',fromlist=['AsyncMock']).AsyncMock()
    clear=__import__('unittest.mock',fromlist=['Mock']).Mock()
    monkeypatch.setattr(kite.kite_auth,'renew',renew)
    monkeypatch.setattr(kite.kite_accounts,'clear_session',clear)
    async def read_profile():
        return {'user_id':'AA0595'}
    async def acquire(_):
        return SimpleNamespace(get_profile=read_profile)
    monkeypatch.setattr(kite.kite_accounts,'acquire_client',acquire)
    pair=mfa.enroll('owner')
    mfa.verify('owner',code(pair['secret'],store[0]),confirm=True)
    store[0]+=30
    challenge=mfa.create_challenge('owner','id',hashlib.sha256(b'enc-test').hexdigest())['challenge_id']
    result=await kite.kite_access_token_reveal('id',kite.KiteTokenRevealRequest(
        code=code(pair['secret'],store[0]),challenge_id=challenge),
        SimpleNamespace(),Response(),UserContext(user_id='owner'))
    assert result['access_token']=='secret-only-in-reveal'
    renew.assert_not_awaited()
    clear.assert_not_called()


def test_corrupt_mfa_encryption_is_unavailable_not_a_security_bypass(monkeypatch,store):
    pair=mfa.enroll('owner')
    mfa.verify('owner',code(pair['secret'],store[0]),confirm=True)
    store[0]+=30
    def broken_decrypt(ciphertext):
        raise RuntimeError('internal key and storage details must remain private')
    monkeypatch.setattr(mfa,'decrypt',broken_decrypt)
    with pytest.raises(HTTPException) as failure:
        mfa.verify('owner','123456')
    assert failure.value.status_code == 503
    assert 'internal key' not in str(failure.value.detail)
    assert mfa.status('owner') is True  # secret was not overwritten or reset


@pytest.mark.asyncio
async def test_status_and_challenge_never_return_token_material(monkeypatch,store):
    from fastapi import Response
    from app.core import rate_limit
    monkeypatch.setattr(rate_limit,'check_login',lambda *args,**kwargs:None)
    monkeypatch.setattr(kite,'require_configuration',lambda *args,**kwargs:None)
    acct=SimpleNamespace(id='id',user_id='owner',is_paper=False,is_sim=False,
        access_token_enc='encrypted-token-opaque',token_is_live=True,
        access_token='must-not-return-through-status',kite_user_id='AA0595')
    monkeypatch.setattr(kite.kite_accounts,'get',lambda uid,account:
                        acct if (uid,account)==('owner','id') else None)
    monkeypatch.setattr(kite.kite_accounts,'get_active',lambda uid:
                        acct if uid=='owner' else None)
    monkeypatch.setattr(kite.kite_accounts,'is_sim_account',lambda acc:False)
    status_response=Response()
    status=await kite.kite_token_mfa_status('id',status_response,UserContext(user_id='owner'))
    assert status == {'configured': False}
    assert status_response.headers['cache-control'].startswith('no-store')
    pair=mfa.enroll('owner')
    mfa.verify('owner',code(pair['secret'],store[0]),confirm=True)
    challenge_response=Response()
    challenge=await kite.kite_access_token_challenge(
        'id',SimpleNamespace(),challenge_response,UserContext(user_id='owner'))
    assert 'challenge_id' in challenge and 'access_token' not in challenge
    assert 'must-not-return-through-status' not in str(status)+str(challenge)
    assert challenge_response.headers['cache-control'].startswith('no-store')


def test_reveal_http_method_is_explicitly_post_only():
    paths={
        route.path:route.methods
        for route in kite.router.routes
        if getattr(route,'path','').endswith(('/session-token/reveal',
            '/session-token/challenge','/session-token-mfa'))
    }
    assert paths['/kite/accounts/{account_id}/session-token/reveal'] == {'POST'}
    assert paths['/kite/accounts/{account_id}/session-token/challenge'] == {'POST'}
    assert paths['/kite/accounts/{account_id}/session-token-mfa'] == {'GET'}
