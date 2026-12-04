"""
Multi-tenant Kite account store.

Per-user credential + session persistence (SQLite ``kite_accounts`` table,
write-through over an in-memory dict — same proven pattern as
``exchange_account_store``, but scoped by ``user_id`` and with secrets encrypted
at rest via :mod:`app.core.security`).

Secrets (``api_secret``, ``access_token``) are encrypted; ``api_key`` is stored in
the clear (it is semi-public — it appears in the login URL). Responses never leak
raw secrets, only a masked hint.

Every account Sterling creates is LIVE. The ``is_paper`` column survives only so
that (a) the test suite can stand up a simulated broker double and (b) rows written
by older builds can be found and converted by
:func:`migrate_legacy_paper_accounts`. No route and no env seed ever sets it.

The one exception is the owner's virtual Simulation account (``SIM-<hash>``, user id
``sim:<owner>``). It is created only by :func:`ensure_sim_account`, never holds a
credential or a token, is always "connected", and builds a ``SimulatedKiteClient``
that cannot reach a real broker write. It lives in the same store so every engine
that iterates accounts sees it as a second tenant; everything below that decides
who may be live (``live_accounts``, ``get_active``, ``migrate_legacy_paper_accounts``,
the write paths) keeps the two populations apart.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import time
import uuid
import hashlib
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.core.security import decrypt, encrypt
from app.services.simulation import identity as _sim

from . import session as _session
from .models import KiteAccountCreate, KiteAccountResponse, KiteAccountUpdate

log = get_logger(__name__)

_accounts: Dict[str, "_Account"] = {}
_loaded = False


def _now_ms() -> int:
    return int(time.time() * 1000)


def _new_id() -> str:
    return "KITE-" + uuid.uuid4().hex[:10].upper()


@dataclass
class _Account:
    id: str
    user_id: str
    label: str
    api_key: str = ""
    api_secret_enc: str = ""
    access_token_enc: str = ""
    refresh_token_enc: str = ""
    public_token: str = ""
    kite_user_id: str = ""
    user_name: str = ""
    is_paper: bool = False
    is_active: bool = False
    last_login_at_ms: Optional[int] = None
    token_expires_at_ms: Optional[int] = None
    created_at_ms: int = field(default_factory=_now_ms)
    updated_at_ms: int = field(default_factory=_now_ms)

    # ── derived ──
    @property
    def api_secret(self) -> str:
        return decrypt(self.api_secret_enc)

    @property
    def access_token(self) -> str:
        return decrypt(self.access_token_enc)

    @property
    def refresh_token(self) -> str:
        return decrypt(self.refresh_token_enc)

    @property
    def is_sim(self) -> bool:
        """The virtual Simulation account (never a broker account)."""
        return _sim.is_sim_account_id(self.id) or _sim.is_sim_uid(self.user_id)

    @property
    def has_credentials(self) -> bool:
        if self.is_sim:
            return False
        return bool(self.api_key and self.api_secret_enc)

    @property
    def connected(self) -> bool:
        # The synthetic session: a virtual account has no token to expire.
        if self.is_sim:
            return True
        return bool(self.access_token_enc)

    @property
    def has_refresh_token(self) -> bool:
        return bool(self.refresh_token_enc)

    @property
    def token_expires_at(self) -> Optional[int]:
        """When this access_token dies, in epoch-ms — ``None`` when unknowable.

        Prefers the stamp recorded at login. Rows written before expiry tracking
        existed carry no stamp, so we derive one from ``last_login_at_ms``: Kite's
        reset is a wall-clock event, so the boundary is reconstructible from the
        login time alone. Only a row with neither is genuinely unknown, and those
        fall through to a network validation rather than being trusted.
        """
        if self.is_sim:
            return None
        if self.token_expires_at_ms:
            return self.token_expires_at_ms
        if self.last_login_at_ms:
            return _session.token_expiry_ms(self.last_login_at_ms)
        return None

    @property
    def token_is_live(self) -> bool:
        """A stored token still inside its validity window. Says nothing about
        whether Kite would *accept* it (revoked, logged out elsewhere) — proving
        that is :func:`app.services.exchanges.kite.auth.ensure_session`'s job."""
        if self.is_sim:
            return True
        if not self.access_token_enc:
            return False
        expires = self.token_expires_at
        if expires is None:
            return False                      # unknown ⇒ not provable ⇒ validate
        return not _session.is_expired(expires)

    def api_key_hint(self) -> str:
        if not self.api_key or len(self.api_key) < 4:
            return "****"
        return "****" + self.api_key[-4:]


class SimAccountProtected(ValueError):
    """An operation that would let the virtual account touch, or become, a broker account."""


def is_sim_account(a: object) -> bool:
    """Whether ``a`` is a virtual Simulation account. Anything unreadable is NOT trusted as live."""
    return bool(getattr(a, "is_sim", False)) or _sim.is_sim_account_id(getattr(a, "id", "")) \
        or _sim.is_sim_uid(getattr(a, "user_id", ""))


def _sim_violation(a: "_Account") -> str:
    """Why ``a`` is not a well-formed account of its population, or ``""``.

    One rule, applied to every write and every load: a virtual account is exactly
    ``SIM-<hash of owner>`` under ``sim:<owner>``, is non-live, and carries no secret.
    A broker account never carries a sim id and never lives under a sim uid.
    """
    sim_id, sim_user = _sim.is_sim_account_id(a.id), _sim.is_sim_uid(a.user_id)
    if sim_id != sim_user:
        return "simulation id and simulation user must come together"
    if not sim_id:
        return ""
    if a.id != _sim.sim_account_id(_sim.owner_uid(a.user_id)):
        return "simulation account id does not belong to its owner"
    if not a.is_paper:
        return "a simulation account is never live"
    if a.api_key or a.api_secret_enc or a.access_token_enc or a.refresh_token_enc or a.public_token:
        return "a simulation account never holds a credential or a session"
    return ""


def _refuse_sim(a: Optional["_Account"], operation: str) -> None:
    if a is not None and is_sim_account(a):
        raise SimAccountProtected(f"{operation}_refused_for_simulation_account")


# ─── SQLite persistence ───────────────────────────────────────────────────────
_AUDIT_DDL = """
    CREATE TABLE IF NOT EXISTS kite_account_audit (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        ts_ms       INTEGER NOT NULL,
        account_id  TEXT NOT NULL,
        user_id     TEXT NOT NULL,
        event       TEXT NOT NULL,
        detail_json TEXT NOT NULL DEFAULT '{}'
    )
"""


def _init_table() -> None:
    from app.services import db
    if not db._available:
        try:
            db.init()
        except Exception as exc:
            raise RuntimeError("kite account database unavailable") from exc
    if not db._available:
        raise RuntimeError("kite account database unavailable")
    try:
        with db._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                c.execute("""
                    CREATE TABLE IF NOT EXISTS kite_accounts (
                        id               TEXT PRIMARY KEY,
                        user_id          TEXT NOT NULL,
                        label            TEXT NOT NULL DEFAULT 'My Kite',
                        api_key          TEXT NOT NULL DEFAULT '',
                        api_secret_enc   TEXT NOT NULL DEFAULT '',
                        access_token_enc TEXT NOT NULL DEFAULT '',
                        refresh_token_enc TEXT NOT NULL DEFAULT '',
                        public_token     TEXT NOT NULL DEFAULT '',
                        kite_user_id     TEXT NOT NULL DEFAULT '',
                        user_name        TEXT NOT NULL DEFAULT '',
                        is_paper         INTEGER NOT NULL DEFAULT 0,
                        is_active        INTEGER NOT NULL DEFAULT 0,
                        last_login_at_ms INTEGER,
                        token_expires_at_ms INTEGER,
                        created_at_ms    INTEGER NOT NULL,
                        updated_at_ms    INTEGER NOT NULL
                    )
                """)
                c.execute("CREATE INDEX IF NOT EXISTS ix_kite_accounts_user ON kite_accounts(user_id)")
                # Login picker preference, NOT the active execution identity.
                # It remains separate from is_active because changing a login
                # preference must never reroute orders or broker protection.
                c.execute("""CREATE TABLE IF NOT EXISTS kite_default_login (
                    user_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
                    actor_id TEXT NOT NULL,
                    updated_at_ms INTEGER NOT NULL
                )""")
                # Append-only record of identity-affecting account events (today:
                # the legacy simulated-mode -> live conversion). Never updated.
                c.execute(_AUDIT_DDL)
                c.execute("CREATE INDEX IF NOT EXISTS ix_kite_account_audit_acct "
                          "ON kite_account_audit(account_id, id)")
                # Execution identity is a database invariant, not just an
                # in-process convention. Partial unique indexes let many inactive
                # accounts coexist while making ambiguous routing impossible
                # across workers and restarts.
                c.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ux_kite_accounts_one_active_per_user "
                    "ON kite_accounts(user_id) WHERE is_active=1"
                )
                c.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ux_kite_accounts_kite_user_id "
                    "ON kite_accounts(kite_user_id) WHERE kite_user_id<>''"
                )
                # Idempotent migrations for DBs created before these columns existed.
                # Each ALTER is tried independently so one already-applied column
                # cannot mask a genuinely missing later one.
                for _ddl in (
                    "ALTER TABLE kite_accounts ADD COLUMN refresh_token_enc TEXT NOT NULL DEFAULT ''",
                    "ALTER TABLE kite_accounts ADD COLUMN token_expires_at_ms INTEGER",
                    "ALTER TABLE kite_accounts ADD COLUMN user_name TEXT NOT NULL DEFAULT ''",
                ):
                    try:
                        c.execute(_ddl)
                    except Exception as _exc:
                        log.debug("suppressed: %s", _exc)
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
    except Exception as exc:
        log.error("kite_accounts table init failed: %s", exc)
        raise RuntimeError("kite account table initialization failed") from exc


def _persist(a: _Account, *, login_confirmation_id: str | None = None, audit_actor: str | None = None, audit_action: str = 'updated') -> None:
    """Persist one account or raise; execution identity is never memory-only."""
    from app.services import db

    problem = _sim_violation(a)
    if problem:
        raise SimAccountProtected(f"kite_account_identity_refused:{problem}")

    # Direct unit/service callers may reach add() before bootstrap(). Make the
    # persistence contract self-contained rather than depending on call order.
    _init_table()
    if not db._available:
        raise RuntimeError("kite account database unavailable")
    try:
        with db._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute("SELECT * FROM kite_accounts WHERE id=?", (a.id,)).fetchone()
            if prior and (
                prior["api_key"] != a.api_key or prior["api_secret_enc"] != a.api_secret_enc
                or bool(prior["is_paper"]) != bool(a.is_paper)
                or str(prior["kite_user_id"] or "") != str(a.kite_user_id or "")
            ):
                _refuse_pending_intents(c, a.user_id, a.id)
            c.execute("""
                INSERT INTO kite_accounts
                    (id, user_id, label, api_key, api_secret_enc, access_token_enc,
                     refresh_token_enc, public_token, kite_user_id, user_name, is_paper,
                     is_active, last_login_at_ms, token_expires_at_ms, created_at_ms, updated_at_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    user_id=excluded.user_id,
                    label=excluded.label,
                    api_key=excluded.api_key,
                    api_secret_enc=excluded.api_secret_enc,
                    access_token_enc=excluded.access_token_enc,
                    refresh_token_enc=excluded.refresh_token_enc,
                    public_token=excluded.public_token,
                    kite_user_id=excluded.kite_user_id,
                    user_name=excluded.user_name,
                    is_paper=excluded.is_paper,
                    is_active=excluded.is_active,
                    last_login_at_ms=excluded.last_login_at_ms,
                    token_expires_at_ms=excluded.token_expires_at_ms,
                    created_at_ms=excluded.created_at_ms,
                    updated_at_ms=excluded.updated_at_ms
            """, (
                a.id, a.user_id, a.label, a.api_key, a.api_secret_enc, a.access_token_enc,
                a.refresh_token_enc, a.public_token, a.kite_user_id, a.user_name,
                int(a.is_paper), int(a.is_active), a.last_login_at_ms, a.token_expires_at_ms,
                a.created_at_ms, a.updated_at_ms,
            ))
            if audit_actor:
                from app.services.auth.account_policy import audit
                audit(c, audit_actor, a.user_id, 'broker.' + audit_action,
                      {'broker_id': a.id, 'label': prior['label']} if prior else {},
                      {'broker_id': a.id, 'label': a.label,
                       'credentials_replaced': bool(not prior or prior['api_key'] != a.api_key or prior['api_secret_enc'] != a.api_secret_enc)},
                      _now_ms())
            if login_confirmation_id is not None:
                c.execute("INSERT OR REPLACE INTO system_config (key,value) VALUES (?,?)", (
                    f"kite_login_receipt:{a.user_id}:{a.id}", login_confirmation_id,
                ))
    except Exception as exc:
        log.error("kite_accounts persist failed for %s: %s", a.id, exc)
        raise RuntimeError(f"kite account persistence failed:{a.id}") from exc


def _publish(candidate: _Account) -> _Account:
    """Publish a durably-written candidate without invalidating held references."""
    current = _accounts.get(candidate.id)
    if current is None:
        _accounts[candidate.id] = candidate
        return candidate
    current.__dict__.update(candidate.__dict__)
    return current


def _refuse_pending_intents(conn, user_id: str, account_id: str) -> None:
    row = conn.execute(
        "SELECT 1 FROM kite_order_intents WHERE uid=? AND account_id=? "
        "AND (state NOT IN ('FILLED','REJECTED','CANCELLED') OR projection_pending=1) LIMIT 1",
        (user_id, account_id),
    ).fetchone()
    if row:
        raise RuntimeError("account change refused: unresolved canonical submission or projection")


def _delete_db_state(
    user_id: str, account_id: str, replacement_id: str | None, *, audit_actor: str | None = None
) -> None:
    """Delete one account and, when needed, promote its replacement atomically."""
    from app.services import db

    if not db._available:
        raise RuntimeError("kite account database unavailable")

    now = _now_ms()
    try:
        with db._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT is_active FROM kite_accounts WHERE id=? AND user_id=?",
                (account_id, user_id),
            ).fetchone()
            if row is None:
                c.execute("ROLLBACK")
                raise RuntimeError("kite account disappeared during delete")
            _refuse_pending_intents(c, user_id, account_id)
            was_active = bool(row["is_active"])
            c.execute(
                "DELETE FROM kite_accounts WHERE id=? AND user_id=?",
                (account_id, user_id),
            )
            c.execute("DELETE FROM system_config WHERE key=?",
                      (f'kite_login_credentials:{user_id}:{account_id}',))
            if was_active:
                c.execute(
                    "UPDATE kite_accounts SET is_active=0, updated_at_ms=? "
                    "WHERE user_id=?",
                    (now, user_id),
                )
                if replacement_id:
                    changed = c.execute(
                        "UPDATE kite_accounts SET is_active=1, updated_at_ms=? "
                        "WHERE id=? AND user_id=?",
                        (now, replacement_id, user_id),
                    ).rowcount
                    if changed != 1:
                        c.execute("ROLLBACK")
                        raise RuntimeError("replacement Kite account is not durable")
            if audit_actor:
                from app.services.auth.account_policy import audit
                audit(c, audit_actor, user_id, 'broker.removed', {'broker_id': account_id}, {}, now)
            c.execute("COMMIT")
    except Exception as exc:
        log.error("kite_accounts delete transaction failed: %s", exc)
        raise


def _set_active_db(user_id: str, account_id: str, updated_at_ms: int) -> None:
    """Persist exactly one active account for a user in one transaction."""
    from app.services import db

    if not db._available:
        raise RuntimeError("kite account database unavailable")
    try:
        with db._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            exists = c.execute(
                "SELECT 1 FROM kite_accounts WHERE id=? AND user_id=?",
                (account_id, user_id),
            ).fetchone()
            if exists is None:
                c.execute("ROLLBACK")
                raise RuntimeError("target Kite account is not durable")
            for current in c.execute(
                "SELECT id FROM kite_accounts WHERE user_id=? AND is_active=1 AND id<>?",
                (user_id, account_id),
            ).fetchall():
                _refuse_pending_intents(c, user_id, str(current["id"]))
            c.execute(
                "UPDATE kite_accounts SET is_active=0, updated_at_ms=? "
                "WHERE user_id=?",
                (updated_at_ms, user_id),
            )
            changed = c.execute(
                "UPDATE kite_accounts SET is_active=1, updated_at_ms=? "
                "WHERE id=? AND user_id=?",
                (updated_at_ms, account_id, user_id),
            ).rowcount
            if changed != 1:
                c.execute("ROLLBACK")
                raise RuntimeError("failed to persist active Kite account")
            c.execute("COMMIT")
    except Exception as exc:
        log.error("kite_accounts active-account transaction failed: %s", exc)
        raise


def _load_from_db() -> List[_Account]:
    from app.services import db
    if not getattr(db, "_available", False):
        try:
            db.init()
        except Exception as exc:
            raise RuntimeError("kite account database unavailable") from exc
    if not getattr(db, "_available", False):
        raise RuntimeError("kite account database unavailable")
    try:
        with db._conn() as c:
            rows = c.execute("SELECT * FROM kite_accounts").fetchall()
        out = []
        for r in rows:
            lbl = r["label"] or "My Kite"
            is_paper = bool(r["is_paper"])
            if not is_paper and " (Paper Mode)" in lbl:
                lbl = lbl.replace(" (Paper Mode)", "").strip() or "My Kite"
            row = _Account(
                id=r["id"], user_id=r["user_id"], label=lbl, api_key=r["api_key"],
                api_secret_enc=r["api_secret_enc"], access_token_enc=r["access_token_enc"],
                refresh_token_enc=(r["refresh_token_enc"] if "refresh_token_enc" in r.keys() else ""),
                public_token=r["public_token"], kite_user_id=r["kite_user_id"],
                user_name=(r["user_name"] if "user_name" in r.keys() else ""),
                is_paper=is_paper, is_active=bool(r["is_active"]),
                last_login_at_ms=r["last_login_at_ms"],
                token_expires_at_ms=(r["token_expires_at_ms"]
                                     if "token_expires_at_ms" in r.keys() else None),
                created_at_ms=r["created_at_ms"], updated_at_ms=r["updated_at_ms"],
            )
            problem = _sim_violation(row)
            if problem:
                # Fail closed: a row that blurs the live/simulation line is not an
                # account at all. ensure_sim_account() rewrites the canonical one.
                if db.maintenance_readonly():
                    raise RuntimeError("Malformed broker account identity during maintenance inspection")
                log.error("ignoring malformed account row %s: %s", row.id, problem)
                continue
            out.append(row)
        return out
    except Exception as exc:
        log.error("kite_accounts load failed: %s", exc)
        raise RuntimeError("kite account store unreadable") from exc


def bootstrap() -> None:
    global _loaded
    if _loaded:
        return
    from app.services import db
    if not db.maintenance_readonly():
        _init_table()
    for a in _load_from_db():
        _accounts[a.id] = a
    _loaded = True


def _assert_live_account_posture() -> None:
    """Require cryptographic and operator posture before live broker authority exists.

    This is deliberately below the API and environment seed. A future caller that
    writes credentials directly through this store must clear the same boundary.
    Test-only paper accounts remain outside it.
    """
    from app.core.security import validate_live_security
    from app.services.auth import user_store

    validate_live_security()
    user_store.bootstrap()
    if not user_store.has_active_admin_credential():
        raise RuntimeError(
            "Live broker security error: no active Argon2id-backed administrator "
            "exists. Configure STERLING_ADMIN_PASSWORD or reset the administrator "
            "before adding or using a live Kite account."
        )


# ─── CRUD (user-scoped) ───────────────────────────────────────────────────────
def add(user_id: str, data: KiteAccountCreate, *, audit_actor: str | None = None) -> _Account:
    """Store a new account. It is live unless a test double sets ``data.is_paper``.

    No production caller sets it: the create route and the env seed both build
    ``KiteAccountCreate`` without it, so the default (live) applies.
    """
    if _sim.is_sim_uid(user_id):
        # Only ensure_sim_account() may put an account under a simulation tenant.
        raise SimAccountProtected("add_refused_for_simulation_tenant")
    if not bool(data.is_paper):
        _assert_live_account_posture()
    first_for_user = not any(a.user_id == user_id for a in _accounts.values())
    candidate = _Account(
        id=_new_id(), user_id=user_id, label=data.label or "My Kite",
        api_key=data.api_key, api_secret_enc=encrypt(data.api_secret),
        is_paper=data.is_paper, is_active=first_for_user,  # first account auto-active
    )
    # Durability first: a successful API response must survive restart.
    _persist(candidate, audit_actor=audit_actor, audit_action='created')
    return _publish(candidate)


def get(user_id: str, account_id: str) -> Optional[_Account]:
    a = _accounts.get(account_id)
    if a is None or a.user_id != user_id:
        return None
    return a if is_sim_account(a) == _sim.is_sim_uid(user_id) else None


def list_accounts(user_id: str) -> List[_Account]:
    # A real tenant never lists a virtual account and vice versa, whatever a row says.
    return [a for a in _accounts.values()
            if a.user_id == user_id and is_sim_account(a) == _sim.is_sim_uid(user_id)]


def all_accounts() -> List[_Account]:
    """Every stored account across all tenants, the virtual Simulation tenant
    included. For the strategy engines, which scan each tenant on its own schedule.

    Anything that needs REAL broker accounts (recovery, exposure, readiness
    and permission reports, alerts about broker sessions) must call
    :func:`live_accounts` instead.
    """
    return list(_accounts.values())


def live_accounts() -> List[_Account]:
    """Every stored account that can hold real money: never the virtual tenant."""
    return [a for a in _accounts.values() if not is_sim_account(a)]


def update(user_id: str, account_id: str, data: KiteAccountUpdate, *, audit_actor: str | None = None) -> Optional[_Account]:
    a = get(user_id, account_id)
    if not a:
        return None
    _refuse_sim(a, "update")
    target_is_paper = a.is_paper if data.is_paper is None else bool(data.is_paper)
    posture_change = (
        target_is_paper is False
        and (
            a.is_paper is True
            or data.api_key is not None
            or data.api_secret is not None
        )
    )
    if posture_change:
        _assert_live_account_posture()

    candidate = replace(a)
    credentials_changed = False
    if data.label is not None:
        candidate.label = data.label
    if data.api_key is not None and data.api_key != a.api_key:
        candidate.api_key = data.api_key
        credentials_changed = True
    if data.api_secret is not None:
        encrypted_secret = encrypt(data.api_secret)
        if encrypted_secret != a.api_secret_enc:
            candidate.api_secret_enc = encrypted_secret
            credentials_changed = True
    # The public route strips ``is_paper`` and refuses a mode change before it gets
    # here; honouring it at this layer exists for test doubles only.
    if data.is_paper is not None:
        candidate.is_paper = data.is_paper

    if credentials_changed:
        # Access/refresh tokens are issued under a concrete Kite app identity.
        # Carrying them across an API-key/secret rotation mixes two identities
        # and can silently renew the old session under new credentials.
        candidate.access_token_enc = ""
        candidate.refresh_token_enc = ""
        candidate.public_token = ""
        candidate.token_expires_at_ms = None

    candidate.updated_at_ms = _now_ms()
    _persist(candidate, audit_actor=audit_actor)
    published = _publish(candidate)
    if credentials_changed:
        _validated_at.pop(published.id, None)
    return published


def delete(user_id: str, account_id: str, *, audit_actor: str | None = None) -> bool:
    a = get(user_id, account_id)
    if not a:
        return False
    _refuse_sim(a, "delete")
    was_active = a.is_active
    remaining = [
        item for item in list_accounts(user_id)
        if item.id != account_id
    ]
    replacement = remaining[0] if was_active and remaining else None

    # Durability first. If this fails, in-memory routing remains untouched.
    _delete_db_state(
        user_id,
        account_id,
        replacement.id if replacement is not None else None,
        audit_actor=audit_actor,
    )

    del _accounts[account_id]
    if was_active:
        now = _now_ms()
        for item in remaining:
            item.is_active = bool(replacement is not None and item.id == replacement.id)
            if item.is_active:
                item.updated_at_ms = now
    return True


def set_active(user_id: str, account_id: str) -> Optional[_Account]:
    target = get(user_id, account_id)
    if not target:
        return None
    _refuse_sim(target, "activate")

    now = _now_ms()
    # Persist the identity switch atomically before changing runtime routing.
    _set_active_db(user_id, account_id, now)

    for a in list_accounts(user_id):
        want = a.id == account_id
        if a.is_active != want:
            a.is_active = want
            a.updated_at_ms = now
    return get(user_id, account_id)


def get_active(user_id: str) -> Optional[_Account]:
    sim_tenant = _sim.is_sim_uid(user_id)
    matches = [
        a for a in _accounts.values()
        if a.user_id == user_id and a.is_active and is_sim_account(a) == sim_tenant
    ]
    if len(matches) > 1:
        log.error(
            "kite account identity ambiguous for %s: %s active rows",
            user_id,
            len(matches),
        )
        return None
    return matches[0] if matches else None


def find_by_kite_user_id(kite_user_id: str) -> Optional[_Account]:
    """Resolve a Zerodha user id (carried in order postbacks) → stored account.

    Order postbacks identify the trader by their Kite ``user_id``, not our app
    ``user_id``; this maps it back so the update can be routed to the right tenant.
    """
    if not kite_user_id:
        return None
    matches = [a for a in _accounts.values()
               if a.kite_user_id == kite_user_id and not is_sim_account(a)]
    if len(matches) > 1:
        log.error(
            "kite postback identity ambiguous for %s: %s stored accounts",
            kite_user_id,
            len(matches),
        )
        return None
    return matches[0] if matches else None


def _assert_unique_kite_user_id(account_id: str, kite_user_id: str) -> None:
    """One broker identity may belong to only one stored Sterling account."""
    value = str(kite_user_id or "").strip()
    if not value:
        return
    conflicts = [
        a for a in _accounts.values()
        if a.id != account_id and str(a.kite_user_id or "").strip() == value
    ]
    if conflicts:
        raise ValueError(
            f"kite_user_id_already_bound:{value}:{conflicts[0].id}"
        )


def _resolved_kite_user_id(a: _Account, incoming: str) -> str:
    """Resolve broker identity without ever silently rebinding an account."""
    current = str(a.kite_user_id or "").strip()
    supplied = str(incoming or "").strip()
    if current and supplied and current != supplied:
        raise ValueError(
            f"kite_user_id_mismatch:{current}!={supplied}"
        )
    resolved = supplied or current
    if not a.is_paper and not resolved:
        raise ValueError("live_kite_session_identity_missing")
    _assert_unique_kite_user_id(a.id, resolved)
    return resolved


def save_session(user_id: str, account_id: str, *, access_token: str,
                 refresh_token: str = "", public_token: str = "",
                 kite_user_id: str = "", user_name: str = "",
                 expires_at_ms: Optional[int] = None,
                 login_confirmation_id: str | None = None) -> Optional[_Account]:
    a = get(user_id, account_id)
    if not a:
        return None
    _refuse_sim(a, "login")

    token = str(access_token or "").strip()
    if not token:
        raise ValueError("kite_access_token_missing")

    if not a.is_paper:
        _assert_live_account_posture()

    resolved_kite_user_id = _resolved_kite_user_id(a, kite_user_id)

    candidate = replace(a)
    candidate.access_token_enc = encrypt(token)
    # Keep the existing refresh_token if the caller didn't supply a new one (a
    # token refresh may not return one); only re-encrypt when present.
    if refresh_token:
        candidate.refresh_token_enc = encrypt(refresh_token)
    candidate.public_token = public_token
    candidate.kite_user_id = resolved_kite_user_id
    # Persisted so /status can name the trader without spending a /user/profile
    # call on every poll.
    candidate.user_name = user_name or a.user_name
    candidate.last_login_at_ms = _now_ms()
    # Stamp the validity window now, so every later "is this usable?" question is
    # answerable locally instead of costing a round-trip to Kite.
    candidate.token_expires_at_ms = expires_at_ms or _session.token_expiry_ms(
        candidate.last_login_at_ms
    )
    candidate.updated_at_ms = candidate.last_login_at_ms

    # Only publish "connected" and validation proof after durable persistence.
    if login_confirmation_id is None:
        _persist(candidate)
    else:
        _persist(candidate, login_confirmation_id=login_confirmation_id)
    published = _publish(candidate)
    mark_validated(published.id)
    return published


def clear_session(user_id: str, account_id: str) -> Optional[_Account]:
    """Remove every credential that can recreate an authenticated session.

    Revocation is safety-monotone: if durable persistence fails, runtime authority
    is still removed immediately and SAFE_MODE is engaged so a restart cannot
    quietly turn a stale on-disk token back into trading authority.
    """
    a = get(user_id, account_id)
    if not a:
        return None
    _refuse_sim(a, "logout")
    candidate = replace(a)
    candidate.access_token_enc = ""
    candidate.refresh_token_enc = ""
    candidate.public_token = ""
    candidate.token_expires_at_ms = None
    candidate.updated_at_ms = _now_ms()

    persistence_error: Exception | None = None
    try:
        _persist(candidate)
    except Exception as exc:  # noqa: BLE001
        persistence_error = exc

    published = _publish(candidate)
    _validated_at.pop(published.id, None)

    if persistence_error is not None:
        try:
            from app.services.safe_mode import SafeModeService, SafeModeTrigger
            from app.services.safety_supervisor import safe_mode_path

            SafeModeService(safe_mode_path()).engage(
                trigger=SafeModeTrigger.EXECUTION_DISCREPANCY,
                reason=(
                    f"Runtime Kite session for {account_id} was revoked but the "
                    f"durable account store could not be updated: {persistence_error}"
                ),
            )
        except Exception as safe_exc:  # noqa: BLE001
            log.critical(
                "Kite session persistence failed and SAFE_MODE could not engage: %s",
                safe_exc,
            )
        raise RuntimeError(
            f"kite session revocation persistence failed:{account_id}"
        ) from persistence_error

    return published


# ─── Validation cache ─────────────────────────────────────────────────────────
# A stored token being inside its window does not prove Kite still honours it (it
# could have been revoked, or the user logged out on another device). Proving that
# costs a /user/profile call, so we remember when we last proved it. In-memory on
# purpose: a process restart should re-prove once rather than trust a stamp
# written by a process that may have been down across the 06:00 IST reset.
_validated_at: Dict[str, int] = {}


def mark_validated(account_id: str) -> None:
    """Record that Kite accepted this account's token just now."""
    _validated_at[account_id] = _now_ms()


def validated_age_ms(account_id: str) -> Optional[int]:
    """How long ago Kite last accepted this token — ``None`` if never proven."""
    at = _validated_at.get(account_id)
    return None if at is None else _now_ms() - at


def set_identity(user_id: str, account_id: str, *, user_name: str = "",
                 kite_user_id: str = "") -> Optional[_Account]:
    """Record who this session belongs to, outside the login handshake — used to
    backfill accounts that connected before the identity was persisted."""
    a = get(user_id, account_id)
    if not a:
        return None
    _refuse_sim(a, "identity_change")
    if kite_user_id:
        _resolved_kite_user_id(a, kite_user_id)
    candidate = replace(a)
    changed = False
    if user_name and user_name != candidate.user_name:
        candidate.user_name, changed = user_name, True
    if kite_user_id and kite_user_id != candidate.kite_user_id:
        candidate.kite_user_id, changed = kite_user_id, True
    if changed:
        candidate.updated_at_ms = _now_ms()
        _persist(candidate)
        return _publish(candidate)
    return a


def forget_validation(account_id: str) -> None:
    """Drop the proof, forcing the next check to ask Kite. For tokens adopted from
    outside the login handshake (e.g. seeded from the environment), where we have
    no evidence Kite ever accepted them."""
    _validated_at.pop(account_id, None)


def get_login_confirmation_id(user_id: str, account_id: str) -> str:
    """The durable interactive receipt; token renewal never updates this value."""
    from app.services import db
    if get(user_id, account_id) is None:
        return ""
    return db.get_config_strict(f"kite_login_receipt:{user_id}:{account_id}", "")


def to_response(a: _Account) -> KiteAccountResponse:
    return KiteAccountResponse(
        id=a.id, user_id=a.user_id, label=a.label, api_key_hint=a.api_key_hint(),
        has_credentials=a.has_credentials, is_paper=a.is_paper, is_active=a.is_active,
        connected=a.connected, has_refresh_token=a.has_refresh_token,
        kite_user_id=a.kite_user_id or None, user_name=a.user_name or None,
        last_login_at_ms=a.last_login_at_ms,
        login_confirmation_id=get_login_confirmation_id(a.user_id, a.id),
        token_expires_at_ms=a.token_expires_at,
        created_at_ms=a.created_at_ms, updated_at_ms=a.updated_at_ms,
    )


def build_client(a: _Account):
    """Construct a fresh KiteClient from a stored account (secrets decrypted
    in-memory). Prefer :func:`acquire_client` on hot paths — a fresh client has an
    empty instrument cache and no connection pool, so building one per request
    re-downloads the ~80k-row instrument dump and re-does the TLS handshake.

    The broker mode is taken from the stored flag and nothing else. Every account
    created by this build is live; a flag of ``True`` can only come from a row an
    older build wrote (see :func:`migrate_legacy_paper_accounts`) or a test double."""
    if is_sim_account(a):
        return _build_sim_client(a)
    if not a.is_paper:
        _assert_live_account_posture()

    from .client import KiteClient
    client = KiteClient(
        api_key=a.api_key, api_secret=a.api_secret, access_token=a.access_token,
        is_paper=a.is_paper,
    )
    client._account_id = str(a.id)
    client._owner_user_id = str(a.user_id)
    client._kite_user_id = str(a.kite_user_id or "")
    client._account_generation = _client_identity(a)
    return client


# ─── The virtual Simulation tenant ────────────────────────────────────────────
SIM_LABEL = "Simulation"


class SimNoLiveSession(RuntimeError):
    """Simulation market data needs the owner's real broker session, and there is none.

    The simulation never invents a price: with no real session its reads fail closed
    (the virtual tenant pauses) rather than trading on made-up quotes."""


def sim_account_for(owner: str) -> Optional[_Account]:
    """The owner's virtual account, if it has been created."""
    return _accounts.get(_sim.sim_account_id(owner))


def ensure_sim_account(owner: str) -> _Account:
    """Create (idempotently) the owner's one virtual account and return it.

    ``sim:<owner>`` / ``SIM-<hash>``, label "Simulation", active, no credentials,
    a synthetic always-valid session (``connected`` is True by construction), a
    synthetic broker id equal to its own id, and ``is_paper`` True so every
    live-only gate reads it as "no real money". Re-running repairs a row that
    drifted (wrong label, inactive) and does nothing when it is already right.
    """
    bootstrap()
    owner = _sim.owner_uid(owner)
    if not owner:
        raise ValueError("owner uid is required")
    uid, account_id = _sim.sim_uid(owner), _sim.sim_account_id(owner)
    existing = _accounts.get(account_id)
    if existing is not None and existing.user_id != uid:
        raise SimAccountProtected("simulation_account_id_collides_with_another_tenant")
    wanted = dict(
        user_id=uid, label=SIM_LABEL, user_name=SIM_LABEL, kite_user_id=account_id,
        api_key="", api_secret_enc="", access_token_enc="", refresh_token_enc="",
        public_token="", is_paper=True, is_active=True,
        last_login_at_ms=None, token_expires_at_ms=None,
    )
    if existing is not None and all(getattr(existing, k) == v for k, v in wanted.items()):
        return existing
    candidate = (replace(existing, **wanted, updated_at_ms=_now_ms()) if existing is not None
                 else _Account(id=account_id, **wanted))
    _persist(candidate)
    return _publish(candidate)


def owner_live_client_provider(owner: str):
    """Awaitable provider of the OWNER's real client, for the simulation's market-data reads.

    ``await provider()`` returns the warm client of the owner's active account, or raises
    :class:`SimNoLiveSession` when there is none (no account, not connected, or a token past
    its window). It only ever resolves a REAL tenant's account: a simulation account has no
    broker to read from, and asking for one is refused rather than looped back to itself.
    """
    owner = _sim.owner_uid(owner)

    async def _provider():
        acct = get_active(owner)
        if acct is None or is_sim_account(acct):
            raise SimNoLiveSession("the owner has no active broker account")
        if not (acct.connected and acct.token_is_live):
            raise SimNoLiveSession("the owner's broker session is not logged in")
        return await acquire_client(acct)

    return _provider


def _build_sim_client(a: _Account):
    """The SimulatedKiteClient of a virtual account. Never a KiteClient, never a credential."""
    try:
        from app.services.simulation.sim_client import get_sim_client
    except ImportError as exc:                       # pragma: no cover - until the ledger exists
        raise RuntimeError("simulation_client_unavailable") from exc
    owner = _sim.owner_uid(a.user_id)
    client = get_sim_client(owner, owner_live_client_provider(owner))
    if getattr(client, "_is_paper", None) is not True:
        raise RuntimeError("simulation_client_must_declare_no_real_money")
    client._account_id = str(a.id)
    client._owner_user_id = str(a.user_id)
    client._kite_user_id = str(a.kite_user_id or "")
    client._account_generation = _client_identity(a)
    return client


# ─── Cached clients (warm instrument dump + connection pool, per account) ──────
# One live KiteClient per account, reused across requests so its InstrumentCache
# (1h TTL) and httpx connection pool stay warm. Identity changes (including paper
# mode) rebuild the client. Compare encrypted fields so the hot path never
# decrypts. This is the fix for instrument search taking minutes
# (every request used to rebuild the client and re-fetch the full dump).
_client_cache: Dict[str, Tuple[str, "object"]] = {}  # id -> (identity, client)


def _client_identity(a: _Account) -> str:
    """Fingerprint execution mode and encrypted credential identity without logging secrets."""
    values = (a.id, a.user_id, a.api_key, a.api_secret_enc, a.access_token_enc,
              str(a.is_paper), a.kite_user_id)
    return hashlib.sha256(repr(values).encode()).hexdigest()


def client_is_current(client, *, user_id: str) -> bool:
    """Verify a retained client still owns the account's current execution identity."""
    account = get(user_id, str(getattr(client, "_account_id", "") or ""))
    return bool(account is not None and
                getattr(client, "_account_generation", "") == _client_identity(account))


def _running_loop_id() -> int:
    """Which event loop is asking. Clients are not portable between loops."""
    import asyncio

    try:
        return id(asyncio.get_running_loop())
    except RuntimeError:
        return 0


async def acquire_client(a: _Account):
    """Return a warm KiteClient for the account, reusing its instrument cache and
    connection pool. Execution mode and every credential/owner change rebuild it.

    A cached client also belongs to the event loop that built it: its HTTP
    session holds that loop's transports. A command-line process that calls
    `asyncio.run` twice gets a second loop, and the cached client then fails
    with "Event loop is closed" — which reads as "the broker is unreachable"
    and, for a flatness check, as "the account might be flat". So the loop is
    part of the cache identity."""
    cached = _client_cache.get(a.id)
    identity = (_client_identity(a), _running_loop_id())
    if cached is not None and cached[0] == identity:
        return cached[1]
    if cached is not None:                      # credentials rotated — drop the stale client
        try:
            await cached[1].close()
        except Exception as _exc:# noqa: BLE001
            log.debug("suppressed: %s", _exc)
    client = build_client(a)
    _client_cache[a.id] = (identity, client)
    return client


async def release_client(account_id: str) -> None:
    """Drop and close a cached client (account deleted / switched / logged out)."""
    cached = _client_cache.pop(account_id, None)
    if cached is not None:
        try:
            await cached[1].close()
        except Exception as _exc:# noqa: BLE001
            log.debug("suppressed: %s", _exc)


# ─── Legacy simulated-account conversion ──────────────────────────────────────
#: Retained for compatibility with existing deployments. The pre-Kite position
#: table no longer blocks conversion, so this flag has no effect.
ACK_LEGACY_STORE_ENV = "STERLING_ACK_LEGACY_POSITIONS"

_background_tasks: set = set()


@dataclass(frozen=True)
class LegacyAccountMigration:
    """Outcome for one stored account that was still flagged as simulated."""
    account_id: str
    user_id: str
    outcome: str                      # "converted" | "blocked"
    reasons: Tuple[str, ...] = ()


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _legacy_account_blockers(a: _Account, *, acknowledge_store: bool) -> List[str]:
    """Everything that makes converting this account unsafe. Empty means safe.

    Converting only relabels the account; it cannot make local state that was
    written under a simulated broker true. So it is refused while any of that
    state is still live: unresolved order-journal intents, a non-flat or
    unreconciled execution ledger, or open positions in any strategy store owned
    by this account (or by nobody, which cannot be ruled out). The pre-Kite
    ``positions`` table is not consulted: nothing in the product writes it, and it
    has no account column, so its rows can never be broker exposure. Anything that
    cannot be read counts as a blocker -
    "could not check" is never "nothing there".
    """
    from app.services import db

    reasons: List[str] = []

    try:
        from app.services.kite_engine import order_journal

        marks = ",".join("?" for _ in order_journal.UNRESOLVED)
        with db._conn() as c:
            n_intents = c.execute(
                f"SELECT COUNT(*) FROM kite_order_intents WHERE account_id=? "
                f"AND (state IN ({marks}) OR reconciliation_required=1)",
                (a.id, *sorted(order_journal.UNRESOLVED)),
            ).fetchone()[0]
            inventory = c.execute(
                "SELECT symbol FROM kite_inventory WHERE account_id=? "
                "AND (net_quantity<>0 OR reconciliation_required<>0)",
                (a.id,),
            ).fetchall()
        if n_intents:
            reasons.append(f"{n_intents} unresolved order intent(s)")
        if inventory:
            names = ", ".join(sorted(str(r["symbol"]) for r in inventory)[:5])
            reasons.append(f"execution ledger not flat or not reconciled: {names}")
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"order journal / ledger unreadable: {exc}")

    try:
        from app.services import (
            adaptive_edge_positions,
            gamma_move_positions,
            intraday_positions,
            snapback_live_positions,
            price_rules_store,
            apex_execution_store,
        )
        from app.services.kite_engine import positions as kite_positions

        stores = (
            ("kite", kite_positions.open_positions),
            ("intraday", intraday_positions.open_positions),
            ("adaptive_edge", adaptive_edge_positions.open_positions),
            ("gamma_move", gamma_move_positions.open_positions),
            ("snapback", snapback_live_positions.open_positions),
            ("price_rules", price_rules_store.open_positions),
            ("apex", apex_execution_store.open_positions),
        )
        for name, open_positions in stores:
            for position in open_positions(a.user_id):
                owner = str(getattr(position, "account_id", "") or "").strip()
                if owner and owner != a.id:
                    continue
                label = (
                    getattr(position, "symbol", None)
                    or getattr(getattr(position, "contract", None), "tradingsymbol", None)
                    or getattr(getattr(position, "instrument", None), "tradingsymbol", None)
                    or "open position"
                )
                reasons.append(
                    f"{name}: {label} ({'owned by this account' if owner else 'owner unknown'})"
                )
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"position stores unreadable: {exc}")

    return reasons


def _write_audit(c, account_id: str, user_id: str, event: str, detail: Dict[str, Any]) -> None:
    c.execute(
        "INSERT INTO kite_account_audit (ts_ms, account_id, user_id, event, detail_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (_now_ms(), account_id, user_id, event,
         json.dumps(detail, sort_keys=True, separators=(",", ":"), default=str)),
    )


def _convert_legacy_row(a: _Account, detail: Dict[str, Any]) -> Optional[_Account]:
    """Flip one stored row to live and write its audit row in ONE transaction.

    Returns the published account, or ``None`` when another process converted it
    first (the row is no longer simulated), which makes the whole migration safe
    to run twice or from two workers.
    """
    from app.services import db

    if is_sim_account(a):
        return None              # the virtual account is never converted to a live one

    now = _now_ms()
    with db._conn() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT is_paper FROM kite_accounts WHERE id=?", (a.id,)
        ).fetchone()
        if row is None or not row["is_paper"]:
            c.execute("ROLLBACK")
            return None
        c.execute(
            "UPDATE kite_accounts SET is_paper=0, access_token_enc='', "
            "refresh_token_enc='', public_token='', kite_user_id='', user_name='', "
            "last_login_at_ms=NULL, token_expires_at_ms=NULL, updated_at_ms=? "
            "WHERE id=?",
            (now, a.id),
        )
        _write_audit(c, a.id, a.user_id, "legacy_account_converted_to_live", detail)
        c.execute("COMMIT")

    candidate = replace(
        a, is_paper=False, access_token_enc="", refresh_token_enc="",
        public_token="", kite_user_id="", user_name="",
        last_login_at_ms=None, token_expires_at_ms=None, updated_at_ms=now,
    )
    _validated_at.pop(a.id, None)
    return _publish(candidate)


def _record_blocked(a: _Account, reasons: List[str]) -> None:
    """Audit a refusal, once per distinct reason set (not once per boot)."""
    from app.services import db

    detail = {"reasons": reasons}
    try:
        with db._conn() as c:
            last = c.execute(
                "SELECT event, detail_json FROM kite_account_audit "
                "WHERE account_id=? ORDER BY id DESC LIMIT 1", (a.id,),
            ).fetchone()
            same = (
                last is not None
                and last["event"] == "legacy_account_conversion_refused"
                and json.loads(last["detail_json"] or "{}") == detail
            )
            if not same:
                _write_audit(c, a.id, a.user_id, "legacy_account_conversion_refused", detail)
    except Exception as exc:  # noqa: BLE001
        log.error("could not audit refused conversion of %s: %s", a.id, exc)


def _alert_conversion_blocked(a: _Account, reasons: List[str]) -> None:
    """Tell the operator, through the shared alert format, that this account is
    still not live. Logged always; sent to Telegram when a loop is running."""
    from app.core.operator_alerts import OperatorAlert, Severity, render_alert

    alert = OperatorAlert(
        code="legacy_account_not_live",
        severity=Severity.CRITICAL,
        what_happened=(
            f"Kite account {a.id} ({a.label}) is still a legacy non-live account and "
            "could not be converted to a live account: " + "; ".join(reasons)
        ),
        trading_blocked=True,
        affected=(a.id,),
        next_action=(
            "No real order can be placed through this account. Resolve the listed "
            "items (flatten or close them) and restart Sterling so the conversion "
            "runs. A second account cannot log in as the same Zerodha user until "
            "this one is converted or deleted."
        ),
    )
    text = render_alert(alert)
    log.error("legacy account conversion blocked:\n%s", text)
    # A tenant's failed conversion must never disclose the owner's broker ID
    # to the administrator's private Telegram chat. Persist it in the existing
    # tenant-scoped lifecycle outbox; the alert worker owns private delivery.
    from app.services.notifications import telegram_lifecycle
    import hashlib
    fingerprint = hashlib.sha256('|'.join(reasons).encode()).hexdigest()[:16]
    telegram_lifecycle.enqueue_best_effort(
        a.user_id,
        dedupe_key=f'legacy-account-conversion:{a.id}:{fingerprint}',
        strategy='Kite account migration',
        event_type='LEGACY ACCOUNT CONVERSION BLOCKED',
        title=str(a.label or a.id),
        detail=text,
        severity='CRITICAL',
    )


def migrate_legacy_paper_accounts(
    *, acknowledge_legacy_store: Optional[bool] = None,
) -> List[LegacyAccountMigration]:
    """Convert accounts that an older build stored as simulated into live accounts.

    Sterling has no simulated mode any more, but a database written by an older
    build can still carry ``is_paper=1`` rows. Left alone they would keep building
    a simulated broker client under a live-looking app, so boot converts them -
    explicitly, idempotently and with an audit row - and only when that is safe
    (see :func:`_legacy_account_blockers`).

    A converted account keeps its id, label, activation and API credentials, so
    anything that references the id survives. It loses every session artefact and
    its broker-identity binding: the next real Kite login re-binds the account to
    whoever actually logs in (a live account must carry a ``kite_user_id``, and an
    unbound one can never trade). An account that is not safe to convert is left
    exactly as it is, an error is logged and an operator alert is raised.

    Safe to call repeatedly: once converted, an account is no longer a candidate.
    """
    bootstrap()
    ack = _env_truthy(ACK_LEGACY_STORE_ENV) if acknowledge_legacy_store is None \
        else bool(acknowledge_legacy_store)

    if any(a.is_paper for a in _accounts.values()):
        # Conversion creates real broker authority from a legacy simulated row.
        # Prove the live posture before changing the first byte of identity.
        _assert_live_account_posture()

    results: List[LegacyAccountMigration] = []
    for a in sorted((x for x in list(_accounts.values()) if x.is_paper and not is_sim_account(x)),
                    key=lambda x: x.id):
        reasons = _legacy_account_blockers(a, acknowledge_store=ack)
        if reasons:
            _record_blocked(a, reasons)
            _alert_conversion_blocked(a, reasons)
            results.append(LegacyAccountMigration(a.id, a.user_id, "blocked", tuple(reasons)))
            continue

        detail = {
            "from": "paper",
            "to": "live",
            "had_access_token": bool(a.access_token_enc),
            "had_refresh_token": bool(a.refresh_token_enc),
            "previous_kite_user_id": a.kite_user_id,
            "acknowledged_legacy_store": ack,
            "note": "sessions and broker identity cleared; next Kite login re-binds",
        }
        try:
            converted = _convert_legacy_row(a, detail)
        except Exception as exc:  # noqa: BLE001
            log.error("legacy conversion of %s failed: %s", a.id, exc)
            _alert_conversion_blocked(a, [f"database error during conversion: {exc}"])
            results.append(LegacyAccountMigration(a.id, a.user_id, "blocked", (str(exc),)))
            continue
        if converted is None:
            continue                                # converted elsewhere; nothing to do
        log.warning(
            "Kite account %s (%s) converted to LIVE; sessions and broker identity "
            "cleared - log in to Kite to bind it", a.id, a.label,
        )
        results.append(LegacyAccountMigration(a.id, a.user_id, "converted"))
    return results


def clear() -> None:
    """Test hook — wipe in-memory state into a 'loaded & empty' state.

    Sets ``_loaded=True`` so a subsequent app-startup ``bootstrap()`` is a no-op and
    never reloads stale rows from a shared test DB (kite has no default account to
    seed, so there is nothing to bootstrap in tests). Keeps the suite deterministic
    regardless of whether another test has flipped ``db._available`` on."""
    global _loaded
    _accounts.clear()
    _validated_at.clear()
    _loaded = True
    from app.services import db
    if not db.is_disposable_path(db._DB_PATH):
        # Never wipe a real store: this hook once deleted the live Kite account.
        log.error("kite_accounts.clear() refused for non-test database %s", db._DB_PATH)
        return
    if getattr(db, "_available", False):
        try:
            with db._conn() as c:
                c.execute("DELETE FROM kite_accounts")
                c.execute("DELETE FROM kite_account_audit")
        except Exception as _exc:  # noqa: BLE001
            log.debug("suppressed: %s", _exc)



def reassign(account_id: str, *, actor_id: str, source_user_id: str, target_user_id: str,
             expected_updated_at_ms: int) -> _Account:
    """Transfer a verified-detachable profile, never its authenticated session.

    Caller holds both tenant execution locks and proves safe broker state first.
    Journals and historical execution ownership are deliberately never rewritten.
    """
    from app.services import db
    from app.services.auth.access_requests import _admin
    from app.services.auth.account_policy import PolicyConflict, audit
    a=get(source_user_id,account_id)
    if not a or a.updated_at_ms != expected_updated_at_ms:
        raise PolicyConflict('Broker assignment changed; reload connections.')
    _refuse_sim(a,'assignment')
    if source_user_id==target_user_id or _sim.is_sim_uid(target_user_id):
        raise ValueError('Choose another active Sterling user.')
    now=max(_now_ms(),expected_updated_at_ms+1)
    candidate=replace(a,user_id=target_user_id,is_active=False,access_token_enc='',refresh_token_enc='',
                      public_token='',token_expires_at_ms=None,last_login_at_ms=None,updated_at_ms=now)
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE');_admin(c,actor_id)
            if not c.execute("SELECT 1 FROM users WHERE id=? AND is_active=1 AND role='user'",(target_user_id,)).fetchone():
                raise ValueError('Choose an active regular Sterling user; administrator is not a broker-account owner.')
            _refuse_pending_intents(c,source_user_id,account_id)
            changed=c.execute('''UPDATE kite_accounts SET user_id=?,is_active=0,access_token_enc='',
                refresh_token_enc='',public_token='',token_expires_at_ms=NULL,last_login_at_ms=NULL,updated_at_ms=?
                WHERE id=? AND user_id=? AND updated_at_ms=?''',
                (target_user_id,now,account_id,source_user_id,expected_updated_at_ms))
            if changed.rowcount!=1: raise PolicyConflict('Broker assignment changed; reload connections.')
            # A prior Sterling user's saved broker password must not be cloned
            # into the receiving tenant during reassignment. Fresh broker
            # authentication and the user's own permission are mandatory.
            old_key=f'kite_login_credentials:{source_user_id}:{account_id}'
            new_key=f'kite_login_credentials:{target_user_id}:{account_id}'
            c.execute('DELETE FROM system_config WHERE key IN (?,?)',(old_key,new_key))
            audit(c,actor_id,target_user_id,'broker.assigned',
                  {'broker_id':account_id,'user_id':source_user_id},
                  {'broker_id':account_id,'user_id':target_user_id,
                   'session_cleared':True,'saved_login_cleared':True},now)
    except (PermissionError,ValueError,PolicyConflict): raise
    except Exception as exc: raise RuntimeError('Broker assignment could not be saved; ownership unchanged.') from exc
    _validated_at.pop(account_id,None)
    return _publish(candidate)
