from pathlib import Path
from unittest.mock import AsyncMock
import pytest
from app.services.notifications import telegram_bot as bot, telegram_admin_desk as desk
from app.api.v1.endpoints import deploy_webhook


def test_release_control_and_webhook_use_the_manager_checkout_root():
    root=Path(__file__).resolve().parents[2]
    assert deploy_webhook.ROOT==root
    assert deploy_webhook.STATE==root/'.runtime/stack'

@pytest.mark.asyncio
@pytest.mark.parametrize('section',['deployments','health','approvals','help'])
async def test_admin_child_views_have_refresh_and_home_without_broker_actions(monkeypatch,section):
    send=AsyncMock();monkeypatch.setattr(bot,'_send',send)
    monkeypatch.setattr(desk,'deployments',lambda:'Stored release status')
    monkeypatch.setattr(desk,'approvals',lambda:'Pending requests')
    from app.services import db
    monkeypatch.setattr(db,'is_available',lambda:True)
    await bot._admin_reply('123','admin:'+section)
    buttons=send.await_args.args[2]['inline_keyboard']
    assert any(b.get('callback_data')=='admin:menu' for row in buttons for b in row)
    assert any(b.get('callback_data')=='admin:'+section for row in buttons for b in row)
    assert not any('order' in b.get('callback_data','') or 'algo' in b.get('callback_data','') for row in buttons for b in row)

@pytest.mark.asyncio
async def test_admin_deployments_are_silent_for_wrong_private_sender(monkeypatch):
    monkeypatch.setattr(bot._tg,'TELEGRAM_CHAT_ID','123')
    send=AsyncMock();monkeypatch.setattr(bot,'_send',send)
    await bot._handle_update({'message':{'chat':{'id':456,'type':'private'},'from':{'id':456},'text':'/deployments'}})
    send.assert_not_awaited()
