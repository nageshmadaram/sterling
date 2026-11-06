"""One administrator-owned App installation; credentials never leave the server."""
from __future__ import annotations
import base64
import hashlib
import json
import re
import threading
import time
from datetime import datetime
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from app.services import github_delivery as delivery

_KEY = 'github_delivery_shared_app'
_LOCK = threading.RLock()
_TOKENS: dict = {}
_FAILURES: dict = {}
_READ = {'contents':'read','pull_requests':'read','actions':'read','checks':'read','statuses':'read','administration':'read'}


def _load():
    raw = delivery._read(_KEY)
    if not raw:
        return {}
    from app.core import security
    try:
        if not raw.startswith('fernet:'):
            raise ValueError()
        value = json.loads(security.decrypt(raw))
        if not isinstance(value, dict) or not value.get('client_id') or not value.get('private_key'):
            raise ValueError()
        return value
    except Exception:
        raise delivery.Unavailable('The administrator must replace the saved GitHub App credentials') from None


def _private_key(pem):
    try:
        key = serialization.load_pem_private_key(pem.encode(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise ValueError()
        return key
    except Exception:
        raise delivery.Unavailable('Choose the unencrypted RSA private-key PEM generated in GitHub App settings') from None


def _jwt(config):
    def encode(value):
        return base64.urlsafe_b64encode(value).rstrip(b'=')
    now = int(time.time())
    message = b'.'.join(encode(json.dumps(v, separators=(',', ':')).encode()) for v in (
        {'alg':'RS256','typ':'JWT'}, {'iat':now-60,'exp':now+540,'iss':config['client_id']}))
    signature = _private_key(config['private_key']).sign(message, padding.PKCS1v15(), hashes.SHA256())
    return (message+b'.'+encode(signature)).decode()


def _issue(config, write=False):
    jwt = _jwt(config)
    installation = delivery.repo_get('/installation', jwt)
    if (not isinstance(installation, dict) or type(installation.get('id')) is not int
            or installation['id'] < 1 or (installation.get('account') or {}).get('login') != 'nageshmadaram'
            or installation.get('suspended_at')):
        raise delivery.Unavailable('Install this GitHub App on nageshmadaram/sterling and approve its permissions')
    permissions = {**_READ, **({'contents':'write'} if write else {})}
    # Explicit single-repository scope, even if the owner installed the App widely.
    value = delivery._request('https://api.github.com/app/installations/'+str(installation['id'])+'/access_tokens',
        token=jwt, json_body={'repositories':['sterling'], 'permissions':permissions}, method='POST')
    try:
        expiry = datetime.fromisoformat(value['expires_at'].replace('Z','+00:00')).timestamp()
        if not isinstance(value['token'], str) or not value['token'] or not time.time()+60 < expiry <= time.time()+3700:
            raise ValueError()
        if any(value.get('permissions', {}).get(k) != v for k,v in permissions.items()):
            raise ValueError()
        repos = value.get('repositories')
        if not isinstance(repos, list) or len(repos)!=1 or repos[0].get('full_name') != delivery.REPOSITORY:
            raise ValueError()
    except (KeyError, TypeError, ValueError, AttributeError):
        raise delivery.Unavailable('GitHub did not confirm the requested repository scope and permissions') from None
    return {'token':value['token'], 'expires_at':expiry}


def generation():
    return hashlib.sha256(delivery._read(_KEY).encode()).hexdigest()


def configure(client_id, private_key):
    if not re.fullmatch(r'(?:Iv1\.|Iv23)[A-Za-z0-9]{6,100}', client_id):
        raise delivery.Unavailable('Enter the public GitHub App Client ID beginning with Iv1. or Iv23')
    if len(private_key.encode()) > 20000:
        raise delivery.Unavailable('The private-key file is too large')
    _private_key(private_key)
    config = {'client_id':client_id, 'private_key':private_key}
    encrypted = delivery._seal(config)
    with _LOCK:
        # Test before replacing a working configuration. No repository write occurs.
        verified = _issue(config)
        delivery._write(_KEY, encrypted)
        _TOKENS.clear()
        _FAILURES.clear()
        _TOKENS[(hashlib.sha256(encrypted.encode()).hexdigest(), False)] = verified
    with delivery._REPO_LOCK:
        delivery._REPO_CACHE.clear()


def token(write=False):
    with _LOCK:
        config = _load()
        if not config:
            return ''
        key = (generation(), bool(write))
        cached = _TOKENS.get(key)
        if cached and cached['expires_at'] > time.time()+60:
            return cached['token']
        if _FAILURES.get(key, 0) > time.time():
            raise delivery.Unavailable('GitHub access renewal failed; check the App installation and retry shortly')
        try:
            fresh = _issue(config, write)
        except delivery.Unavailable:
            _FAILURES[key] = time.time()+60
            raise
        _FAILURES.pop(key, None)
        _TOKENS[key] = fresh
        return fresh['token']


def status():
    configured = False
    try:
        configured = bool(delivery._read(_KEY))
        config = _load()
        connected = bool(token()) if config else False
        return {'connected':connected,'configured':bool(config),'client_id':config.get('client_id',''),
                'key_saved':bool(config),'managed_by_admin':True,'needs_reconnect':False,
                'repository':delivery.REPOSITORY,'error':None}
    except delivery.Unavailable as exc:
        return {'connected':False,'configured':configured, 'managed_by_admin':True,
                'needs_reconnect':True,'repository':delivery.REPOSITORY,'error':str(exc)}


def disconnect():
    with _LOCK:
        delivery._write(_KEY, '')
        _TOKENS.clear()
        _FAILURES.clear()
    with delivery._REPO_LOCK:
        delivery._REPO_CACHE.clear()
