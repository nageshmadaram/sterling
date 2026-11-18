"""Durable native broker credentials, explicit grants and one-use login attempts.

Never changes Kite's active trading account. Secrets require real Fernet with an
operator-configured key, including in development. No weaker encryption fallback.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time

from app.core import security
from app.services import db
from app.services.auth import account_policy


class BrokerError(ValueError):
    pass


class Denied(BrokerError):
    pass


class Conflict(BrokerError):
    pass


class Unavailable(RuntimeError):
    pass


def now_ms():
    return int(time.time() * 1000)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def seal(value):
    require_secure_runtime()
    key = os.environ.get('STERLING_SECRET_KEY', '')
    if len(key) < 32 or key in security.DEV_FALLBACK_VALUES:
        raise Unavailable('Configure a strong Sterling encryption key before saving broker credentials.')
    encrypted = security.encrypt(json.dumps(value, separators=(',', ':')))
    if not encrypted.startswith('fernet:'):
        raise Unavailable('Verified broker credential encryption is unavailable.')
    return encrypted


def unseal(value):
    require_secure_runtime()
    if not value.startswith('fernet:'):
        raise Unavailable('Broker credentials require verified encryption.')
    try:
        return json.loads(security.decrypt(value))
    except Exception:
        raise Unavailable('Broker credentials could not be read; no login was attempted.') from None


def require_secure_runtime():
    """Real broker authority needs the same posture as existing live Kite use."""
    try:
        security.validate_live_security()
        with db.connection() as c:
            admin = c.execute("""SELECT 1 FROM users u JOIN platform_admin p ON p.user_id=u.id
                WHERE u.is_active=1 AND u.role='admin' AND u.password_hash LIKE '$argon2id$%'""").fetchone()
        if not admin:
            raise RuntimeError('No usable designated administrator')
    except Exception:
        raise Unavailable('Secure Sterling login, encryption and administrator setup are required before broker credentials can be used.') from None


@contextmanager
def transaction():
    if not db.is_available():
        raise Unavailable('Broker connection storage is unavailable.')
    try:
        with db.connection() as c:
            c.execute('PRAGMA busy_timeout=1500')
            c.execute('BEGIN IMMEDIATE')
            c.execute('''CREATE TABLE IF NOT EXISTS broker_login_grants(
                owner TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                expires INTEGER, revision INTEGER NOT NULL, actor TEXT NOT NULL)''')
            c.execute('''CREATE TABLE IF NOT EXISTS broker_connections(
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, broker TEXT NOT NULL,
                label TEXT NOT NULL, expected_client TEXT NOT NULL, credentials_enc TEXT NOT NULL,
                token_enc TEXT NOT NULL DEFAULT '', broker_user TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'disconnected', revision INTEGER NOT NULL,
                created INTEGER NOT NULL, verified INTEGER, valid_until INTEGER)''')
            c.execute('CREATE INDEX IF NOT EXISTS broker_connections_owner ON broker_connections(owner)')
            c.execute('''CREATE TABLE IF NOT EXISTS broker_login_attempts(
                state_hash TEXT PRIMARY KEY, cookie_hash TEXT NOT NULL, owner TEXT NOT NULL,
                account TEXT NOT NULL, broker TEXT NOT NULL, revision INTEGER NOT NULL,
                expires INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0)''')
            c.execute('''CREATE TABLE IF NOT EXISTS broker_login_budget(
                owner TEXT PRIMARY KEY, since INTEGER NOT NULL, attempts INTEGER NOT NULL)''')
            yield c
    except sqlite3.Error:
        raise Unavailable('Broker connection storage is unavailable; changes were not saved.') from None


def _permission(c, owner):
    row = c.execute('''SELECT u.is_active,u.role,g.enabled,g.expires,f.enabled AS workspace
        FROM users u LEFT JOIN broker_login_grants g ON g.owner=u.id
        LEFT JOIN user_feature_grants f ON f.user_id=u.id AND f.feature='kite'
        WHERE u.id=?''', (owner,)).fetchone()
    return bool(row and row['is_active'] == 1 and row['role'] != 'admin'
                and row['enabled'] == 1 and row['workspace'] == 1
                and (row['expires'] is None or row['expires'] > now_ms())
                and not owner.startswith('sim:'))


def require_permission(c, owner):
    if not _permission(c, owner):
        raise Denied('Ask your Sterling administrator to allow multi-broker login management.')


def permission(owner):
    with transaction() as c:
        row = c.execute('SELECT revision,expires FROM broker_login_grants WHERE owner=?', (owner,)).fetchone()
        return {'enabled': _permission(c, owner), 'revision': row['revision'] if row else 0,
                'expires_at_ms': row['expires'] if row else None}


def grant(actor, owner, enabled, expires, revision):
    with transaction() as c:
        admin = c.execute('''SELECT 1 FROM users u JOIN platform_admin p ON p.user_id=u.id
            WHERE u.id=? AND u.is_active=1 AND u.role='admin' ''', (actor,)).fetchone()
        if not admin:
            raise Denied('Designated Sterling administrator required.')
        target = c.execute('SELECT role,is_active FROM users WHERE id=?', (owner,)).fetchone()
        if not target or target['role'] != 'user' or target['is_active'] != 1:
            raise BrokerError('Choose an active regular Sterling user.')
        if expires is not None and (not enabled or type(expires) is not int or not now_ms() < expires < 2**63):
            raise BrokerError('Choose a future grant expiry, or no expiry.')
        old = c.execute('SELECT enabled,expires,revision FROM broker_login_grants WHERE owner=?', (owner,)).fetchone()
        if (old['revision'] if old else 0) != revision:
            raise Conflict('Broker permission changed; reload before saving.')
        c.execute('INSERT OR REPLACE INTO broker_login_grants VALUES(?,?,?,?,?)',
                  (owner, int(enabled), expires, revision + 1, actor))
        if not enabled:
            # Regranting authority must not resurrect an old callback or token.
            # Increment every active source revision so in-flight saves fail CAS.
            c.execute('DELETE FROM broker_login_attempts WHERE owner=?', (owner,))
            c.execute("""UPDATE broker_connections SET token_enc='',broker_user='',
                status='disconnected',verified=NULL,valid_until=NULL,revision=revision+1
                WHERE owner=? AND status<>'archived'""", (owner,))
        account_policy.audit(c, actor, owner, 'brokers.login_grant',
                             {'enabled': bool(old and old['enabled'])}, {'enabled': enabled, 'expires': expires}, now_ms())
    return permission(owner)


def _owned(c, owner, identity):
    row = c.execute('SELECT * FROM broker_connections WHERE id=? AND owner=?', (identity, owner)).fetchone()
    if not row:
        raise Denied('This broker connection is unavailable to the current user.')
    return {**dict(row), 'credentials': row['credentials_enc'], 'token': row['token_enc']}


def public(row):
    status = row['status']
    if status == 'connected':
        if not row['valid_until'] or row['valid_until'] <= now_ms():
            status = 'reconnect_required'
        elif not row['verified'] or now_ms() - row['verified'] > 300000:
            status = 'verification_due'
    return {k: row[k] for k in ('id', 'broker', 'label', 'expected_client', 'broker_user', 'revision')} | {
        'status': status, 'verified_at_ms': row['verified'], 'session_recheck_after_ms': row['valid_until'],
        'credentials_saved': bool(row['credentials']), 'research_only': True}


def list_owned(owner):
    with transaction() as c:
        return [public(_owned(c, owner, r['id'])) for r in c.execute('SELECT id FROM broker_connections WHERE owner=? ORDER BY created,id', (owner,))]


def create(owner, broker, label, expected_client, credentials):
    encrypted = seal(credentials)
    with transaction() as c:
        require_permission(c, owner)
        if c.execute("SELECT COUNT(*) FROM broker_connections WHERE owner=? AND status<>'archived'", (owner,)).fetchone()[0] >= 20:
            raise BrokerError('A maximum of twenty saved broker connections is supported.')
        if c.execute('SELECT COUNT(*) FROM broker_connections WHERE owner=?', (owner,)).fetchone()[0] >= 200:
            raise BrokerError('The saved and archived broker identity limit has been reached.')
        identity = 'BRK-' + secrets.token_hex(12)
        c.execute('''INSERT INTO broker_connections(id,owner,broker,label,expected_client,credentials_enc,revision,created)
            VALUES(?,?,?,?,?,?,1,?)''', (identity, owner, broker, label, expected_client, encrypted, now_ms()))
        return public(_owned(c, owner, identity))


def owned(owner, identity, *, credentials=False):
    with transaction() as c:
        require_permission(c, owner)
        row = _owned(c, owner, identity)
    if credentials:
        if not row['credentials']:
            raise Denied('This connection is archived; add a new broker connection to sign in again.')
        row['credentials'] = unseal(row['credentials'])
        row['token'] = unseal(row['token']) if row['token'] else None
    return row


def read_owned(owner, identity):
    """Read identity only. Login revocation does not erase archived research."""
    with transaction() as c:
        return _owned(c, owner, identity)


def update(owner, identity, revision, label=None, api_key=None, api_secret=None):
    with transaction() as c:
        require_permission(c, owner)
        row = _owned(c, owner, identity)
        if not row['credentials']:
            raise Denied('Archived connections cannot receive new credentials; add a new connection.')
        if row['revision'] != revision:
            raise Conflict('Broker connection changed; reload before editing.')
        credentials = unseal(row['credentials'])
        rotated = api_key is not None or api_secret is not None
        if rotated:
            if row['broker'] == 'dhan':
                raise BrokerError('Use Dhan’s verified access-token form instead of app credentials.')
            for key, value in (('api_key', api_key), ('api_secret', api_secret)):
                if value is not None:
                    if not value or len(value) > 512 or any(ch.isspace() for ch in value):
                        raise BrokerError('Enter nonempty broker app credentials without whitespace.')
                    credentials[key] = value
        if label is not None and (not label.strip() or len(label) > 80):
            raise BrokerError('Choose a connection name of one to eighty characters.')
        reset = rotated or row['status'] == 'login_pending'
        c.execute('DELETE FROM broker_login_attempts WHERE account=?', (identity,))
        c.execute('''UPDATE broker_connections SET label=?,credentials_enc=?,revision=revision+1,
            token_enc=?,status=?,verified=?,valid_until=? WHERE owner=? AND id=?''',
                  (label.strip() if label is not None else row['label'], seal(credentials) if rotated else row['credentials'],
                   '' if reset else row['token'], 'disconnected' if reset else row['status'],
                   None if reset else row['verified'], None if reset else row['valid_until'], owner, identity))
        account_policy.audit(c, owner, owner, 'brokers.connection_updated', {},
                             {'connection_id': identity, 'credentials_rotated': rotated, 'label_changed': label is not None}, now_ms())
        return public(_owned(c, owner, identity))


def archive_guard(c, owner, identity, revision):
    require_permission(c, owner)
    row = _owned(c, owner, identity)
    if row['revision'] != revision or row['status'] != 'connected' or not row['token'] or not row['valid_until'] or row['valid_until'] <= now_ms():
        raise Conflict('Broker session changed during capture. No research was saved.')


def begin(owner, identity, revision):
    state, cookie = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with transaction() as c:
        require_permission(c, owner)
        row = _owned(c, owner, identity)
        if row['revision'] != revision:
            raise Conflict('Broker connection changed; reload before starting login.')
        _budget(c, owner)
        c.execute('DELETE FROM broker_login_attempts WHERE account=? OR expires<?', (identity, now_ms()))
        c.execute("UPDATE broker_connections SET revision=revision+1,status='login_pending' WHERE id=?", (identity,))
        c.execute('INSERT INTO broker_login_attempts VALUES(?,?,?,?,?,?,?,0)',
                  (digest(state), digest(cookie), owner, identity, row['broker'], revision + 1, now_ms() + 600000))
    return state, cookie, revision + 1


def _budget(c, owner):
    row = c.execute('SELECT * FROM broker_login_budget WHERE owner=?', (owner,)).fetchone()
    now = now_ms()
    if row and now - row['since'] < 300000:
        if row['attempts'] >= 10:
            raise BrokerError('Too many broker verification attempts. Wait five minutes before trying again.')
        c.execute('UPDATE broker_login_budget SET attempts=attempts+1 WHERE owner=?', (owner,))
    else:
        c.execute('INSERT OR REPLACE INTO broker_login_budget VALUES(?,?,1)', (owner, now))


def reserve_verification(owner, identity, revision):
    with transaction() as c:
        require_permission(c, owner)
        row = _owned(c, owner, identity)
        if row['revision'] != revision:
            raise Conflict('Broker connection changed; reload before verifying.')
        _budget(c, owner)
        c.execute('DELETE FROM broker_login_attempts WHERE account=?', (identity,))
        c.execute("UPDATE broker_connections SET revision=revision+1,status='login_pending' WHERE id=?", (identity,))
        return revision + 1


def consume(state, cookie, broker):
    with transaction() as c:
        row = c.execute('SELECT * FROM broker_login_attempts WHERE state_hash=?', (digest(state),)).fetchone()
        if not row or row['used'] or row['expires'] <= now_ms() or row['broker'] != broker or not hmac.compare_digest(row['cookie_hash'], digest(cookie)):
            raise Denied('Broker login expired or belongs to another browser. Start again in Sterling.')
        require_permission(c, row['owner'])
        account = _owned(c, row['owner'], row['account'])
        if account['revision'] != row['revision']:
            raise Conflict('Broker connection changed during login; start again.')
        c.execute('UPDATE broker_login_attempts SET used=1 WHERE state_hash=?', (digest(state),))
        return dict(row)


def save_session(owner, identity, revision, token, broker_user):
    encrypted = seal({'access_token': token})
    with transaction() as c:
        require_permission(c, owner)
        row = _owned(c, owner, identity)
        if row['revision'] != revision:
            raise Conflict('Broker connection changed during verification; reload and reconnect.')
        if not hmac.compare_digest(row['expected_client'].upper(), broker_user.upper()):
            raise Denied('The broker login belongs to a different client ID. No session was saved.')
        # This is a Sterling recheck bound, not a claim of broker token expiry.
        c.execute("""UPDATE broker_connections SET token_enc=?,broker_user=?,status='connected',
            verified=?,valid_until=?,revision=revision+1 WHERE id=? AND owner=?""",
                  (encrypted, broker_user, now_ms(), now_ms() + 86400000, identity, owner))
        account_policy.audit(c, owner, owner, 'brokers.session_verified', {},
                             {'connection_id': identity, 'broker': row['broker']}, now_ms())
        return public(_owned(c, owner, identity))


def fail_session(owner, identity, revision):
    with transaction() as c:
        c.execute("""UPDATE broker_connections SET status='reconnect_required',token_enc='',verified=NULL,
            valid_until=NULL,revision=revision+1 WHERE owner=? AND id=? AND revision=?""", (owner, identity, revision))


def disconnect(owner, identity, revision, *, remove=False):
    # Revocation must not prevent a user from clearing their own credentials.
    with transaction() as c:
        row = _owned(c, owner, identity)
        if row['revision'] != revision:
            raise Conflict('Broker connection changed; reload before disconnecting.')
        c.execute('DELETE FROM broker_login_attempts WHERE account=?', (identity,))
        if remove:
            # Keep the immutable source identity so its owned historical archive
            # remains readable. Remove all credential material and pending state.
            c.execute("""UPDATE broker_connections SET token_enc='',credentials_enc='',status='archived',
                verified=NULL,valid_until=NULL,revision=revision+1 WHERE owner=? AND id=?""", (owner, identity))
        else:
            c.execute("""UPDATE broker_connections SET token_enc='',broker_user='',status='disconnected',
                verified=NULL,valid_until=NULL,revision=revision+1 WHERE owner=? AND id=?""", (owner, identity))
        account_policy.audit(c, owner, owner, 'brokers.removed' if remove else 'brokers.disconnected', {},
                             {'connection_id': identity, 'broker': row['broker']}, now_ms())
    return {'disconnected': True, 'removed': remove}
