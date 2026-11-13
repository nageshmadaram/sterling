"""Durable, default-deny account policy. No trading-worker authority lives here.

The additive migration preserves legacy identities. Ambiguous administrator data
requires explicit recovery; it is never silently reassigned or demoted.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Literal

from app.services import db

Feature = Literal['kite', 'tv', 'radio']
FEATURES: tuple[Feature, ...] = ('kite', 'tv', 'radio')


class PolicyUnavailable(RuntimeError):
    pass


class PolicyConflict(ValueError):
    pass


def migrate(c: sqlite3.Connection) -> None:
    """Run inside the caller's schema transaction, before loading identities."""
    admins = c.execute("SELECT id, is_active FROM users WHERE role='admin'").fetchall()
    if len(admins) > 1 or (admins and not admins[0]['is_active']):
        raise PolicyUnavailable('Administrator migration requires one active administrator; no identities changed.')
    c.execute('''CREATE TABLE IF NOT EXISTS platform_admin (
        slot INTEGER PRIMARY KEY CHECK(slot=1), user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT
    )''')
    if admins:
        c.execute('INSERT OR IGNORE INTO platform_admin(slot,user_id) VALUES(1,?)', (admins[0]['id'],))
    designated = c.execute('SELECT user_id FROM platform_admin WHERE slot=1').fetchone()
    if designated and (not admins or admins[0]['id'] != designated['user_id']):
        raise PolicyUnavailable('Designated administrator does not match active identity; recovery required.')
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_users_single_admin ON users(role) WHERE role='admin'")
    # Triggers protect raw SQL, scripts and legacy INSERT OR REPLACE writers too.
    statements = (
        '''CREATE TRIGGER IF NOT EXISTS platform_admin_validate_insert BEFORE INSERT ON platform_admin
           WHEN NOT EXISTS(SELECT 1 FROM users WHERE id=NEW.user_id AND role='admin' AND is_active=1)
           BEGIN SELECT RAISE(ABORT,'designation requires an active administrator'); END''',
        '''CREATE TRIGGER IF NOT EXISTS users_preserve_admin_replace BEFORE INSERT ON users
           WHEN NEW.id=(SELECT user_id FROM platform_admin WHERE slot=1)
           AND (NEW.role<>'admin' OR NEW.is_active<>1)
           BEGIN SELECT RAISE(ABORT,'designated administrator must remain active'); END''',
        '''CREATE TRIGGER IF NOT EXISTS users_designate_admin AFTER INSERT ON users
           WHEN NEW.role='admin' BEGIN
             INSERT INTO platform_admin(slot,user_id) VALUES(1,NEW.id);
           END''',
        '''CREATE TRIGGER IF NOT EXISTS users_preserve_admin_update BEFORE UPDATE ON users
           WHEN OLD.id=(SELECT user_id FROM platform_admin WHERE slot=1)
           AND (NEW.id<>OLD.id OR NEW.role<>'admin' OR NEW.is_active<>1)
           BEGIN SELECT RAISE(ABORT,'designated administrator must remain active'); END''',
        '''CREATE TRIGGER IF NOT EXISTS users_preserve_admin_delete BEFORE DELETE ON users
           WHEN OLD.id=(SELECT user_id FROM platform_admin WHERE slot=1)
           BEGIN SELECT RAISE(ABORT,'designated administrator cannot be deleted'); END''',
        '''CREATE TRIGGER IF NOT EXISTS platform_admin_preserve_update BEFORE UPDATE ON platform_admin
           BEGIN SELECT RAISE(ABORT,'administrator identity cannot be transferred'); END''',
        '''CREATE TRIGGER IF NOT EXISTS platform_admin_preserve_delete BEFORE DELETE ON platform_admin
           BEGIN SELECT RAISE(ABORT,'administrator designation cannot be deleted'); END''',
        '''CREATE TRIGGER IF NOT EXISTS users_prevent_admin_promotion BEFORE UPDATE OF role ON users
           WHEN NEW.role='admin' AND OLD.role<>'admin'
           BEGIN SELECT RAISE(ABORT,'additional administrator is forbidden'); END''',
        '''CREATE TRIGGER IF NOT EXISTS users_admin_active BEFORE INSERT ON users
           WHEN NEW.role='admin' AND NEW.is_active<>1
           BEGIN SELECT RAISE(ABORT,'administrator must be active'); END''',
    )
    for statement in statements:
        c.execute(statement)
    c.execute('''CREATE TABLE IF NOT EXISTS account_policy_revisions (
        user_id TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision>=1)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS user_feature_grants (
        user_id TEXT NOT NULL, feature TEXT NOT NULL CHECK(feature IN ('kite','tv','radio')),
        enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), actor_id TEXT NOT NULL,
        updated_at_ms INTEGER NOT NULL, PRIMARY KEY(user_id,feature)
    )''')
    # Presentation policy is independent of feature authorization. Legacy accounts
    # default to showing all workspaces; hidden entries are persisted explicitly.
    c.execute('''CREATE TABLE IF NOT EXISTS user_workspace_visibility (
        user_id TEXT NOT NULL REFERENCES users(id),
        feature TEXT NOT NULL CHECK(feature IN ('kite','tv','radio')),
        visible INTEGER NOT NULL CHECK(visible IN (0,1)),
        PRIMARY KEY(user_id,feature)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS auth_audit_events (
        id TEXT PRIMARY KEY, actor_id TEXT NOT NULL, target_id TEXT NOT NULL,
        action TEXT NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL,
        created_at_ms INTEGER NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS auth_event_outbox (
        event_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, revision INTEGER NOT NULL,
        delivered_at_ms INTEGER
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS account_schema_versions (
        version INTEGER PRIMARY KEY, description TEXT NOT NULL
    )''')
    # Distinct from Kite workspace access and broker configuration grants:
    # authenticating a broker account is opt-in and administrator-approved.
    c.execute('''CREATE TABLE IF NOT EXISTS user_kite_login_grants (
        user_id TEXT PRIMARY KEY REFERENCES users(id),
        enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
        expires_at_ms INTEGER,
        actor_id TEXT NOT NULL,
        updated_at_ms INTEGER NOT NULL
    )''')
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(7,'admin-granted interactive Kite logins')")
    c.execute("INSERT OR IGNORE INTO account_schema_versions VALUES(1,'singleton administrator and feature policy')")
    from app.services.auth.configuration_policy import migrate as migrate_configuration
    migrate_configuration(c)
    from app.services.auth.telegram_user_policy import migrate as migrate_telegram_user
    migrate_telegram_user(c)
    from app.services.auth.media_document_store import migrate as migrate_media
    migrate_media(c)
    from app.services.auth.access_requests import migrate as migrate_requests
    migrate_requests(c)
    from app.services.auth.login_activity import migrate as migrate_activity
    migrate_activity(c)


def _available() -> None:
    if not db.is_available():
        raise PolicyUnavailable('Account policy storage unavailable; access denied.')


@dataclass(frozen=True)
class Policy:
    user_id: str
    revision: int
    active: bool
    administrator: bool
    features: dict[str, bool]
    visibility: dict[str, bool]


def read(user_id: str) -> Policy:
    _available()
    try:
        with db._conn() as c:
            # One read transaction prevents mixing account and policy revisions.
            c.execute('BEGIN')
            row = c.execute('''SELECT u.is_active, p.revision,
                EXISTS(SELECT 1 FROM platform_admin a WHERE a.user_id=u.id AND u.role='admin') AS administrator
                FROM users u LEFT JOIN account_policy_revisions p ON p.user_id=u.id WHERE u.id=?''', (user_id,)).fetchone()
            grants = c.execute('SELECT feature,enabled FROM user_feature_grants WHERE user_id=?', (user_id,)).fetchall()
            rows_visibility = c.execute('SELECT feature,visible FROM user_workspace_visibility WHERE user_id=?', (user_id,)).fetchall()
        active = bool(row and row['is_active'] == 1)
        stored = {r['feature']: r['enabled'] == 1 for r in grants}
        stored_visibility = {r['feature']: r['visible'] == 1 for r in rows_visibility}
        return Policy(user_id, int(row['revision'] or 0) if row else 0, active,
                      bool(active and row['administrator']),
                      {feature: active and stored.get(feature, False) for feature in FEATURES},
                      {feature: active and stored_visibility.get(feature, True) for feature in FEATURES})
    except sqlite3.Error as exc:
        raise PolicyUnavailable('Account policy could not be loaded; access denied.') from exc


def account_type(policy: Policy, configuration: dict) -> str:
    """Label an exact supported grant profile, never infer authority from a tier.

    Extra visibility or delegated actions mean a custom account. In particular,
    an integrations/test or GitHub-merge grant must not be presented as media-only
    Basic or non-editing Pro; such grants do not imply Pro+ broker permissions.
    """
    if policy.administrator:
        return 'administrator'
    if not policy.active:
        return 'suspended'
    sections = configuration.get('sections') if isinstance(configuration, dict) else None
    if not isinstance(sections, dict):
        return 'custom'

    visible_sections: set[str] = set()
    active_grants: list[tuple[str, str, str]] = []
    for section_name in ('brokers', 'telegram', 'integrations', 'releases'):
        section = sections.get(section_name)
        if not isinstance(section, dict) or type(section.get('visible')) is not bool:
            return 'custom'
        grants = section.get('grants')
        if not isinstance(grants, list):
            return 'custom'
        if section['visible']:
            visible_sections.add(section_name)
        elif grants:
            return 'custom'
        for grant in grants:
            if not isinstance(grant, dict) or not isinstance(grant.get('action'), str) or not isinstance(grant.get('resource_id'), str):
                return 'custom'
            active_grants.append((section_name, grant['action'], grant['resource_id']))

    media = policy.features.get('radio') is True and policy.features.get('tv') is True
    if not media:
        return 'custom'
    kite = policy.features.get('kite') is True
    if not visible_sections and not active_grants:
        return 'sterling_pro' if kite else 'sterling_basic'
    if not kite or 'integrations' in visible_sections or 'releases' in visible_sections:
        return 'custom'

    allowed_actions = {'brokers': {'create', 'update'}, 'telegram': {'recipients', 'test'}}
    if not all(scope == 'own' and action in allowed_actions.get(section, set())
               for section, action, scope in active_grants):
        return 'custom'
    if any((section, action) in {('brokers', 'create'), ('brokers', 'update'),
                                 ('telegram', 'recipients')}
           for section, action, _scope in active_grants):
        return 'sterling_pro_plus'
    return 'custom'


def require_feature(user_id: str, feature: Feature) -> Policy:
    if feature not in FEATURES:
        raise ValueError('Unknown feature.')
    policy = read(user_id)
    if not policy.features[feature]:
        raise PermissionError('Feature access is not enabled.')
    return policy


def audit(c, actor_id: str, target_id: str, action: str, before: dict, after: dict, now: int) -> str:
    event_id = uuid.uuid4().hex
    c.execute('INSERT INTO auth_audit_events VALUES(?,?,?,?,?,?,?)',
              (event_id, actor_id, target_id, action, json.dumps(before, sort_keys=True),
               json.dumps(after, sort_keys=True), now))
    return event_id


def set_features(actor_id: str, target_id: str, features: dict[str, bool], expected_revision: int,
                 *, visibility: dict[str, bool] | None = None) -> Policy:
    """Compare-and-swap, audit and invalidation outbox in a single transaction."""
    from app.services.auth import user_store
    if set(features) != set(FEATURES) or any(type(v) is not bool for v in features.values()):
        raise ValueError('Provide explicit booleans for Kite, TV and Radio.')
    if visibility is not None and (set(visibility) != set(FEATURES)
            or any(type(v) is not bool for v in visibility.values())):
        raise ValueError('Provide explicit visibility booleans for Kite, TV and Radio.')
    _available()
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            actor = c.execute('''SELECT 1 FROM users u JOIN platform_admin a ON a.user_id=u.id
                WHERE u.id=? AND u.is_active=1 AND u.role='admin' ''', (actor_id,)).fetchone()
            if not actor:
                raise PermissionError('Designated administrator access required.')
            if not c.execute('SELECT 1 FROM users WHERE id=?', (target_id,)).fetchone():
                raise ValueError('User not found.')
            row = c.execute('SELECT revision FROM account_policy_revisions WHERE user_id=?', (target_id,)).fetchone()
            revision = int(row['revision']) if row else 0
            if revision != expected_revision:
                raise PolicyConflict('Account policy changed; reload before saving.')
            old = {r['feature']: bool(r['enabled']) for r in c.execute(
                'SELECT feature,enabled FROM user_feature_grants WHERE user_id=?', (target_id,))}
            old_visibility = {r['feature']: bool(r['visible']) for r in c.execute(
                'SELECT feature,visible FROM user_workspace_visibility WHERE user_id=?', (target_id,))}
            now = user_store._now_ms()
            for feature, enabled in features.items():
                c.execute('''INSERT INTO user_feature_grants VALUES(?,?,?,?,?)
                    ON CONFLICT(user_id,feature) DO UPDATE SET enabled=excluded.enabled,
                    actor_id=excluded.actor_id,updated_at_ms=excluded.updated_at_ms''',
                          (target_id, feature, int(enabled), actor_id, now))
            if visibility is not None:
                for feature, visible in visibility.items():
                    c.execute('''INSERT INTO user_workspace_visibility(user_id,feature,visible) VALUES(?,?,?)
                        ON CONFLICT(user_id,feature) DO UPDATE SET visible=excluded.visible''',
                              (target_id, feature, int(visible)))
            c.execute('''INSERT INTO account_policy_revisions VALUES(?,?)
                ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision''', (target_id, revision + 1))
            event_id = audit(c, actor_id, target_id, 'features.updated',
                             {'features': {f: old.get(f, False) for f in FEATURES},
                              'visibility': {f: old_visibility.get(f, True) for f in FEATURES}},
                             {'features': features,
                              'visibility': visibility if visibility is not None else {f: old_visibility.get(f, True) for f in FEATURES}}, now)
            c.execute('INSERT INTO auth_event_outbox(event_id,user_id,revision) VALUES(?,?,?)',
                      (event_id, target_id, revision + 1))
    except sqlite3.Error as exc:
        raise PolicyUnavailable('Account policy could not be saved; nothing changed.') from exc
    return read(target_id)


def entry_refusal(user_id: str) -> str | None:
    """New-risk admission only; protective reductions do not call this helper."""
    from app.services.simulation.identity import owner_uid
    try:
        require_feature(owner_uid(user_id), 'kite')
    except (PermissionError, PolicyUnavailable):
        return 'Kite access is disabled or its policy cannot be verified.'
    return None


@dataclass(frozen=True)
class KiteLoginAccess:
    user_id: str
    revision: int
    active: bool
    enabled: bool
    expires_at_ms: int | None


def kite_login_access(user_id: str) -> KiteLoginAccess:
    """Read exact user grant, fail-closed if policy storage is unavailable.

    It never returns Kite credentials or broker inventory. Admin identities have
    no implicit interactive broker-login authority.
    """
    from app.services.auth.user_store import _now_ms

    _available()
    try:
        with db._conn() as c:
            c.execute('BEGIN')
            row = c.execute('''SELECT u.is_active, u.role, p.revision,
                    g.enabled, g.expires_at_ms
                FROM users u
                LEFT JOIN account_policy_revisions p ON p.user_id=u.id
                LEFT JOIN user_kite_login_grants g ON g.user_id=u.id
                WHERE u.id=?''', (user_id,)).fetchone()
        if row is None:
            return KiteLoginAccess(user_id, 0, False, False, None)
        expiry = row['expires_at_ms']
        if expiry is not None and type(expiry) is not int:
            raise PolicyUnavailable('Broker login grant expiry is invalid.')
        active = bool(row['is_active'] == 1)
        enabled = bool(active and row['role'] != 'admin'
                       and row['enabled'] == 1 and (expiry is None or expiry > _now_ms()))
        return KiteLoginAccess(user_id, int(row['revision'] or 0), active, enabled, expiry)
    except sqlite3.Error as exc:
        raise PolicyUnavailable('Broker login permission unavailable; access denied.') from exc


def require_kite_login(user_id: str) -> KiteLoginAccess:
    """Allow interactive Kite authentication only on a live, explicitly granted tenant.

    The broker account must still be independently bound to this tenant. The
    permission does not approve order entry, trading or cross-tenant access.
    """
    require_feature(user_id, 'kite')
    access = kite_login_access(user_id)
    if not access.enabled:
        raise PermissionError('Ask your Sterling administrator to allow Kite login management.')
    return access


def set_kite_login_access(actor_id: str, user_id: str, *, enabled: bool,
                          expires_at_ms: int | None, expected_revision: int) -> KiteLoginAccess:
    """Administrator-only audited CAS grant; revocation is immediate for new login actions.

    Do not invalidate existing sessions on revocation: that could orphan active
    positions, protection, ticker recovery and an already ongoing broker exit.
    """
    from app.services.auth.user_store import _now_ms

    if type(enabled) is not bool or type(expected_revision) is not int or expected_revision < 0:
        raise ValueError('Invalid Kite login grant request.')
    now = _now_ms()
    if expires_at_ms is not None and (type(expires_at_ms) is not int or
                                      not now < expires_at_ms <= 2**63 - 1):
        raise ValueError('Grant expiry must be a future timestamp.')
    if not enabled and expires_at_ms is not None:
        raise ValueError('Disabled grants must not carry an expiry.')
    _available()
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            actor = c.execute('''SELECT 1 FROM users u
                JOIN platform_admin p ON p.user_id=u.id
                WHERE u.id=? AND u.role='admin' AND u.is_active=1''', (actor_id,)).fetchone()
            if actor is None:
                raise PermissionError('Designated administrator access required.')
            target = c.execute('SELECT role,is_active FROM users WHERE id=?', (user_id,)).fetchone()
            if target is None or target['is_active'] != 1 or target['role'] == 'admin':
                raise ValueError('Choose an active non-administrator Sterling user.')
            old = c.execute('SELECT enabled,expires_at_ms FROM user_kite_login_grants WHERE user_id=?', (user_id,)).fetchone()
            row = c.execute('SELECT revision FROM account_policy_revisions WHERE user_id=?', (user_id,)).fetchone()
            revision = int(row['revision']) if row else 0
            if revision != expected_revision:
                raise PolicyConflict('Account policy changed; reload before saving.')
            c.execute('''INSERT INTO user_kite_login_grants(user_id,enabled,expires_at_ms,actor_id,updated_at_ms)
                VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                enabled=excluded.enabled,expires_at_ms=excluded.expires_at_ms,
                actor_id=excluded.actor_id,updated_at_ms=excluded.updated_at_ms''',
                (user_id, int(enabled), expires_at_ms, actor_id, now))
            c.execute('''INSERT INTO account_policy_revisions(user_id,revision)
                VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision''',
                (user_id, revision+1))
            event_id = audit(c, actor_id, user_id, 'kite_login.updated',
                             {'enabled': bool(old['enabled']) if old else False,
                              'expires_at_ms': old['expires_at_ms'] if old else None},
                             {'enabled': enabled, 'expires_at_ms': expires_at_ms}, now)
            c.execute('INSERT INTO auth_event_outbox(event_id,user_id,revision) VALUES(?,?,?)',
                      (event_id, user_id, revision+1))
    except sqlite3.Error as exc:
        raise PolicyUnavailable('Kite login grant could not be saved; no change committed.') from exc
    return kite_login_access(user_id)
