"""Opt-in Telegram alert delivery handoff with no customer broker calls.

The legacy destination is never erased or silently reactivated once a tenant
moves to the separately verified Sterling-user bot.
"""
from __future__ import annotations

import asyncio
import hashlib
from unittest.mock import AsyncMock

import pytest

from app.services import db
from app.services.auth import user_store, telegram_user_policy as policy
from app.services.notifications import telegram_lifecycle as outbox
from app.services.notifications import kite_telegram_store as legacy
from app.services.notifications import telegram_user_alert_route as route
from app.services.notifications import telegram_user_bot as bot
from app.services.notifications import telegram_kite as tk

TOKEN='123456789:'+'Q'*35
FINGERPRINT=hashlib.sha256(TOKEN.encode()).hexdigest()


@pytest.fixture
def installed(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'alerts-test.db'))
    assert db.init()
    outbox.clear_for_tests()
    monkeypatch.setattr(user_store,'_users',{})
    monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('admin','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('owner','Synthetic-password-123',user_id='owner')
    user_store.add('customer','Synthetic-password-123',user_id='customer')
    monkeypatch.setattr(bot,'config',lambda:(TOKEN,'SterlingUserBot','synthetic'))
    monkeypatch.setattr(tk,'_MIN_SEND_GAP_S',0.0)
    tk._alerted.clear();tk._alerted_loaded.clear();tk._dest_last_send.clear()
    legacy.set_own_chat('owner','1111111111',reachable=True)
    yield
    outbox.clear_for_tests()
    tk._alerted.clear();tk._alerted_loaded.clear()


def enroll_and_confirm():
    nonce=policy.request('owner','2222222222')
    policy.verify_start('2222222222',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    policy.confirm_alert_delivery('owner','2222222222',FINGERPRINT)
    return policy.for_user('owner')


def cutover():
    binding=policy.for_user('owner')
    routing=policy.alert_route_status('owner')
    return policy.activate_alert_delivery('default','owner',
        expected_binding_revision=binding.revision,
        expected_route_revision=routing['revision'],
        bot_fingerprint=FINGERPRINT)


def enqueue(key='event-1'):
    outbox.enqueue('owner', dedupe_key=key,strategy='SuperTrend',
        event_type='PROTECTION FAILED',title='Protective order status',
        detail='Protection needs operator review',severity='CRITICAL')


def test_no_cutover_without_verified_two_way_private_chat(installed):
    nonce=policy.request('owner','2222222222')
    policy.verify_start('2222222222',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    with pytest.raises(policy.InvalidBinding,match='confirmation'):
        cutover()
    assert policy.alert_route_status('owner')['mode']=='legacy'


def test_pending_lifecycle_blocks_cutover_and_does_not_delete_any_event(installed):
    enroll_and_confirm()
    enqueue()
    with pytest.raises(policy.InvalidBinding,match='Pending trade lifecycle'):
        cutover()
    assert outbox.pending_summary('owner')['pending']==1
    assert policy.alert_route_status('owner')['mode']=='legacy'
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'


def test_cutover_is_explicit_and_legacy_configuration_remains(installed, monkeypatch):
    enroll_and_confirm()
    status=cutover()
    assert status['mode']=='user_bot'
    assert status['activated_ms']
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'
    def wrong(*args):
        raise AssertionError('Old admin bot must never receive this migrated tenant')
    monkeypatch.setattr(legacy,'enabled_targets',wrong)
    targets,migrated,at=route.effective_targets('owner',legacy)
    assert migrated and len(targets)==1 and targets[0].chat_id=='2222222222'
    assert targets[0].user_bot_route
    assert at==status['activated_ms']


@pytest.mark.asyncio
async def test_private_confirm_requires_outbound_telegram_ack(installed,monkeypatch):
    nonce=policy.request('owner','2222222222')
    policy.verify_start('2222222222',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    user=policy.for_chat('2222222222','2222222222')
    assert user is not None
    monkeypatch.setattr(bot,'_call',AsyncMock(return_value={'ok':False}))
    await bot._dispatch(TOKEN,user,'2222222222','user:confirmalerts')
    assert policy.alert_route_status('owner')['confirmed_ms'] is None
    monkeypatch.setattr(bot,'_call',AsyncMock(return_value={'ok':True}))
    await bot._dispatch(TOKEN,user,'2222222222','user:confirmalerts')
    assert policy.alert_route_status('owner')['confirmed_ms'] is not None


@pytest.mark.asyncio
async def test_migrated_lifecycle_delivers_only_via_user_bot_and_acks(installed,monkeypatch):
    enroll_and_confirm();cutover()
    enqueue()
    send=AsyncMock(return_value={'ok':True})
    monkeypatch.setattr(bot,'_call',send)
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(AssertionError('Legacy path invoked')))
    await tk._push_user('owner',legacy,False,False)
    assert outbox.pending_summary('owner')['pending']==0
    assert send.await_count==1
    method,payload=send.await_args.args[1:3]
    assert method=='sendMessage' and payload['chat_id']=='2222222222'
    assert 'PROTECTION FAILED' in payload['text']
    assert payload['parse_mode']=='HTML'


@pytest.mark.asyncio
async def test_migrated_send_failure_keeps_lifecycle_queued_not_legacy(installed,monkeypatch):
    enroll_and_confirm();cutover();enqueue()
    send=AsyncMock(return_value={'ok':False})
    monkeypatch.setattr(bot,'_call',send)
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(AssertionError('Legacy path invoked')))
    await tk._push_user('owner',legacy,False,False)
    assert outbox.pending_summary('owner')['pending']==1
    assert send.await_count==1


@pytest.mark.asyncio
async def test_revocation_stops_new_bot_and_never_reactivates_legacy(installed,monkeypatch):
    enroll_and_confirm();cutover();enqueue()
    policy.revoke('default','owner')
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(AssertionError('Legacy path invoked')))
    targets,migrated,_=route.effective_targets('owner',legacy)
    assert migrated and targets==[]
    send=AsyncMock()
    monkeypatch.setattr(bot,'_call',send)
    await tk._push_user('owner',legacy,False,False)
    send.assert_not_awaited()
    assert outbox.pending_summary('owner')['pending']==1
    assert policy.alert_route_status('owner')['mode']=='user_bot'


def test_token_rotation_refuses_silent_new_bot_recipient(installed,monkeypatch):
    enroll_and_confirm();cutover()
    monkeypatch.setattr(bot,'config',lambda:('987654321:'+'Z'*35,'OtherBot','synthetic'))
    targets,migrated,_=route.effective_targets('owner',legacy)
    assert migrated and targets==[]
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'


def test_stale_binding_revision_rejected_atomically(installed):
    enroll_and_confirm()
    grant=policy.for_user('owner')
    current=policy.alert_route_status('owner')
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False},
                   expected_revision=grant.revision)
    with pytest.raises(policy.InvalidBinding,match='changed'):
        policy.activate_alert_delivery('default','owner',
            expected_binding_revision=grant.revision,
            expected_route_revision=current['revision'],bot_fingerprint=FINGERPRINT)


@pytest.mark.asyncio
async def test_old_signal_not_replayed_at_cutover(installed,monkeypatch):
    enroll_and_confirm();status=cutover()
    monkeypatch.setattr(tk,'alerts_enabled',lambda uid:True)
    monkeypatch.setattr(tk,'_strategy_alerts',lambda uid:[tk.StrategyAlert(
        strategy='kite_supertrend',strategy_label='SuperTrend',dedupe_key='before-migration',
        timestamp_ms=status['activated_ms']-1000,title='NIFTY',direction='LONG')])
    send=AsyncMock()
    monkeypatch.setattr(bot,'_call',send)
    await tk._push_user('owner',legacy,False,True)
    send.assert_not_awaited()


def test_simulation_lifecycle_is_part_of_migration_backlog(installed):
    enroll_and_confirm()
    from app.services.simulation import identity as simulation
    sim=simulation.sim_uid('owner')
    assert sim != 'owner'
    outbox.enqueue(sim, dedupe_key='virtual-protect',strategy='Snapback',
                   event_type='PROTECTION FAILED',title='Simulated protective event',
                   detail='Owner virtual book pending',severity='CRITICAL')
    with pytest.raises(policy.InvalidBinding,match='Pending trade lifecycle'):
        cutover()
    assert outbox.pending_summary(sim)['pending']==1
    assert policy.alert_route_status('owner')['mode']=='legacy'


@pytest.mark.asyncio
async def test_admin_cutover_route_is_revision_checked_and_owner_scoped(installed):
    from fastapi import HTTPException, Response
    from app.core.auth import UserContext
    from app.api.v1.endpoints import telegram_user_portal as api
    enroll_and_confirm()
    binding=policy.for_user('owner')
    state=policy.alert_route_status('owner')
    admin=UserContext(user_id='default',role='admin')
    denied=UserContext(user_id='customer',role='user')
    request=api.AlertCutoverRequest(expected_binding_revision=binding.revision,
                                    expected_route_revision=state['revision'])
    with pytest.raises(HTTPException) as blocked:
        await api.activate_user_bot_alert_delivery('owner',request,Response(),denied)
    assert blocked.value.status_code==403
    assert policy.alert_route_status('owner')['mode']=='legacy'
    accepted=await api.activate_user_bot_alert_delivery('owner',request,Response(),admin)
    assert accepted['delivery']['mode']=='user_bot'
    with pytest.raises(HTTPException) as stale:
        await api.activate_user_bot_alert_delivery('owner',request,Response(),admin)
    assert stale.value.status_code==409
    # Customer account and legacy destination must not be touched by the change.
    assert policy.alert_route_status('customer')['mode']=='legacy'
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'


@pytest.mark.asyncio
async def test_user_bot_alert_send_requires_current_route_on_every_delivery(installed,monkeypatch):
    nonce=policy.request('owner','2222222222')
    policy.verify_start('2222222222',nonce)
    policy.approve('default','owner',{'alerts':True,'account_health':False,'mfa_help':False})
    send=AsyncMock(return_value={'ok':True})
    monkeypatch.setattr(bot,'_call',send)
    assert not await bot.send_private('owner','alert','alerts',html=True,require_cutover=True)
    send.assert_not_awaited()
    policy.confirm_alert_delivery('owner','2222222222',FINGERPRINT)
    cutover()
    assert await bot.send_private('owner','<b>alert</b>','alerts',html=True,require_cutover=True)
    assert send.await_count==1
    policy.revoke('default','owner')
    assert not await bot.send_private('owner','alert','alerts',html=True,require_cutover=True)
    assert send.await_count==1


@pytest.mark.asyncio
async def test_universal_notification_adapter_uses_approved_bot_not_legacy(installed,monkeypatch):
    from app.services.notifications import channels
    enroll_and_confirm();cutover()
    sent=AsyncMock(return_value=True)
    monkeypatch.setattr(bot,'send_private',sent)
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(
        AssertionError('Universal router attempted old customer destination')))
    targets,use_legacy=channels._telegram_destinations('owner')
    assert len(targets)==1 and use_legacy is False
    assert await channels._telegram_send_target(targets[0],'<b>Protection warning</b>')
    sent.assert_awaited_once_with('owner','<b>Protection warning</b>',
                                  'alerts',html=True,require_cutover=True)


@pytest.mark.asyncio
async def test_snapback_direct_alert_uses_user_bot_after_migration(installed,monkeypatch):
    from app.services.snapback_alert_telegram import TelegramAlertSink
    enroll_and_confirm();cutover()
    sent=AsyncMock(return_value=True)
    monkeypatch.setattr(bot,'send_private',sent)
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(
        AssertionError('Snapback tried legacy customer chat')))
    sink=TelegramAlertSink(user_id='owner')
    assert sink.targets_configured()
    await sink._deliver('<b>Snapback operational warning</b>')
    sent.assert_awaited_once_with('owner','<b>Snapback operational warning</b>',
                                  'alerts',html=True,require_cutover=True)


@pytest.mark.asyncio
async def test_cutover_revocation_prevents_all_three_legacy_adapters(installed,monkeypatch):
    from app.services.notifications import channels
    from app.services.snapback_alert_telegram import TelegramAlertSink
    enroll_and_confirm();cutover()
    policy.revoke('default','owner')
    monkeypatch.setattr(legacy,'enabled_targets',lambda uid: (_ for _ in ()).throw(
        AssertionError('Any adapter attempted legacy after revocation')))
    targets,legacy_fallback=channels._telegram_destinations('owner')
    assert not targets and not legacy_fallback
    sink=TelegramAlertSink(user_id='owner')
    assert sink.targets_configured() is False
    assert route.effective_targets('owner',legacy)[0]==[]


def test_legacy_broker_conversion_blocked_alert_is_tenant_scoped(installed,monkeypatch):
    from types import SimpleNamespace
    from app.services.exchanges.kite import accounts
    from app.services.notifications import telegram as adminbot
    attempted=AsyncMock()
    monkeypatch.setattr(adminbot,'send',attempted)
    acct=SimpleNamespace(id='broker-of-customer',label='Customer Kite',user_id='customer')
    accounts._alert_conversion_blocked(acct,['cannot verify protective exit'])
    assert outbox.pending_summary('customer')['pending']==1
    assert outbox.pending_summary('owner')['pending']==0
    attempted.assert_not_awaited()


def test_reverified_user_can_resume_after_same_bot_token_rotation_without_legacy(installed,monkeypatch):
    enroll_and_confirm()
    initial=cutover()
    new_token='123456789:'+'R'*35
    new_fingerprint=hashlib.sha256(new_token.encode()).hexdigest()
    monkeypatch.setattr(bot,'config',lambda:(new_token,'SterlingUserBot','synthetic'))
    assert route.effective_targets('owner',legacy)[0]==[]
    policy.confirm_alert_delivery('owner','2222222222',new_fingerprint)
    updated=policy.alert_route_status('owner')
    assert updated['mode']=='user_bot'
    assert updated['activated_ms']==initial['activated_ms']
    targets,migrated,_=route.effective_targets('owner',legacy)
    assert migrated and len(targets)==1 and targets[0].bot_token==new_token
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'


def test_misconfigured_admin_bot_token_cannot_become_user_alert_transport(installed,monkeypatch):
    from app.services.notifications import telegram as admin_bot
    enroll_and_confirm();cutover()
    monkeypatch.setattr(admin_bot,'TELEGRAM_TOKEN',TOKEN)
    targets,migrated,_=route.effective_targets('owner',legacy)
    assert migrated and targets == []
    assert policy.alert_route_status('owner')['mode']=='user_bot'


@pytest.mark.asyncio
async def test_in_flight_legacy_delivery_blocks_admin_cutover_atomically(installed):
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    enroll_and_confirm()
    # The worker already selected the legacy recipient. A pending outbound
    # request must not overlap the administrator's cutover transaction.
    async with guard.legacy_send('owner') as allowed:
        assert allowed
        assert guard.active_count('owner') == 1
        state = policy.alert_route_status('owner')
        assert state['in_flight_legacy'] == 1
        with pytest.raises(policy.InvalidBinding,match='in flight'):
            cutover()
        assert policy.alert_route_status('owner')['mode']=='legacy'
    assert guard.active_count('owner') == 0
    assert cutover()['mode']=='user_bot'
    async with guard.legacy_send('owner') as allowed:
        assert not allowed  # an already-selected old target cannot start sending


@pytest.mark.asyncio
async def test_legacy_lease_fail_closed_when_transport_raises(installed):
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    enroll_and_confirm()
    with pytest.raises(OSError,match='network disconnected'):
        async with guard.legacy_send('owner') as allowed:
            assert allowed
            raise OSError('network disconnected')
    assert guard.active_count('owner') == 0
    assert cutover()['mode']=='user_bot'


def test_crashed_legacy_sender_stays_blocked_without_unsafe_timeout(installed,monkeypatch):
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    enroll_and_confirm()
    reserved = guard.reserve('owner')
    assert reserved
    # There is intentionally no automatic TTL that could incorrectly allow
    # a very slow Telegram HTTP request to complete after cutover.
    monkeypatch.setattr(policy,'_now',lambda:2_700_000_000_000)
    policy.confirm_alert_delivery('owner','2222222222',FINGERPRINT)  # renew proof, not lease
    with pytest.raises(policy.InvalidBinding,match='in flight'):
        cutover()
    assert guard.active_count('owner') == 1
    guard.release('owner',reserved)  # only the owning lease id can release
    assert guard.active_count('owner') == 0
    # Do not cut over here because the synthetic time also expired confirmation.


@pytest.mark.asyncio
async def test_unrelated_customer_legacy_send_does_not_block_another_user(installed):
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    enroll_and_confirm()
    async with guard.legacy_send('customer') as allowed:
        assert allowed
        assert guard.active_count('customer') == 1
        assert guard.active_count('owner') == 0
        assert cutover()['mode']=='user_bot'
        assert guard.active_count('customer') == 1


@pytest.mark.asyncio
async def test_legacy_sender_guard_prevents_stale_recipient_dispatch_after_cutover(installed,monkeypatch):
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    enroll_and_confirm()
    # Simulate reading a target first, then a later cutover before network send.
    stale = legacy.enabled_targets('owner')[0]
    assert stale.chat_id == '1111111111'
    cutover()
    old_send=AsyncMock(return_value=True)
    monkeypatch.setattr(legacy,'send_via',old_send)
    async with guard.legacy_send('owner') as allowed:
        if allowed:
            await legacy.send_via(stale.bot_token,stale.chat_id,'private alert')
    old_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_signal_with_preselected_legacy_recipient_is_refused_after_cutover(installed,monkeypatch):
    """Deterministic interleaving: selector -> pause -> activation -> network."""
    import time
    enroll_and_confirm()
    legacy_targets = legacy.enabled_targets('owner')
    assert legacy_targets
    chosen = asyncio.Event()
    proceed = asyncio.Event()

    async def delay_before_send(destination):
        chosen.set()
        await asyncio.wait_for(proceed.wait(),timeout=4)

    monkeypatch.setattr(tk,'_pace',delay_before_send)
    monkeypatch.setattr(tk,'alerts_enabled',lambda uid:True)
    monkeypatch.setattr(tk,'_load_alerted',lambda uid:None)
    monkeypatch.setattr(tk,'_save_alerted',lambda uid:None)
    monkeypatch.setattr(tk,'_prune_alerted',lambda uid:False)
    monkeypatch.setattr(tk,'_mode_label',lambda uid:'LIVE')
    monkeypatch.setattr(tk,'_strategy_alerts',lambda uid:[tk.StrategyAlert(
        strategy='kite_supertrend',strategy_label='SuperTrend',
        dedupe_key='stale-selected-at-cutover',timestamp_ms=int(time.time()*1000),
        title='NIFTY',direction='LONG')])
    old_send=AsyncMock(return_value=True)
    monkeypatch.setattr(legacy,'send_via',old_send)

    task=asyncio.create_task(tk._push_user('owner',legacy,False,True))
    try:
        await asyncio.wait_for(chosen.wait(),timeout=5)
        assert cutover()['mode']=='user_bot'
    finally:
        proceed.set()
    await asyncio.wait_for(task,timeout=6)
    old_send.assert_not_awaited()
    assert not any(key[2]=='stale-selected-at-cutover' for key in tk._alerted)


@pytest.mark.asyncio
async def test_universal_router_refuses_preselected_legacy_destination_after_cutover(installed):
    from app.services.notifications import channels
    from app.services.notifications.notification_router import ChannelConfig, Notification
    enroll_and_confirm()
    invoked=AsyncMock(return_value=True)
    adapter=channels.TelegramChannel(
        destinations=lambda uid:([type('Target',(),{'id':'stale-old'})()],False),
        send_target=invoked)
    cutover()
    n=Notification(notification_id='notification-1',uid='owner',severity='WARNING',
                   category='broker',title='Broker status',what_happened='synthetic',
                   trading_blocked=True,affected=(),next_action='read-only check',
                   dedupe_key='synthetic-warning')
    result=await adapter.send(ChannelConfig(channel_id='telegram',kind='telegram'),n)
    assert not result.ok
    invoked.assert_not_awaited()


@pytest.mark.asyncio
async def test_snapback_refuses_stale_target_after_cutover(installed,monkeypatch):
    from app.services.snapback_alert_telegram import TelegramAlertSink
    import app.services.snapback_alert_telegram as snap
    enroll_and_confirm()
    old=legacy.enabled_targets('owner')
    assert old
    monkeypatch.setattr(snap,'_targets',lambda uid:old)  # deliberately stale preselection
    old_send=AsyncMock(return_value=True)
    monkeypatch.setattr(legacy,'send_via',old_send)
    cutover()
    with pytest.raises(RuntimeError,match='rejected every'):
        await TelegramAlertSink('owner')._deliver('<b>synthetic alert</b>')
    old_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_simulation_alert_uses_owner_route_and_cannot_lease_old_bot(installed):
    from app.services.simulation import identity as simulation
    from app.services.notifications import telegram_legacy_delivery_guard as guard
    from app.services.notifications import channels
    enroll_and_confirm()
    sim=simulation.sim_uid('owner')
    assert sim != 'owner'
    # Before migration, a simulated tenant already selects its owner's
    # recipient, not an independently invented chat registration.
    legacy_targets,migrated,_=route.effective_targets(sim,legacy)
    assert not migrated and len(legacy_targets)==1
    assert legacy_targets[0].chat_id=='1111111111'
    async with guard.legacy_send(sim) as allowed:
        assert allowed and guard.active_count('owner')==1
        assert guard.active_count(sim)==1
    assert cutover()['mode']=='user_bot'
    targets,migrated,_=route.effective_targets(sim,legacy)
    assert migrated and len(targets)==1
    assert targets[0].owner_uid=='owner'
    assert targets[0].chat_id=='2222222222'
    assert targets[0].chat_id != '1111111111'  # no owner simulation bypass
    channel_targets,use_admin=channels._telegram_destinations(sim)
    assert len(channel_targets)==1 and channel_targets[0].chat_id=='2222222222'
    assert not use_admin
    async with guard.legacy_send(sim) as allowed:
        assert not allowed


@pytest.mark.asyncio
async def test_legacy_target_admin_crud_and_test_send_blocked_after_migration(installed,monkeypatch):
    from fastapi import HTTPException
    from app.core.auth import UserContext
    from app.api.v1.endpoints import admin_connections as admin_api
    from app.api.v1.endpoints import kite_telegram as legacy_api
    monkeypatch.setattr(admin_api,'_admin',lambda actor:None)
    monkeypatch.setattr(admin_api,'_target',lambda uid:None)
    monkeypatch.setattr(legacy_api,'require_configuration',lambda *args,**kwargs:None)
    existing=legacy.list_targets('owner')
    assert len(existing)==1
    target_id=existing[0].id
    enroll_and_confirm();cutover()
    admin=UserContext(user_id='default',role='admin')
    owner=UserContext(user_id='owner',role='user')
    sent=AsyncMock()
    monkeypatch.setattr(legacy,'send_via',sent)
    calls=[
      lambda:admin_api.create_telegram('owner',admin_api.TelegramCreate(label='other',chat_id='3333333333'),admin),
      lambda:admin_api.update_telegram('owner',target_id,admin_api.TelegramUpdate(label='altered'),admin),
      lambda:admin_api.test_telegram('owner',target_id,admin),
      lambda:admin_api.remove_telegram('owner',target_id,admin),
      lambda:legacy_api.create_target(legacy_api.TargetIn(label='another',bot_token=TOKEN,chat_id='3333333333'),owner),
      lambda:legacy_api.update_target(target_id,legacy_api.TargetPatch(label='altered'),owner),
      lambda:legacy_api.test_target(target_id,owner),
      lambda:legacy_api.delete_target(target_id,owner),
    ]
    for invoke in calls:
        with pytest.raises(HTTPException) as denied:
            await invoke()
        assert denied.value.status_code==409
    sent.assert_not_awaited()
    assert len(legacy.list_targets('owner'))==1
    assert legacy.list_targets('owner')[0].chat_id=='1111111111'
    assert policy.alert_route_status('owner')['mode']=='user_bot'


@pytest.mark.asyncio
async def test_legacy_chat_linking_never_discards_unread_protective_alerts(installed,monkeypatch):
    from app.core.auth import UserContext
    from app.api.v1.endpoints import admin_connections as admin_api
    from app.services.notifications import telegram as transport
    monkeypatch.setattr(admin_api,'_admin',lambda actor:None)
    monkeypatch.setattr(admin_api,'_target',lambda uid:None)
    monkeypatch.setattr(transport,'TELEGRAM_TOKEN',TOKEN)
    sent=AsyncMock(return_value=True)
    monkeypatch.setattr(legacy,'send_via',sent)
    expire=AsyncMock()
    monkeypatch.setattr(outbox,'expire_backlog',expire)
    enqueue('protected-before-chat-edit')
    assert outbox.pending_summary('owner')['pending']==1
    await admin_api.create_telegram('owner',admin_api.TelegramCreate(
        label='User alert legacy',chat_id='5555555555'),
        UserContext(user_id='default',role='admin'))
    sent.assert_awaited_once()
    expire.assert_not_awaited()
    assert outbox.pending_summary('owner')['pending']==1
