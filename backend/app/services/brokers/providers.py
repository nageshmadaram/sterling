"""Original account-scoped HTTP adapters, informed by pinned OpenAlgo protocols.

No shared BROKER_API_KEY environment, upstream plugin import or order endpoint.
Every remote origin/path is fixed here, not supplied by a browser or response.
"""
from __future__ import annotations

import hashlib
import os
from urllib.parse import urlencode, urlsplit

import httpx

from .store import BrokerError, Unavailable

REFERENCE = 'https://github.com/marketcalls/openalgo/tree/a1d539764f0c63bd1aa80ff4f61f9b2472dac3ab'
CATALOG = {
    'upstox': {'name': 'Upstox', 'login': 'oauth', 'accent': 'violet',
               'setup_url': 'https://upstox.com/developer/api-documentation/authentication/'},
    'fyers': {'name': 'FYERS', 'login': 'oauth', 'accent': 'blue',
              'setup_url': 'https://myapi.fyers.in/'},
    'dhan': {'name': 'Dhan', 'login': 'access_token', 'accent': 'green',
             'setup_url': 'https://dhanhq.co/docs/v2/authentication/'},
}


def public_origin():
    from app.core import runtime_env
    # A named Sterling deployment already declares its canonical public origin.
    # Never send its broker consent back to a development-only loopback address.
    # Both settings are operator-controlled; request Host/forwarded headers are
    # deliberately not used to construct credential-bearing redirects.
    value = (os.environ.get('STERLING_BROKER_PUBLIC_ORIGIN')
             or os.environ.get('STERLING_CLOUDFLARE_HOSTNAME') or '').rstrip('/')
    if not value and not runtime_env.is_production():
        value = 'http://127.0.0.1:5173'
    try:
        parsed = urlsplit(value)
        parsed.port  # Validate malformed configured ports as well as the host.
    except ValueError:
        raise Unavailable('Configure a valid public Sterling broker callback origin.') from None
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment
            or (parsed.scheme != 'https' and parsed.hostname not in ('127.0.0.1', 'localhost', '::1'))):
        raise Unavailable('Configure the public Sterling broker callback origin before starting OAuth login.')
    return value


def redirect_uri(broker):
    if broker not in CATALOG or CATALOG[broker]['login'] != 'oauth':
        raise BrokerError('This broker does not use a browser callback.')
    return public_origin() + '/api/v1/brokers/oauth/' + broker + '/callback'


def authorization_url(broker, credentials, state):
    callback = redirect_uri(broker)
    if broker == 'upstox':
        return 'https://api.upstox.com/v2/login/authorization/dialog?' + urlencode({
            'client_id': credentials['api_key'], 'redirect_uri': callback, 'response_type': 'code', 'state': state})
    if broker == 'fyers':
        return 'https://api-t1.fyers.in/api/v3/generate-authcode?' + urlencode({
            'client_id': credentials['api_key'], 'redirect_uri': callback, 'response_type': 'code', 'state': state})
    raise BrokerError('Choose a broker with a supported browser login flow.')


async def request_json(method, url, *, headers=None, data=None, json=None, params=None):
    # Private callers use only literal known origins/paths. Never forward a
    # browser's headers, cookies, credentials, proxy or provider redirect.
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
            async with client.stream(method, url, headers=headers, data=data, json=json, params=params) as response:
                if response.status_code in (401, 403):
                    raise BrokerError('The broker refused this session. Reconnect or check your app permissions.')
                if response.status_code != 200:
                    raise Unavailable('The broker is unavailable or refused this request. Try again later.')
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > 2_000_000:
                        raise Unavailable('The broker response exceeded the supported size.')
                import json as codec
                result = codec.loads(content)
                if not isinstance(result, dict):
                    raise ValueError()
                return result
    except (BrokerError, Unavailable):
        raise
    except (httpx.HTTPError, ValueError):
        raise Unavailable('The broker response could not be verified. No substitute data was used.') from None


async def exchange(broker, credentials, code):
    if broker == 'upstox':
        result = await request_json('POST', 'https://api.upstox.com/v2/login/authorization/token', data={
            'code': code, 'client_id': credentials['api_key'], 'client_secret': credentials['api_secret'],
            'redirect_uri': redirect_uri(broker), 'grant_type': 'authorization_code'})
        token = result.get('access_token')
    elif broker == 'fyers':
        result = await request_json('POST', 'https://api-t1.fyers.in/api/v3/validate-authcode', json={
            'grant_type': 'authorization_code', 'appIdHash': hashlib.sha256(
                (credentials['api_key'] + ':' + credentials['api_secret']).encode()).hexdigest(), 'code': code})
        token = result.get('access_token') if result.get('s') == 'ok' else None
    else:
        raise BrokerError('This broker requires its dedicated connection flow.')
    if not isinstance(token, str) or not 8 <= len(token) <= 8192 or any(c.isspace() for c in token):
        raise BrokerError('The broker did not return a valid session. Start login again.')
    return token


async def profile(broker, credentials, token):
    if broker == 'upstox':
        result = await request_json('GET', 'https://api.upstox.com/v2/user/profile',
                                    headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
        data = result.get('data')
        identity = data.get('user_id') if result.get('status') == 'success' and isinstance(data, dict) else None
    elif broker == 'fyers':
        result = await request_json('GET', 'https://api-t1.fyers.in/api/v3/profile',
                                    headers={'Authorization': credentials['api_key'] + ':' + token})
        data = result.get('data')
        identity = data.get('fy_id') if result.get('s') == 'ok' and isinstance(data, dict) else None
    elif broker == 'dhan':
        result = await request_json('GET', 'https://api.dhan.co/v2/profile', headers={'access-token': token})
        identity = result.get('dhanClientId')
    else:
        raise BrokerError('Unknown broker provider.')
    if not isinstance(identity, str) or not 1 <= len(identity) <= 100:
        raise BrokerError('Broker client identity was not verified. No session was saved.')
    return identity
