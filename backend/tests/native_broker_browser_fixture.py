"""Loopback-only synthetic native-broker browser backend; never production main.

Actual broker/research routes, persisted grants, Fernet and disposable SQLite.
Only provider transports and the authenticated test identity are synthetic.
"""
import os
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

os.environ['STERLING_UNDER_TEST'] = '1'
os.environ['ENVIRONMENT'] = 'test'
os.environ['STERLING_DB_PATH'] = str(Path(tempfile.mkdtemp(prefix='sterling-native-browser-')) / 'native_test.db')
os.environ['STERLING_SECRET_KEY'] = 'native-browser-fixture-only-' + 'a' * 48
os.environ['STERLING_JWT_SECRET'] = 'native-browser-fixture-only-' + 'b' * 48
os.environ['STERLING_ADMIN_USERNAME'] = 'native-fixture-admin'
os.environ['STERLING_ADMIN_PASSWORD'] = 'native-fixture-password-not-real'
os.environ['STERLING_BROKER_PUBLIC_ORIGIN'] = 'http://127.0.0.1:5198'

from app.core import runtime_env
from tests.hermetic_env import isolate_dotenv
isolate_dotenv(runtime_env)

from fastapi import FastAPI
import httpx
from app.core.auth import UserContext, get_current_user
from app.services import db, research_workspace as archive
from app.services.brokers import store
from app.services.auth import user_store
from app.services.research_participants import COLUMNS
from app.api.v1.endpoints.brokers import router
from tests.feature_grants import grant_kite

app = FastAPI()
app.include_router(router, prefix='/api/v1')
state = {'owner': 'alice', 'count': 0, 'clock': 0, 'refuse': False}
store.now_ms = lambda: state['clock']


def identity():
    return UserContext(state['owner'], role='admin' if state['owner'] == 'default' else 'user')


app.dependency_overrides[get_current_user] = identity
db._available = True


def reset_state():
    if not db.is_disposable_path(db._DB_PATH):
        raise RuntimeError('Refuse non-disposable broker fixture database')
    Path(db._DB_PATH).unlink(missing_ok=True)
    user_store._loaded = False
    user_store._users.clear()
    clock = datetime.now(archive.IST).replace(hour=10, minute=15, second=0, microsecond=0)
    state.update(owner='alice', count=0, clock=int(clock.timestamp() * 1000), refuse=False)
    user_store.bootstrap()
    grant_kite('alice', 'bob')
    store.grant('default', 'alice', True, None, 0)
    store.grant('default', 'bob', True, None, 0)
    return {'now_ms': state['clock'], 'today': clock.date().isoformat(), 'expiry': (clock.date() + timedelta(days=9)).isoformat()}


@app.get('/health')
def health():
    return {'synthetic_fixture': True}


@app.post('/fixture/reset')
def reset():
    return reset_state()


@app.post('/api/v1/fixture/owner/{owner}')
def owner(owner: str):
    if owner not in ('alice', 'bob', 'default'):
        raise ValueError('Only fixture identities are available')
    state['owner'] = owner
    return {'synthetic_fixture': True}


@app.post('/fixture/refuse')
def refuse():
    state['refuse'] = True
    return {'synthetic_fixture': True}


@app.get('/api/v1/auth/me')
def me():
    return {'user_id': state['owner'], 'role': identity().role}


def reply(data):
    return httpx.Response(200, json={'status': 'success', 'data': data})


def provider(request):
    path, host = request.url.path, request.url.host
    if host == 'nsearchives.nseindia.com':
        stamp = path.rsplit('_', 1)[1].removesuffix('.csv')
        day = datetime.strptime(stamp, '%d%m%Y').date()
        lines = ['Participant wise Open Interest as on ' + day.strftime('%b %d,%Y'), ','.join(COLUMNS)]
        for name in ('Client', 'DII', 'FII', 'Pro', 'TOTAL'):
            q = 4 if name == 'TOTAL' else 1
            lines.append(','.join([name] + [str(q)] * 12 + [str(q * 6)] * 2))
        return httpx.Response(200, text='\n'.join(lines))
    if state['refuse']:
        return httpx.Response(403, json={'status': 'error', 'message': 'synthetic provider refusal'})
    if host == 'api.upstox.com':
        if path.endswith('/authorization/token'):
            return httpx.Response(200, json={'access_token': 'synthetic-upstox-token'})
        if path.endswith('/user/profile'):
            return reply({'user_id': 'CLIENT1'})
        prefix = 'BSE' if request.url.params.get('exchanges') == 'BSE' else 'NSE'
        symbol = 'SENSEX' if prefix == 'BSE' else 'NIFTY'
        spot = prefix + '_INDEX|' + ('SENSEX' if prefix == 'BSE' else 'Nifty 50')
        day = datetime.fromtimestamp(state['clock'] / 1000, archive.IST).date()
        expiry = (day + timedelta(days=9)).isoformat()
        if path.endswith('/instruments/search'):
            if request.url.params.get('query') == 'UNKNOWN':
                rows = []
            elif request.url.params.get('instrument_types') == 'FUT':
                rows = [{'instrument_key': prefix + '_FO|' + str(52000 + i), 'exchange_token': str(52000 + i),
                    'segment': prefix + '_FO', 'expiry': (day + timedelta(days=d)).isoformat(), 'instrument_type': 'FUT',
                    'trading_symbol': symbol + ' FUT ' + (day + timedelta(days=d)).strftime('%d %b %y').upper()} for i, d in enumerate((9, 40))]
            else:
                rows = [{'instrument_key': spot, 'trading_symbol': symbol, 'segment': prefix + '_INDEX'}]
            return httpx.Response(200, json={'status': 'success', 'data': rows,
                'meta_data': {'page': {'page_number': 1, 'total_pages': 1, 'total_records': len(rows)}}})
        if path.endswith('/option/contract'):
            root = request.url.params['instrument_key']
            prefix = root.split('_')[0]
            symbol = 'NIFTY' if prefix == 'NSE' else 'SENSEX'
            return reply([{'instrument_key': prefix + '_FO|' + str(51000 + i), 'exchange_token': str(51000 + i),
                'segment': prefix + '_FO', 'expiry': expiry, 'underlying_key': root, 'underlying_symbol': symbol,
                'instrument_type': right, 'strike_price': strike, 'lot_size': 50}
                for i, (strike, right) in enumerate((s, r) for s in (90, 100, 110) for r in ('CE', 'PE'))])
        if path.endswith('/market-quote/quotes'):
            count = min(state['count'], 2)
            stamp = state['clock'] - 120000 + count * 60000
            values = {}
            keys = request.url.params['instrument_key'].split(',')
            chain = any('|51' in key for key in keys)
            for i, key in enumerate(keys):
                option = '|51' in key
                call = int(key.split('|')[1]) % 2 == 0 if option else False
                price = 100 if '_INDEX|' in key else (5 + count if call else 6) if option else 102 if key.endswith('52000') else 105
                values[str(i)] = {'instrument_token': key, 'last_price': price,
                    'oi': 100 + count * 10 if call else 200, 'volume': (100, 200, 500)[count],
                    'timestamp': datetime.fromtimestamp(stamp / 1000, archive.IST).isoformat()}
            if chain:
                state['count'] += 1
            return reply(values)
        if '/historical-candle/' in path:
            return reply({'candles': [[day.isoformat() + 'T09:15:00+05:30', 100, 102, 99, 101, 500, 2000],
                                      [day.isoformat() + 'T09:30:00+05:30', 101, 103, 100, 102, 800, 2100]]})
    if host == 'api-t1.fyers.in':
        if path.endswith('/validate-authcode'):
            return httpx.Response(200, json={'s': 'ok', 'access_token': 'synthetic-fyers-token'})
        if path.endswith('/profile'):
            return httpx.Response(200, json={'s': 'ok', 'data': {'fy_id': 'CLIENT1'}})
    if host == 'api.dhan.co':
        if path == '/v2/profile':
            return httpx.Response(200, json={'dhanClientId': 'CLIENT1'})
        if path.startswith('/v2/instrument/'):
            day = datetime.fromtimestamp(state['clock'] / 1000, archive.IST).date()
            expiry = (day + timedelta(days=9)).isoformat()
            exchange = 'BSE' if path.endswith('BSE_FNO') else 'NSE'
            symbol = 'SENSEX' if exchange == 'BSE' else 'NIFTY'
            header = 'EXCH_ID,SEGMENT,SECURITY_ID,INSTRUMENT,UNDERLYING_SECURITY_ID,UNDERLYING_SYMBOL,SM_EXPIRY_DATE,STRIKE_PRICE,OPTION_TYPE,LOT_SIZE'
            rows = [f'{exchange},D,51000,FUTIDX,13,{symbol},{expiry},0,XX,50.0',
                    f"{exchange},D,51001,FUTIDX,13,{symbol},{(day+timedelta(days=40)).isoformat()},0,XX,50.0",
                    f'{exchange},D,52000,OPTIDX,13,{symbol},{expiry},100,CE,50.0',
                    f'{exchange},D,52001,OPTIDX,13,{symbol},{expiry},100,PE,50.0']
            return httpx.Response(200, text=header + '\n' + '\n'.join(rows))
        if path.startswith('/v2/charts/'):
            import json
            far = json.loads(request.content)['securityId'] == '51001'
            day = datetime.fromtimestamp(state['clock'] / 1000, archive.IST).replace(hour=9, minute=15)
            return httpx.Response(200, json={'timestamp': [int(day.timestamp()), int(day.timestamp())+900],
                'open': [105, 106] if far else [100, 101], 'high': [107, 108] if far else [102, 103], 'low': [104, 105] if far else [99, 100], 'close': [106, 107] if far else [101, 102],
                'volume': [500, 800], 'open_interest': [3000, 3100] if far else [2000, 2100]})
    raise RuntimeError('Fixture rejected unexpected provider network destination')


_real_client = httpx.AsyncClient
httpx.AsyncClient = lambda **kwargs: _real_client(**kwargs, transport=httpx.MockTransport(provider))
reset_state()
