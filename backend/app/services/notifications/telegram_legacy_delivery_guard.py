"""Durable multi-process recipient barrier for legacy Telegram messages.

Every legacy outbound network send must acquire a per-tenant durable lease in
SQLite *before* contacting Telegram. The cutover transaction checks this same
ledger while holding BEGIN IMMEDIATE. This prevents the stale-target race:

  worker: read old target -> reserve in DB -> network send -> release in DB
  admin:  read grant + require zero in-flight reservations -> activate route

If a worker crashes, the lease intentionally survives. There is no expiry,
automatic cleanup, or force-bypass: an operator must establish that no old
worker can still send before independent recovery. Trading must not depend on
Telegram notification success.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager

from app.services import db

log = logging.getLogger(__name__)


def reserve(user_id: str) -> str | None:
    """Atomic authorization against the current route. None means cutover.

    Unknown or inaccessible state raises; it must never select the old bot.
    """
    from app.services.auth import telegram_user_policy as policy
    from app.services.simulation import identity as sim_identity
    user_id = sim_identity.owner_uid(user_id)
    token = uuid.uuid4().hex
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        state = policy._alert_route(c, user_id)
        if state is not None and state['mode'] != 'legacy':
            return None
        c.execute('''INSERT INTO telegram_alert_legacy_leases(user_id,lease_id,created_ms)
                     VALUES(?,?,?)''', (user_id,token,policy._now()))
    return token


def release(user_id: str, lease_id: str) -> None:
    """Delete only our exact reservation after the network operation settles."""
    from app.services.simulation import identity as sim_identity
    user_id = sim_identity.owner_uid(user_id)
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        removed = c.execute('''DELETE FROM telegram_alert_legacy_leases
            WHERE user_id=? AND lease_id=?''',(user_id, lease_id))
        if removed.rowcount != 1:
            raise RuntimeError('Telegram legacy lease missing: cutover recovery needs review')


def active_count(user_id: str) -> int:
    """Read-only operational evidence; never automatically clear a crash lease."""
    from app.services.simulation import identity as sim_identity
    user_id = sim_identity.owner_uid(user_id)
    with db._conn() as c:
        return int(c.execute('''SELECT COUNT(*) FROM telegram_alert_legacy_leases
            WHERE user_id=?''',(user_id,)).fetchone()[0])


@asynccontextmanager
async def legacy_send(user_id: str):
    """Guard the entire outbound request; False refuses a stale legacy route.

    A cancellation before release does not allow cutover ahead of the SQLite
    cleanup; the background release finishes or the durable row stays blocked.
    """
    lease_id = await asyncio.to_thread(reserve, user_id)
    if lease_id is None:
        yield False
        return
    try:
        yield True
    finally:
        # Shield the actual thread operation from cancellation of the caller.
        # If SQLite is down the row remains, blocking migration as designed.
        try:
            await asyncio.shield(asyncio.to_thread(release,user_id,lease_id))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.error('Telegram legacy lease cleanup failed; cutover remains blocked')
            raise
