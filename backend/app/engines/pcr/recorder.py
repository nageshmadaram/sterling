"""Durable admission and receipt metadata for explicit PCR REST recordings.

All operations run in the caller's existing BEGIN IMMEDIATE transaction.
No scheduler, broker connection, order path, or automatic data deletion.
The lease limits this recorder, not total broker/account subscription capacity.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass

INTERVAL_MS = 30_000
LEASE_MS = 120_000
MAX_ACTIVE = 4
MAX_SCOPES = 1024


class RecorderBusy(ValueError):
    """The recorder must not start another acquisition."""


def prepare(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_recording_leases (
        owner TEXT NOT NULL, account TEXT NOT NULL,
        token TEXT, started_ms INTEGER NOT NULL,
        expires_ms INTEGER NOT NULL, next_allowed_ms INTEGER NOT NULL,
        PRIMARY KEY(owner,account))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_capture_receipts (
        owner TEXT NOT NULL, account TEXT NOT NULL, id TEXT NOT NULL,
        requested_ms INTEGER NOT NULL, payload_available_ms INTEGER NOT NULL,
        ready_ms INTEGER NOT NULL, persisted_ms INTEGER NOT NULL,
        PRIMARY KEY(owner,account,id))""")


def clock(value):
    if type(value) is not int or not 0 < value < 253402300799000:
        raise ValueError("Invalid server receipt clock")
    return value


@dataclass(frozen=True)
class Receipt:
    requested_ms: int
    payload_available_ms: int
    ready_ms: int

    def validate(self, now):
        for value in (self.requested_ms, self.payload_available_ms, self.ready_ms, now):
            clock(value)
        if not self.requested_ms <= self.payload_available_ms <= self.ready_ms <= now:
            raise ValueError("Server receipt clock regressed")


def reserve(conn, owner, account, now):
    clock(now)
    row = conn.execute(
        "SELECT token,started_ms,expires_ms,next_allowed_ms FROM pcr_recording_leases "
        "WHERE owner=? AND account=?", (owner,account)
    ).fetchone()
    if row and (now < row[1] or now < row[3] or (row[0] is not None and now < row[2])):
        raise RecorderBusy("Recorder cooldown or acquisition already in progress")
    active = conn.execute(
        "SELECT COUNT(*) FROM pcr_recording_leases WHERE token IS NOT NULL AND expires_ms>?",
        (now,),
    ).fetchone()[0]
    if active >= MAX_ACTIVE:
        raise RecorderBusy("Recorder acquisition capacity exhausted")
    if row is None and conn.execute("SELECT COUNT(*) FROM pcr_recording_leases").fetchone()[0] >= MAX_SCOPES:
        raise RecorderBusy("Recorder scope capacity exhausted; operator review required")
    token = secrets.token_hex(16)
    conn.execute("""INSERT INTO pcr_recording_leases
        (owner,account,token,started_ms,expires_ms,next_allowed_ms) VALUES (?,?,?,?,?,?)
        ON CONFLICT(owner,account) DO UPDATE SET token=excluded.token,
        started_ms=excluded.started_ms,expires_ms=excluded.expires_ms,
        next_allowed_ms=excluded.next_allowed_ms""",
        (owner,account,token,now,now+LEASE_MS,now+INTERVAL_MS))
    return token


def assert_lease(conn, owner, account, token, now):
    clock(now)
    row = conn.execute(
        "SELECT token,started_ms,expires_ms FROM pcr_recording_leases WHERE owner=? AND account=?",
        (owner,account),
    ).fetchone()
    if not row or not isinstance(token,str) or row[0] != token or not row[1] <= now < row[2]:
        raise RecorderBusy("Recorder acquisition lease expired or was superseded")


def release(conn, owner, account, token):
    # A late worker must never release a replacement worker's lease.
    conn.execute(
        "UPDATE pcr_recording_leases SET token=NULL,expires_ms=0 WHERE owner=? AND account=? AND token=?",
        (owner,account,token),
    )


def put_receipt(conn, owner, account, identity, receipt, now):
    receipt.validate(now)
    conn.execute("""INSERT INTO pcr_capture_receipts
        (owner,account,id,requested_ms,payload_available_ms,ready_ms,persisted_ms)
        VALUES (?,?,?,?,?,?,?)""",
        (owner,account,identity,receipt.requested_ms,receipt.payload_available_ms,receipt.ready_ms,now))


def get_receipt(conn, owner, account, identity):
    row = conn.execute(
        "SELECT requested_ms,payload_available_ms,ready_ms,persisted_ms FROM pcr_capture_receipts "
        "WHERE owner=? AND account=? AND id=?", (owner,account,identity)
    ).fetchone()
    if row is None:
        return None
    return dict(zip(("requested_ms","payload_available_ms","ready_ms","persisted_ms"), row)) | {
        "version": 1,
        "clock": "server_wall_clock",
        "origin": "rest_payload_available_after_reader",
        "wire_receipt_known": False,
        "oi_event_time_known": False,
    }


def status(conn, owner, account, now):
    clock(now)
    row = conn.execute(
        "SELECT token,started_ms,expires_ms,next_allowed_ms FROM pcr_recording_leases WHERE owner=? AND account=?",
        (owner,account),
    ).fetchone()
    count = conn.execute(
        "SELECT COUNT(*) FROM pcr_capture_receipts WHERE owner=? AND account=?",
        (owner,account),
    ).fetchone()[0]
    return {
        "active": bool(row and row[0] is not None and now < row[2]),
        "next_allowed_ms": max(row[3], row[2] if row[0] is not None else 0) if row else None,
        "receipt_count": count,
        "minimum_interval_ms": INTERVAL_MS,
        "lease_ms": LEASE_MS,
        "mode": "explicit_rest_capture_only",
        "automatic_recording": False,
        "retention": "preserve_all_refuse_at_quota",
        "provider_capacity_verified": False,
    }
