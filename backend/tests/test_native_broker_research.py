from datetime import datetime
from copy import deepcopy

import httpx
import pytest

from app.core.auth import UserContext
from app.services import db, research_workspace as archive
from app.services.brokers import store
from tests.test_native_brokers import setup, create

NOW = int(datetime.fromisoformat('2026-11-17T10:00:00+05:30').timestamp() * 1000)
BASE = '/api/v1/brokers/research'


@pytest.fixture
def research(setup, monkeypatch):
    http, current, calls, transport = setup
    monkeypatch.setattr(store, 'now_ms', lambda: NOW)
    account = create(http)
    store.save_session('alice', account['id'], 1, 'synthetic-upstox-session', 'CLIENT1')
    original = transport['handler']
    spot_key = 'NSE_INDEX|Nifty 50'
    contracts = [{'instrument_key': 'NSE_FO|' + str(51000 + i), 'exchange_token': str(51000 + i),
                  'segment': 'NSE_FO', 'expiry': '2026-11-26', 'underlying_key': spot_key,
                  'underlying_symbol': 'NIFTY', 'instrument_type': side, 'strike_price': strike,
                  'lot_size': 50} for i, (strike, side) in enumerate((s, side) for s in [90, 100, 110] for side in ['CE', 'PE'])]
    futures = [{'instrument_key': 'NSE_FO|' + str(52000 + i), 'exchange_token': str(52000 + i),
                'segment': 'NSE_FO', 'expiry': expiry, 'instrument_type': 'FUT',
                'trading_symbol': symbol} for i, (expiry, symbol) in enumerate([
                    ('2026-11-26', 'NIFTY FUT 26 NOV 26'), ('2026-12-31', 'NIFTY FUT 31 DEC 26')])]
    tweak = {'quotes': lambda r: r, 'contracts': lambda r: r, 'search': lambda r: r}

    def payload(data):
        return httpx.Response(200, json={'status': 'success', 'data': data})

    def remote(request):
        path = request.url.path
        if path.endswith('/instruments/search'):
            rows = futures if request.url.params.get('instrument_types') == 'FUT' else [
                {'instrument_key': spot_key, 'segment': 'NSE_INDEX', 'trading_symbol': 'NIFTY'}]
            result = {'status': 'success', 'data': deepcopy(rows), 'meta_data': {'page': {
                'page_number': 1, 'total_pages': 1, 'total_records': len(rows)}}}
            return httpx.Response(200, json=tweak['search'](result))
        if path.endswith('/option/contract'):
            return payload(tweak['contracts'](deepcopy(contracts)))
        if path.endswith('/market-quote/quotes'):
            values = {}
            for i, key in enumerate(request.url.params['instrument_key'].split(',')):
                row = {'instrument_token': key, 'last_price': 100 if key == spot_key else 102 if key.endswith('52000') else 105 if key.endswith('52001') else 6,
                       'oi': 100, 'volume': 100, 'timestamp': datetime.fromtimestamp(store.now_ms() / 1000, archive.IST).isoformat()}
                values['provider-row-' + str(i)] = row
            return payload(tweak['quotes'](values))
        if '/historical-candle/' in path:
            return payload({'candles': [['2026-11-17T09:30:00+05:30', 100, 103, 99, 102, 600, 2100],
                                        ['2026-11-17T09:15:00+05:30', 100, 102, 99, 101, 500, 2000]]})
        return original(request)

    transport['handler'] = remote
    return http, current, account, tweak, transport


def capture(http, account, kind='chain'):
    return http.post(BASE + '/capture', json={'account_id': account['id'], 'underlying': 'NIFTY', 'exchange': 'NFO', 'kind': kind})


def test_upstox_chain_source_identity_metadata_and_owned_archive(research):
    http, current, account, _, _ = research
    result = capture(http, account)
    assert result.status_code == 200, result.text
    snapshot = result.json()['snapshot']
    assert snapshot['provider'] == 'upstox' and snapshot['asof_ms'] == NOW
    rows = snapshot['expiries'][0]['rows']
    assert rows[1]['call_units'] == 50 and rows[1]['call_provider_key'].startswith('NSE_FO|')
    assert all(r['call_iv'] is None and r['put_iv'] is None for r in rows)
    assert snapshot['expiries'][0]['pcr'] == 1
    saved = http.get(BASE, params={'account_id': account['id'], 'underlying': 'NIFTY'}).json()
    assert saved['snapshot_count'] == 1
    inspected = http.get(BASE + '/observation/' + snapshot['id'], params={'account_id': account['id']})
    assert inspected.json()['snapshot']['id'] == snapshot['id']
    assert http.get(BASE + '/screen', params={'account_id': account['id']}).json()['rows'][0]['id'] == snapshot['id']
    current['user'] = UserContext('bob')
    assert http.get(BASE, params={'account_id': account['id'], 'underlying': 'NIFTY'}).status_code == 403


@pytest.mark.parametrize('mutate', [
    lambda rows: next(iter(rows.values())).pop('oi', None),
    lambda rows: next(iter(rows.values())).update(timestamp='2026-11-17T09:00:00+05:30'),
    lambda rows: next(iter(rows.values())).update(timestamp='2026-11-17T10:00:31+05:30'),
    lambda rows: next(iter(rows.values())).update(instrument_token='NSE_FO|999999'),
    lambda rows: next(iter(rows.values())).update(oi=-1),
])
def test_unverified_quote_fields_never_enter_archive(research, mutate):
    http, _, account, tweak, _ = research

    def corrupt(rows):
        # Underlying OI is irrelevant; corrupt the actual option quote batch.
        if len(rows) > 1:
            mutate(rows)
        return rows

    tweak['quotes'] = corrupt
    result = capture(http, account)
    assert result.status_code == 422, result.text
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


def test_invalid_or_incomplete_contract_identity_rejected(research):
    http, _, account, tweak, _ = research
    tweak['contracts'] = lambda rows: [{**r, 'underlying_key': 'FOREIGN|KEY'} for r in rows]
    assert capture(http, account).status_code == 422
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


def test_search_pagination_must_agree_and_complete(research):
    http, _, account, tweak, _ = research

    def incomplete(result):
        result['meta_data']['page']['total_records'] += 1
        return result

    tweak['search'] = incomplete
    assert capture(http, account).status_code == 422


def test_missing_lot_metadata_withholds_units_without_fabricating_it(research):
    http, _, account, tweak, _ = research
    tweak['contracts'] = lambda rows: [{k: v for k, v in r.items() if k != 'lot_size'} for r in rows]
    result = capture(http, account)
    assert result.status_code == 200, result.text
    assert result.json()['snapshot']['expiries'][0]['rows'][0]['call_units'] is None


def test_futures_basis_spreads_and_verified_historical_oi(research):
    http, _, account, _, _ = research
    result = capture(http, account, 'curve')
    assert result.status_code == 200, result.text
    snapshot = result.json()['snapshot']
    assert snapshot['contracts'][0]['basis'] == 2 and snapshot['spreads'][0]['roll_spread'] == 3
    body = {'account_id': account['id'], 'underlying': 'NIFTY', 'exchange': 'NFO',
            'contract': snapshot['contracts'][0]['contract'], 'interval': '15minute',
            'from_date': '2026-11-17', 'to_date': '2026-11-17'}
    history = http.post(BASE + '/historical', json=body)
    assert history.status_code == 200, history.text
    candles = history.json()['snapshot']['candles']
    assert candles[0]['oi'] == 2000 and candles[1]['oi'] == 2100
    assert candles[0]['asof_ms'] < candles[1]['asof_ms']


def test_verified_futures_keep_spreads_when_spot_cannot_be_verified(research):
    http, _, account, tweak, _ = research

    def missing_spot(rows):
        return {} if any('_INDEX|' in r['instrument_token'] for r in rows.values()) else rows

    tweak['quotes'] = missing_spot
    result = capture(http, account, 'curve')
    assert result.status_code == 200, result.text
    snapshot = result.json()['snapshot']
    assert snapshot['spot'] is None and snapshot['spreads'][0]['roll_spread'] == 3
    assert all(row['basis'] is row['basis_pct'] is row['annualized_basis_pct'] is None for row in snapshot['contracts'])


def test_option_history_reverifies_archived_contract_identity(research):
    http, _, account, tweak, _ = research
    snapshot = capture(http, account).json()['snapshot']
    body = {'account_id': account['id'], 'snapshot_id': snapshot['id'], 'expiry': '2026-11-26',
            'strike': 100.0, 'side': 'call', 'interval': '15minute', 'from_date': '2026-11-17', 'to_date': '2026-11-17'}
    result = http.post(BASE + '/option-history', json=body)
    assert result.status_code == 200, result.text
    tweak['contracts'] = lambda rows: [{**r, 'strike_price': r['strike_price'] + 5} for r in rows]
    assert http.post(BASE + '/option-history', json=body).status_code == 422


def test_disconnect_during_acquisition_prevents_archive_write(research):
    http, _, account, tweak, _ = research

    def disconnect(rows):
        if len(rows) > 1:
            row = store.read_owned('alice', account['id'])
            store.disconnect('alice', account['id'], row['revision'])
        return rows

    tweak['quotes'] = disconnect
    result = capture(http, account)
    assert result.status_code == 409, result.text
    assert archive.read('alice', account['id'], 'NIFTY')['snapshot_count'] == 0


def test_removing_credentials_preserves_owned_research_access(research):
    http, _, account, _, _ = research
    snapshot = capture(http, account).json()['snapshot']
    row = store.read_owned('alice', account['id'])
    assert http.delete('/api/v1/brokers/' + account['id'], params={'revision': row['revision']}).status_code == 200
    assert http.get(BASE, params={'account_id': account['id'], 'underlying': 'NIFTY'}).json()['snapshot_count'] == 1
    assert http.get(BASE + '/observation/' + snapshot['id'], params={'account_id': account['id']}).status_code == 200
    row = store.read_owned('alice', account['id'])
    assert row['token'] == row['credentials'] == '' and row['status'] == 'archived'
    assert capture(http, account).status_code == 403


def test_other_login_protocols_do_not_imply_unimplemented_market_data(research):
    http, _, _, _, _ = research
    account = create(http, 'dhan')
    response = http.get(BASE + '/capabilities', params={'account_id': account['id']}).json()
    assert response['owner_id'] == 'alice' and response['capture_chain'] is False
    assert capture(http, account).status_code == 422
