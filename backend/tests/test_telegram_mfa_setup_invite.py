"""Admin MFA setup links require *verified and approved* user-bot identity."""
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, Response
from app.services import db, public_access
from app.services.auth import user_store, mfa, telegram_user_policy as policy
from app.services.notifications import telegram_user_bot as user_bot
from app.api.v1.endpoints import admin_connections
from app.core.auth import UserContext


@pytest.fixture
def identities(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'telegram-invite-test.db'))
    assert db.init()
    monkeypatch.setattr(user_store,'_users',{})
    monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('admin','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('member','Synthetic-password-123',user_id='member')
    monkeypatch.setattr(mfa,'status',lambda uid:{'enrolled':False})
    monkeypatch.setattr(public_access,'status',lambda:{'app_url':'https://sterling.example.test'})
    monkeypatch.setattr(user_bot,'public_status',lambda:{'configured':True})
    send=AsyncMock(return_value=True)
    monkeypatch.setattr(user_bot,'send_private',send)
    return send, UserContext(user_id='default',role='admin')


def enroll(*,mfa_help:bool):
    nonce=policy.request('member','1234567890')
    policy.verify_start('1234567890',nonce)
    policy.approve('default','member',{'mfa_help':mfa_help,'alerts':False,'account_health':False})


@pytest.mark.asyncio
async def test_secret_free_link_only_after_identity_and_permission(identities):
    send,admin=identities
    with pytest.raises(HTTPException) as pending:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert pending.value.status_code==409
    nonce=policy.request('member','1234567890')
    with pytest.raises(HTTPException):
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    policy.verify_start('1234567890',nonce)
    policy.approve('default','member',{'mfa_help':False,'alerts':True,'account_health':False})
    with pytest.raises(HTTPException):
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    policy.approve('default','member',{'mfa_help':True,'alerts':True,'account_health':False})
    result=await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert result['sent'] and result['includes_authenticator_secret'] is False
    send.assert_awaited_once()
    uid,text,feature=send.call_args.args
    assert uid=='member' and feature=='mfa_help'
    assert 'https://sterling.example.test' in text
    assert 'QR code and setup key' in text
    assert 'otpauth://' not in text and 'secret=' not in text
    assert 'recovery code:' not in text.lower()
    with pytest.raises(HTTPException) as throttled:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert throttled.value.status_code==429
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_revocation_and_missing_mfa_permission_blocks_send(identities):
    send,admin=identities
    enroll(mfa_help=True)
    policy.revoke('default','member')
    with pytest.raises(HTTPException) as refused:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert refused.value.status_code==409
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_authenticator_requires_separate_admin_reset(identities,monkeypatch):
    send,admin=identities
    enroll(mfa_help=True)
    monkeypatch.setattr(mfa,'status',lambda uid:{'enrolled':True})
    with pytest.raises(HTTPException) as blocked:
        await admin_connections.invite_user_mfa_setup('member',Response(),admin)
    assert blocked.value.status_code==409
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_admin_cannot_send_invites(identities):
    send,admin=identities
    enroll(mfa_help=True)
    with pytest.raises(HTTPException) as blocked:
        await admin_connections.invite_user_mfa_setup('member',Response(),UserContext(user_id='member',role='user'))
    assert blocked.value.status_code==403
    send.assert_not_awaited()
