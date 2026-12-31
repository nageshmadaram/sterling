"""FIFO admission for contending background SQLite writers in this process."""
from collections import deque
import logging
import sqlite3
import threading
import time

_log = logging.getLogger(__name__)
_condition = threading.Condition()
_queues = {}


def begin(conn: sqlite3.Connection, source: str) -> None:
    """Queue only the lock acquisition. Never replay a transaction or delay readers.

    SQLite's polling busy handler can repeatedly lose to new arrivals. One thread
    polls at a time. Charge queue time against the connection's existing budget.
    SQLite still coordinates other processes and nonparticipating connections.
    """
    path = conn.execute("PRAGMA database_list").fetchone()[2] or id(conn)
    budget = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    start = time.monotonic()
    deadline = start + budget / 1000
    ticket = object()
    with _condition:
        queue = _queues.setdefault(path, deque())
        queue.append(ticket)
    try:
        with _condition:
            while queue[0] is not ticket:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise sqlite3.OperationalError("database is locked (writer queue)")
                _condition.wait(remaining)
        ms = max(0, int((deadline - time.monotonic()) * 1000))
        conn.execute(f"PRAGMA busy_timeout={ms}")
        try:
            conn.execute("BEGIN IMMEDIATE")
        finally:
            conn.execute(f"PRAGMA busy_timeout={budget}")
    finally:
        with _condition:
            queue.remove(ticket)
            if not queue:
                del _queues[path]
            _condition.notify_all()
        elapsed = time.monotonic() - start
        if elapsed > 1:
            _log.warning("SQLite writer wait %.2fs source=%s acquired=%s", elapsed, source, conn.in_transaction)
