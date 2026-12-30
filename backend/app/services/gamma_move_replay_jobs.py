"""Owner-scoped historical reconstruction, independent of HTTP request lifetime.

Jobs only rebuild read-only historical evidence. They never arm a strategy,
change its configuration, subscribe live tokens, or invoke broker order APIs.
The durable Gamma archive remains authoritative; an interrupted in-memory job
is reported as interrupted, never as a completed/quiet historical session.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import date
from weakref import WeakValueDictionary

from app.core.async_work import run_blocking

log = logging.getLogger(__name__)
_jobs: dict[tuple, dict] = {}
_tasks: dict[tuple, asyncio.Task] = {}
_owner_locks = WeakValueDictionary()


class ReplayQueueFull(RuntimeError):
    """This owner already has the bounded history workload in flight."""


def _key(uid: str, day: date):
    return (asyncio.get_running_loop(), uid, day.isoformat())


def status(uid: str, day: date, job_id: str | None = None) -> dict:
    job = _jobs.get(_key(uid, day))
    if job is None or (job_id is not None and job['job_id'] != job_id):
        return {'day': day.isoformat(), 'state': 'interrupted',
                'message': 'History loading was interrupted. Retry the selected day.'}
    return dict(job)


def start(uid: str, day: date, cfg) -> dict:
    key = _key(uid, day)
    if key in _tasks and not _tasks[key].done():
        return status(uid, day)
    if sum(k[:2] == key[:2] for k in _tasks) >= 6:
        raise ReplayQueueFull('Six history days are already queued. Wait for a current load to finish.')
    job = {'job_id': uuid.uuid4().hex, 'day': day.isoformat(), 'state': 'queued',
           'started_ms': None, 'finished_ms': None, 'message': 'Waiting to load history.'}
    _jobs[key] = job
    # Bound terminal presentation records, never remove active work or archives.
    previous = [k for k in _jobs if k[:2] == key[:2] and k != key and k not in _tasks]
    for stale in sorted(previous, key=lambda k: _jobs[k].get('finished_ms') or 0)[:-59]:
        _jobs.pop(stale, None)
    _tasks[key] = asyncio.create_task(_run(key, uid, day, cfg, job))
    return dict(job)


async def _run(key, uid, day, cfg, job):
    from app.services.gamma_move_historical import replay_day
    from app.services.gamma_move_history import record_replay
    owner = key[:2]
    lock = _owner_locks.get(owner)
    if lock is None:
        lock = asyncio.Lock()
        _owner_locks[owner] = lock
    try:
        async with lock:
            job.update(state='running', started_ms=int(time.time() * 1000),
                       message='Loading broker history. Saved rows remain available.')
            result = await replay_day(uid, day, cfg)
            await run_blocking(record_replay, uid, result)
            complete = result.get('complete') is True
            job.update(state='complete' if complete else 'partial',
                       message='History loaded.' if complete else
                       str(result.get('issue') or 'Historical coverage is incomplete.'))
    except asyncio.CancelledError:
        job.update(state='interrupted', message='History loading was interrupted. Retry the selected day.')
        raise
    except Exception as exc:
        from app.services.exchanges.kite.errors import KiteTokenError
        if isinstance(exc, KiteTokenError):
            job.update(state='failed', message='The broker session is unavailable or changed. Reconnect Kite if needed, then retry. Saved rows are retained.')
        else:
            log.exception('Gamma historical reconstruction failed for selected day %s', day)
            job.update(state='failed', message='Historical data could not be rebuilt. Retry the selected day; saved rows are retained.')
    finally:
        job['finished_ms'] = int(time.time() * 1000)
        _tasks.pop(key, None)
