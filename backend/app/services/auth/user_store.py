"""
User store — SQLite ``users`` table + write-through in-memory dict.

Same proven persistence idiom as
:mod:`app.services.exchanges.kite.accounts` (idempotent ``_init_table`` with
additive ``ALTER``, ``bootstrap`` load, CRUD), but for first-party identities.

Passwords are stored as Argon2id hashes (:mod:`app.core.passwords`) — one-way,
never reversible ``security.encrypt``.

The bootstrap admin is seeded with ``id="default"`` on purpose: the pre-auth
system attributed everything to the ``"default"`` user id, so seeding the admin
with that id keeps every existing per-user row (kite accounts, navigator configs,
paper positions) owned by a real, now-authenticated account.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional

from app.core.logging import get_logger
from app.core.passwords import hash_password, verify_password

log = get_logger(__name__)

DEFAULT_ADMIN_ID = "default"

_users: Dict[str, "_User"] = {}
_loaded = False


def _now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class _User:
    id: str
    username: str
    password_hash: str = ""
    role: str = "user"                       # "admin" | "user"
    is_active: bool = True
    token_version: int = 1
    created_at_ms: int = field(default_factory=_now_ms)
    updated_at_ms: int = field(default_factory=_now_ms)
    archived_at_ms: Optional[int] = None  # removal tombstone; historical ownership stays intact


# ─── SQLite persistence ───────────────────────────────────────────────────────
def _init_table() -> None:
    from app.services import db
    if not db._available:
        return
    try:
        with db._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                c.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id            TEXT PRIMARY KEY,
                        username      TEXT NOT NULL UNIQUE,
                        password_hash TEXT NOT NULL DEFAULT '',
                        role          TEXT NOT NULL DEFAULT 'user',
                        is_active     INTEGER NOT NULL DEFAULT 1,
                        token_version INTEGER NOT NULL DEFAULT 1,
                        created_at_ms INTEGER NOT NULL,
                        updated_at_ms INTEGER NOT NULL
                    )
                """)
                # Additive migration: audit and broker references require stable user ids.
                columns = {r['name'] for r in c.execute("PRAGMA table_info(users)")}
                if 'archived_at_ms' not in columns:
                    c.execute("ALTER TABLE users ADD COLUMN archived_at_ms INTEGER")
                # Preserve irreversible archival even if an older backend is
                # temporarily restarted after a rolling deployment or rollback.
                # These triggers reject stale resurrection / replacement writers.
                c.execute("""CREATE TRIGGER IF NOT EXISTS users_archived_no_resurrection
                    BEFORE UPDATE ON users
                    WHEN OLD.archived_at_ms IS NOT NULL AND (
                        NEW.archived_at_ms IS NULL OR NEW.is_active<>0
                        OR NEW.password_hash<>'' OR NEW.role<>'user'
                        OR NEW.username<>OLD.username
                    )
                    BEGIN SELECT RAISE(ABORT,'archived user is immutable'); END""")
                c.execute("""CREATE TRIGGER IF NOT EXISTS users_archived_no_replace
                    BEFORE INSERT ON users
                    WHEN EXISTS(SELECT 1 FROM users
                                WHERE id=NEW.id AND archived_at_ms IS NOT NULL)
                    BEGIN SELECT RAISE(ABORT,'archived user cannot be replaced'); END""")
                c.execute("""CREATE TRIGGER IF NOT EXISTS users_archived_no_delete
                    BEFORE DELETE ON users
                    WHEN OLD.archived_at_ms IS NOT NULL
                    BEGIN SELECT RAISE(ABORT,'archived user audit identity cannot be deleted'); END""")
                c.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username ON users(username)")
                from app.services.auth.account_policy import migrate
                migrate(c)
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
    except Exception as exc:
        raise RuntimeError("Account schema migration failed; recovery required.") from exc


def _persist(u: "_User") -> None:
    from app.services import db
    if not db._available:
        raise RuntimeError("Credential storage unavailable; nothing changed.")
    try:
        with db._conn() as c:
            saved = c.execute("""
                INSERT INTO users
                    (id, username, password_hash, role, is_active, token_version,
                     created_at_ms, updated_at_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    username=excluded.username, password_hash=excluded.password_hash,
                    role=excluded.role, is_active=excluded.is_active,
                    token_version=excluded.token_version, updated_at_ms=excluded.updated_at_ms
                WHERE users.archived_at_ms IS NULL
            """, (
                u.id, u.username, u.password_hash, u.role, int(u.is_active),
                int(u.token_version), u.created_at_ms, u.updated_at_ms,
            ))
            if saved.rowcount != 1:
                raise RuntimeError("Archived identity cannot be rewritten.")
    except Exception as exc:
        raise RuntimeError("Identity could not be persisted; nothing changed.") from exc


def _load_from_db() -> List["_User"]:
    from app.services import db
    if not db._available:
        return []
    try:
        with db._conn() as c:
            rows = c.execute("SELECT * FROM users").fetchall()
        return [
            _User(
                id=r["id"], username=r["username"], password_hash=r["password_hash"],
                role=r["role"], is_active=bool(r["is_active"]),
                token_version=int(r["token_version"]),
                created_at_ms=r["created_at_ms"], updated_at_ms=r["updated_at_ms"],
                archived_at_ms=r["archived_at_ms"],
            )
            for r in rows
        ]
    except Exception as exc:
        raise RuntimeError("Identity storage could not be loaded; bootstrap denied.") from exc


def bootstrap() -> None:
    global _loaded
    if _loaded:
        return
    from app.services import db
    if not db.maintenance_readonly():
        _init_table()
    for u in _load_from_db():
        _users[u.id] = u
    if not db.maintenance_readonly():
        _maybe_seed_admin()
        from app.services.auth import mfa
        mfa.migrate()
    _loaded = True


_MIN_ADMIN_PASSWORD_LEN = 12
_COMMON_PASSWORDS = frozenset({
    "admin", "administrator", "password", "password1", "passw0rd", "changeme", "letmein",
    "welcome", "qwerty", "123456", "12345678", "sterling", "sterling123",
})


def _is_weak_admin_password(password: str) -> bool:
    """An administrator password must be long and not a well-known default."""
    value = (password or "").strip()
    return len(value) < _MIN_ADMIN_PASSWORD_LEN or value.lower() in _COMMON_PASSWORDS


def _maybe_seed_admin() -> None:
    """Seed a bootstrap admin (id="default") when no users exist yet.

    Credentials come from ``STERLING_ADMIN_USERNAME`` / ``STERLING_ADMIN_PASSWORD``.
    No environment gets an unrecoverable generated password. Local loopback
    development can use the anonymous development identity while no live broker
    authority exists; a real broker account requires an explicit administrator
    credential first."""
    if _users:
        return
    username = (os.environ.get("STERLING_ADMIN_USERNAME", "") or "admin").strip() or "admin"
    password = (os.environ.get("STERLING_ADMIN_PASSWORD", "") or "").strip()
    if not password:
        # Local development can use the loopback-only anonymous identity while
        # there is no live broker account. Do not manufacture an administrator
        # password nobody can recover: adding live broker authority requires a
        # real admin credential first.
        log.warning(
            "No bootstrap administrator was seeded because "
            "STERLING_ADMIN_PASSWORD is unset. Local anonymous development remains "
            "available until a live broker account is configured."
        )
        return

    if _is_weak_admin_password(password):
        log.error(
            "STERLING_ADMIN_PASSWORD is too weak for an administrator (at least %d "
            "characters, not a common password) — refusing to seed it.",
            _MIN_ADMIN_PASSWORD_LEN,
        )
        return
    u = _User(
        id=DEFAULT_ADMIN_ID, username=username,
        password_hash=hash_password(password), role="admin", is_active=True,
    )
    _persist(u)
    _users[u.id] = u
    log.info("Seeded bootstrap admin id=%s username=%s", u.id, u.username)


# ─── Lookups / CRUD ───────────────────────────────────────────────────────────
def get_by_id(user_id: str) -> Optional["_User"]:
    return _users.get(user_id)


def session_is_current(user_id: str, version: int, *, require_mfa: bool = True) -> bool:
    """Read authoritative persisted session state; never trust a worker-local cache.

    A reset, suspension or re-enrollment in another process must revoke tokens
    immediately on every worker. SQLite errors fail closed.
    """
    from app.services import db
    if not db.is_available():
        return False
    try:
        with db._conn() as c:
            row = c.execute("""SELECT u.token_version, u.is_active, t.active AS mfa_active
                FROM users u LEFT JOIN user_totp t ON t.user_id=u.id
                WHERE u.id=?""", (user_id,)).fetchone()
        return bool(row and row['is_active'] and int(row['token_version']) == int(version)
                    and (not require_mfa or row['mfa_active'] == 1))
    except Exception:
        return False


def get_by_username(username: str) -> Optional["_User"]:
    if not username:
        return None
    uname = username.strip()
    from app.services import db
    if db.is_available():
        # The durable row wins over a stale worker-local cache. In particular,
        # after archival a newly provisioned identity may reuse the username.
        try:
            with db._conn() as c:
                row = c.execute('SELECT * FROM users WHERE username=?', (uname,)).fetchone()
        except Exception:
            return None  # fail closed on storage errors
        if row is None:
            return None
        current = _User(
            id=row['id'], username=row['username'], password_hash=row['password_hash'],
            role=row['role'], is_active=bool(row['is_active']),
            token_version=int(row['token_version']),
            created_at_ms=row['created_at_ms'], updated_at_ms=row['updated_at_ms'],
            archived_at_ms=row['archived_at_ms'],
        )
        _users[current.id] = current
        return current
    return next((u for u in _users.values() if u.username == uname
                 and u.archived_at_ms is None), None)


def add(username: str, password: str, role: str = "user",
        user_id: Optional[str] = None) -> "_User":
    if role not in ("admin", "user"):
        raise ValueError("Invalid role.")
    if role == "admin" and any(u.role == "admin" for u in _users.values()):
        raise ValueError("Only one designated administrator is allowed.")
    if user_id and user_id in _users:
        raise ValueError("User identity already exists.")
    if get_by_username(username):
        raise ValueError(f"username already exists: {username!r}")
    if str(role or "").lower() == "admin" and _is_weak_admin_password(password):
        raise ValueError(
            f"administrator password must be at least {_MIN_ADMIN_PASSWORD_LEN} "
            "characters and not a common password"
        )
    import uuid
    u = _User(
        id=user_id or ("USR-" + uuid.uuid4().hex[:10].upper()),
        username=username.strip(),
        password_hash=hash_password(password),
        role=role,
    )
    _persist(u)
    _users[u.id] = u
    return u


def set_password(user_id: str, password: str) -> Optional["_User"]:
    u = _users.get(user_id)
    if not u:
        return None
    if str(u.role or "").lower() == "admin" and _is_weak_admin_password(password):
        raise ValueError(
            f"administrator password must be at least {_MIN_ADMIN_PASSWORD_LEN} "
            "characters and not a common password"
        )
    candidate = replace(u, password_hash=hash_password(password), updated_at_ms=_now_ms())
    _persist(candidate)
    _users[user_id] = candidate
    return candidate


def bump_token_version(user_id: str) -> Optional["_User"]:
    """Invalidate every outstanding token for a user (logout-all)."""
    u = _users.get(user_id)
    if not u:
        return None
    candidate = replace(u, token_version=u.token_version + 1, updated_at_ms=_now_ms())
    _persist(candidate)
    _users[user_id] = candidate
    return candidate


def verify_credentials(username: str, password: str) -> Optional["_User"]:
    """Return the user iff the password matches and the account is active.

    Anti-enumeration: callers should still run a dummy verify on the miss path so
    a nonexistent username costs the same time as a wrong password."""
    u = get_by_username(username)
    if u is None or not u.is_active or u.archived_at_ms is not None:
        return None
    if not verify_password(password, u.password_hash):
        return None
    # A different worker may have archived this identity after our cache load.
    # Consult the durable identity row without depending on MFA table bootstrap.
    from app.services import db
    if not db.is_available():
        return None
    try:
        with db._conn() as c:
            state = c.execute('SELECT is_active,token_version,archived_at_ms FROM users WHERE id=?',
                              (u.id,)).fetchone()
        if (not state or not state['is_active'] or state['archived_at_ms'] is not None
                or int(state['token_version']) != u.token_version):
            return None
    except Exception:
        return None
    return u


def all_users(*, include_archived: bool = False) -> List["_User"]:
    # The in-memory account cache is process-local. A removal committed by one
    # worker must disappear from every worker's directory on its next request.
    snapshot = list(_users.values())
    if include_archived:
        return snapshot
    from app.services import db
    if not db.is_available():
        return [u for u in snapshot if u.archived_at_ms is None]
    try:
        with db._conn() as c:
            visible_ids = {row['id'] for row in c.execute(
                'SELECT id FROM users WHERE archived_at_ms IS NULL')}
    except Exception as exc:
        # On a damaged/unavailable directory, fail closed rather than expose a
        # removed identity from a stale worker cache.
        raise RuntimeError('User directory unavailable; reload denied.') from exc
    return [u for u in snapshot if u.archived_at_ms is None and u.id in visible_ids]


def has_active_admin_credential() -> bool:
    """Whether production has at least one usable administrator identity.

    Startup cannot prove a password without knowing it, but it can reject the
    dangerous persisted states that are objectively unusable or legacy:
    inactive-only users, user-only roles, blank hashes, and non-Argon2id hashes.
    """
    return any(
        u.is_active
        and u.archived_at_ms is None
        and u.role == "admin"
        and str(u.password_hash or "").startswith("$argon2id$")
        for u in _users.values()
    )


def clear() -> None:
    """Test hook — wipe in-memory state and force the next bootstrap to reseed."""
    global _loaded
    _users.clear()
    _loaded = False
