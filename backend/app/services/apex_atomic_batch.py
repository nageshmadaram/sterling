"""Research candidate: bounded atomic APEX ledger batches.

No scanner integration, background acknowledgement, broker or order access.
A caller must not publish speculative engine state before commit succeeds.
Use one writer on its creating thread. Existing per-row writer remains unchanged.
"""
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import json
import sqlite3

from . import apex_signal_history as history

MAX_OPERATIONS = 64
MAX_PAYLOAD_BYTES = 512 * 1024
MAX_SCANNER_OPERATIONS = 1024
MAX_SCANNER_PAYLOAD_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class Operation:
    scope: str
    day: date
    kind: str
    payload: dict
    signal_id: str | None = None


class AtomicSignalBatchWriter:
    def __init__(self, path, *, max_operations=MAX_OPERATIONS,
                 max_payload_bytes=MAX_PAYLOAD_BYTES):
        if (type(max_operations) is not int or not 1 <= max_operations <= MAX_SCANNER_OPERATIONS
                or type(max_payload_bytes) is not int or not 1 <= max_payload_bytes <= MAX_SCANNER_PAYLOAD_BYTES):
            raise ValueError("invalid transaction bounds")
        self.max_operations = max_operations
        self.max_payload_bytes = max_payload_bytes
        path = Path(path)
        if path.is_symlink():
            raise ValueError("symlink ledger refused")
        self.db = sqlite3.connect(path, timeout=2)
        try:
            if self.db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() != "wal":
                raise sqlite3.OperationalError("Apex WAL unavailable")
            self.db.execute("PRAGMA synchronous=FULL")
            with self.db:
                history._ensure_schema(self.db)
        except BaseException:
            self.db.close()
            raise

    def commit(self, operations):
        """Return ordered IDs only after the entire transaction is durable."""
        if not isinstance(operations, (list, tuple)) or not 1 <= len(operations) <= self.max_operations:
            raise ValueError("invalid bounded batch size")
        prepared = []
        total_bytes = 0
        for op in operations:
            if (not isinstance(op, Operation) or not isinstance(op.scope, str)
                    or not op.scope or len(op.scope) > 128 or type(op.day) is not date
                    or not isinstance(op.payload, dict)):
                raise ValueError("invalid batch operation")
            raw = json.dumps(op.payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
            total_bytes += len(raw.encode("utf-8"))
            if total_bytes > self.max_payload_bytes:
                raise ValueError("batch payload limit")
            payload = json.loads(raw)
            if op.kind == "emission":
                if op.signal_id is not None or type(payload.get("timestamp_ms")) is not int:
                    raise ValueError("invalid emission operation")
                identity, _ = history._emission_identity(payload)
            elif op.kind == "progress":
                identity = op.signal_id
                if not isinstance(identity, str) or not identity:
                    raise ValueError("missing progress identity")
                history._validate_progress(op.scope, identity, payload)
            else:
                raise ValueError("unknown operation")
            prepared.append((op.scope, op.day, op.kind, identity, payload))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for scope, day, kind, identity, payload in prepared:
                if kind == "emission":
                    actual = history._insert_emission(self.db, scope, day, payload)
                    if actual != identity:
                        raise ValueError("emission identity mismatch")
                else:
                    raw = history._validate_progress(scope, identity, payload)
                    history._update_progress(self.db, scope, day, identity, payload, raw)
        return tuple(op[3] for op in prepared)

    def close(self):
        self.db.close()
