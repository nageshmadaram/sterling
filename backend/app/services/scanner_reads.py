"""Opt-in scanner reads. No stored responses, order methods or provider fallback."""
import asyncio
from collections import Counter
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
import time

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass
class _Read:
    task: asyncio.Task | None = None
    users: int = 0
    shared: bool = False


class ScannerReads:
    """Owned by one account client. Each waiter retains its own timeout."""

    def __init__(self):
        self.pending = {}
        self.counts = Counter()
        self.next_report = time.monotonic() + 60

    def _report(self):
        now = time.monotonic()
        if now < self.next_report:
            return
        self.next_report = now + 60
        # Cumulative since session creation. No identities, symbols or payloads.
        log.info("Scanner reads since client creation %s", {
            kind: {metric: self.counts[kind, metric] for metric in
                   ("requested", "joined", "dispatched", "failed")}
            for kind in ("master", "quotes", "history")
        })

    async def run(self, key, operation):
        kind = key[0]
        self.counts[kind, "requested"] += 1
        slot = self.pending.get(key)
        if slot is None:
            slot = _Read()

            async def dispatch():
                # A subsequent timed sample must not join a quote already sent.
                if kind != "master":
                    self.pending.pop(key, None)
                self.counts[kind, "dispatched"] += 1
                try:
                    return await operation()
                except Exception:
                    self.counts[kind, "failed"] += 1
                    raise
                finally:
                    if self.pending.get(key) is slot:
                        del self.pending[key]

            self.pending[key] = slot
            slot.task = asyncio.create_task(dispatch())
        else:
            slot.shared = True
            self.counts[kind, "joined"] += 1
        slot.users += 1
        try:
            value = await asyncio.shield(slot.task)
            if not slot.shared:
                return value
            # Parsed master rows are flat. Avoid blocking the loop on large copies.
            if kind == "master":
                return await asyncio.to_thread(lambda: [row.copy() for row in value])
            return deepcopy(value)
        finally:
            slot.users -= 1
            if not slot.users and not slot.task.done():
                if self.pending.get(key) is slot:
                    del self.pending[key]
                slot.task.cancel()
            self._report()


async def _read(client, key, operation):
    pool = getattr(client, "_scanner_reads", None)
    if not isinstance(pool, ScannerReads):
        return await operation()
    # Only real account-bound Kite clients opt in. Preserve rate-limit priority.
    from app.services.exchanges.kite.client import BACKGROUND_CALLS
    def binding():
        return tuple(getattr(client, attr, None) for attr in
                     ("_owner_user_id", "_account_id", "_account_generation"))

    identity = binding()
    if not all(identity):
        return await operation()
    session = client.access_token

    def verify():
        if identity != binding() or session != client.access_token or pool is not client._scanner_reads:
            raise RuntimeError("Scanner session changed during read")

    async def guarded():
        verify()
        return await operation()

    result = await pool.run((*key, identity, BACKGROUND_CALLS.get(), asyncio.get_running_loop()), guarded)
    verify()
    return result


# Only share the raw Kite history leg, after the caller's provider preference
# is resolved. Candle caches, fallback policy and normalization stay local.
candle_client = ContextVar("scanner_candle_client", default=None)


async def candles(client, instrument, resolution, limit):
    token = candle_client.set(client)
    try:
        return await client.get_candles(instrument, resolution, limit)
    finally:
        candle_client.reset(token)


async def master(client, venue, fetch):
    return await _read(client, ("master", venue), fetch)


async def quotes(client, keys):
    batch = tuple(keys)
    return await _read(client, ("quotes", batch), lambda: client.get_quote(list(batch)))


async def history(client, token, interval, start, end, *flags):
    return await _read(client, ("history", token, interval, start, end, *(flags or (False, False))),
                       lambda: client.get_historical(token, interval, start, end, *flags))


class QuoteBatches:
    """Per-scan pacing across consecutive batches, including separate spot reads."""

    def __init__(self, size, gap_seconds):
        if size < 1 or gap_seconds < 0:
            raise ValueError("Invalid scanner batch limits")
        self.size = size
        self.gap = gap_seconds
        self.next_read = 0.0

    async def collect(self, keys, read):
        result = {}
        for start in range(0, len(keys), self.size):
            delay = self.next_read - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self.next_read = time.monotonic() + self.gap
            result.update(await read(keys[start:start + self.size]))
        return result
