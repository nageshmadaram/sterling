"""Bounded, authenticated Upstox research acquisition using native contracts.

Quotes (not server receipt time) establish source timestamps. Instrument search
pagination must be complete within the declared bound; it is never a full-market
master claim. Option-chain model IV has no individual quote timestamp, so it is
not inserted into the observed IV archive.
"""
from datetime import date, datetime, timezone
import re
from urllib.parse import quote

from app.services import research_workspace as research
from . import providers
from .store import BrokerError, Unavailable

ROOT = 'https://api.upstox.com'
ALIASES = {'NIFTY': {'NIFTY', 'NIFTY 50', 'NIFTY50'},
           'BANKNIFTY': {'BANKNIFTY', 'NIFTY BANK', 'NIFTYBANK'},
           'FINNIFTY': {'FINNIFTY', 'NIFTY FIN SERVICE'},
           'MIDCPNIFTY': {'MIDCPNIFTY', 'NIFTY MIDCAP SELECT'},
           'SENSEX': {'SENSEX'}, 'BANKEX': {'BANKEX'}}


async def get(path, token, params=None):
    result = await providers.request_json('GET', ROOT + path,
        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}, params=params)
    if result.get('status') != 'success':
        raise BrokerError('Upstox did not confirm this research response.')
    return result


def exchange_prefix(exchange):
    if exchange not in ('NFO', 'BFO'):
        raise BrokerError('Choose NFO or BFO for derivatives research.')
    return 'NSE' if exchange == 'NFO' else 'BSE'


def expiry_day(value):
    try:
        if type(value) is int and 0 < value < 2**53:
            return datetime.fromtimestamp(value / 1000, timezone.utc).astimezone(research.IST).date().isoformat()
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError, OverflowError):
        raise BrokerError('Upstox contract expiry could not be verified.') from None


async def search(symbol, exchange, segments, token, instrument_types=None):
    params = {'query': symbol, 'exchanges': exchange_prefix(exchange), 'segments': segments,
              'records': 30, 'page_number': 1}
    if instrument_types:
        params['instrument_types'] = instrument_types
    all_rows, expected_total, pages = [], None, None
    for page in range(1, 11):
        result = await get('/v2/instruments/search', token, {**params, 'page_number': page})
        outer = result.get('meta_data')
        rows, meta = result.get('data'), outer.get('page') if isinstance(outer, dict) else None
        if not isinstance(rows, list) or not isinstance(meta, dict) or len(rows) > 30:
            raise BrokerError('Upstox instrument-search shape was not confirmed.')
        if any(type(meta.get(k)) is not int for k in ('page_number', 'total_pages', 'total_records')):
            raise BrokerError('Upstox search pagination was not confirmed.')
        if page == 1:
            expected_total, pages = meta['total_records'], meta['total_pages']
            if not 1 <= pages <= 10 or not 0 <= expected_total <= 300:
                raise BrokerError('Narrow this research symbol; instrument search exceeds the supported bound.')
        if meta['page_number'] != page or meta['total_pages'] != pages or meta['total_records'] != expected_total:
            raise BrokerError('Upstox search changed during pagination; retry the lookup.')
        if any(not isinstance(r, dict) or not isinstance(r.get('instrument_key'), str) for r in rows):
            raise BrokerError('Upstox returned a malformed instrument row.')
        all_rows.extend(rows)
        if page == pages:
            if len(all_rows) != expected_total or len({r.get('instrument_key') for r in all_rows}) != len(all_rows):
                raise BrokerError('Upstox search was incomplete or duplicated.')
            return all_rows
    raise BrokerError('Upstox instrument lookup could not be completed.')


async def underlying(symbol, exchange, token):
    rows = await search(symbol, exchange, 'INDEX,EQ', token)
    aliases = ALIASES.get(symbol, {symbol})
    prefix = exchange_prefix(exchange)
    matches = [r for r in rows if r.get('segment') in (prefix + '_INDEX', prefix + '_EQ')
               and str(r.get('trading_symbol', '')).upper() in aliases]
    if len(matches) != 1:
        raise BrokerError('Upstox underlying identity is ambiguous or unavailable. Use its exact symbol.')
    key = matches[0].get('instrument_key')
    if not isinstance(key, str) or not re.fullmatch(prefix + r'_(?:INDEX|EQ)\|[A-Za-z0-9 .&_-]{1,100}', key):
        raise BrokerError('Upstox underlying instrument key was not confirmed.')
    return key


def instrument(row, exchange):
    prefix = exchange_prefix(exchange) + '_FO'
    key = row.get('instrument_key')
    if not isinstance(key, str) or not re.fullmatch(re.escape(prefix) + r'\|[1-9][0-9]{0,12}', key):
        raise BrokerError('Upstox derivative instrument key was not confirmed.')
    if row.get('segment') != prefix or str(row.get('exchange_token')) != key.split('|')[1]:
        raise BrokerError('Upstox derivative segment or exchange token disagrees.')
    return {'provider_key': key, 'contract': 'UPSTOX-' + exchange + '-' + key.split('|')[1],
            'expiry': expiry_day(row.get('expiry')), 'token': key.split('|')[1]}


async def quotes(keys, token, now):
    if not 1 <= len(keys) <= 500 or len(set(keys)) != len(keys):
        raise BrokerError('Choose a bounded set of distinct Upstox instruments.')
    result = await get('/v2/market-quote/quotes', token, {'instrument_key': ','.join(keys)})
    values = result.get('data')
    if not isinstance(values, dict) or len(values) != len(keys):
        raise BrokerError('Upstox quotes are incomplete; no missing quote was zero-filled.')
    by_key = {}
    for row in values.values():
        if not isinstance(row, dict) or not isinstance(row.get('instrument_token'), str) or row['instrument_token'] not in keys or row['instrument_token'] in by_key:
            raise BrokerError('Upstox quote instrument identity disagrees with the request.')
        research.quote_ms(row.get('timestamp'), now)
        by_key[row['instrument_token']] = row
    if set(by_key) != set(keys):
        raise BrokerError('An Upstox quote was not returned for the selected instrument.')
    times = [research.timestamp_ms(r['timestamp']) for r in by_key.values()]
    if max(times) - min(times) > 30000:
        raise BrokerError('Upstox quote timestamps differ by more than thirty seconds.')
    return by_key


async def option_contracts(symbol, exchange, token, expiry=None):
    key = await underlying(symbol, exchange, token)
    result = await get('/v2/option/contract', token, {'instrument_key': key,
        'expiry_date': expiry or ('current_week' if symbol in ALIASES else 'current_month')})
    rows = result.get('data')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20000:
        raise BrokerError('No bounded Upstox option contracts were returned.')
    normalized = []
    for row in rows:
        if not isinstance(row, dict) or row.get('underlying_key') != key or row.get('underlying_symbol') != symbol or row.get('instrument_type') not in ('CE', 'PE'):
            raise BrokerError('Upstox option underlying or right was not confirmed.')
        contract = instrument(row, exchange)
        lot = row.get('lot_size')
        try:
            lot = research.number(lot, positive=True, integer=True)
            lot = int(lot) if lot <= 1000000 else None
        except research.ResearchError:
            lot = None
        contract.update(strike=research.number(row.get('strike_price'), positive=True),
                        right=row['instrument_type'], lot_size=lot)
        normalized.append(contract)
    if len({r['provider_key'] for r in normalized}) != len(normalized):
        raise BrokerError('Duplicate Upstox option contract identity.')
    return key, normalized


async def chain(symbol, exchange, token, account, now, expiry=None):
    underlying_key, contracts = await option_contracts(symbol, exchange, token, expiry)
    today = datetime.fromtimestamp(now / 1000, research.IST).date().isoformat()
    expiries = sorted({r['expiry'] for r in contracts if r['expiry'] >= today})
    if not expiries or (expiry and expiry not in expiries):
        raise BrokerError('No currently listed Upstox option expiry matches this selection.')
    chosen = expiry or expiries[0]
    spot_quote = (await quotes([underlying_key], token, now))[underlying_key]
    spot = research.number(spot_quote.get('last_price'), positive=True)
    eligible = [r for r in contracts if r['expiry'] == chosen]
    strikes = sorted({r['strike'] for r in eligible})
    nearest = min(range(len(strikes)), key=lambda i: abs(strikes[i] - spot))
    selected = set(strikes[max(0, nearest - 10):nearest + 11])
    eligible = [r for r in eligible if r['strike'] in selected]
    keys = [r['provider_key'] for r in eligible] + [underlying_key]
    observed = await quotes(keys, token, now)
    spot = research.number(observed[underlying_key].get('last_price'), positive=True)
    rows, metadata = {}, {}
    for contract in eligible:
        q = observed[contract['provider_key']]
        row = rows.setdefault(contract['strike'], {'strike': contract['strike']})
        side = 'call' if contract['right'] == 'CE' else 'put'
        if side in row:
            raise BrokerError('Duplicate Upstox strike/right in this expiry.')
        row[side] = {'oi': q.get('oi'), 'iv': None, 'ltp': q.get('last_price'), 'volume': q.get('volume'),
                     'symbol': contract['contract'], 'quote_timestamp_ms': research.quote_ms(q.get('timestamp'), now)}
        metadata[exchange + ':' + contract['contract']] = {
            'expiry': chosen, 'instrument_type': contract['right'], 'segment': exchange + '-OPT',
            'strike': contract['strike'], 'lot_size': contract['lot_size'], 'instrument_token': contract['token']}
    snapshot = research.chain_snapshot({'account_id': account, 'research_adapter_version': 1,
        'option_exchange': exchange, 'oldest_quote_timestamp_ms': min(research.quote_ms(q.get('timestamp'), now) for q in observed.values()),
        'spot': spot, 'chain': {chosen: list(rows.values())}, 'contract_metadata': metadata}, symbol, account, now)
    for row in snapshot['expiries'][0]['rows']:
        for side in ('call', 'put'):
            c = next(r for r in eligible if r['contract'] == row[side + '_symbol'])
            row[side + '_provider_key'] = c['provider_key']
    snapshot.update(provider='upstox', coverage='returned_nearest_expiry_strikes_at_most_21_no_full_chain_claim',
                    iv_unavailable_reason='Individual source timestamps are absent from the provider chain IV response.')
    return snapshot


async def futures(symbol, exchange, token, now):
    rows = await search(symbol, exchange, 'FO', token, 'FUT')
    today = datetime.fromtimestamp(now / 1000, research.IST).date().isoformat()
    contracts = []
    for row in rows:
        if row.get('instrument_type') != 'FUT':
            continue
        if not re.fullmatch(re.escape(symbol) + r' FUT [0-9]{2} [A-Z]{3} [0-9]{2}', str(row.get('trading_symbol', ''))):
            continue
        c = instrument(row, exchange)
        if c['expiry'] >= today:
            contracts.append(c)
    if not 1 <= len(contracts) <= 12 or len({c['expiry'] for c in contracts}) != len(contracts):
        raise BrokerError('Select an underlying with one to twelve distinct listed Upstox futures expiries.')
    return sorted(contracts, key=lambda c: c['expiry'])


async def curve(symbol, exchange, token, now):
    contracts = await futures(symbol, exchange, token, now)
    data = await quotes([c['provider_key'] for c in contracts], token, now)
    joined = {exchange + ':' + c['contract']: data[c['provider_key']] for c in contracts}
    spot_key = ''
    try:
        spot_key = await underlying(symbol, exchange, token)
        joined[spot_key] = (await quotes([spot_key], token, now))[spot_key]
    except (BrokerError, Unavailable, research.ResearchError):
        # Already-verified futures can support calendar spreads without a spot
        # quote. The common normalizer withholds every spot-dependent basis.
        spot_key = ''
    snapshot = research.curve_snapshot(contracts, joined, spot_key, symbol, exchange, now)
    for row, contract in zip(snapshot['contracts'], contracts):
        row['provider_key'] = contract['provider_key']
    snapshot.update(provider='upstox', coverage='all_pages_of_filtered_provider_futures_search_not_full_market_master')
    return snapshot


async def historical(key, contract, symbol, exchange, interval, start, end, token, now):
    if not re.fullmatch(exchange_prefix(exchange) + r'_FO\|[1-9][0-9]{0,12}', key):
        raise BrokerError('Historical Upstox contract identity was not confirmed.')
    units, step = {'day': ('days', '1'), '5minute': ('minutes', '5'),
                   '15minute': ('minutes', '15'), '60minute': ('hours', '1')}[interval]
    result = await get('/v3/historical-candle/' + quote(key, safe='') + '/' + units + '/' + step
                       + '/' + end.isoformat() + '/' + start.isoformat(), token)
    data = result.get('data')
    rows = data.get('candles') if isinstance(data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000 or any(not isinstance(r, list) or len(r) != 7 for r in rows):
        raise BrokerError('Bounded Upstox candles with actual OI were not returned.')
    ordered = sorted(rows, key=lambda r: research.timestamp_ms(r[0]))
    snapshot = research.historical_snapshot({'candles': ordered}, contract, symbol, exchange, interval, start, end, now)
    return {**snapshot, 'provider': 'upstox', 'provider_key': key}
