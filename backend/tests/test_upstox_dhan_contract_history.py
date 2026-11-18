from copy import deepcopy
from datetime import datetime
import json

import httpx
import pytest

from app.core.auth import UserContext
from app.services import research_workspace as archive
from app.services.brokers import store, dhan_research
from tests.test_native_brokers import setup, create
from tests.test_native_broker_research import research

BASE = '/api/v1/brokers/research'
NOW = int(datetime.fromisoformat('2026-11-17T10:00:00+05:30').timestamp() * 1000)
HEADER = 'EXCH_ID,SEGMENT,SECURITY_ID,INSTRUMENT,UNDERLYING_SECURITY_ID,UNDERLYING_SYMBOL,SM_EXPIRY_DATE,STRIKE_PRICE,OPTION_TYPE,LOT_SIZE'


def master(exchange='NFO'):
    prefix, symbol = ('NSE', 'NIFTY') if exchange == 'NFO' else ('BSE', 'SENSEX')
    return HEADER + '\n' + '\n'.join([
        f'{prefix},D,51000,FUTIDX,13,{symbol},2026-11-26,0,XX,50.0',
        f'{prefix},D,51001,FUTIDX,13,{symbol},2026-12-31,0,XX,50.0',
        f'{prefix},D,52000,OPTIDX,13,{symbol},2026-11-26,100,CE,50.0',
        f'{prefix},D,52001,OPTIDX,13,{symbol},2026-11-26,100,PE,50.0'])


@pytest.fixture
def dhan(setup, monkeypatch):
    http, current, calls, transport = setup
    monkeypatch.setattr(store, 'now_ms', lambda: NOW)
    account = create(http, 'dhan')
    store.save_session('alice', account['id'], 1, 'synthetic-dhan-session', 'CLIENT1')
    original = transport['handler']
    data = {'timestamp': [int(datetime.fromisoformat('2026-11-17T09:15:00+05:30').timestamp()),
                          int(datetime.fromisoformat('2026-11-17T09:30:00+05:30').timestamp())],
            'open': [100, 101], 'high': [102, 103], 'low': [99, 100], 'close': [101, 102],
            'volume': [500, 800], 'open_interest': [2000, 2100]}
    change = {'master': lambda x: x, 'history': lambda x: x, 'during_history': lambda: None}

    def remote(request):
        if request.url.path.startswith('/v2/instrument/'):
            calls.append(request)
            assert 'access-token' not in request.headers and 'client-id' not in request.headers
            return httpx.Response(200, text=change['master'](master('BFO' if request.url.path.endswith('BSE_FNO') else 'NFO')))
        if request.url.path.startswith('/v2/charts/'):
            calls.append(request)
            assert request.headers['access-token'] == 'synthetic-dhan-session'
            assert request.headers['client-id'] == 'CLIENT1'
            change['during_history']()
            return httpx.Response(200, json=change['history'](deepcopy(data)))
        return original(request)
    transport['handler'] = remote
    return http, current, account, change, calls


def scope(account, **extra):
    return {'account_id': account['id'], 'underlying': 'NIFTY', 'exchange': 'NFO', **extra}


def body(account, kind='future'):
    return scope(account, kind=kind, contract='DHAN-NFO-' + ('51000' if kind == 'future' else '52000'),
                 expiry='2026-11-26', right='XX' if kind == 'future' else 'CE', strike=None if kind == 'future' else 100.0,
                 interval='15minute', from_date='2026-11-17', to_date='2026-11-17')


@pytest.mark.parametrize('kind', ['future', 'option'])
def test_dhan_contract_lookup_history_archive_and_owner_scope(dhan, kind):
    http, current, account, _, calls = dhan
    query = scope(account, kind=kind, **({'expiry': '2026-11-26'} if kind == 'option' else {}))
    result = http.get(BASE + '/contracts', params=query)
    assert result.status_code == 200, result.text
    assert result.json()['broker'] == 'dhan' and len(result.json()['contracts']) == 2
    assert result.json()['contracts'][0]['lot_size'] == 50
    result = http.post(BASE + '/contract-history', json=body(account, kind))
    assert result.status_code == 200, result.text
    snapshot = result.json()['snapshot']
    assert snapshot['provider'] == 'dhan' and snapshot['candles'][0]['oi'] == 2000
    assert snapshot['contract_kind'] == kind and snapshot['contract_expiry'] == '2026-11-26'
    assert snapshot['contract_right'] == ('XX' if kind == 'future' else 'CE')
    assert snapshot['source'] == 'authenticated_broker_historical_oi' and snapshot['iv'] is None
    request = next(c for c in calls if '/charts/' in c.url.path)
    payload = json.loads(request.content)
    assert payload['oi'] is True and payload['toDate'] == '2026-11-18 00:00:00'
    assert payload['instrument'] == ('FUTIDX' if kind == 'future' else 'OPTIDX')
    assert http.get(BASE, params=scope(account)).json()['snapshot_count'] == 1
    current['user'] = UserContext('bob')
    assert http.get(BASE + '/contracts', params=query).status_code == 403
    assert http.post(BASE + '/contract-history', json=body(account, kind)).status_code == 403


def test_dhan_bfo_and_daily_exclusive_end_date(dhan):
    http, _, account, _, calls = dhan
    result = http.get(BASE + '/contracts', params=scope(account, underlying='SENSEX', exchange='BFO'))
    assert result.status_code == 200 and result.json()['contracts'][0]['contract'] == 'DHAN-BFO-51000'
    data = {**body(account), 'underlying': 'SENSEX', 'exchange': 'BFO', 'contract': 'DHAN-BFO-51000', 'interval': 'day'}
    result = http.post(BASE + '/contract-history', json=data)
    assert result.status_code == 200, result.text
    payload = json.loads(next(c for c in calls if '/charts/' in c.url.path).content)
    assert payload['toDate'] == '2026-11-18' and 'interval' not in payload


@pytest.mark.parametrize('edit', [
    lambda x: x.replace('SECURITY_ID,', 'FOREIGN_ID,', 1),
    lambda x: x.replace('NSE,D,51000', 'BSE,D,51000'),
    lambda x: x.replace('51000,FUTIDX', 'BAD,FUTIDX'),
    lambda x: x.replace('13,NIFTY', '0,NIFTY'),
    lambda x: x.replace('2026-11-26', '2026-99-99'),
    lambda x: x.replace('50.0', 'NaN'),
    lambda x: x + '\n' + x.splitlines()[1],
])
def test_dhan_bad_master_does_not_allow_partial_contracts(dhan, edit):
    http, _, account, change, _ = dhan
    change['master'] = edit
    result = http.get(BASE + '/contracts', params=scope(account))
    assert result.status_code == 422, result.text
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


@pytest.mark.parametrize('edit', [
    lambda x: {k:v for k,v in x.items() if k != 'open_interest'},
    lambda x: {**x, 'open_interest': [2000]},
    lambda x: {**x, 'open_interest': [2000, -1]},
    lambda x: {**x, 'open_interest': [2000, True]},
    lambda x: {**x, 'timestamp': [x['timestamp'][0], x['timestamp'][0]]},
    lambda x: {**x, 'timestamp': [x['timestamp'][0], NOW // 1000 + 1]},
    lambda x: {**x, 'low': [105, 100]},
    lambda x: {**x, 'timestamp': [True, x['timestamp'][1]]},
    lambda x: {**x, 'timestamp': [x['timestamp'][0], 9_000_000_000_000]},
    lambda x: {**x, 'timestamp': [float(x['timestamp'][0]), x['timestamp'][1]]},
])
def test_dhan_invalid_or_missing_oi_candles_never_enter_archive(dhan, edit):
    http, _, account, change, _ = dhan
    change['history'] = edit
    assert http.post(BASE + '/contract-history', json=body(account)).status_code == 422
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


def test_dhan_changed_selection_budget_and_disconnect_guard(dhan, monkeypatch):
    http, _, account, change, _ = dhan
    changed = {**body(account, 'option'), 'strike': 105.0}
    assert http.post(BASE + '/contract-history', json=changed).status_code == 422
    monkeypatch.setattr(dhan_research, 'MASTER_LIMIT', 20)
    assert http.get(BASE + '/contracts', params=scope(account)).status_code == 503
    monkeypatch.setattr(dhan_research, 'MASTER_LIMIT', 64 * 1024 * 1024)
    def disconnect():
        row = store.read_owned('alice', account['id'])
        store.disconnect('alice', account['id'], row['revision'])
    change['during_history'] = disconnect
    assert http.post(BASE + '/contract-history', json=body(account)).status_code == 409
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


def test_upstox_lookup_history_without_a_prior_chain_or_curve(research):
    http, _, account, _, _ = research
    for kind in ('future', 'option'):
        query = scope(account, kind=kind, expiry='2026-11-26')
        result = http.get(BASE + '/contracts', params=query)
        assert result.status_code == 200, result.text
        selected = result.json()['contracts'][0]
        payload = scope(account, kind=kind, **{k:selected[k] for k in ('contract','expiry','right','strike')},
                        interval='15minute', from_date='2026-11-17', to_date='2026-11-17')
        saved = http.post(BASE + '/contract-history', json=payload)
        assert saved.status_code == 200, saved.text
        assert saved.json()['snapshot']['provider'] == 'upstox'
        assert saved.json()['snapshot']['contract_kind'] == kind
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 2


def test_dhan_reordered_columns_preserve_candle_identity(dhan):
    http, _, account, change, _ = dhan
    change['history'] = lambda data: {key:list(reversed(values)) for key,values in data.items()}
    result = http.post(BASE + '/contract-history', json=body(account))
    assert result.status_code == 200, result.text
    candles = result.json()['snapshot']['candles']
    assert candles[0]['asof_ms'] < candles[1]['asof_ms']
    assert candles[0]['oi'] == 2000 and candles[0]['close'] == 101
