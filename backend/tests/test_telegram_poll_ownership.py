"""Deterministic offline DB fencing for both Telegram pollers; no Telegram I/O."""
from __future__ import annotations

import asyncio
import hashlib
from unittest.mock import AsyncMock

import pytest

from app.services import db
from app.services.auth import user_store
from app.services.notifications import telegram_poll_ownership as lease

TOKEN='123456789:'+'K'*35
OTHER_TOKEN='998765432:'+'Z'*35


@pytest.fixture
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'telegram-poll-test.db'))
    assert db.init()
    user_store._init_table()
    return TOKEN


def test_two_workers_same_bot_never_obtain_simultaneous_claim(isolated):
    a=lease.claim(TOKEN,'first')
    assert a and a.epoch==1
    assert lease.claim(TOKEN,'second') is None
    assert lease.status(TOKEN)['claimed']
    assert lease.renew(a)
    lease.release(a)
    b=lease.claim(TOKEN,'second')
    assert b and b.epoch==2 and b.owner=='second'
    assert not lease.renew(a)
    assert not lease.is_owner(a)
    assert lease.is_owner(b)
    # A stale owner's release cannot cancel the new owner.
    lease.release(a)
    assert lease.is_owner(b)
    lease.release(b)


def test_distinct_admin_and_user_tokens_are_independent(isolated):
    admin=lease.claim(TOKEN,'admin')
    user=lease.claim(OTHER_TOKEN,'user')
    assert admin and user and admin.fingerprint != user.fingerprint
    assert lease.claim(TOKEN,'rival-admin') is None
    assert lease.claim(OTHER_TOKEN,'rival-user') is None
    assert lease.status(TOKEN)['fingerprint_last8']==hashlib.sha256(TOKEN.encode()).hexdigest()[-8:]
    assert TOKEN not in str(lease.status(TOKEN))
    lease.release(admin)
    assert lease.is_owner(user)
    lease.release(user)


def test_expired_worker_fenced_off_and_cannot_checkpoint(isolated,monkeypatch):
    current=1_900_000_000_000
    monkeypatch.setattr(lease,'_now',lambda:current)
    old=lease.claim(TOKEN,'old')
    lease.checkpoint(old, 32)
    assert lease.read_offset(old)==32
    monkeypatch.setattr(lease,'_now',lambda:current+lease.LEASE_MS+1)
    fresh=lease.claim(TOKEN,'new')
    assert fresh and fresh.epoch==old.epoch+1
    with pytest.raises(lease.PollOwnershipLost):
        lease.checkpoint(old,10_000)
    assert not lease.renew(old)
    assert lease.read_offset(fresh)==32
    lease.checkpoint(fresh,34)
    lease.checkpoint(fresh,33)
    assert lease.read_offset(fresh)==34
    lease.release(old)
    assert lease.is_owner(fresh)


@pytest.mark.asyncio
async def test_supervisor_standby_does_not_run_second_telegram_poller(isolated,monkeypatch):
    monkeypatch.setattr(lease,'RETRY_INTERVAL_S',.025)
    monkeypatch.setattr(lease,'RENEW_INTERVAL_S',.025)
    first_started=asyncio.Event()
    second_started=asyncio.Event()
    first_calls=0
    second_calls=0
    async def first():
        nonlocal first_calls
        first_calls+=1
        await lease.require_current()
        first_started.set()
        await asyncio.Event().wait()
    async def second():
        nonlocal second_calls
        second_calls+=1
        second_started.set()
        await lease.require_current()
        await asyncio.Event().wait()
    one=asyncio.create_task(lease.run_owned('one',lambda:TOKEN,first))
    two=None
    try:
        await asyncio.wait_for(first_started.wait(),timeout=2)
        two=asyncio.create_task(lease.run_owned('two',lambda:TOKEN,second))
        await asyncio.sleep(.13)
        assert first_calls==1 and second_calls==0
        assert not second_started.is_set()
    finally:
        one.cancel()
        await asyncio.gather(one,return_exceptions=True)
        if two is not None:
            two.cancel()
            await asyncio.gather(two,return_exceptions=True)


@pytest.mark.asyncio
async def test_token_rotation_stops_first_worker_then_claims_new_bot(isolated,monkeypatch):
    monkeypatch.setattr(lease,'RETRY_INTERVAL_S',.015)
    monkeypatch.setattr(lease,'RENEW_INTERVAL_S',.015)
    token=[TOKEN]
    started=[]
    running=asyncio.Event()
    async def poll():
        started.append(token[0])
        await lease.require_current()
        running.set()
        await asyncio.Event().wait()
    task=asyncio.create_task(lease.run_owned('user',lambda:token[0],poll))
    try:
        await asyncio.wait_for(running.wait(),timeout=2)
        running.clear()
        token[0]=OTHER_TOKEN
        await asyncio.wait_for(running.wait(),timeout=2)
        assert started[:2]==[TOKEN,OTHER_TOKEN]
        assert not lease.status(TOKEN)['claimed']
        assert lease.status(OTHER_TOKEN)['claimed']
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)


@pytest.mark.asyncio
async def test_owner_rechecks_before_processing_external_update(isolated,monkeypatch):
    clock=[1_900_000_000_000]
    monkeypatch.setattr(lease,'_now',lambda:clock[0])
    a=lease.claim(TOKEN,'old')
    async def prove():
        context=lease._current_owner.set((a.fingerprint,a.owner,a.epoch))
        try:
            await lease.require_current()
            clock[0]+=lease.LEASE_MS+1
            successor=lease.claim(TOKEN,'replacement')
            assert successor
            with pytest.raises(lease.PollOwnershipLost):
                await lease.require_current()
        finally:
            lease._current_owner.reset(context)
    await prove()


@pytest.mark.asyncio
async def test_bot_cannot_process_update_when_cursor_storage_unavailable(isolated,monkeypatch):
    a=lease.claim(TOKEN,'owner')
    monkeypatch.setattr(lease,'checkpoint',lambda *a: (_ for _ in ()).throw(OSError('db unavailable')))
    context=lease._current_owner.set((a.fingerprint,a.owner,a.epoch))
    try:
        with pytest.raises(lease.PollOwnershipLost):
            await lease.save_offset(1)
    finally:
        lease._current_owner.reset(context)
        lease.release(a)


@pytest.mark.asyncio
async def test_user_bot_persists_telegram_update_cursor_across_owned_restart(isolated,monkeypatch):
    from app.services.notifications import telegram_user_bot as user_bot
    monkeypatch.setattr(lease,'RENEW_INTERVAL_S',.025)
    monkeypatch.setattr(lease,'RETRY_INTERVAL_S',.01)
    monkeypatch.setattr(user_bot,'config',lambda:(TOKEN,'SyntheticUserBot','test'))
    offsets=[]
    called=[]
    handled=asyncio.Event()
    async def invoke(token,method,payload,**kw):
        if method=='getWebhookInfo':
            return {'ok':True,'result':{'url':''}}
        if method=='getUpdates':
            offsets.append(payload['offset'])
            await asyncio.sleep(.01)
            if payload['offset']==0:
                return {'ok':True,'result':[{'update_id':21,'message':{'text':'/menu'}}]}
            return {'ok':True,'result':[]}
        return {'ok':True}
    async def handler(token,update):
        called.append(update['update_id'])
        handled.set()
    monkeypatch.setattr(user_bot,'_call',invoke)
    monkeypatch.setattr(user_bot,'handle_update',handler)
    task=asyncio.create_task(lease.run_owned('user',lambda:TOKEN,user_bot.poll_loop))
    try:
        await asyncio.wait_for(handled.wait(),timeout=3)
        # Checkpoint must finish before cancelling the polling worker.
        await asyncio.wait_for(_wait_until(lambda: lease.status(TOKEN)['claimed']
            and lease.read_offset(_current_claim(TOKEN))==22),timeout=3)
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    assert called==[21]
    assert offsets[0]==-1  # first use skips stale provider backlog
    assert 0 in offsets  # subsequent live poll handles fresh commands
    offsets.clear()
    handled.clear()
    second=asyncio.create_task(lease.run_owned('user-again',lambda:TOKEN,user_bot.poll_loop))
    try:
        await asyncio.wait_for(_wait_until(lambda:bool(offsets)),timeout=3)
        assert offsets[0]==22
        await asyncio.sleep(.055)
        assert called==[21]  # no replay after restart
    finally:
        second.cancel()
        await asyncio.gather(second,return_exceptions=True)


async def _wait_until(predicate):
    for _ in range(300):
        if predicate():
            return
        await asyncio.sleep(.01)
    raise AssertionError('state not reached')


def _current_claim(token):
    fp=lease._fingerprint(token)
    with db._conn() as c:
        row=c.execute('SELECT owner_id,epoch FROM telegram_poll_owners WHERE bot_fingerprint=?',(fp,)).fetchone()
    return lease.Claim(fp,row['owner_id'],int(row['epoch']))


@pytest.mark.asyncio
async def test_user_bot_rejects_active_webhook_without_deleting_it(isolated,monkeypatch):
    from app.services.notifications import telegram_user_bot as user_bot
    monkeypatch.setattr(user_bot,'config',lambda:(TOKEN,'SyntheticUserBot','test'))
    request_seen=asyncio.Event()
    calls=[]
    async def fake_call(token,method,payload,**kwargs):
        calls.append(method)
        if method=='getWebhookInfo':
            request_seen.set()
            return {'ok':True,'result':{'url':'https://example.invalid/telegram/webhook'}}
        raise AssertionError('Must not poll or delete a provider webhook')
    monkeypatch.setattr(user_bot,'_call',fake_call)
    running=asyncio.create_task(lease.run_owned('user',lambda:TOKEN,user_bot.poll_loop))
    try:
        await asyncio.wait_for(request_seen.wait(),timeout=2)
        assert 'getUpdates' not in calls and 'deleteWebhook' not in calls
    finally:
        running.cancel()
        await asyncio.gather(running,return_exceptions=True)


@pytest.mark.asyncio
async def test_new_bot_token_cannot_replay_stale_confirmation_update(isolated,monkeypatch):
    """Old /confirmalerts must never count as fresh proof after token rotation."""
    from app.services.notifications import telegram_user_bot as user_bot
    monkeypatch.setattr(user_bot,'config',lambda:(OTHER_TOKEN,'DifferentBot','test'))
    monkeypatch.setattr(lease,'RETRY_INTERVAL_S',.01)
    messages=[]
    requests=[]
    finished=asyncio.Event()
    async def fake_api(token,method,payload,**kwargs):
        if method=='getWebhookInfo':
            return {'ok':True,'result':{'url':''}}
        if method=='getUpdates':
            requests.append(payload['offset'])
            await asyncio.sleep(.01)
            if payload['offset']==-1:
                return {'ok':True,'result':[{'update_id':99,'message':{'text':'/confirmalerts'}}]}
            if payload['offset']==100:
                return {'ok':True,'result':[{'update_id':100,'message':{'text':'/menu'}}]}
            return {'ok':True,'result':[]}
        return {'ok':True}
    async def handler(token,update):
        messages.append(update['update_id'])
        finished.set()
    monkeypatch.setattr(user_bot,'_call',fake_api)
    monkeypatch.setattr(user_bot,'handle_update',handler)
    task=asyncio.create_task(lease.run_owned('user',lambda:OTHER_TOKEN,user_bot.poll_loop))
    try:
        await asyncio.wait_for(finished.wait(),timeout=3)
        await asyncio.wait_for(_wait_until(lambda:lease.read_offset(_current_claim(OTHER_TOKEN))==101),timeout=3)
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    assert requests[:2]==[-1,100]
    assert messages==[100]
