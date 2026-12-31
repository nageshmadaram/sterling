"""Owner-scoped preferred login, intentionally independent of execution account.

The administrator can preselect the *login picker* for a Sterling user. Any
actual broker session still requires the owner-scoped broker authentication
and its separate admin-issued access grant. Preferences never move credentials,
copy a session, change `kite_accounts.is_active`, or authorize live orders.
"""
from __future__ import annotations

from dataclasses import dataclass
import sqlite3
import time

from app.services import db
from app.services.exchanges.kite import accounts


class PreferenceConflict(ValueError):
    pass


@dataclass(frozen=True)
class Preference:
    user_id: str
    account_id: str | None
    revision: int

    def public(self) -> dict:
        return {'user_id':self.user_id,'account_id':self.account_id,'revision':self.revision}


def _row(c, user_id: str) -> Preference:
    row=c.execute('''SELECT p.account_id,p.revision,
        EXISTS(SELECT 1 FROM kite_accounts a
               WHERE a.id=p.account_id AND a.user_id=p.user_id AND a.is_paper=0) AS owned
        FROM kite_default_login p WHERE p.user_id=?''',(user_id,)).fetchone()
    if row is None:
        return Preference(user_id,None,0)
    return Preference(user_id,str(row['account_id']) if row['owned'] else None,int(row['revision']))


def read(user_id: str) -> Preference:
    # Account polling must not acquire a writer lease or run ALTER TABLE.
    # Keep first-use initialization for callers outside application startup.
    if not db.is_available():
        accounts._init_table()
    try:
        with db._conn() as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kite_default_login'").fetchone():
                return _row(c, user_id)
        accounts._init_table()
        with db._conn() as c:
            return _row(c, user_id)
    except sqlite3.Error as exc:
        raise RuntimeError('Broker login preference unavailable') from exc


def set_for_owner(user_id: str, account_id: str, *, actor_id: str,
                  expected_revision: int) -> Preference:
    """Atomic CAS; a user must already own the exact profile, with no sharing."""
    from app.services.auth.account_policy import audit
    if not user_id or not account_id or not actor_id or type(expected_revision) is not int or expected_revision < 0:
        raise ValueError('Invalid preferred broker account request.')
    accounts._init_table()
    now=int(time.time()*1000)
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            owner=c.execute("SELECT 1 FROM users WHERE id=? AND is_active=1 AND role='user'",(user_id,)).fetchone()
            if owner is None:
                raise ValueError('An active Sterling user is required.')
            administrator=c.execute('''SELECT 1 FROM users u JOIN platform_admin p ON p.user_id=u.id
                WHERE u.id=? AND u.is_active=1 AND u.role='admin' ''',(actor_id,)).fetchone()
            if not administrator:
                if actor_id != user_id:
                    raise PermissionError('Cannot change another Sterling user’s preferred login.')
                grant=c.execute('''SELECT 1 FROM user_kite_login_grants g
                    JOIN user_feature_grants f ON f.user_id=g.user_id AND f.feature='kite'
                    WHERE g.user_id=? AND g.enabled=1 AND f.enabled=1
                      AND (g.expires_at_ms IS NULL OR g.expires_at_ms>?)''', (actor_id,now)).fetchone()
                if grant is None:
                    raise PermissionError('Your administrator must allow Kite login management.')
            broker=c.execute('''SELECT 1 FROM kite_accounts WHERE id=? AND user_id=? AND is_paper=0''',
                             (account_id,user_id)).fetchone()
            if broker is None:
                raise ValueError('Broker account does not belong to this Sterling user.')
            current=_row(c,user_id)
            if current.revision != expected_revision:
                raise PreferenceConflict('Preferred login changed; refresh before saving.')
            if current.account_id == account_id:
                return current
            c.execute('''INSERT INTO kite_default_login(user_id,account_id,revision,actor_id,updated_at_ms)
                VALUES(?,?,1,?,?) ON CONFLICT(user_id) DO UPDATE SET
                account_id=excluded.account_id,revision=kite_default_login.revision+1,
                actor_id=excluded.actor_id,updated_at_ms=excluded.updated_at_ms''',
                (user_id,account_id,actor_id,now))
            audit(c,actor_id,user_id,'broker.preferred_login.updated',
                  {'account_id':current.account_id}, {'account_id':account_id},now)
            return _row(c,user_id)
    except (PreferenceConflict,ValueError):
        raise
    except sqlite3.Error as exc:
        raise RuntimeError('Preferred broker login could not be saved.') from exc
