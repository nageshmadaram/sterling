"""Await blocking work without abandoning an in-flight durable transaction."""
import asyncio


async def drain_cancelled_work(work: asyncio.Task) -> None:
    """Keep a shielded worker alive until it settles, even on repeated cancellation.

    The caller must already be handling CancelledError and re-raise it after
    draining. A worker exception must not replace the caller's cancellation.
    """
    while not work.done():
        try:
            await asyncio.shield(work)
        except asyncio.CancelledError:
            # Another cancellation targets this waiter, not the worker.
            # A cancelled worker itself is already done and exits the loop.
            continue
        except Exception:
            break
    if work.done() and not work.cancelled():
        work.exception()  # Retrieve any failure without replacing cancellation.


async def run_blocking(fn, *args, **kwargs):
    work = asyncio.create_task(asyncio.to_thread(fn, *args, **kwargs))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        await drain_cancelled_work(work)
        raise
