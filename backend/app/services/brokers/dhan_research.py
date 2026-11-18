"""Original Dhan contract discovery and timestamped historical OI acquisition.

Public fixed-origin segment masters identify contracts, never authenticate users.
Every acquisition still requires a verified owned Dhan session. REST last-trade
clocks do not timestamp OI; live chain/curve admission remains unavailable.
"""
import asyncio
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import io
import re

import httpx
from starlette.concurrency import run_in_threadpool

from app.services import research_workspace as research
from . import providers
from .store import BrokerError, Unavailable

SEGMENTS = {'NFO': 'NSE_FNO', 'BFO': 'BSE_FNO'}
MASTER_LIMIT = 64 * 1024 * 1024


def segment(exchange):
    if exchange not in SEGMENTS:
        raise BrokerError('Choose NFO or BFO for Dhan derivatives research.')
    return SEGMENTS[exchange]


async def master_text(exchange):
    # No caller URL, credentials, redirects, proxies or persistent master cache.
    try:
        async with asyncio.timeout(20):
            async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
                async with client.stream('GET', 'https://api.dhan.co/v2/instrument/' + segment(exchange)) as response:
                    if response.status_code != 200:
                        raise Unavailable('Dhan contract master is unavailable. No retained master was substituted.')
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > MASTER_LIMIT:
                            raise Unavailable('Dhan contract master exceeds the supported size.')
                    return body.decode('utf-8-sig')
    except (httpx.HTTPError, UnicodeError, TimeoutError):
        raise Unavailable('Dhan contract master could not be read. Retry the lookup.') from None


def numeric(value, *, integer=False):
    try:
        result = Decimal(value)
        if not result.is_finite() or result <= 0 or result > 9_007_199_254_740_991 or (integer and result != result.to_integral_value()):
            raise ValueError()
        return int(result) if integer else float(result)
    except (InvalidOperation, ValueError, TypeError):
        raise BrokerError('Dhan contract numeric metadata was not verified.') from None


def parse_master(text, underlying, exchange, kind, expiry, now):
    segment(exchange)
    wanted = ('FUTIDX', 'FUTSTK') if kind == 'future' else ('OPTIDX', 'OPTSTK')
    if kind not in ('future', 'option') or (kind == 'option' and not expiry):
        raise BrokerError('Choose a contract type and an explicit option expiry.')
    if expiry:
        try:
            date.fromisoformat(expiry)
        except ValueError:
            raise BrokerError('Choose a valid contract expiry.') from None
    today = datetime.fromtimestamp(now / 1000, research.IST).date().isoformat()
    required = {'EXCH_ID', 'SEGMENT', 'SECURITY_ID', 'INSTRUMENT', 'UNDERLYING_SECURITY_ID',
                'UNDERLYING_SYMBOL', 'SM_EXPIRY_DATE', 'STRIKE_PRICE', 'OPTION_TYPE', 'LOT_SIZE'}
    rows, seen = [], set()
    try:
        reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
        headers = reader.fieldnames or []
        if not required.issubset(headers) or len(headers) != len(set(headers)):
            raise BrokerError('Dhan contract-master columns were not confirmed.')
        for count, row in enumerate(reader, 1):
            if count > 250000 or None in row or any(v is None or len(v) > 1024 for v in row.values()):
                raise BrokerError('Dhan contract master is excessive or malformed.')
            if row['UNDERLYING_SYMBOL'] != underlying or row['INSTRUMENT'] not in wanted:
                continue
            if row['EXCH_ID'] != segment(exchange)[:3] or row['SEGMENT'] != 'D':
                raise BrokerError('Dhan contract exchange or segment disagrees.')
            identity, parent = row['SECURITY_ID'], row['UNDERLYING_SECURITY_ID']
            if not re.fullmatch(r'[1-9][0-9]{0,12}', identity) or not re.fullmatch(r'[1-9][0-9]{0,12}', parent) or identity in seen:
                raise BrokerError('Dhan contract security identity is invalid or duplicated.')
            seen.add(identity)
            try:
                day = date.fromisoformat(row['SM_EXPIRY_DATE']).isoformat()
            except ValueError:
                raise BrokerError('Dhan contract expiry was not verified.') from None
            if day < today or (expiry and day != expiry):
                continue
            right = row['OPTION_TYPE'] if kind == 'option' else 'XX'
            if kind == 'option' and right not in ('CE', 'PE'):
                raise BrokerError('Dhan option right was not verified.')
            rows.append({'contract': 'DHAN-' + exchange + '-' + identity, 'provider_key': identity,
                         'expiry': day, 'right': right, 'strike': numeric(row['STRIKE_PRICE']) if kind == 'option' else None,
                         'lot_size': numeric(row['LOT_SIZE'], integer=True), 'instrument': row['INSTRUMENT'],
                         'underlying_security_id': parent})
            if len(rows) > (12 if kind == 'future' else 1000):
                raise BrokerError('Narrow the Dhan contract selection; too many matching contracts.')
    except csv.Error:
        raise BrokerError('Dhan contract-master CSV could not be verified.') from None
    if not rows or len({(r['expiry'], r['right'], r['strike']) for r in rows}) != len(rows) or len({r['underlying_security_id'] for r in rows}) != 1:
        raise BrokerError('Dhan contracts are absent, ambiguous or duplicated for this selection.')
    return sorted(rows, key=lambda r: (r['expiry'], r['strike'] or 0, r['right']))


async def contracts(underlying, exchange, kind, expiry, now):
    text = await master_text(exchange)
    return await run_in_threadpool(parse_master, text, underlying, exchange, kind, expiry, now)


async def historical(contract, underlying, exchange, interval, start, end, token, client_id, now):
    key = contract['provider_key']
    if contract['contract'] != 'DHAN-' + exchange + '-' + key or not re.fullmatch(r'[1-9][0-9]{0,12}', key):
        raise BrokerError('Dhan historical contract identity was not confirmed.')
    if end > date.fromisoformat(contract['expiry']):
        raise BrokerError('Historical dates must not extend beyond the selected contract expiry.')
    payload = {'securityId': key, 'exchangeSegment': segment(exchange), 'instrument': contract['instrument'],
               'oi': True, 'fromDate': start.isoformat(), 'toDate': (end + timedelta(days=1)).isoformat()}
    if interval != 'day':
        if interval not in ('5minute', '15minute', '60minute'):
            raise BrokerError('Choose a supported historical interval.')
        payload['interval'] = interval.removesuffix('minute')
        payload['fromDate'] += ' 00:00:00'
        payload['toDate'] += ' 00:00:00'
    result = await providers.request_json('POST', 'https://api.dhan.co/v2/charts/' + ('historical' if interval == 'day' else 'intraday'),
        headers={'access-token': token, 'client-id': client_id, 'Accept': 'application/json'}, json=payload)
    fields = ['timestamp', 'open', 'high', 'low', 'close', 'volume', 'open_interest']
    if result.get('status') not in (None, 'success') or any(not isinstance(result.get(k), list) for k in fields):
        raise BrokerError('Dhan historical candles with actual OI were not returned.')
    size = len(result['timestamp'])
    if not 1 <= size <= 5000 or any(len(result[k]) != size for k in fields):
        raise BrokerError('Dhan historical columns are incomplete or excessive.')
    rows = []
    for values in zip(*(result[k] for k in fields)):
        stamp = values[0]
        if type(stamp) is not int or not 0 < stamp <= now // 1000:
            raise BrokerError('Dhan historical epoch timestamp was not verified.')
        rows.append([datetime.fromtimestamp(stamp, research.IST).isoformat(), *values[1:]])
    rows.sort(key=lambda r: research.timestamp_ms(r[0]))
    snapshot = research.historical_snapshot({'candles': rows}, contract['contract'], underlying, exchange, interval, start, end, now)
    return {**snapshot, 'provider': 'dhan', 'provider_key': key, 'contract_expiry': contract['expiry']}
