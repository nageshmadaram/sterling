"""Isolated read-only user-bot desk tests; no network, trading or real secrets."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest

from app.services.notifications import telegram_user_desk as desk
from app.services.exchanges.kite import accounts


@pytest.mark.asyncio
async def test_read_views_use_exact_account_owner_and_never_send_order_writes(monkeypatch):
    owner = SimpleNamespace(user_id='owner',id='owner_kite',label='Primary',
                            is_paper=False,token_is_live=True)
    client = SimpleNamespace(
        get_margins=AsyncMock(return_value={'equity':{
            'net':1234.5,'utilised':{'debits':10},'available':{'opening_balance':1400}}}),
        get_positions=AsyncMock(return_value=[{'symbol':'NFO:NIFTY',
             'size':50,'unrealized_pnl':12.4}]),
        get_orders=AsyncMock(return_value=[{'tradingsymbol':'NIFTY',
            'transaction_type':'BUY','quantity':50,'status':'COMPLETE',
            'order_timestamp':'2026-11-15T11:00:00'}]),
    )
    monkeypatch.setattr(accounts,'get_active',lambda uid:owner if uid=='owner' else None)
    acquire=AsyncMock(return_value=client)
    monkeypatch.setattr(accounts,'acquire_client',acquire)
    assert '₹1,234.50' in await desk.funds('owner')
    assert 'NFO:NIFTY' in await desk.positions('owner')
    assert 'COMPLETE' in await desk.orders('owner')
    assert acquire.await_count==3
    assert 'No active Kite account' in await desk.funds('attacker')
    assert acquire.await_count==3
    client.get_margins.assert_awaited_once()
    client.get_positions.assert_awaited_once()
    client.get_orders.assert_awaited_once()


@pytest.mark.asyncio
async def test_offline_kite_is_not_reported_as_flat(monkeypatch):
    offline=SimpleNamespace(user_id='owner',id='offline',label='Offline',
                            is_paper=False,token_is_live=False)
    monkeypatch.setattr(accounts,'get_active',lambda _:offline)
    acquire=AsyncMock()
    monkeypatch.setattr(accounts,'acquire_client',acquire)
    msg=await desk.positions('owner')
    assert 'offline or unverified' in msg
    assert 'No open positions' not in msg
    acquire.assert_not_awaited()


@pytest.mark.asyncio
async def test_kite_read_failure_does_not_claim_zero_orders_or_positions(monkeypatch):
    active=SimpleNamespace(user_id='owner',id='active',label='Primary',
                           is_paper=False,token_is_live=True)
    monkeypatch.setattr(accounts,'get_active',lambda _:active)
    client=SimpleNamespace(get_positions=AsyncMock(side_effect=RuntimeError('secret')),
                           get_orders=AsyncMock(side_effect=RuntimeError('secret')))
    monkeypatch.setattr(accounts,'acquire_client',AsyncMock(return_value=client))
    assert 'no flatness claim can be made' in await desk.positions('owner')
    msg=await desk.orders('owner')
    assert 'no order-state claim can be made' in msg
    assert 'secret' not in msg


@pytest.mark.asyncio
async def test_signal_reader_uses_exact_owner_id_and_recent_stored_rows(monkeypatch):
    now=int(datetime.now(timezone.utc).timestamp()*1000)
    called=[]
    def stored(uid):
        called.append(uid)
        return [(now-60_000,'SuperTrend','NIFTY','LONG')]
    monkeypatch.setattr(desk,'_stored_signal_rows',stored)
    result=await desk.signals('owner')
    assert 'NIFTY' in result
    assert 'SuperTrend' in result
    assert 'No strategy execution' in result
    assert called==['owner']


def test_persisted_signal_sources_are_owner_scoped_and_do_not_start_engines(monkeypatch):
    from app.services import db
    import json
    now=int(datetime.now(timezone.utc).timestamp()*1000)
    values={'kite_engine_signals_owner':json.dumps({'rows':[
        {'underlying':'NIFTY','direction':'LONG','timestamp_ms':now,'is_active':True}]}),
        'kite_engine_signals_other':json.dumps({'rows':[
        {'underlying':'SECRET','direction':'SHORT','timestamp_ms':now,'is_active':True}]})}
    monkeypatch.setattr(db,'get_config',lambda key, default='':values.get(key,default))
    from contextlib import contextmanager
    @contextmanager
    def empty_ema():
        class Conn:
            def execute(self,*args,**kwargs):
                return []
        yield Conn()
    monkeypatch.setattr(db,'_conn',empty_ema)
    assert any('NIFTY' in row for row in desk._stored_signal_rows('owner'))
    assert all('SECRET' not in row for row in desk._stored_signal_rows('owner'))
