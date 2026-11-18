"""Administrator-approved private Telegram binding, independent of brokerage ownership.

Telegram IDs and chat messages never confer Sterling login, trading, or MFA
verification authority. Only the user-initiated, short-lived /start proof can
establish the Telegram sender; administrator approval then unlocks individual
read-only bot capabilities. All policy decisions are fresh DB reads.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass

from app.services import db
from app.services.auth import account_policy

FEATURES = ('alerts', 'account_health', 'mfa_help', 'broker_read', 'signals_read')
_LEGACY_FEATURES = frozenset(('alerts', 'account_health', 'mfa_help'))
_DESK_FEATURES = frozenset(('broker_read', 'signals_read'))
_ID = re.compile(r'^[1-9][0-9]{4,19}$')
_NONCE = re.compile(r'^[A-Za-z0-9_-]{30,80}$')
LINK_TTL_MS = 15 * 60_000
REQUEST_COOLDOWN_MS = 60_000


class InvalidBinding(ValueError):
    pass


@dataclass(frozen=True)
class Access:
    user_id: str
    telegram_id: str
    status: str
    features: tuple[str, ...]
    requested_ms: int
    verified_ms: int | None
    approved_ms: int | None
    revision: int
    expires_ms: int | None


def _now() -> int:
    return int(time.time() * 1000)


def migrate(c: sqlite3.Connection) -> None:
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_user_bindings(
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
        telegram_id TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL CHECK(status IN ('pending','verified','approved','revoked')),
        nonce_hash TEXT UNIQUE,
        nonce_expires_ms INTEGER,
        requested_ms INTEGER NOT NULL,
        verified_ms INTEGER,
        approved_ms INTEGER,
        approved_by TEXT,
        updated_ms INTEGER NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1
    )''')
    columns={r['name'] for r in c.execute('PRAGMA table_info(telegram_user_bindings)')}
    if 'revision' not in columns:
        c.execute('ALTER TABLE telegram_user_bindings ADD COLUMN revision INTEGER NOT NULL DEFAULT 1')
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_user_grants(
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        feature TEXT NOT NULL CHECK(feature IN ('alerts','account_health','mfa_help')),
        expires_ms INTEGER,
        actor_id TEXT NOT NULL,
        updated_ms INTEGER NOT NULL,
        PRIMARY KEY(user_id,feature)
    )''')
    # Keep the legacy grants schema unchanged; new explicit sensitive read grants
    # are stored separately to avoid an unsafe SQLite table rebuild.
    c.execute("""CREATE TABLE IF NOT EXISTS telegram_user_desk_grants(
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        feature TEXT NOT NULL CHECK(feature IN ('broker_read','signals_read')),
        expires_ms INTEGER,
        actor_id TEXT NOT NULL,
        updated_ms INTEGER NOT NULL,
        PRIMARY KEY(user_id,feature)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS telegram_user_quick_links(
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
        nonce_hash TEXT NOT NULL UNIQUE,
        bot_fingerprint TEXT NOT NULL,
        expires_ms INTEGER NOT NULL,
        requested_ms INTEGER NOT NULL
    )""")
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_user_dashboard_requests(
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
        requested_ms INTEGER NOT NULL,
        updated_ms INTEGER NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_telegram_binding_nonce ON telegram_user_bindings(nonce_hash)')
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_user_alert_routes(
        user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
        mode TEXT NOT NULL CHECK(mode IN ('legacy','user_bot')),
        confirmed_ms INTEGER,
        confirmed_telegram_id TEXT,
        confirmed_bot_fingerprint TEXT,
        activated_ms INTEGER,
        activated_by TEXT,
        revision INTEGER NOT NULL DEFAULT 1
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_alert_legacy_leases(
        user_id TEXT NOT NULL,
        lease_id TEXT NOT NULL PRIMARY KEY,
        created_ms INTEGER NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS ix_telegram_alert_leases_owner ON telegram_alert_legacy_leases(user_id)')
    # Shared-database token-hash polling ownership is separate from trader state.
    # Every bot has one fenced poll owner for getUpdates, even across hosts
    # that explicitly share the same canonical SQLite database.
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_poll_owners(
        bot_fingerprint TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        epoch INTEGER NOT NULL CHECK(epoch>0),
        expires_ms INTEGER NOT NULL,
        updated_ms INTEGER NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS telegram_poll_offsets(
        bot_fingerprint TEXT PRIMARY KEY,
        next_offset INTEGER NOT NULL CHECK(next_offset>=0),
        updated_ms INTEGER NOT NULL
    )''')
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(12,'self-service Telegram dashboard access requests')")
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(11,'fenced single-owner Telegram polling')")
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(10,'durable in-flight legacy Telegram delivery guard')")
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(9,'user Telegram alert delivery cutover')")
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(8,'verified admin-approved Telegram-user bot identity and grants')")


def _valid_id(value: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise InvalidBinding('Enter your numeric Telegram user ID, not a username or group ID.')
    return value


def _authorize_admin(c, actor_id: str) -> None:
    row = c.execute('''SELECT 1 FROM users u JOIN platform_admin p ON p.user_id=u.id
        WHERE u.id=? AND u.is_active=1 AND u.role='admin' ''', (actor_id,)).fetchone()
    if row is None:
        raise PermissionError('Sterling administrator approval required.')


def _owner(c, uid: str) -> None:
    row = c.execute("SELECT 1 FROM users WHERE id=? AND role='user' AND is_active=1", (uid,)).fetchone()
    if row is None:
        raise PermissionError('An active Sterling user account is required.')


def _read(c, user_id: str, now: int) -> Access | None:
    row = c.execute('''SELECT b.* FROM telegram_user_bindings b JOIN users u ON u.id=b.user_id
        WHERE b.user_id=? AND u.is_active=1 AND u.role='user' ''', (user_id,)).fetchone()
    if row is None:
        return None
    allowed = ()
    expiry = None
    if row['status'] == 'approved' and row['verified_ms'] is not None:
        grants = c.execute('''SELECT feature,expires_ms FROM telegram_user_grants
            WHERE user_id=? AND (expires_ms IS NULL OR expires_ms>?) ORDER BY feature''', (user_id, now)).fetchall()
        grants += c.execute("""SELECT feature,expires_ms FROM telegram_user_desk_grants
            WHERE user_id=? AND (expires_ms IS NULL OR expires_ms>?) ORDER BY feature""",
            (user_id, now)).fetchall()
        allowed = tuple(r['feature'] for r in grants)
        expiry = min((int(r['expires_ms']) for r in grants if r['expires_ms'] is not None), default=None)
    return Access(user_id, str(row['telegram_id']), str(row['status']), allowed,
                  int(row['requested_ms']), row['verified_ms'], row['approved_ms'],
                  int(row['revision']), expiry)


def for_user(user_id: str) -> Access | None:
    with db._conn() as c:
        return _read(c, user_id, _now())


def request(user_id: str, telegram_id: str) -> str:
    """Return an unpredictable /start nonce only to the authenticated requester.

    A successful /start must come from this exact Telegram sender, and it only
    verifies possession. It never authorizes account data or requests.
    """
    ident = _valid_id(telegram_id)
    now = _now()
    nonce = secrets.token_urlsafe(32)
    digest = hashlib.sha256(nonce.encode()).hexdigest()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _owner(c, user_id)
        previous = c.execute('SELECT status,requested_ms FROM telegram_user_bindings WHERE user_id=?', (user_id,)).fetchone()
        if previous is not None:
            if previous['status'] == 'approved':
                raise InvalidBinding('Your approved Telegram binding must be revoked by the administrator first.')
            if now - int(previous['requested_ms']) < REQUEST_COOLDOWN_MS:
                raise InvalidBinding('A recent enrollment request is pending. Try again shortly.')
        try:
            c.execute('''INSERT INTO telegram_user_bindings(
                user_id,telegram_id,status,nonce_hash,nonce_expires_ms,requested_ms,
                verified_ms,approved_ms,approved_by,updated_ms,revision)
                VALUES(?,?,?,?,?,?,NULL,NULL,NULL,?,1)
                ON CONFLICT(user_id) DO UPDATE SET telegram_id=excluded.telegram_id,
                status='pending',nonce_hash=excluded.nonce_hash,
                nonce_expires_ms=excluded.nonce_expires_ms,requested_ms=excluded.requested_ms,
                verified_ms=NULL,approved_ms=NULL,approved_by=NULL,updated_ms=excluded.updated_ms,
                revision=telegram_user_bindings.revision+1''',
                (user_id, ident, 'pending', digest, now + LINK_TTL_MS, now, now))
        except sqlite3.IntegrityError as exc:
            raise InvalidBinding('This Telegram ID is already registered to a different Sterling user.') from exc
        c.execute('DELETE FROM telegram_user_grants WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_desk_grants WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_quick_links WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_dashboard_requests WHERE user_id=?', (user_id,))
        account_policy.audit(c, user_id, user_id, 'telegram.enrollment_requested', {},
                             {'telegram_id_last4': ident[-4:]}, now)
    return nonce


def request_quick_link(user_id: str, bot_fingerprint: str) -> str:
    """A signed-in Sterling user gets a single-use deep link without typing an ID.

    The Telegram sender ID is learned only after the private /start proof. This
    does not approve any account data access or bypass administrator grants.
    """
    if not isinstance(bot_fingerprint, str) or not re.fullmatch(r'[a-f0-9]{64}',bot_fingerprint):
        raise InvalidBinding('Verified user bot identity is required.')
    now = _now()
    nonce = secrets.token_urlsafe(32)
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _owner(c, user_id)
        existing = c.execute(
            'SELECT status FROM telegram_user_bindings WHERE user_id=?', (user_id,)
        ).fetchone()
        if existing and existing['status'] == 'approved':
            raise InvalidBinding('Telegram already connected. Ask the administrator to revoke before relinking.')
        recent = c.execute(
            'SELECT requested_ms FROM telegram_user_quick_links WHERE user_id=?', (user_id,)
        ).fetchone()
        if recent and now - int(recent['requested_ms']) < REQUEST_COOLDOWN_MS:
            raise InvalidBinding('A recent connection link is pending. Try again shortly.')
        c.execute("""INSERT INTO telegram_user_quick_links(user_id,nonce_hash,bot_fingerprint,expires_ms,requested_ms)
            VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            nonce_hash=excluded.nonce_hash,bot_fingerprint=excluded.bot_fingerprint,
            expires_ms=excluded.expires_ms,requested_ms=excluded.requested_ms""",
            (user_id, hashlib.sha256(nonce.encode()).hexdigest(), bot_fingerprint, now+LINK_TTL_MS, now))
        # A replacement invitation supersedes any outstanding manual proof.
        c.execute('UPDATE telegram_user_bindings SET nonce_hash=NULL,nonce_expires_ms=NULL '
                  'WHERE user_id=?', (user_id,))
        account_policy.audit(c,user_id,user_id,'telegram.quick_link_requested',{}, {},now)
    return nonce


def verify_quick_start(telegram_sender: str, nonce: str, bot_fingerprint: str) -> Access:
    """Bind the authenticated Sterling requester to the actual Telegram sender."""
    ident = _valid_id(telegram_sender)
    if not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
        raise InvalidBinding('The Telegram connection link is invalid or expired.')
    now = _now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute("""SELECT user_id FROM telegram_user_quick_links
            WHERE nonce_hash=? AND expires_ms>? AND bot_fingerprint=?""",
            (hashlib.sha256(nonce.encode()).hexdigest(),now,bot_fingerprint)).fetchone()
        if row is None:
            raise InvalidBinding('The Telegram connection link is invalid, expired or already used.')
        user_id = str(row['user_id'])
        _owner(c,user_id)
        existing = c.execute(
            'SELECT status FROM telegram_user_bindings WHERE user_id=?', (user_id,)
        ).fetchone()
        if existing and existing['status'] == 'approved':
            raise InvalidBinding('An approved Telegram account must be revoked before relinking.')
        try:
            c.execute("""INSERT INTO telegram_user_bindings(
                user_id,telegram_id,status,nonce_hash,nonce_expires_ms,requested_ms,
                verified_ms,approved_ms,approved_by,updated_ms,revision)
                VALUES(?,?,'verified',NULL,NULL,?, ?,NULL,NULL,?,1)
                ON CONFLICT(user_id) DO UPDATE SET telegram_id=excluded.telegram_id,
                status='verified',nonce_hash=NULL,nonce_expires_ms=NULL,
                requested_ms=excluded.requested_ms,verified_ms=excluded.verified_ms,
                approved_ms=NULL,approved_by=NULL,updated_ms=excluded.updated_ms,
                revision=telegram_user_bindings.revision+1""",
                (user_id,ident,now,now,now))
        except sqlite3.IntegrityError as exc:
            raise InvalidBinding('This Telegram account is already bound to another Sterling user.') from exc
        c.execute('DELETE FROM telegram_user_quick_links WHERE user_id=?',(user_id,))
        c.execute('DELETE FROM telegram_user_grants WHERE user_id=?',(user_id,))
        c.execute('DELETE FROM telegram_user_desk_grants WHERE user_id=?',(user_id,))
        # One-tap onboarding creates the request, never the permission grant.
        c.execute('''INSERT INTO telegram_user_dashboard_requests(user_id,requested_ms,updated_ms)
            VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            requested_ms=excluded.requested_ms,updated_ms=excluded.updated_ms''',
                  (user_id,now,now))
        account_policy.audit(c,user_id,user_id,'telegram.quick_identity_verified',{},
                             {'telegram_id_last4':ident[-4:], 'dashboard_requested':True},now)
        return _read(c,user_id,now)


def dashboard_request_status(user_id: str) -> dict:
    """Read the current user's pending dashboard access request, no side effects."""
    with db._conn() as c:
        binding = _read(c,user_id,_now())
        if binding is None or binding.status not in ('verified','approved'):
            return {'status':'link_required','requested_ms':None}
        if {'account_health','broker_read','signals_read'}.issubset(binding.features):
            return {'status':'enabled','requested_ms':None}
        row = c.execute('SELECT requested_ms FROM telegram_user_dashboard_requests WHERE user_id=?',
                        (user_id,)).fetchone()
        return {'status':'pending' if row else 'not_requested',
                'requested_ms':int(row['requested_ms']) if row else None}


def request_dashboard_access(user_id: str) -> dict:
    """A verified Sterling user may request, but never self-grant, dashboard reads.

    Repeated requests are idempotent. No bot/API credential, broker state,
    strategy switch or order is touched. Administrators approve separately.
    """
    now=_now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _owner(c,user_id)
        binding = _read(c,user_id,now)
        if binding is None or binding.status not in ('verified','approved') or not binding.verified_ms:
            raise InvalidBinding('Verify your personal Telegram account before requesting access.')
        if {'account_health','broker_read','signals_read'}.issubset(binding.features):
            return {'status':'enabled','requested_ms':None}
        existing=c.execute('SELECT requested_ms FROM telegram_user_dashboard_requests WHERE user_id=?',
                           (user_id,)).fetchone()
        if existing:
            return {'status':'pending','requested_ms':int(existing['requested_ms'])}
        c.execute('INSERT INTO telegram_user_dashboard_requests VALUES(?,?,?)',
                  (user_id,now,now))
        account_policy.audit(c,user_id,user_id,'telegram.dashboard_requested',{},
                             {'requested':True},now)
        return {'status':'pending','requested_ms':now}


def verify_start(telegram_sender: str, nonce: str) -> Access:
    """Atomically consume a short-lived nonce, matching the real Telegram sender."""
    ident = _valid_id(telegram_sender)
    if not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
        raise InvalidBinding('The Telegram invitation is invalid or expired.')
    now = _now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        digest = hashlib.sha256(nonce.encode()).hexdigest()
        row = c.execute('''SELECT b.user_id FROM telegram_user_bindings b
            JOIN users u ON u.id=b.user_id
            WHERE b.telegram_id=? AND b.nonce_hash=? AND b.nonce_expires_ms>?
              AND b.status='pending' AND u.is_active=1 AND u.role='user' ''',
            (ident, digest, now)).fetchone()
        if row is None:
            raise InvalidBinding('Invitation expired, already used, or belongs to another Telegram account.')
        user_id = str(row['user_id'])
        updated = c.execute('''UPDATE telegram_user_bindings SET status='verified',
            verified_ms=?,nonce_hash=NULL,nonce_expires_ms=NULL,updated_ms=?,revision=revision+1
            WHERE user_id=? AND status='pending' AND nonce_hash=?''',
            (now, now, user_id, digest))
        if updated.rowcount != 1:
            raise InvalidBinding('Invitation already used.')
        c.execute('''INSERT INTO telegram_user_dashboard_requests(user_id,requested_ms,updated_ms)
            VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
            requested_ms=excluded.requested_ms,updated_ms=excluded.updated_ms''',
                  (user_id,now,now))
        account_policy.audit(c, user_id, user_id, 'telegram.identity_verified', {},
                             {'dashboard_requested':True}, now)
        return _read(c, user_id, now)


def approve(actor_id: str, user_id: str, features: dict[str, bool], expires_ms: int | None = None,
            *, expected_revision: int | None = None) -> Access:
    if (not _LEGACY_FEATURES.issubset(features) or
            not set(features).issubset(FEATURES) or
            any(type(v) is not bool for v in features.values())):
        raise ValueError('Explicit feature selections are required.')
    now = _now()
    if expires_ms is not None and (type(expires_ms) is not int or not now < expires_ms <= 2**63-1):
        raise ValueError('Expiration must be a future timestamp.')
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _authorize_admin(c, actor_id)
        _owner(c, user_id)
        before = _read(c, user_id, now)
        if before is None or before.status not in ('verified','approved') or before.verified_ms is None:
            raise InvalidBinding('User must first verify their Telegram identity using the user bot.')
        if expected_revision is not None and before.revision != expected_revision:
            raise InvalidBinding('Telegram access changed. Reload before saving permissions.')
        c.execute("UPDATE telegram_user_bindings SET status='approved',approved_ms=?,approved_by=?,updated_ms=?,revision=revision+1 WHERE user_id=?",
                  (now, actor_id, now, user_id))
        c.execute('DELETE FROM telegram_user_grants WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_desk_grants WHERE user_id=?', (user_id,))
        for feature, enabled in features.items():
            if enabled:
                table = ('telegram_user_desk_grants' if feature in _DESK_FEATURES
                         else 'telegram_user_grants')
                c.execute('INSERT INTO '+table+' VALUES(?,?,?,?,?)',
                          (user_id, feature, expires_ms, actor_id, now))
        if all(features.get(key) is True for key in ('account_health','broker_read','signals_read')):
            c.execute('DELETE FROM telegram_user_dashboard_requests WHERE user_id=?',(user_id,))
        account_policy.audit(c, actor_id, user_id, 'telegram.grants_updated',
                             {'features': list(before.features)},
                             {'features': [k for k,v in features.items() if v], 'expires_ms': expires_ms}, now)
        return _read(c, user_id, now)


def revoke(actor_id: str, user_id: str, *, expected_revision: int | None = None) -> None:
    now = _now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _authorize_admin(c, actor_id)
        row = c.execute('SELECT status FROM telegram_user_bindings WHERE user_id=?', (user_id,)).fetchone()
        if row is None:
            raise InvalidBinding('No Telegram binding to revoke.')
        if expected_revision is not None:
            revision = c.execute('SELECT revision FROM telegram_user_bindings WHERE user_id=?', (user_id,)).fetchone()
            if int(revision['revision']) != expected_revision:
                raise InvalidBinding('Telegram access changed. Reload before revocation.')
        c.execute("UPDATE telegram_user_bindings SET status='revoked',nonce_hash=NULL,nonce_expires_ms=NULL,updated_ms=?,revision=revision+1 WHERE user_id=?", (now, user_id))
        c.execute('DELETE FROM telegram_user_grants WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_desk_grants WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_quick_links WHERE user_id=?', (user_id,))
        c.execute('DELETE FROM telegram_user_dashboard_requests WHERE user_id=?',(user_id,))
        account_policy.audit(c, actor_id, user_id, 'telegram.binding_revoked',
                             {'status': row['status']}, {'status':'revoked'}, now)


def for_chat(sender_id: str, chat_id: str) -> Access | None:
    """Private-chat only. Never authenticate by account name or Telegram username."""
    if sender_id != chat_id or not _ID.fullmatch(str(sender_id)):
        return None
    now = _now()
    with db._conn() as c:
        row = c.execute('''SELECT b.user_id FROM telegram_user_bindings b JOIN users u ON u.id=b.user_id
            WHERE b.telegram_id=? AND b.status='approved' AND b.verified_ms IS NOT NULL
              AND u.role='user' AND u.is_active=1''', (sender_id,)).fetchone()
        return _read(c, str(row['user_id']), now) if row else None


def list_for_admin(actor_id: str) -> list[dict]:
    with db._conn() as c:
        _authorize_admin(c, actor_id)
        rows = c.execute('''SELECT u.id,u.username,u.is_active FROM users u
            WHERE u.role='user' ORDER BY LOWER(u.username)''').fetchall()
        requested = {str(row['user_id']):int(row['requested_ms']) for row in
                     c.execute('SELECT user_id,requested_ms FROM telegram_user_dashboard_requests')}
        now = _now()
        return [{ 'user_id': str(r['id']), 'username': str(r['username']),
                  'active': bool(r['is_active']), 'binding': _read(c, str(r['id']), now),
                  'dashboard_requested_ms': requested.get(str(r['id']))}
                for r in rows]


# Alert migration is independent from eligibility to see the Alerts button.
# Historic destination records must remain intact for audit and rollback; they
# cannot be used for silent fallback after a user-bot cutover.
ALERT_CONFIRM_TTL_MS = 24 * 60 * 60_000


def _alert_route(c, user_id: str):
    return c.execute('SELECT * FROM telegram_user_alert_routes WHERE user_id=?', (user_id,)).fetchone()


def alert_route_status(user_id: str) -> dict:
    with db._conn() as c:
        state = _alert_route(c, user_id)
        in_flight = int(c.execute('SELECT COUNT(*) FROM telegram_alert_legacy_leases WHERE user_id=?',
                                   (user_id,)).fetchone()[0])
        if state is None:
            return {'mode':'legacy','confirmed_ms':None,'activated_ms':None,
                    'revision':0,'in_flight_legacy':in_flight}
        return {'mode':str(state['mode']), 'confirmed_ms':state['confirmed_ms'],
                'activated_ms':state['activated_ms'],'revision':int(state['revision']),
                'in_flight_legacy':in_flight}


def confirm_alert_delivery(user_id: str, telegram_id: str, bot_fingerprint: str) -> None:
    """Called only after a private user-bot reply was acknowledged by Telegram."""
    now=_now()
    if not bot_fingerprint or len(bot_fingerprint)!=64:
        raise InvalidBinding('Verified bot identity unavailable.')
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        state=_read(c,user_id,now)
        if (state is None or state.status!='approved' or 'alerts' not in state.features
                or state.telegram_id != str(telegram_id)):
            raise InvalidBinding('An approved alert grant and verified private Telegram identity are required.')
        # A rotated BotFather token for the SAME user bot invalidates the
        # previous fingerprint. The verified user must confirm the new token's
        # two-way channel. Keep the cutover mode (never switch to legacy).
        c.execute('''INSERT INTO telegram_user_alert_routes(
            user_id,mode,confirmed_ms,confirmed_telegram_id,confirmed_bot_fingerprint,revision)
            VALUES(?,'legacy',?,?,?,1)
            ON CONFLICT(user_id) DO UPDATE SET confirmed_ms=excluded.confirmed_ms,
              confirmed_telegram_id=excluded.confirmed_telegram_id,
              confirmed_bot_fingerprint=excluded.confirmed_bot_fingerprint,
              revision=telegram_user_alert_routes.revision+1''',
            (user_id,now,telegram_id,bot_fingerprint))
        account_policy.audit(c,user_id,user_id,'telegram.alerts_delivery_confirmed',{},
                             {'bot_fingerprint_last8':bot_fingerprint[-8:]},now)


def activate_alert_delivery(actor_id: str, user_id: str, *, expected_binding_revision: int,
                            expected_route_revision: int, bot_fingerprint: str) -> dict:
    """Atomic per-user cutover: never silently drain a backlog to a new bot."""
    from app.services.notifications import telegram_lifecycle
    from app.services.simulation import identity as sim_identity
    simulation_user_id = sim_identity.sim_uid(user_id)
    for affected_uid in (user_id, simulation_user_id):
        snapshot=telegram_lifecycle.pending_summary(affected_uid)
        if not snapshot.get('readable') or snapshot.get('pending') is None or snapshot.get('spooled'):
            raise InvalidBinding('Lifecycle outbox is unavailable or has unpersisted alerts; cutover blocked.')
    now=_now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        _authorize_admin(c,actor_id)
        _owner(c,user_id)
        binding=_read(c,user_id,now)
        if (binding is None or binding.status!='approved' or 'alerts' not in binding.features
                or binding.revision!=expected_binding_revision):
            raise InvalidBinding('User alert permission changed; verify and reload before cutover.')
        state=_alert_route(c,user_id)
        if state is None:
            raise InvalidBinding('Telegram two-way delivery confirmation is missing.')
        if (state['mode']!='legacy'
                or int(state['revision'])!=expected_route_revision):
            raise InvalidBinding('Alert route changed; reload before cutover.')
        if (state['confirmed_telegram_id'] != binding.telegram_id
                or state['confirmed_bot_fingerprint'] != bot_fingerprint
                or not state['confirmed_ms']
                or now-int(state['confirmed_ms'])>ALERT_CONFIRM_TTL_MS):
            raise InvalidBinding('Telegram two-way confirmation is missing or expired.')
        # Under the same durable SQLite BEGIN IMMEDIATE as route activation,
        # prevent moving an undelivered lifecycle event to another recipient.
        pending=c.execute('''SELECT COUNT(*) FROM telegram_lifecycle_outbox
            WHERE uid IN (?,?) AND completed=0''',(user_id, simulation_user_id)).fetchone()[0]
        if pending:
            raise InvalidBinding('Pending trade lifecycle alerts must be delivered first; no alert was discarded.')
        in_flight=c.execute('SELECT COUNT(*) FROM telegram_alert_legacy_leases WHERE user_id=?',
                            (user_id,)).fetchone()[0]
        if in_flight:
            raise InvalidBinding('Existing legacy Telegram deliveries are still in flight. Confirm worker shutdown or delivery completion before retrying cutover; no lease was removed.')
        c.execute('''UPDATE telegram_user_alert_routes SET mode='user_bot',activated_ms=?,
            activated_by=?,revision=revision+1 WHERE user_id=? AND mode='legacy' ''',
            (now,actor_id,user_id))
        account_policy.audit(c,actor_id,user_id,'telegram.alerts_cutover',
                             {'mode':'legacy'}, {'mode':'user_bot','bot_fingerprint_last8':bot_fingerprint[-8:]},now)
    return alert_route_status(user_id)
