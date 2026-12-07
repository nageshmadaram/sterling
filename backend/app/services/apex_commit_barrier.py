"""Opt-in scanner persistence barrier; only committed engine snapshots are public."""
import asyncio
from contextlib import closing
from datetime import date
import json
from pathlib import Path

from . import apex_signal_history as history
from .apex_atomic_batch import (
    AtomicSignalBatchWriter, Operation, MAX_SCANNER_OPERATIONS, MAX_SCANNER_PAYLOAD_BYTES,
)


class SignalCommitBarrier:
    """Stage immutable scoped operations on the event loop.

    The returned emission ID is tentative, only for engine-local bookkeeping.
    The caller must hide engine snapshots while dirty and after any failure.
    No background publication or retry. Each flush commits one bounded atomic
    transaction on a worker-owned SQLite connection, then closes that connection.
    """
    def __init__(self, path, day: date):
        self.path = Path(path)
        self.day = day
        self._pending = []
        self._bytes = 0
        self._inflight = False
        self.failed = False

    @property
    def publishable(self):
        return not (self.failed or self._pending or self._inflight)

    @property
    def pending_count(self):
        return len(self._pending)

    def abort(self):
        self.failed = True
        self._pending.clear()
        self._bytes = 0

    def _stage(self, scope, kind, row, identity=None):
        if self.failed or self._inflight:
            self.abort()
            raise OSError("APEX batch barrier unavailable")
        try:
            raw = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
            size = len(raw.encode("utf-8"))
            if (len(self._pending) >= MAX_SCANNER_OPERATIONS
                    or self._bytes + size > MAX_SCANNER_PAYLOAD_BYTES):
                raise ValueError("APEX batch staging capacity exceeded")
            payload = json.loads(raw)
            if kind == "emission":
                identity, _ = history._emission_identity(payload)
            else:
                history._validate_progress(scope, identity, payload)
            self._pending.append(Operation(scope, self.day, kind, payload,
                                           identity if kind == "progress" else None))
            self._bytes += size
            return identity
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            self.abort()
            raise OSError("APEX batch staging failed") from exc

    def record(self, scope, row):
        return self._stage(scope, "emission", row)

    def progress(self, scope, identity, row):
        self._stage(scope, "progress", row, identity)

    def _commit(self, operations):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(AtomicSignalBatchWriter(
            self.path, max_operations=MAX_SCANNER_OPERATIONS,
            max_payload_bytes=MAX_SCANNER_PAYLOAD_BYTES
        )) as writer:
            return writer.commit(operations)

    async def flush(self):
        if self.failed or self._inflight:
            raise OSError("APEX batch barrier unavailable")
        if not self._pending:
            return 0
        operations = tuple(self._pending)
        self._inflight = True
        task = asyncio.create_task(asyncio.to_thread(self._commit, operations))
        try:
            await asyncio.shield(task)
            if self.failed:
                raise OSError("APEX batch invalidated during commit")
            self._pending.clear()
            self._bytes = 0
            return len(operations)
        except asyncio.CancelledError:
            # SQLite may commit after cancellation. Never publish speculative
            # engine state or retry. The worker owns its connection lifetime.
            self.abort()
            try:
                await asyncio.shield(task)
            except Exception:
                pass
            raise
        except Exception as exc:
            self.abort()
            raise OSError("APEX atomic ledger commit failed") from exc
        finally:
            self._inflight = False
