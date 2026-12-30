import asyncio
from unittest.mock import AsyncMock

import pytest

from app.services import scanner_reads as reads
from app.services.exchanges.kite.client import BACKGROUND_CALLS, KiteClient
from app.services.pcr_provider import Scope, select

pytestmark = pytest.mark.asyncio


def client(account="a"):
    c = KiteClient(api_key="test", access_token="test")
    c._account_id = account
    c._owner_user_id = "owner"
    c._account_generation = "generation"
    return c


async def test_fresh_nfo_download_shared_but_mutations_and_permissions_are_not():
    c = client()
    c._fetch_instruments_csv = AsyncMock(return_value="instrument_token,tradingsymbol\n7,TEST\n")
    apex, pcr = await asyncio.gather(c.get_apex_instrument_master("NFO"),
                                     c.get_pcr_instrument_master("NFO"))
    c._fetch_instruments_csv.assert_awaited_once_with("NFO")
    apex[0]["instrument_token"] = 8
    assert pcr[0]["instrument_token"] == 7
    with pytest.raises(ValueError):
        await c.get_apex_instrument_master("BFO")
    await c.get_pcr_instrument_master("NFO")
    assert c._fetch_instruments_csv.await_count == 2
    assert not c._scanner_reads.pending


async def test_independent_quote_consumers_and_later_sample():
    c = client()
    c.get_quote = AsyncMock(return_value={"NSE:X": {"depth": [1]}})
    calls = []
    async def check(scope):
        calls.append(scope)
    reader = select("kite", Scope("kite", "owner", "a"), c, check)
    first, second = await asyncio.gather(reader.quote(("NSE:X",)), reads.quotes(c, ["NSE:X"]))
    assert len(calls) == 2
    assert c.get_quote.await_count == 1
    second["NSE:X"]["depth"].clear()
    assert first.require_scope(reader.scope)["NSE:X"]["depth"] == [1]
    await reader.quote(("NSE:X",))
    assert c.get_quote.await_count == 2


async def test_no_join_after_quote_dispatch_or_across_accounts():
    c, other = client(), client("b")
    started, release = asyncio.Event(), asyncio.Event()
    async def quote(keys):
        started.set()
        await release.wait()
        return {}
    c.get_quote = other.get_quote = AsyncMock(side_effect=quote)
    first = asyncio.create_task(reads.quotes(c, ["NSE:X"]))
    await started.wait()
    release.set()
    await asyncio.gather(first, reads.quotes(c, ["NSE:X"]), reads.quotes(other, ["NSE:X"]))
    assert c.get_quote.await_count == 3


async def test_history_exact_range_flags_and_priority():
    c = client()
    c.get_historical = AsyncMock(return_value={"candles": []})
    def fetch(end="b", oi=False):
        return reads.history(c, 42, "minute", "a", end, False, oi)
    token = BACKGROUND_CALLS.set(True)
    bg = asyncio.create_task(fetch())
    BACKGROUND_CALLS.reset(token)
    await asyncio.gather(bg, fetch(), fetch(), fetch("c"), fetch(oi=True))
    assert c.get_historical.await_count == 4
    assert c._scanner_reads.counts["history", "joined"] == 1


async def test_cancel_one_waiter_and_retry_on_error():
    c = client()
    entered, release = asyncio.Event(), asyncio.Event()
    async def fetch():
        entered.set()
        await release.wait()
        return [{"name": "X"}]
    one, two = [asyncio.create_task(reads.master(c, "NFO", fetch)) for _ in range(2)]
    await entered.wait()
    one.cancel()
    with pytest.raises(asyncio.CancelledError):
        await one
    release.set()
    assert await two == [{"name": "X"}]
    failed = AsyncMock(side_effect=ValueError("bad data"))
    errors = await asyncio.gather(*(reads.master(c, "NFO", failed) for _ in range(2)),
                                  return_exceptions=True)
    assert failed.await_count == 1 and all(isinstance(e, ValueError) for e in errors)
    assert not c._scanner_reads.pending
    assert await reads.master(c, "NFO", fetch) == [{"name": "X"}]


async def test_session_change_rejects_pending_results():
    c = client()
    async def fetch():
        await c.close()
        return []
    with pytest.raises(RuntimeError, match="session changed"):
        await reads.master(c, "NFO", fetch)


async def test_batch_pacing_across_calls(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(reads, "time", SimpleNamespace(monotonic=lambda: 100))
    sleep = AsyncMock()
    monkeypatch.setattr(reads, "asyncio", SimpleNamespace(sleep=sleep))
    batches = reads.QuoteBatches(2, 1.05)
    seen = []
    async def read(keys):
        seen.append(keys)
        return dict.fromkeys(keys, 1)
    assert await batches.collect(["a", "b", "c"], read) == {"a": 1, "b": 1, "c": 1}
    await batches.collect(["d"], read)
    assert seen == [["a", "b"], ["c"], ["d"]]
    assert sleep.await_count == 2
    assert sleep.await_args.args[0] == pytest.approx(1.05)


async def test_candle_scope_is_task_local_even_on_failure():
    c = client()
    async def read(*args):
        assert reads.candle_client.get() is c
        raise ValueError("bad candle")
    c.get_candles = read
    with pytest.raises(ValueError):
        await reads.candles(c, None, "1D", 100)
    assert reads.candle_client.get() is None


async def test_final_waiter_cancellation_stops_read():
    c = client()
    entered, stopped = asyncio.Event(), asyncio.Event()
    async def fetch():
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()
    task = asyncio.create_task(reads.master(c, "NFO", fetch))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(stopped.wait(), 1)
    assert not c._scanner_reads.pending


async def test_metrics_have_no_account_keys_or_data(monkeypatch):
    from unittest.mock import Mock
    c = client("private-account")
    c.get_quote = AsyncMock(return_value={"NSE:PRIVATE": {"last_price": 99999}})
    report = Mock()
    monkeypatch.setattr(reads.log, "info", report)
    c._scanner_reads.next_report = 0
    await asyncio.gather(*(reads.quotes(c, ["NSE:PRIVATE"]) for _ in range(3)))
    report.assert_called_once()
    assert report.call_args.args[1]["quotes"] == dict(requested=3, joined=2, dispatched=1, failed=0)
    for secret in ("private-account", "PRIVATE", "99999"):
        assert secret not in str(report.call_args)
