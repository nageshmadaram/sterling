"""Synthetic, isolated signal subscriptions. No live Telegram/broker calls."""
import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.services import db
from app.services.auth import user_store
from app.services.auth import telegram_user_policy as policy
from app.services.notifications import telegram_user_bot as bot, telegram_user_signals as updates
from app.services.notifications import telegram_poll_ownership as ownership, telegram_user_alert_route as route

TOKEN='synthetic-user-bot'
CHAT='1234567890'

@pytest.fixture
def installed(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'signals.db'));assert db.init()
    monkeypatch.setattr(user_store,'_users',{});monkeypatch.setattr(user_store,'_loaded',True)
    user_store._init_table()
    user_store.add('supervisor','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('owner','Synthetic-password-123',user_id='owner')
    nonce=policy.request('owner',CHAT);policy.verify_start(CHAT,nonce)
    policy.approve('default','owner',{'signals_read':True,'alerts':True,'account_health':False,'broker_read':False,'mfa_help':False})
    monkeypatch.setattr(bot,'config',lambda:(TOKEN,'SyntheticBot','database'))
    monkeypatch.setattr(bot,'_call',AsyncMock(return_value={'ok':True,'result':{'message_id':12}}))
    monkeypatch.setattr(ownership,'require_current',AsyncMock())
    monkeypatch.setattr(route,'effective_targets',lambda *_:([SimpleNamespace(chat_id=CHAT,bot_token=TOKEN)],True,1))
    monkeypatch.setattr(updates,'_BOARDS',{});monkeypatch.setattr(updates,'_last_tick',0)
    clock=[time.time()];monkeypatch.setattr(updates.time,'time',lambda:clock[0]);monkeypatch.setattr(updates.time,'monotonic',lambda:clock[0])
    return policy.for_user('owner'),clock


def signal(clock,symbol='NIFTY'):
    return (int(clock[0]*1000),'SuperTrend',symbol,'LONG')

@pytest.mark.asyncio
async def test_push_is_opt_in_seeds_history_and_acknowledges_only_delivered_new_rows(installed,monkeypatch):
    access,clock=installed;rows=[signal(clock)]
    monkeypatch.setattr(updates.desk,'_stored_signal_rows',lambda uid,**kw:rows)
    await updates.tick(TOKEN);bot._call.assert_not_awaited()
    updates.subscribe(access,TOKEN);clock[0]+=11
    await updates.tick(TOKEN);bot._call.assert_not_awaited()  # never replay old history
    clock[0]+=11;rows.append(signal(clock,'BANKNIFTY'))
    await updates.tick(TOKEN)
    assert bot._call.await_count==1
    assert bot._call.await_args.args[1]=='sendMessage'
    assert 'BANKNIFTY' in bot._call.await_args.args[2]['text']
    clock[0]+=11;await updates.tick(TOKEN);assert bot._call.await_count==1

@pytest.mark.asyncio
async def test_pending_route_never_sends_or_initializes_signal_read(installed,monkeypatch):
    access,clock=installed;updates.subscribe(access,TOKEN)
    read=AsyncMock();monkeypatch.setattr(updates.desk,'_stored_signal_rows',read)
    monkeypatch.setattr(route,'effective_targets',lambda *_:([],False,0))
    await updates.tick(TOKEN)
    bot._call.assert_not_awaited();read.assert_not_called()
    assert updates._load('owner')['started_ms'] is None

@pytest.mark.asyncio
async def test_failed_delivery_retries_without_advancing_seen_marker(installed,monkeypatch):
    access,clock=installed;rows=[];monkeypatch.setattr(updates.desk,'_stored_signal_rows',lambda uid,**kw:rows)
    updates.subscribe(access,TOKEN);await updates.tick(TOKEN)
    clock[0]+=11;rows.append(signal(clock));bot._call.return_value={'ok':False,'status_code':429}
    await updates.tick(TOKEN);assert updates._load('owner')['seen']==[]
    clock[0]+=61;bot._call.return_value={'ok':True};await updates.tick(TOKEN)
    assert bot._call.await_count==2;assert updates._load('owner')['seen']

@pytest.mark.asyncio
async def test_opt_out_during_read_suppresses_push(installed,monkeypatch):
    access,clock=installed;updates.subscribe(access,TOKEN)
    monkeypatch.setattr(updates.desk,'_stored_signal_rows',lambda uid,**kw:[])
    await updates.tick(TOKEN);clock[0]+=11
    def stop(uid,**kw):updates.unsubscribe(access);return [signal(clock)]
    monkeypatch.setattr(updates.desk,'_stored_signal_rows',stop)
    await updates.tick(TOKEN);bot._call.assert_not_awaited();assert not updates.requested(access)

@pytest.mark.asyncio
@pytest.mark.parametrize('change',['revoke','rotate','stop'])
async def test_live_board_rechecks_grants_token_and_navigation_after_await(installed,monkeypatch,change):
    access,clock=installed;updates.start_board(access,TOKEN,12)
    async def read(uid):
        if change=='stop':updates.stop_board(uid)
        elif change=='rotate':monkeypatch.setattr(bot,'config',lambda:('changed-token','OtherBot','database'))
        else:policy.revoke('default','owner')
        return 'private snapshot'
    monkeypatch.setattr(updates.desk,'signals',read)
    await updates.tick(TOKEN);bot._call.assert_not_awaited()

@pytest.mark.asyncio
async def test_live_board_expires_and_never_triggers_a_scan(installed,monkeypatch):
    access,clock=installed;updates.start_board(access,TOKEN,12)
    read=AsyncMock(return_value='saved rows');monkeypatch.setattr(updates.desk,'signals',read)
    clock[0]+=601;await updates.tick(TOKEN);read.assert_not_awaited();bot._call.assert_not_awaited()

@pytest.mark.asyncio
async def test_user_callback_edits_only_own_message_and_home_stops_board(installed):
    access,clock=installed;updates.start_board(access,TOKEN,12)
    await bot.handle_update(TOKEN,{'callback_query':{'id':'synthetic','from':{'id':int(CHAT)},
       'message':{'chat':{'id':int(CHAT),'type':'private'},'message_id':12},'data':'user:home'}})
    assert not updates.live(access)
    edits=[c for c in bot._call.await_args_list if c.args[1]=='editMessageText']
    assert edits and edits[-1].args[2]['message_id']==12 and edits[-1].args[2]['chat_id']==CHAT
    assert 'user:funds' not in json.dumps(edits[-1].args[2])

@pytest.mark.asyncio
async def test_duplicate_subscription_request_preserves_delivery_cursor(installed,monkeypatch):
    access,clock=installed;updates.subscribe(access,TOKEN)
    monkeypatch.setattr(updates.desk,'_stored_signal_rows',lambda uid,**kw:[])
    await updates.tick(TOKEN);original=updates._load('owner')
    clock[0]+=11;updates.subscribe(access,TOKEN)
    assert updates._load('owner')==original

@pytest.mark.asyncio
async def test_loss_of_poll_ownership_prevents_live_board_transport(installed,monkeypatch):
    access,clock=installed;updates.start_board(access,TOKEN,12)
    monkeypatch.setattr(ownership,'require_current',AsyncMock(side_effect=ownership.PollOwnershipLost('lost')))
    with pytest.raises(ownership.PollOwnershipLost):await updates.tick(TOKEN)
    bot._call.assert_not_awaited()

@pytest.mark.asyncio
async def test_admin_bot_token_cannot_be_used_for_a_user_live_board(installed,monkeypatch):
    access,clock=installed
    from app.services.notifications import telegram as admin
    monkeypatch.setattr(admin,'TELEGRAM_TOKEN',TOKEN)
    updates.start_board(access,TOKEN,12);await updates.tick(TOKEN)
    bot._call.assert_not_awaited()


def test_subscriptions_are_paginated_so_later_users_are_not_starved(installed,monkeypatch):
    monkeypatch.setattr(updates,'_subscription_cursor','')
    with db._conn() as conn:
        conn.executemany('INSERT OR REPLACE INTO system_config(key,value) VALUES (?,?)',
            [(updates._PREFIX+str(i).zfill(4),'{}') for i in range(105)])
    seen=set()
    for _ in range(6):seen.update(key for key,_ in updates._subscriptions())
    assert all(updates._PREFIX+str(i).zfill(4) in seen for i in range(105))

@pytest.mark.asyncio
async def test_more_than_128_same_timestamp_signals_are_not_announced_again(installed,monkeypatch):
    access,clock=installed;rows=[]
    monkeypatch.setattr(updates.desk,'_stored_signal_rows',lambda uid,**kw:rows)
    updates.subscribe(access,TOKEN);await updates.tick(TOKEN)
    clock[0]+=11;rows.extend(signal(clock,str(i)) for i in range(200))
    await updates.tick(TOKEN);assert bot._call.await_count==1
    clock[0]+=11;await updates.tick(TOKEN);assert bot._call.await_count==1
    rows.append(signal(clock,'LATER'));await updates.tick(TOKEN)
    clock[0]+=11;await updates.tick(TOKEN);assert bot._call.await_count==2

@pytest.mark.asyncio
async def test_signal_worker_failure_cancels_polling_for_serial_supervisor_restart(monkeypatch):
    stopped=asyncio.Event()
    async def polling():
        try:await asyncio.Event().wait()
        finally:stopped.set()
    async def updates_failed():
        await asyncio.sleep(0)
        raise ownership.PollOwnershipLost('synthetic ownership loss')
    monkeypatch.setattr(bot,'_poll_updates',polling)
    monkeypatch.setattr(bot,'_signal_updates_loop',updates_failed)
    with pytest.raises(ownership.PollOwnershipLost):await bot.poll_loop()
    assert stopped.is_set()
