"""Admin can invite MFA setup over a separate user bot, without secrets."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, Response
from app.services import db, public_access
from app.services.auth import user_store, mfa
from app.services.notifications import telegram as admin_tg
from app.services.notifications import kite_telegram_store as store
from app.api.v1.endpoints import admin_connections
from app.core.auth import UserContext


@pytest.fixture
def fixture(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'invite-test.db'))
    assert db.init()
    monkeypatch.setattr(user_store,'_users',{})
    monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('admin','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('member','Synthetic-password-123',user_id='member')
    monkeypatch.setattr(mfa,'status',lambda uid:{'enrolled':False})
    monkeypatch.setattr(public_access,'status',lambda:{'app_url':'https://sterling.example.test'})
    monkeypatch.setattr(admin_tg,'TELEGRAM_TOKEN','synthetic-admin-token')
    target=SimpleNamespace(id='user-destination',enabled=True,reachable=True,chat_id='123456789',
        system_bot=False,bot_token='synthetic-user-token',credential_error='')
    monkeypatch.setattr(store,'list_targets',lambda uid: [target] if uid=='member' else [])
    send=AsyncMock(return_value=True)
    monkeypatch.setattr(store,'send_via',send)
    return target,send,UserContext(user_id='default',role='admin')


@pytest.mark.asyncio
async def test_only_user_bot_gets_secret_free_link(fixture):
    target,send,admin=fixture
    result=await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert result['sent'] and result['includes_authenticator_secret'] is False
    send.assert_awaited_once()
    token,chat,message=send.call_args.args
    assert token=='synthetic-user-token' and chat=='123456789'
    assert 'https://sterling.example.test' in message
    assert 'setup key' in message
    assert 'otpauth://' not in message
    assert 'secret=' not in message
    assert 'recovery code:' not in message
    with db._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM auth_audit_events WHERE action='mfa.setup_invitation_requested'").fetchone()[0] == 1
    with pytest.raises(HTTPException) as throttled:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert throttled.value.status_code==429
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_legacy_admin_bot_cannot_deliver_customer_invite(fixture,monkeypatch):
    target,send,admin=fixture
    target.system_bot=True
    with pytest.raises(HTTPException) as refused:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert refused.value.status_code==409
    send.assert_not_awaited()
    target.system_bot=False
    target.bot_token='synthetic-admin-token'
    with pytest.raises(HTTPException) as refused:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert refused.value.status_code==409


@pytest.mark.asyncio
async def test_active_authenticator_requires_separate_reset(fixture,monkeypatch):
    target,send,admin=fixture
    monkeypatch.setattr(mfa,'status',lambda uid:{'enrolled':True})
    with pytest.raises(HTTPException) as blocked:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert blocked.value.status_code==409
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_admin_cannot_send_invites(fixture):
    target,send,admin=fixture
    with pytest.raises(HTTPException) as blocked:
        await admin_connections.invite_user_mfa_setup('member',Response(),UserContext(user_id='member',role='user'))
    assert blocked.value.status_code==403
    send.assert_not_awaited()
