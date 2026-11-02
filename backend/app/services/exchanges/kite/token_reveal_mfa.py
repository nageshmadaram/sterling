"""Owner-bound TOTP proof for optional reveal of the CURRENT Kite access token.

The existing bulk /credentials/reveal route intentionally stays disabled.
This module never handles request_tokens, API secrets or refresh_tokens.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import struct
import time

from fastapi import HTTPException

from app.core.security import DEV_FALLBACK_VALUES, encrypt, decrypt
from app.services import db

_PERIOD = 30
_PENDING_MS = 10 * 60_000
_LOCK_MS = 15 * 60_000
_MAX_FAILURES = 5


def _table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS kite_token_reveal_mfa (
        user_id TEXT PRIMARY KEY,
        secret_enc TEXT NOT NULL DEFAULT '',
        pending_enc TEXT NOT NULL DEFAULT '',
        pending_expires_ms INTEGER NOT NULL DEFAULT 0,
        last_step INTEGER NOT NULL DEFAULT -1,
        failures INTEGER NOT NULL DEFAULT 0,
        locked_until_ms INTEGER NOT NULL DEFAULT 0
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS kite_token_reveal_challenges (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        account_id TEXT NOT NULL,
        token_fingerprint TEXT NOT NULL,
        expires_ms INTEGER NOT NULL
    )""")


def create_challenge(user_id: str, account_id: str, token_fingerprint: str) -> dict:
    """A 60-second, one-use grant bound to the token's current encrypted version."""
    _ready()
    if len(token_fingerprint) != 64 or any(ch not in '0123456789abcdef' for ch in token_fingerprint):
        raise HTTPException(409, 'Token version cannot be verified')
    if not status(user_id):
        raise HTTPException(409, 'Configure an authenticator first')
    challenge_id = secrets.token_urlsafe(32)
    now_ms = int(time.time() * 1000)
    try:
        with db._conn() as c:
            _table(c)
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM kite_token_reveal_challenges WHERE expires_ms<?', (now_ms,))
            c.execute('INSERT INTO kite_token_reveal_challenges VALUES(?,?,?,?,?)',
                      (challenge_id, user_id, account_id, token_fingerprint, now_ms + 60_000))
    except sqlite3.Error as exc:
        raise HTTPException(503, 'MFA challenge storage unavailable') from exc
    return {'challenge_id': challenge_id, 'expires_in_s': 60}


def consume_challenge(user_id: str, account_id: str, challenge_id: str,
                      token_fingerprint: str) -> None:
    """Consume before checking MFA: even a failed or stale attempt cannot replay."""
    _ready()
    now_ms = int(time.time() * 1000)
    matched = False
    try:
        with db._conn() as c:
            _table(c)
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM kite_token_reveal_challenges WHERE id=? AND user_id=?',
                            (challenge_id, user_id)).fetchone()
            if row:
                c.execute('DELETE FROM kite_token_reveal_challenges WHERE id=?', (challenge_id,))
                matched = (row['account_id'] == account_id and
                           row['token_fingerprint'] == token_fingerprint and
                           row['expires_ms'] >= now_ms)
    except sqlite3.Error as exc:
        raise HTTPException(503, 'MFA challenge storage unavailable') from exc
    if not matched:
        raise HTTPException(403, 'Token reveal challenge expired or not valid for this session')


def _ready():
    if not db.is_available():
        raise HTTPException(503, 'MFA storage unavailable')


def _otp(secret: str, step: int) -> str:
    key = base64.b32decode(secret, casefold=True)
    digest = hmac.new(key, struct.pack('>Q', step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return str((struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7fffffff) % 1_000_000).zfill(6)


def _matching_step(secret: str, code: str, last_step: int, now_ms: int):
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    tick = now_ms // 1000 // _PERIOD
    for step in (tick - 1, tick, tick + 1):
        if step > last_step and hmac.compare_digest(code, _otp(secret, step)):
            return step
    return None


def status(user_id: str) -> bool:
    _ready()
    try:
        with db._conn() as c:
            _table(c)
            row = c.execute('SELECT secret_enc FROM kite_token_reveal_mfa WHERE user_id=?', (user_id,)).fetchone()
            return bool(row and row['secret_enc'])
    except sqlite3.Error as exc:
        raise HTTPException(503, 'MFA storage unavailable') from exc


def enroll(user_id: str) -> dict:
    """Requires fresh Sterling password verification by the route."""
    _ready()
    secret = base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')
    configured_key = os.getenv('STERLING_SECRET_KEY', '')
    if len(configured_key) < 32 or configured_key in DEV_FALLBACK_VALUES:
        raise HTTPException(503, 'Strong encrypted credential storage is required')
    ciphertext = encrypt(secret)
    if not ciphertext.startswith('fernet:'):
        raise HTTPException(503, 'MFA requires encrypted credential storage')
    now_ms = int(time.time() * 1000)
    try:
        with db._conn() as c:
            _table(c)
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT secret_enc FROM kite_token_reveal_mfa WHERE user_id=?', (user_id,)).fetchone()
            if row and row['secret_enc']:
                raise HTTPException(409, 'Authenticator already enabled')
            c.execute("""INSERT INTO kite_token_reveal_mfa(user_id,pending_enc,pending_expires_ms)
                VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                pending_enc=excluded.pending_enc,pending_expires_ms=excluded.pending_expires_ms,
                failures=0,locked_until_ms=0""", (user_id, ciphertext, now_ms + _PENDING_MS))
    except sqlite3.Error as exc:
        raise HTTPException(503, 'MFA storage unavailable') from exc
    return {'secret': secret, 'expires_in_s': _PENDING_MS // 1000}


def verify(user_id: str, code: str, *, confirm: bool = False) -> None:
    """Consume each TOTP *time step* once, transactionally across processes."""
    _ready()
    now_ms = int(time.time() * 1000)
    error = None
    try:
        with db._conn() as c:
            _table(c)
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM kite_token_reveal_mfa WHERE user_id=?', (user_id,)).fetchone()
            if not row:
                error = (409, 'Configure an authenticator first')
            elif row['locked_until_ms'] > now_ms:
                error = (429, 'Authenticator temporarily locked. Try later.')
            else:
                active = row['secret_enc']
                pending = row['pending_enc']
                if confirm and (active or not pending or row['pending_expires_ms'] < now_ms):
                    error = (409, 'Authenticator enrollment unavailable or expired')
                elif not confirm and not active:
                    error = (409, 'Configure an authenticator first')
                else:
                    secret_enc = pending if confirm else active
                    # Old/insecure ciphertext is never eligible for token reveal.
                    if not secret_enc.startswith('fernet:'):
                        error = (503, 'Encrypted authenticator unavailable')
                    else:
                        try:
                            secret = decrypt(secret_enc)
                        except Exception:
                            # A lost/rotated encryption key, damaged ciphertext,
                            # or missing crypto package must never return raw
                            # exception details or weaken the MFA gate.
                            error = (503, 'Encrypted authenticator unavailable')
                            secret = None
                        step = _matching_step(secret, code, int(row['last_step']), now_ms) if secret else None
                        if error:
                            pass
                        elif step is None:
                            failures = int(row['failures']) + 1
                            locked = now_ms + _LOCK_MS if failures >= _MAX_FAILURES else 0
                            c.execute('UPDATE kite_token_reveal_mfa SET failures=?,locked_until_ms=? WHERE user_id=?',
                                      (failures, locked, user_id))
                            error = (429 if locked else 403, 'Invalid or previously used authenticator code')
                        elif confirm:
                            c.execute("""UPDATE kite_token_reveal_mfa SET
                                secret_enc=pending_enc,pending_enc='',pending_expires_ms=0,
                                last_step=?,failures=0,locked_until_ms=0 WHERE user_id=?""",
                                (step, user_id))
                        else:
                            c.execute("""UPDATE kite_token_reveal_mfa SET last_step=?,failures=0,
                                locked_until_ms=0 WHERE user_id=?""", (step, user_id))
    except sqlite3.Error as exc:
        raise HTTPException(503, 'MFA storage unavailable') from exc
    if error:
        raise HTTPException(*error)
