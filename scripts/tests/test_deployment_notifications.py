"""Mock-only deployment announcement delivery, acknowledgement and retry tests."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('isolated_deployment_notice',ROOT/'scripts/notify_deployment.py')
notice=importlib.util.module_from_spec(spec);spec.loader.exec_module(notice)
SHA='a'*40

@pytest.fixture
def installed(tmp_path,monkeypatch):
    monkeypatch.setattr(notice,'STATE',tmp_path)
    (tmp_path/'published.json').write_text(json.dumps({'sha':SHA}))
    (tmp_path/'status.json').write_text(json.dumps({'backend_runtime_sha':'b'*40,
        'public_ready':{'cloudflare':True},'urls':{'cloudflare':'https://sterling.example'}}))
    saved={}
    db=SimpleNamespace(get_config_strict=lambda key,default='':saved.get(key,default),
        set_config_strict=lambda key,value:saved.__setitem__(key,value))
    api=AsyncMock(return_value={'ok':True,'result':{'message_id':123}})
    monkeypatch.setattr(notice,'_runtime',lambda:(db,SimpleNamespace(TELEGRAM_TOKEN='synthetic',TELEGRAM_CHAT_ID='123'),SimpleNamespace(_api=api)))
    monkeypatch.setattr(notice,'get_git_info',lambda sha:{'short_sha':sha[:12],'author':'Synthetic',
        'subject':'Restore login & signal menus','date':''})
    return saved,db,api

@pytest.mark.asyncio
async def test_acknowledges_only_provider_success_and_deduplicates(installed):
    saved,db,api=installed
    result=await notice.send_deployment_notification(SHA)
    assert result['sent'] and result['message_id']==123
    assert saved['sterling_last_deployment_notified']==SHA
    assert (await notice.send_deployment_notification(SHA))['reason']=='ALREADY_NOTIFIED'
    assert api.await_count==1
    payload=api.await_args.args[1]
    assert 'Restore login &amp; signal menus' in payload['text']
    assert 'web_app' not in json.dumps(payload)

@pytest.mark.asyncio
async def test_failed_provider_response_stays_retryable_without_raw_errors(installed):
    saved,db,api=installed;api.return_value={'ok':False,'error_code':429,'description':'sensitive provider content'}
    result=await notice.send_deployment_notification(SHA)
    assert result=={'sent':False,'sha':SHA,'error_code':'RATE_LIMITED'}
    assert not saved
    api.return_value={'ok':True,'result':{'message_id':124}}
    assert (await notice.send_deployment_notification(SHA))['sent'];assert api.await_count==2

@pytest.mark.asyncio
async def test_provider_receipt_prevents_duplicate_when_db_ack_write_fails(installed):
    saved,db,api=installed
    def failed(*args):raise RuntimeError('Storage down')
    db.set_config_strict=failed
    result=await notice.send_deployment_notification(SHA)
    assert result['sent'] and result['dedup_storage']=='receipt_only'
    assert (await notice.send_deployment_notification(SHA))['reason']=='ALREADY_NOTIFIED'
    assert api.await_count==1

@pytest.mark.asyncio
async def test_never_announces_unpublished_or_invalid_source(installed):
    saved,db,api=installed
    for sha in ['b'*40,'unknown','--force']:
        assert (await notice.send_deployment_notification(sha))['reason']=='SHA_NOT_PUBLISHED'
    api.assert_not_awaited()


def test_manager_tracks_failures_retries_and_acknowledges(monkeypatch,tmp_path):
    spec=importlib.util.spec_from_file_location('notification_manager',ROOT/'scripts/sterling_stack.py')
    stack=importlib.util.module_from_spec(spec);spec.loader.exec_module(stack)
    monkeypatch.delenv('STERLING_DEPLOY_NOTIFY',raising=False);monkeypatch.setattr(stack,'STATE',tmp_path)
    clock=[10];monkeypatch.setattr(stack.time,'monotonic',lambda:clock[0])
    manager=object.__new__(stack.Stack);manager.python=Path('/runtime/python')
    manager.publisher=SimpleNamespace(current=lambda:SHA)
    manager.status={'local_release_commit':SHA,'cloudflare_release_commit':SHA,'public_ready':{'cloudflare':True},
                    'release_identity_checked_at_ms':int(stack.time.time()*1000)}
    calls=[]
    def spawn(command,**kwargs):
        calls.append(command)
        value={'sent':len(calls)>1,'sha':SHA,'error_code':'RATE_LIMITED'}
        kwargs['stdout'].write(json.dumps(value));kwargs['stdout'].flush()
        return SimpleNamespace(poll=lambda:0)
    monkeypatch.setattr(stack.subprocess,'Popen',spawn)
    manager.notify_deployment(SHA);manager.poll_deployment_notification(clock[0])
    assert manager.status['deployment_notification']['state']=='retrying' and len(calls)==1
    clock[0]=71;manager.poll_deployment_notification(clock[0]);assert len(calls)==2
    manager.poll_deployment_notification(72);assert manager.status['deployment_notification']['state']=='sent'
    manager.poll_deployment_notification(200);assert len(calls)==2
