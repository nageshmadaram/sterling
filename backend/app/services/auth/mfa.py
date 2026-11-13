"""Per-account, mandatory, challenge-bound RFC 6238 TOTP for Sterling login.

No existing TOTP seed is returned to an administrator. DB transactions enforce
single use of login challenges, recovery codes and time steps across workers.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from urllib.parse import quote

from app.core import security, tokens
from app.services import db

STEP = 30
LOCK_MS = 5 * 60 * 1000
CHALLENGE_MS = 10 * 60 * 1000


class MFAError(ValueError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def require_secure_keys() -> None:
    """Reject known/default/weak JWT or TOTP encryption keys in deployable code."""
    encryption = os.environ.get('STERLING_SECRET_KEY', '')
    signing = os.environ.get('STERLING_JWT_SECRET', '')
    invalid = security.DEV_FALLBACK_VALUES
    if (len(encryption) < 32 or len(signing) < 32
            or encryption in invalid or signing in invalid or encryption == signing):
        raise RuntimeError('MFA requires distinct strong STERLING_SECRET_KEY and STERLING_JWT_SECRET')


def _strong_encryption(secret: str) -> str:
    require_secure_keys()
    encrypted = security.encrypt(secret)
    if not encrypted.startswith('fernet:'):
        raise RuntimeError('MFA requires Fernet encryption')
    return encrypted


def migrate() -> None:
    """Migrate before serving requests; revoke legacy JWTs once."""
    from app.core.auth import _hermetic_auth_fixture
    if not _hermetic_auth_fixture():
        require_secure_keys()
    if not db.is_available():
        raise RuntimeError('MFA database unavailable')
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        exists = c.execute("SELECT 1 FROM sqlite_master WHERE name='user_totp' AND type='table'").fetchone()
        c.execute('''CREATE TABLE IF NOT EXISTS user_totp(
            user_id TEXT PRIMARY KEY, secret_enc TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 0, last_used_step INTEGER NOT NULL DEFAULT -1,
            last_verified_ms INTEGER, updated_ms INTEGER NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_mfa_challenges(
            nonce_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL,
            token_version INTEGER NOT NULL, expires_ms INTEGER NOT NULL,
            consumed_ms INTEGER)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_mfa_attempts(
            user_id TEXT PRIMARY KEY, failures INTEGER NOT NULL DEFAULT 0,
            locked_until_ms INTEGER NOT NULL DEFAULT 0)''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_mfa_recovery(
            user_id TEXT NOT NULL, code_hash TEXT NOT NULL,
            used_ms INTEGER, PRIMARY KEY(user_id,code_hash))''')
        c.execute('''CREATE TABLE IF NOT EXISTS user_mfa_audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT NOT NULL,
            subject_id TEXT NOT NULL, event TEXT NOT NULL, created_ms INTEGER NOT NULL)''')
        if not exists:
            # All refresh/access tokens minted by pre-MFA code must become invalid.
            c.execute('UPDATE users SET token_version=token_version+1')
    if not exists:
        from app.services.auth import user_store
        for user in user_store.all_users():
            user.token_version += 1


def status(user_id: str) -> dict:
    with db._conn() as c:
        row = c.execute('SELECT active,last_verified_ms FROM user_totp WHERE user_id=?', (user_id,)).fetchone()
    return {'enrolled': bool(row and row['active']),
            'enrollment_pending': bool(row and not row['active']),
            'last_verified_ms': row['last_verified_ms'] if row else None}


def _secret(value: str) -> str:
    if not value.startswith('fernet:'):
        raise RuntimeError('Unencrypted MFA credential refused')
    return security.decrypt(value)


def _otp(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack('>Q', step), hashlib.sha1).digest()
    index = digest[-1] & 15
    return f'{(struct.unpack(">I", digest[index:index+4])[0] & 0x7fffffff) % 1000000:06d}'


def totp_for_test(secret: str, now: int | None = None) -> str:
    """For deterministic RFC tests; never mount a code-generating API."""
    return _otp(secret, int(time.time() if now is None else now) // STEP)


def _audit(c, actor: str, subject: str, event: str, now: int) -> None:
    c.execute('INSERT INTO user_mfa_audit(actor_id,subject_id,event,created_ms) VALUES(?,?,?,?)',
              (actor, subject, event, now))
    # Bound audit growth from repeated bad codes without losing recent evidence.
    c.execute('DELETE FROM user_mfa_audit WHERE subject_id=? AND id NOT IN '
              '(SELECT id FROM user_mfa_audit WHERE subject_id=? ORDER BY id DESC LIMIT 200)',
              (subject, subject))


def challenge(user) -> str:
    require_secure_keys()
    now = _now()
    nonce = secrets.token_urlsafe(32)
    digest = hashlib.sha256(nonce.encode()).hexdigest()
    with db._conn() as c:
        c.execute('DELETE FROM user_mfa_challenges WHERE expires_ms<?', (now,))
        c.execute('INSERT INTO user_mfa_challenges VALUES(?,?,?,?,NULL)',
                  (digest, user.id, user.token_version, now + CHALLENGE_MS))
    return tokens.mint_mfa_challenge(user.id, user.username, user.role,
                                     user.token_version, nonce, CHALLENGE_MS // 1000)


def _challenge_claims(ticket: str):
    try:
        claims = tokens.decode(ticket, expected_typ='mfa_challenge')
        uid = str(claims['sub'])
        nonce = str(claims['jti'])
        if len(nonce) < 32:
            raise ValueError()
    except (tokens.TokenError, KeyError, ValueError, TypeError):
        raise MFAError('Invalid or expired authentication challenge') from None
    from app.services.auth import user_store
    user = user_store.get_by_id(uid)
    if not user or not user.is_active or user.token_version != claims.get('ver'):
        raise MFAError('Invalid or expired authentication challenge')
    return user, hashlib.sha256(nonce.encode()).hexdigest()


def _validate_challenge(c, user, digest: str, now: int) -> None:
    row = c.execute('SELECT token_version,expires_ms,consumed_ms FROM user_mfa_challenges WHERE nonce_hash=? AND user_id=?',
                    (digest, user.id)).fetchone()
    persisted = c.execute('SELECT token_version, is_active FROM users WHERE id=?', (user.id,)).fetchone()
    if (not row or not persisted or not persisted['is_active']
            or persisted['token_version'] != user.token_version
            or row['token_version'] != persisted['token_version']
            or row['expires_ms'] <= now or row['consumed_ms'] is not None):
        raise MFAError('Invalid or expired authentication challenge')


def _check_locked(c, uid: str, now: int) -> None:
    row = c.execute('SELECT locked_until_ms FROM user_mfa_attempts WHERE user_id=?', (uid,)).fetchone()
    if row and row['locked_until_ms'] > now:
        raise MFAError('Authenticator temporarily locked. Try again later.')


def _fail(c, uid: str, now: int) -> None:
    row = c.execute('SELECT failures,locked_until_ms FROM user_mfa_attempts WHERE user_id=?', (uid,)).fetchone()
    if row and row['locked_until_ms'] and row['locked_until_ms'] <= now:
        failures = 1
    else:
        failures = (row['failures'] if row else 0) + 1
    locked = now + LOCK_MS if failures >= 5 else 0
    c.execute('INSERT INTO user_mfa_attempts(user_id,failures,locked_until_ms) VALUES(?,?,?) '
              'ON CONFLICT(user_id) DO UPDATE SET failures=excluded.failures, '
              'locked_until_ms=excluded.locked_until_ms', (uid, failures, locked))


def _succeed(c, uid: str) -> None:
    c.execute('DELETE FROM user_mfa_attempts WHERE user_id=?', (uid,))


def _matching_step(secret: str, code: str, now: int, last_step: int) -> int | None:
    if len(code) != 6 or not code.isascii() or not code.isdecimal():
        return None
    step = now // (1000 * STEP)
    for candidate in (step, step - 1, step + 1):
        if candidate > last_step and hmac.compare_digest(_otp(secret, candidate), code):
            return candidate
    return None


def begin_enrollment(ticket: str) -> dict:
    user, digest = _challenge_claims(ticket)
    now = _now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _validate_challenge(c, user, digest, now)
        row = c.execute('SELECT secret_enc,active FROM user_totp WHERE user_id=?', (user.id,)).fetchone()
        if row and row['active']:
            raise MFAError('Authenticator is already enrolled')
        secret = (_secret(row['secret_enc']) if row else
                  base64.b32encode(secrets.token_bytes(20)).decode('ascii'))
        if not row:
            c.execute('INSERT INTO user_totp(user_id,secret_enc,updated_ms) VALUES(?,?,?)',
                      (user.id, _strong_encryption(secret), now))
    uri = (f'otpauth://totp/{quote("Sterling:"+user.username,safe="")}?'
           f'secret={secret}&issuer=Sterling&algorithm=SHA1&digits=6&period=30')
    return {'secret': secret, 'otpauth_uri': uri, 'issuer': 'Sterling', 'account': user.username}


def _complete(ticket: str, code: str, *, enroll: bool) -> tuple[object, list[str]]:
    user, digest = _challenge_claims(ticket)
    now = _now()
    recoveries: list[str] = []
    failure = False
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _validate_challenge(c, user, digest, now)
        _check_locked(c, user.id, now)
        row = c.execute('SELECT secret_enc,active,last_used_step FROM user_totp WHERE user_id=?', (user.id,)).fetchone()
        if row is None or bool(row['active']) == enroll:
            raise MFAError('Authenticator enrollment state changed; sign in again')
        secret = _secret(row['secret_enc'])
        step = _matching_step(secret, code, now, int(row['last_used_step']))
        if step is None and not enroll and len(code) == 24 and code.isascii() and all(
            character in '0123456789abcdefABCDEF' for character in code
        ):
            # Recovery codes are generated as lowercase hexadecimal. The UI
            # permits uppercase transcription; canonicalize before hashing.
            # This retains the existing stored hash and single-use atomic UPDATE.
            digest_code = hashlib.sha256(code.lower().encode()).hexdigest()
            used = c.execute('UPDATE user_mfa_recovery SET used_ms=? WHERE user_id=? AND code_hash=? AND used_ms IS NULL',
                             (now, user.id, digest_code))
            if used.rowcount == 1:
                step = -2  # Recovery code used once atomically.
        if step is None:
            _fail(c, user.id, now)
            _audit(c, user.id, user.id, 'verify_failed', now)
            failure = True
        else:
            _succeed(c, user.id)
            if enroll:
                recoveries = [secrets.token_hex(12) for _ in range(8)]
                for recovery in recoveries:
                    c.execute('INSERT INTO user_mfa_recovery(user_id,code_hash) VALUES(?,?)',
                              (user.id, hashlib.sha256(recovery.encode()).hexdigest()))
                c.execute('UPDATE user_totp SET active=1,updated_ms=? WHERE user_id=?', (now, user.id))
            if step >= 0:
                c.execute('UPDATE user_totp SET last_used_step=?,last_verified_ms=? WHERE user_id=?',
                          (step, now, user.id))
            else:
                c.execute('UPDATE user_totp SET last_verified_ms=? WHERE user_id=?', (now, user.id))
            c.execute('UPDATE user_mfa_challenges SET consumed_ms=? WHERE nonce_hash=?', (now, digest))
            _audit(c, user.id, user.id, 'enrolled' if enroll else 'verified', now)
    if failure:
        raise MFAError('Authenticator code not accepted')
    return user, recoveries


def enroll(ticket: str, code: str) -> tuple[object, list[str]]:
    return _complete(ticket, code, enroll=True)


def verify(ticket: str, code: str):
    return _complete(ticket, code, enroll=False)[0]


def reset_by_admin(admin_id: str, subject_id: str, own_code: str) -> None:
    """Require fresh admin OTP and immediately revoke all target sessions."""
    from app.services.auth import user_store
    admin = user_store.get_by_id(admin_id)
    target = user_store.get_by_id(subject_id)
    if admin is None or admin.role != 'admin' or not admin.is_active or target is None:
        raise MFAError('Account unavailable')
    now = _now()
    bad = False
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _check_locked(c, admin_id, now)
        row = c.execute('SELECT secret_enc,active,last_used_step FROM user_totp WHERE user_id=?', (admin_id,)).fetchone()
        if row is None or not row['active']:
            raise MFAError('Administrator authenticator required')
        step = _matching_step(_secret(row['secret_enc']), own_code, now, row['last_used_step'])
        if step is None:
            _fail(c, admin_id, now)
            _audit(c, admin_id, subject_id, 'reset_refused', now)
            bad = True
        else:
            _succeed(c, admin_id)
            c.execute('UPDATE user_totp SET last_used_step=?,last_verified_ms=? WHERE user_id=?', (step,now,admin_id))
            c.execute('DELETE FROM user_totp WHERE user_id=?', (subject_id,))
            c.execute('DELETE FROM user_mfa_recovery WHERE user_id=?', (subject_id,))
            c.execute('DELETE FROM user_mfa_challenges WHERE user_id=?', (subject_id,))
            c.execute('DELETE FROM user_mfa_attempts WHERE user_id=?', (subject_id,))
            c.execute('UPDATE users SET token_version=token_version+1 WHERE id=?', (subject_id,))
            _audit(c, admin_id, subject_id, 'reset', now)
    if bad:
        raise MFAError('Administrator code not accepted')
    target.token_version += 1
