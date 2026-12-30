"""Process-local scanner scheduling, with no order or quote-storage API.

Service workers stay on their original lifespan tasks, so the existing health
checks, task-local context and shutdown handlers continue to apply. Session-
leased scans have a separate capacity budget and revocable access.
"""
from contextlib import asynccontextmanager
import asyncio
import contextvars
import logging
import math
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

log = logging.getLogger(__name__)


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


@dataclass
class Worker:
    passes: int = 0
    started: float = 0
    finished: float = 0
    next_due: float | None = None


async def _repeat(step, wait, active, worker):
    """Run immediately, then delay from completion. Never queue missed passes."""
    while active():
        worker.started = time.monotonic()
        worker.next_due = None
        delay = await step()
        if delay is None:
            break
        if not math.isfinite(delay) or delay < 0:
            raise ValueError("Invalid scan delay")
        worker.passes += 1
        worker.finished = time.monotonic()
        worker.next_due = worker.finished + delay
        await wait(delay)


class ScanScheduler:
    def __init__(self, capacity=4):
        self.lanes = {}
        self.capacity = capacity
        self.workers = {}
        self._gates = {}

    async def periodic(self, name: str, step: Callable[[], Awaitable[float]], *,
                       startup=None, shutdown=None):
        """One owner per service loop. The strategy decides the next delay."""
        key = (asyncio.get_running_loop(), name)
        if key in self.workers:
            raise RuntimeError(f"Scanner already running: {name}")
        worker = self.workers[key] = Worker()
        try:
            if startup:
                await startup()
            log.info("Scanner registered: %s", name)
            await _repeat(step, asyncio.sleep, lambda: True, worker)
        finally:
            try:
                if shutdown:
                    await shutdown()
            finally:
                del self.workers[key]
                log.info("Scanner stopped: %s after %d passes", name, worker.passes)

    @asynccontextmanager
    async def on_demand(self, name: str | tuple):
        """Serialize matching feed refreshes. Callers recheck cache after admission."""
        key = (asyncio.get_running_loop(), name)
        if key not in self._gates:
            self._gates[key] = (asyncio.Lock(), 0)
        lock, users = self._gates[key]
        self._gates[key] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            _, users = self._gates[key]
            if users == 1:
                del self._gates[key]
            else:
                self._gates[key] = (lock, users - 1)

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

        async def step():
            nonlocal failures
            lane.progress = lane.total = 0
            lane.retry_at = 0
            try:
                result = await lane.sweep(lane)
                if not lane.active():
                    return None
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
            return delay

        try:
            await _repeat(step, lane.wait, lane.active, Worker())
        finally:
            lane.stop()
            if self.lanes.get(key) is lane:
                del self.lanes[key]


scheduler = ScanScheduler()
