"""Disposable DB tests; no production tokens, bots or broker requests."""
from __future__ import annotations

import re
import hashlib

_FINGERPRINT = hashlib.sha256(b'mock-user-bot').hexdigest()
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, Response

from app.services import db
from app.services.auth import user_store, telegram_user_policy as policy
from app.services.notifications import telegram_user_bot as bot
from app.api.v1.endpoints import telegram_user_portal as api
from app.core.auth import UserContext


@pytest.fixture
def people(tmp_path, monkeypatch):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path / 'bot-enrollment-test.db'))
    assert db.init()
    monkeypatch.setattr(user_store,'_users',{})
    monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('supervisor','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('me','Synthetic-password-123',user_id='owner')
    user_store.add('customer','Synthetic-password-123',user_id='customer')
    monkeypatch.setattr(bot, 'public_status', lambda: {'configured':True,
        'username':'SterlingUserBot','bot_link':'https://t.me/SterlingUserBot'})
    monkeypatch.setattr(bot,'config',lambda:('mock-user-bot','SterlingUserBot','database'))
    return UserContext(user_id='default',role='admin'), UserContext(user_id='owner',role='user')


def test_default_denial_and_wrong_telegram_identity(people):
    assert policy.for_user('owner') is None
    nonce=policy.request('owner','1234567890')
    assert len(nonce)>30
    assert policy.for_user('owner').status=='pending'
    assert policy.for_chat('1234567890','1234567890') is None
    with pytest.raises(policy.InvalidBinding):
        policy.verify_start('2222222222',nonce)
    assert policy.verify_start('1234567890',nonce).status=='verified'
    with pytest.raises(policy.InvalidBinding):
        policy.verify_start('1234567890',nonce)  # replay
    assert policy.for_chat('1234567890','1234567890') is None
    assert policy.for_chat('1234567890','9999999999') is None


def test_approval_is_separate_from_ownership_and_never_crosses_users(people):
    with pytest.raises(policy.InvalidBinding):
        policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890',nonce)
    with pytest.raises(PermissionError):
        policy.approve('customer','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    access=policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    assert access.features==('alerts',)
    assert policy.for_chat('1234567890','1234567890').user_id=='owner'
    assert policy.for_user('customer') is None
    assert policy.for_chat('2222222222','2222222222') is None
    with pytest.raises(policy.InvalidBinding):
        policy.request('owner','3333333333')  # cannot rebind approved chat
    policy.revoke('default','owner')
    assert policy.for_chat('1234567890','1234567890') is None
    assert policy.for_user('owner').features==()


def test_second_user_cannot_claim_another_persons_telegram_id(people):
    policy.request('owner','1234567890')
    with pytest.raises(policy.InvalidBinding,match='already registered'):
        policy.request('customer','1234567890')
    with pytest.raises(policy.InvalidBinding):
        policy.request('customer','-1234567890')


@pytest.mark.asyncio
async def test_private_start_telegram_verification_never_auto_approves(people, monkeypatch):
    nonce=policy.request('owner','1234567890')
    send=AsyncMock()
    monkeypatch.setattr(bot,'_message',send)
    await bot.handle_update('fake-user-token',{'message':{
        'chat':{'id':1234567890,'type':'private'},'from':{'id':1234567890},'text':'/start '+nonce}})
    assert policy.for_user('owner').status=='verified'
    assert policy.for_chat('1234567890','1234567890') is None
    assert 'administrator' in send.await_args.args[2].lower()
    send.reset_mock()
    await bot.handle_update('fake-user-token',{'message':{
        'chat':{'id':-1234567890,'type':'group'},'from':{'id':1234567890},'text':'/start '+nonce}})
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_callbacks_only_have_current_owner_granted_features(people,monkeypatch):
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    calls=[]
    async def mock_call(token, method, payload, **kw):
        calls.append((method,payload))
        return {'ok':True}
    monkeypatch.setattr(bot,'_call',mock_call)
    message={'chat':{'id':1234567890,'type':'private'}}
    await bot.handle_update('test-user-token',{'callback_query':{
        'id':'cb','from':{'id':1234567890},'message':message,'data':'user:accounts'}})
    assert any('unavailable' in a[1].get('text','') for a in calls)
    assert not any('linked live Kite' in a[1].get('text','') for a in calls)
    calls.clear()
    await bot.handle_update('test-user-token',{'callback_query':{
        'id':'cb2','from':{'id':9876543210},'message':message,'data':'user:alerts'}})
    assert calls == []


@pytest.mark.asyncio
async def test_api_user_cannot_self_approve_and_no_nonce_in_status(people):
    admin, owner=people
    request=await api.request_enrollment(api.EnrollmentRequest(telegram_id='1234567890'),Response(),owner)
    assert request['bot_link'].startswith('https://t.me/SterlingUserBot?start=')
    status=await api.my_telegram(Response(),owner)
    assert 'start=' not in str(status)
    assert '1234567890' not in str(status)
    with pytest.raises(HTTPException) as denied:
        await api.approve_enrollment('owner',api.GrantRequest(alerts=True,expected_revision=policy.for_user('owner').revision),Response(),owner)
    assert denied.value.status_code==403
    with pytest.raises(HTTPException):
        await api.approve_enrollment('owner',api.GrantRequest(alerts=True,expected_revision=policy.for_user('owner').revision),Response(),admin)
    match=re.search(r'\?start=([A-Za-z0-9_-]+)',request['bot_link'])
    policy.verify_start('1234567890',match.group(1))
    approved=await api.approve_enrollment('owner',api.GrantRequest(alerts=True,expected_revision=policy.for_user('owner').revision),Response(),admin)
    assert approved['binding']['status']=='approved'
    assert approved['binding']['features']==['alerts']
    await api.revoke_enrollment('owner',api.RevokeRequest(expected_revision=policy.for_user('owner').revision),Response(),admin)
    assert policy.for_chat('1234567890','1234567890') is None


def test_middleware_treats_user_enrollment_as_identity_not_kite():
    from app.core.feature_access import route_policy
    assert route_policy('/api/v1/telegram-user/enrollment','POST')=='identity'
    assert route_policy('/api/v1/admin/telegram-user/users','GET')=='administration'


def test_stale_administrator_tab_must_not_replace_grants(people):
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890',nonce)
    observed=policy.for_user('owner').revision
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False}, expected_revision=observed)
    with pytest.raises(policy.InvalidBinding,match='Reload'):
        policy.approve('default','owner',{'alerts':False,'account_health':True,'mfa_help':True}, expected_revision=observed)
    with pytest.raises(policy.InvalidBinding,match='Reload'):
        policy.revoke('default','owner',expected_revision=observed)
    assert policy.for_user('owner').features==('alerts',)



def test_telegram_one_time_link_expires_without_approving(people,monkeypatch):
    now=1_800_000_000_000
    monkeypatch.setattr(policy,'_now',lambda:now)
    nonce=policy.request('owner','1234567890')
    monkeypatch.setattr(policy,'_now',lambda:now+policy.LINK_TTL_MS+1)
    with pytest.raises(policy.InvalidBinding,match='expired'):
        policy.verify_start('1234567890',nonce)
    assert policy.for_chat('1234567890','1234567890') is None


def test_expiring_permissions_stop_all_private_commands_after_expiration(people,monkeypatch):
    now=1_800_000_000_000
    monkeypatch.setattr(policy,'_now',lambda:now)
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':True,'mfa_help':True},expires_ms=now+1000)
    assert len(policy.for_chat('1234567890','1234567890').features)==3
    monkeypatch.setattr(policy,'_now',lambda:now+2000)
    assert policy.for_chat('1234567890','1234567890').features == ()


@pytest.mark.asyncio
async def test_user_bot_cannot_be_same_as_admin_bot_even_with_rotated_token(people,monkeypatch):
    from app.services.notifications import telegram as admin
    admin_token='123456789:'+('X'*35)
    user_token='987654321:'+('Y'*35)
    monkeypatch.setattr(admin,'TELEGRAM_TOKEN',admin_token)
    with pytest.raises(ValueError,match='own BotFather'):
        await bot.verify_bot_token(admin_token)
    async def fake_call(token,method,payload,**kwargs):
        return {'ok':True,'result':{'is_bot':True,'id':455,'username':'SameBot'}}
    monkeypatch.setattr(bot,'_call',fake_call)
    with pytest.raises(ValueError,match='different Telegram bots'):
        await bot.verify_bot_token(user_token)


@pytest.mark.asyncio
async def test_unauthorized_user_cannot_modify_bot_configuration(people):
    _,member=people
    with pytest.raises(HTTPException) as denied:
        await api.save_bot(api.BotCredentials(bot_token='123456789:'+('Y'*35)),Response(),member)
    assert denied.value.status_code==403


@pytest.mark.asyncio
async def test_one_tap_link_learns_telegram_sender_but_never_self_approves(people,monkeypatch):
    admin,member=people
    invite=await api.quick_enrollment(Response(),member)
    assert invite['bot_link'].startswith('https://t.me/SterlingUserBot?start=')
    assert policy.for_user('owner') is None
    assert 'start=' not in str(await api.my_telegram(Response(),member))
    sent=AsyncMock()
    monkeypatch.setattr(bot,'_message',sent)
    nonce=invite['bot_link'].split('start=',1)[1]
    await bot.handle_update('mock-user-bot',{'message':{
        'chat':{'id':1234567890,'type':'private'},
        'from':{'id':1234567890},'text':'/start '+nonce}})
    verified=policy.for_user('owner')
    assert verified.status=='verified'
    assert verified.telegram_id=='1234567890'
    assert verified.features==()
    assert policy.for_chat('1234567890','1234567890') is None
    with pytest.raises(policy.InvalidBinding,match='already used|invalid'):
        policy.verify_quick_start('1234567890',nonce,_FINGERPRINT)
    assert policy.for_chat('1234567890','1234567890') is None


def test_quick_link_rejects_group_replay_cross_owner_and_expiry(people,monkeypatch):
    nonce=policy.request_quick_link('owner',_FINGERPRINT)
    with pytest.raises(policy.InvalidBinding):
        policy.verify_quick_start('-1001234567890',nonce,_FINGERPRINT)
    policy.verify_quick_start('1234567890',nonce,_FINGERPRINT)
    second=policy.request_quick_link('customer',_FINGERPRINT)
    with pytest.raises(policy.InvalidBinding,match='another Sterling user'):
        policy.verify_quick_start('1234567890',second,_FINGERPRINT)
    assert policy.for_user('customer') is None
    with pytest.raises(policy.InvalidBinding):
        policy.verify_quick_start('1234567890',nonce,_FINGERPRINT)
    now=1_800_000_000_000
    monkeypatch.setattr(policy,'_now',lambda:now)
    fresh=policy.request_quick_link('customer',_FINGERPRINT)
    monkeypatch.setattr(policy,'_now',lambda:now+policy.LINK_TTL_MS+1)
    with pytest.raises(policy.InvalidBinding,match='expired'):
        policy.verify_quick_start('2222222222',fresh,_FINGERPRINT)


@pytest.mark.asyncio
async def test_explicit_broker_and_signal_grants_never_inherit_alerts(people,monkeypatch):
    nonce=policy.request_quick_link('owner',_FINGERPRINT)
    policy.verify_quick_start('1234567890',nonce,_FINGERPRINT)
    policy.approve('default','owner',{'alerts':True,'account_health':True,
        'mfa_help':False,'broker_read':False,'signals_read':False})
    from app.services.notifications import telegram_user_desk as desk
    funds=AsyncMock(return_value='Private funds for owner')
    signals=AsyncMock(return_value='Private signals for owner')
    send=AsyncMock()
    monkeypatch.setattr(desk,'funds',funds)
    monkeypatch.setattr(desk,'signals',signals)
    monkeypatch.setattr(bot,'_message',send)
    for callback in ('user:funds','user:signals'):
        await bot.handle_update('mock-user-bot',{'callback_query':{
            'id':'cb','from':{'id':1234567890},
            'message':{'chat':{'id':1234567890,'type':'private'}},'data':callback}})
    funds.assert_not_awaited()
    signals.assert_not_awaited()
    policy.approve('default','owner',{'alerts':True,'account_health':True,
        'mfa_help':False,'broker_read':True,'signals_read':True})
    for callback in ('user:funds','user:signals'):
        await bot.handle_update('mock-user-bot',{'callback_query':{
            'id':'cb','from':{'id':1234567890},
            'message':{'chat':{'id':1234567890,'type':'private'}},'data':callback}})
    funds.assert_awaited_once_with('owner')
    signals.assert_awaited_once_with('owner')
    # A different Telegram sender cannot read the owner's data.
    await bot.handle_update('mock-user-bot',{'callback_query':{
        'id':'bad','from':{'id':9876543210},
        'message':{'chat':{'id':9876543210,'type':'private'}},'data':'user:funds'}})
    assert funds.await_count==1
    policy.revoke('default','owner')
    assert policy.for_chat('1234567890','1234567890') is None


@pytest.mark.asyncio
async def test_one_tap_endpoint_cannot_be_invoked_in_simulation(people):
    _,member=people
    forbidden=UserContext(user_id=member.user_id,role='user',view='simulation')
    with pytest.raises(HTTPException) as denied:
        await api.quick_enrollment(Response(),forbidden)
    assert denied.value.status_code==403


@pytest.mark.asyncio
async def test_revocation_during_broker_query_prevents_private_data_delivery(people,monkeypatch):
    nonce=policy.request_quick_link('owner',_FINGERPRINT)
    policy.verify_quick_start('1234567890',nonce,_FINGERPRINT)
    policy.approve('default','owner',{'alerts':False,'account_health':False,'mfa_help':False,
                                      'broker_read':True,'signals_read':False})
    from app.services.notifications import telegram_user_desk as desk
    async def read_then_revoke(uid):
        policy.revoke('default',uid)
        return 'DO NOT DISCLOSE FUNDS'
    monkeypatch.setattr(desk,'funds',read_then_revoke)
    send=AsyncMock()
    monkeypatch.setattr(bot,'_message',send)
    monkeypatch.setattr(bot,'_call',AsyncMock(return_value={'ok':True}))
    await bot.handle_update('mock-user-bot',{'callback_query':{
        'id':'cb','from':{'id':1234567890},
        'message':{'chat':{'id':1234567890,'type':'private'}},'data':'user:funds'}})
    send.assert_not_awaited()

@pytest.mark.asyncio
async def test_one_tap_enrollment_requests_dashboard_without_granting_data(people, monkeypatch):
    admin, owner = people
    invite = await api.quick_enrollment(Response(), owner)
    nonce = invite['bot_link'].split('start=', 1)[1]
    verified = policy.verify_quick_start('1234567890', nonce, _FINGERPRINT)
    assert verified.status == 'verified'
    assert verified.features == ()
    assert policy.for_chat('1234567890', '1234567890') is None
    status = (await api.my_telegram(Response(), owner))['dashboard_request']
    assert status['status'] == 'pending'
    assert status['requested_ms'] is not None
    directory = await api.admin_enrollments(Response(), admin)
    member = next(row for row in directory['users'] if row['user_id'] == 'owner')
    assert member['dashboard_requested_ms'] == status['requested_ms']
    approved = await api.approve_enrollment('owner', api.GrantRequest(
        account_health=True, broker_read=True, signals_read=True,
        expected_revision=verified.revision), Response(), admin)
    assert set(approved['binding']['features']) == {'account_health', 'broker_read', 'signals_read'}
    assert (await api.my_telegram(Response(), owner))['dashboard_request']['status'] == 'enabled'
    directory = await api.admin_enrollments(Response(), admin)
    assert next(row for row in directory['users'] if row['user_id'] == 'owner')['dashboard_requested_ms'] is None


@pytest.mark.asyncio
async def test_approved_alerts_user_can_request_dashboard_idempotently(people):
    admin, owner = people
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890', nonce)
    policy.approve('default', 'owner', {
        'alerts':True, 'account_health':False, 'mfa_help':False})
    # Simulate an alert-only member enrolled before dashboard requests existed.
    with db._conn() as c:
        c.execute('DELETE FROM telegram_user_dashboard_requests WHERE user_id=?', ('owner',))
    assert policy.dashboard_request_status('owner')['status'] == 'not_requested'
    initial=await api.request_my_dashboard(Response(), owner)
    duplicate=await api.request_my_dashboard(Response(), owner)
    assert initial == duplicate and initial['status'] == 'pending'
    assert policy.for_user('owner').features == ('alerts',)
    granted = policy.approve('default','owner',{
        'alerts':True,'account_health':True,'mfa_help':False,
        'broker_read':True,'signals_read':True})
    assert policy.dashboard_request_status('owner')['status'] == 'enabled'
    policy.revoke('default','owner',expected_revision=granted.revision)
    assert policy.dashboard_request_status('owner')['status'] == 'link_required'


@pytest.mark.asyncio
async def test_dashboard_request_requires_verified_owner_not_simulation(people):
    _, owner = people
    with pytest.raises(HTTPException) as not_linked:
        await api.request_my_dashboard(Response(), owner)
    assert not_linked.value.status_code == 409
    virtual=UserContext(user_id='owner', role='user', view='simulation')
    with pytest.raises(HTTPException) as simulated:
        await api.request_my_dashboard(Response(), virtual)
    assert simulated.value.status_code == 403
    nonce=policy.request('owner','1234567890')
    assert policy.for_user('owner').status == 'pending'
    with pytest.raises(HTTPException) as unverified:
        await api.request_my_dashboard(Response(), owner)
    assert unverified.value.status_code == 409

@pytest.mark.asyncio
async def test_approved_alert_only_user_requests_dashboard_from_private_bot(people, monkeypatch):
    nonce=policy.request('owner','1234567890')
    policy.verify_start('1234567890',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    send=AsyncMock()
    monkeypatch.setattr(bot,'_message',send)
    monkeypatch.setattr(bot,'_call',AsyncMock(return_value={'ok':True}))
    await bot.handle_update('mock-user-bot',{'callback_query':{
        'id':'cb','from':{'id':1234567890},
        'message':{'chat':{'id':1234567890,'type':'private'}},
        'data':'user:requestdashboard'}})
    assert policy.dashboard_request_status('owner')['status']=='pending'
    assert set(policy.for_user('owner').features)=={'alerts'}
    assert 'awaiting SterlingHQ administrator approval' in send.await_args.args[2]
    assert any('Dashboard approval pending' in label for label,_ in bot._menu(policy.for_user('owner')))
    send.reset_mock()
    await bot.handle_update('mock-user-bot',{'callback_query':{
        'id':'forged','from':{'id':9876543210},
        'message':{'chat':{'id':9876543210,'type':'private'}},
        'data':'user:requestdashboard'}})
    assert send.await_count==1
    assert 'pending approval or has been revoked' in send.await_args.args[2]
    assert policy.dashboard_request_status('owner')['status']=='pending'


def test_manual_start_requests_dashboard_without_granting_access(people):
    nonce = policy.request('owner', '1234567890')
    verified = policy.verify_start('1234567890', nonce)
    assert verified.status == 'verified'
    assert verified.features == ()
    assert policy.dashboard_request_status('owner')['status'] == 'pending'
    assert policy.for_chat('1234567890', '1234567890') is None
    item = next(row for row in policy.list_for_admin('default') if row['user_id'] == 'owner')
    assert item['dashboard_requested_ms'] is not None


@pytest.mark.parametrize('first', ['manual', 'quick'])
def test_switching_invitation_methods_invalidates_old_proof(people, first):
    if first == 'manual':
        old = policy.request('owner', '1234567890')
        fresh = policy.request_quick_link('owner', _FINGERPRINT)
        with pytest.raises(policy.InvalidBinding):
            policy.verify_start('1234567890', old)
        policy.verify_quick_start('1234567890', fresh, _FINGERPRINT)
    else:
        old = policy.request_quick_link('owner', _FINGERPRINT)
        fresh = policy.request('owner', '1234567890')
        with pytest.raises(policy.InvalidBinding):
            policy.verify_quick_start('2222222222', old, _FINGERPRINT)
        policy.verify_start('1234567890', fresh)
    assert policy.for_user('owner').telegram_id == '1234567890'
    assert policy.for_user('owner').features == ()


@pytest.mark.asyncio
@pytest.mark.parametrize('view', ['funds', 'positions', 'orders', 'signals'])
async def test_bot_change_during_read_prevents_private_disclosure(people, monkeypatch, view):
    nonce = policy.request_quick_link('owner', _FINGERPRINT)
    policy.verify_quick_start('1234567890', nonce, _FINGERPRINT)
    policy.approve('default', 'owner', {'alerts':False, 'account_health':False,
        'mfa_help':False, 'broker_read':True, 'signals_read':True})
    from app.services.notifications import telegram_user_desk as desk
    async def read_then_rotate(uid):
        monkeypatch.setattr(bot, 'config', lambda: ('replacement-bot', 'ReplacementBot', 'database'))
        return 'DO NOT DISCLOSE PRIVATE DATA'
    monkeypatch.setattr(desk, view, read_then_rotate)
    send = AsyncMock()
    monkeypatch.setattr(bot, '_message', send)
    monkeypatch.setattr(bot, '_call', AsyncMock(return_value={'ok':True}))
    await bot.handle_update('mock-user-bot', {'callback_query':{
        'id':'cb', 'from':{'id':1234567890},
        'message':{'chat':{'id':1234567890, 'type':'private'}}, 'data':'user:' + view}})
    send.assert_not_awaited()
