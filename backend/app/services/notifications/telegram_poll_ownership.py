"""Fenced ownership for Telegram getUpdates on the canonical SQLite database.

No secrets, raw bot tokens or Telegram chat IDs are persisted. This uses
short-lived fenced DB leases, not a broker execution lock. In a shared-backend
process each bot needs its own owner; another host using the same database can
only become owner after expiry. An expired owner cannot dispatch updates when
it resumes. Credential rotation forces the current runner to stop and release.

Important: a lease is NOT a proof that historical workers on other database
paths, webhooks or old binaries have stopped. Real deployment must check them.
"""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import logging
import sqlite3
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Awaitable

from app.services import db

log = logging.getLogger(__name__)
LEASE_MS = 90_000
RENEW_INTERVAL_S = 5
RETRY_INTERVAL_S = 8
# Authenticated runner context; only the current fenced poller may dispatch.
_current_owner: contextvars.ContextVar[tuple[str,str,int]|None] = contextvars.ContextVar(
    'sterling_telegram_poll_owner', default=None)


class PollOwnershipLost(RuntimeError):
    pass


@dataclass(frozen=True)
class Claim:
    fingerprint: str
    owner: str
    epoch: int


def _now() -> int:
    return int(time.time() * 1000)


def _fingerprint(token: str) -> str:
    if not token:
        raise ValueError('Telegram bot token unavailable.')
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def claim(token: str, owner: str) -> Claim | None:
    """A single canonical SQLite BEGIN IMMEDIATE chooses the current poller."""
    fingerprint = _fingerprint(token)
    now = _now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('''SELECT owner_id,epoch,expires_ms FROM telegram_poll_owners
                           WHERE bot_fingerprint=?''',(fingerprint,)).fetchone()
        if row and int(row['expires_ms']) > now:
            return None
        epoch=int(row['epoch'])+1 if row else 1
        c.execute('''INSERT INTO telegram_poll_owners
            (bot_fingerprint,owner_id,epoch,expires_ms,updated_ms)
            VALUES(?,?,?,?,?) ON CONFLICT(bot_fingerprint) DO UPDATE SET
            owner_id=excluded.owner_id,epoch=excluded.epoch,
            expires_ms=excluded.expires_ms,updated_ms=excluded.updated_ms''',
            (fingerprint,owner,epoch,now+LEASE_MS,now))
    return Claim(fingerprint,owner,epoch)


def renew(lease: Claim) -> bool:
    now=_now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        updated=c.execute('''UPDATE telegram_poll_owners SET expires_ms=?,updated_ms=?
            WHERE bot_fingerprint=? AND owner_id=? AND epoch=? AND expires_ms>?''',
            (now+LEASE_MS,now,lease.fingerprint,lease.owner,lease.epoch,now))
        return updated.rowcount==1


def is_owner(lease: Claim) -> bool:
    now=_now()
    with db._conn() as c:
        row=c.execute('''SELECT 1 FROM telegram_poll_owners WHERE
            bot_fingerprint=? AND owner_id=? AND epoch=? AND expires_ms>?''',
            (lease.fingerprint,lease.owner,lease.epoch,now)).fetchone()
    return row is not None


def release(lease: Claim) -> None:
    """Fenced release; a stale owner cannot revoke the replacement."""
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('''UPDATE telegram_poll_owners SET expires_ms=0,updated_ms=?
            WHERE bot_fingerprint=? AND owner_id=? AND epoch=?''',
            (_now(),lease.fingerprint,lease.owner,lease.epoch))


def status(token: str) -> dict:
    """Read-only nonsecret evidence for diagnostics (never a production approval)."""
    fingerprint=_fingerprint(token)
    with db._conn() as c:
        row=c.execute('''SELECT epoch,expires_ms FROM telegram_poll_owners
                         WHERE bot_fingerprint=?''',(fingerprint,)).fetchone()
    return {'claimed':bool(row and int(row['expires_ms'])>_now()),
            'epoch':int(row['epoch']) if row else 0,
            'fingerprint_last8':fingerprint[-8:]}


def read_offset(lease: Claim) -> int | None:
    """Read the durable cursor only for an active fenced worker."""
    now=_now()
    with db._conn() as c:
        row=c.execute('''SELECT p.next_offset FROM telegram_poll_offsets p
            JOIN telegram_poll_owners o ON o.bot_fingerprint=p.bot_fingerprint
            WHERE o.bot_fingerprint=? AND o.owner_id=? AND o.epoch=?
              AND o.expires_ms>?''',
            (lease.fingerprint,lease.owner,lease.epoch,now)).fetchone()
        if row is not None:
            return int(row['next_offset'])
        if not c.execute('''SELECT 1 FROM telegram_poll_owners
            WHERE bot_fingerprint=? AND owner_id=? AND epoch=? AND expires_ms>?''',
            (lease.fingerprint,lease.owner,lease.epoch,now)).fetchone():
            raise PollOwnershipLost('Cannot read Telegram cursor after ownership loss.')
    return None  # first use of a new token: discard stale provider backlog


def checkpoint(lease: Claim, next_offset: int) -> None:
    """Advance the cursor only on current fenced ownership."""
    if type(next_offset) is not int or next_offset < 0:
        raise ValueError('Invalid Telegram polling offset.')
    now=_now()
    with db._conn() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('''SELECT 1 FROM telegram_poll_owners WHERE
            bot_fingerprint=? AND owner_id=? AND epoch=? AND expires_ms>?''',
            (lease.fingerprint,lease.owner,lease.epoch,now)).fetchone():
            raise PollOwnershipLost('Cannot checkpoint after Telegram owner changed.')
        c.execute('''INSERT INTO telegram_poll_offsets(bot_fingerprint,next_offset,updated_ms)
            VALUES(?,?,?) ON CONFLICT(bot_fingerprint) DO UPDATE SET
            next_offset=MAX(telegram_poll_offsets.next_offset,excluded.next_offset),
            updated_ms=excluded.updated_ms''',
            (lease.fingerprint,next_offset,now))


async def current_offset() -> int | None:
    """User-bot startup loads its persisted update checkpoint."""
    raw=_current_owner.get()
    if raw is None:
        if db.under_test():
            return 0
        raise PollOwnershipLost('Telegram offset read without fenced runner.')
    await require_current()
    return await asyncio.to_thread(read_offset,Claim(*raw))


async def save_offset(next_offset: int) -> None:
    """Commit each Telegram update's next offset before requesting more."""
    raw=_current_owner.get()
    if raw is None:
        if db.under_test():
            return
        raise PollOwnershipLost('Telegram offset checkpoint without fenced runner.')
    await require_current()
    try:
        await asyncio.to_thread(checkpoint,Claim(*raw),next_offset)
    except Exception as exc:
        raise PollOwnershipLost('Telegram offset could not be safely checkpointed.') from exc


async def require_current() -> None:
    """Check the exact fenced claim before update processing or an API poll.

    Direct unit tests may invoke legacy poll_loop without a supervisor. A real
    runtime MUST use run_owned and cannot bypass this check accidentally.
    """
    raw=_current_owner.get()
    if raw is None:
        if db.under_test():
            return
        raise PollOwnershipLost('Telegram poller was launched without ownership supervision.')
    lease=Claim(*raw)
    try:
        valid=await asyncio.to_thread(is_owner,lease)
    except Exception as exc:
        raise PollOwnershipLost('Telegram polling ownership storage unavailable.') from exc
    if not valid:
        raise PollOwnershipLost('Telegram poll owner was superseded or expired.')


async def run_owned(name: str, token_provider: Callable[[],str],
                    runner: Callable[[],Awaitable[None]],
                    *, on_state: Callable[[str],None]|None=None) -> None:
    """Run a bot's existing long poller only while owning its token fingerprint.

    The owner loop renews every 5 s, cancels the poll immediately on ownership
    loss or token rotation, and never invokes Telegram itself. A failed claim
    becomes STANDBY, not a second getUpdates client. No broker workers change.
    """
    def state(value: str) -> None:
        if on_state:
            on_state(value)
    while True:
        try:
            token=str(token_provider() or '').strip()
        except Exception:
            state('configuration_error')
            await asyncio.sleep(RETRY_INTERVAL_S)
            continue
        if not token:
            state('waiting_configuration')
            await asyncio.sleep(RETRY_INTERVAL_S)
            continue
        owner=uuid.uuid4().hex
        try:
            lease=await asyncio.to_thread(claim, token, owner)
        except (sqlite3.Error, RuntimeError):
            state('ownership_unavailable')
            await asyncio.sleep(RETRY_INTERVAL_S)
            continue
        if lease is None:
            state('standby_other_owner')
            await asyncio.sleep(RETRY_INTERVAL_S)
            continue
        state('poll_owner')

        async def protected_runner():
            context=_current_owner.set((lease.fingerprint,lease.owner,lease.epoch))
            try:
                await runner()
            finally:
                _current_owner.reset(context)

        child=asyncio.create_task(protected_runner(),name=f'telegram-{name}-poll-owner')
        try:
            while True:
                done,_=await asyncio.wait({child},timeout=RENEW_INTERVAL_S)
                if done:
                    # Propagate the worker failure to the outer supervisor, so
                    # its bounded restart rule remains the single authority.
                    await child
                    raise RuntimeError('Telegram polling task returned unexpectedly.')
                if str(token_provider() or '').strip()!=token:
                    state('token_rotated')
                    break
                try:
                    still_owner=await asyncio.to_thread(renew,lease)
                except Exception:
                    still_owner=False
                if not still_owner:
                    state('lost_ownership')
                    break
        finally:
            child.cancel()
            await asyncio.gather(child,return_exceptions=True)
            try:
                await asyncio.shield(asyncio.to_thread(release,lease))
            except Exception:
                # If release fails, another owner cannot enter until expiry;
                # no unsafe force-delete or lock bypass is attempted.
                log.warning('Telegram %s polling owner release incomplete (%s)',name,'storage_unavailable')
        await asyncio.sleep(RETRY_INTERVAL_S)
