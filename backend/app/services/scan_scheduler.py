"""Single-process, session-leased scheduling for read-only scanner adapters.

Each adapter runs a complete sweep and owns provider admission, sample timing
and cleanup. At most one sweep per lane. No persistent jobs or quote storage.
"""
import asyncio
import contextvars
import time
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Lane:
    scope: tuple
    sweep: Callable
    deadline: float
    authorize: Callable | None = None
    stopped: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None
    completed: int = 0
    progress: int = 0
    total: int = 0
    latest: Any = None
    reason: str | None = None
    retry_at: float = 0

    def active(self):
        return not self.stopped.is_set() and time.monotonic() < self.deadline

    def stop(self):
        self.stopped.set()
        self.latest = None

    async def wait(self, seconds):
        remaining = min(seconds, self.deadline - time.monotonic())
        if remaining <= 0:
            return False
        try:
            await asyncio.wait_for(self.stopped.wait(), remaining)
        except TimeoutError:
            return self.active()
        return False


class ScanScheduler:
    def __init__(self, capacity=4):
        self.lanes = {}
        self.capacity = capacity

    def occupied(self, prefix):
        return any(key[:len(prefix)] == prefix and lane.active()
                   for key, lane in self.lanes.items() if isinstance(key, tuple))

    def stop(self, key):
        lane = self.lanes.get(key)
        if lane:
            lane.stop()

    def ensure(self, key, scope, sweep, *, lease, interval, describe, authorize=None):
        if lease <= 0 or interval <= 0:
            raise ValueError("Invalid timing")
        lane = self.lanes.get(key)
        deadline = time.monotonic() + lease
        if lane:
            if not lane.active() or lane.scope != scope:
                lane.stop()
                return None  # prior adapter still releasing its acquisition lease
            lane.authorize = authorize
            lane.deadline = deadline
            lane.sweep = sweep
            return lane
        if len(self.lanes) >= self.capacity:
            return None
        lane = self.lanes[key] = Lane(scope, sweep, deadline, authorize=authorize)
        # Do not capture HTTP request context, credentials or client cancellation.
        lane.task = asyncio.create_task(self._run(key, lane, interval, describe),
                                        context=contextvars.Context())
        return lane

    async def _run(self, key, lane, interval, describe):
        failures = 0
        try:
            while lane.active():
                lane.progress = lane.total = 0
                lane.retry_at = 0
                try:
                    result = await lane.sweep(lane)
                    if not lane.active():
                        break
                    lane.latest = result
                    del result
                    lane.completed += 1
                    lane.reason = None
                    failures = 0
                    delay = interval
                except Exception as exc:
                    lane.latest = None
                    lane.progress = lane.total = 0
                    lane.reason = describe(exc)
                    failures += 1
                    delay = min(120, 30 * 2 ** min(2, failures-1))
                    lane.retry_at = time.monotonic() + delay
                if not await lane.wait(delay):
                    break
        finally:
            lane.stop()
            if self.lanes.get(key) is lane:
                del self.lanes[key]


scheduler = ScanScheduler()
