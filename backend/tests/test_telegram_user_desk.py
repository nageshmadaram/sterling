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
        get_positions_raw=AsyncMock(return_value={'net':[{'tradingsymbol':'NFO:NIFTY',
             'quantity':50,'unrealised':12.4}]}),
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
    client.get_positions_raw.assert_awaited_once_with(strict=True)
    client.get_orders.assert_awaited_once_with(strict=True)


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
    client=SimpleNamespace(get_positions_raw=AsyncMock(side_effect=RuntimeError('secret')),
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


@pytest.mark.asyncio
@pytest.mark.parametrize('net', [None, [None], [{}], [{'tradingsymbol':'NIFTY','quantity':'bad'}],
    [{'tradingsymbol':'NIFTY','quantity':0}, {'quantity':50}]])
async def test_malformed_position_rows_never_report_flat(monkeypatch, net):
    client = SimpleNamespace(get_positions_raw=AsyncMock(return_value={'net':net}))
    monkeypatch.setattr(desk, '_read_client', AsyncMock(return_value=(client, '')))
    result = await desk.positions('owner')
    assert 'no flatness claim' in result
    assert 'No open positions' not in result


@pytest.mark.asyncio
async def test_raw_positions_distinguish_total_from_unrealized_pnl(monkeypatch):
    client = SimpleNamespace(get_positions_raw=AsyncMock(return_value={'net':[
        {'tradingsymbol':'NIFTY','quantity':50,'pnl':999,'unrealised':12.4}]}))
    monkeypatch.setattr(desk, '_read_client', AsyncMock(return_value=(client, '')))
    result = await desk.positions('owner')
    assert 'Unrealized P&L ₹12.40' in result
    assert '999' not in result


@pytest.mark.asyncio
@pytest.mark.parametrize('rows', [[None], [{}], [{'tradingsymbol':'NIFTY'}]])
async def test_malformed_order_rows_do_not_claim_valid_order_state(monkeypatch, rows):
    client = SimpleNamespace(get_orders=AsyncMock(return_value=rows))
    monkeypatch.setattr(desk, '_read_client', AsyncMock(return_value=(client, '')))
    assert 'no order-state claim' in await desk.orders('owner')


@pytest.mark.asyncio
async def test_all_persisted_signal_sources_use_owner_and_freshness_without_writes(monkeypatch):
    import json
    import sqlite3
    from contextlib import contextmanager
    from app.services import db
    now = int(datetime.now(timezone.utc).timestamp()*1000)
    values = {
        'kite_engine_signals_owner': {'rows':[
            {'underlying':'ST_OWNER','timestamp_ms':now,'direction':'LONG'},
            {'underlying':'REPLAY','timestamp_ms':now,'is_replay':True},
            {'underlying':'OLD','timestamp_ms':now-25*60*60_000},
            {'underlying':'FUTURE','timestamp_ms':now+120_000}]},
        'snapback.last_rows.v1:owner': {'rows':[
            {'symbol':'SNAP_OWNER','timestamp_ms':now,'state':'armed','direction':'SHORT'}]},
        'gamma_move_signals:owner': [
            {'instrument':'malformed'},
            {'underlying':'GAMMA_OWNER','at_ms':now,'instrument':{'option_type':'CE'}}],
    }
    queried = []
    def get_config(key, default=''):
        queried.append(key)
        return json.dumps(values[key]) if key in values else default
    monkeypatch.setattr(db, 'get_config', get_config)
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE ema_trend_documents(owner_uid,kind,updated_ms,data_json)')
    for uid, symbol in [('owner','EMA_OWNER'), ('other','OTHER_TENANT')]:
        conn.execute('INSERT INTO ema_trend_documents VALUES(?,?,?,?)',
            (uid,'signal',now,json.dumps({'symbol':symbol,'close_ms':now,'direction':'LONG'})))
    # Any write or optional-table creation by the reader fails this test.
    conn.set_authorizer(lambda action, *args: sqlite3.SQLITE_OK if action in
        (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ) else sqlite3.SQLITE_DENY)
    @contextmanager
    def read_connection():
        yield conn
    monkeypatch.setattr(db, '_conn', read_connection)
    # Execute synchronously here; the async presentation runs the same reader
    # in its worker thread in production.
    rows = desk._stored_signal_rows('owner')
    conn.close()
    monkeypatch.setattr(desk, '_stored_signal_rows', lambda uid: rows)
    result = await desk.signals('owner')
    for symbol in ('ST_OWNER', 'SNAP_OWNER', 'GAMMA_OWNER', 'EMA_OWNER'):
        assert symbol in result
    for symbol in ('OTHER_TENANT', 'REPLAY', 'OLD', 'FUTURE'):
        assert symbol not in result
    assert queried == ['kite_engine_signals_owner', 'snapback.last_rows.v1:owner',
                       'gamma_move_signals:owner']


@pytest.mark.asyncio
@pytest.mark.parametrize('method, payload', [('get_positions_raw', None), ('get_positions_raw', {}),
    ('get_positions_raw', {'net':None}), ('get_orders', None), ('get_orders', {})])
async def test_strict_kite_adapter_preserves_unavailable_response(method, payload):
    from app.services.exchanges.kite.client import KiteClient
    client = object.__new__(KiteClient)
    client._access_token = 'synthetic-test-session'
    client._auth_get = AsyncMock(return_value=payload)
    with pytest.raises(ValueError, match='Unexpected Kite'):
        await getattr(client, method)(strict=True)


@pytest.mark.asyncio
@pytest.mark.parametrize('method', ['get_positions_raw', 'get_orders'])
async def test_strict_kite_adapter_never_turns_absent_session_into_empty(method):
    from app.services.exchanges.kite.client import KiteClient
    client = object.__new__(KiteClient)
    client._access_token = ''
    client._auth_get = AsyncMock()
    with pytest.raises(ValueError, match='current Kite session'):
        await getattr(client, method)(strict=True)
    client._auth_get.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('method, payload', [('get_positions_raw', {'net':[]}), ('get_orders', [])])
async def test_strict_kite_adapter_accepts_confirmed_empty(method, payload):
    from app.services.exchanges.kite.client import KiteClient
    client = object.__new__(KiteClient)
    client._access_token = 'synthetic-test-session'
    client._auth_get = AsyncMock(return_value=payload)
    assert await getattr(client, method)(strict=True) == payload
