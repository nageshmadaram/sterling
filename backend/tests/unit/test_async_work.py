"""Cancellation must never release a caller before its blocking work drains."""
import asyncio
from threading import Event

import pytest

from app.core.async_work import run_blocking


@pytest.mark.asyncio
@pytest.mark.parametrize("worker_fails", [False, True])
async def test_repeated_cancellation_drains_blocking_work(worker_fails):
    started, release, finished = Event(), Event(), Event()

    def blocking():
        started.set()
        try:
            assert release.wait(5)
            if worker_fails:
                raise RuntimeError("synthetic worker failure")
            return 42
        finally:
            finished.set()

    task = asyncio.create_task(run_blocking(blocking))
    try:
        assert await asyncio.to_thread(started.wait, 2)
        for _ in range(3):
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
            assert not finished.is_set()
    finally:
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert finished.is_set()


@pytest.mark.asyncio
async def test_uncancelled_worker_preserves_result_and_error():
    assert await run_blocking(lambda: 42) == 42

    def fail():
        raise ValueError("synthetic error")

    with pytest.raises(ValueError, match="synthetic error"):
        await run_blocking(fail)
