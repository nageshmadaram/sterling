"""Scheduling contracts only. No external data, orders, or persisted positions."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.services import scan_scheduler as scheduling

pytestmark = pytest.mark.asyncio


async def test_periodic_rejects_duplicate_before_setup_and_isolates_other_workers():
    scheduler = scheduling.ScanScheduler()
    entered, blocked = asyncio.Event(), asyncio.Event()
    startup, shutdown = AsyncMock(), AsyncMock()

    async def tick():
        entered.set()
        await blocked.wait()
        return 5

    task = asyncio.create_task(scheduler.periodic("one",tick,startup=startup,shutdown=shutdown))
    try:
        await asyncio.wait_for(entered.wait(),1)
        with pytest.raises(RuntimeError, match="already running"):
            await scheduler.periodic("one",tick,startup=startup,shutdown=shutdown)
        startup.assert_awaited_once()
        shutdown.assert_not_awaited()
        failing = AsyncMock(side_effect=ValueError("unhandled"))
        with pytest.raises(ValueError):
            await scheduler.periodic("two",failing)
        assert not task.done() and len(scheduler.workers)==1
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    shutdown.assert_awaited_once()
    assert not scheduler.workers


async def test_periodic_waits_after_completion_and_keeps_original_task(monkeypatch):
    scheduler = scheduling.ScanScheduler()
    parent = asyncio.current_task()
    trace=[]
    async def step():
        assert asyncio.current_task() is parent
        trace.append("work")
        return 2 if len(trace)==1 else 15
    async def wait(delay):
        trace.append(delay)
        if len(trace)==4:
            raise asyncio.CancelledError
    monkeypatch.setattr(scheduling.asyncio,"sleep",wait)
    with pytest.raises(asyncio.CancelledError):
        await scheduler.periodic("adaptive",step)
    assert trace==["work",2,"work",15]
    assert not scheduler.workers


@pytest.fixture
def passes(monkeypatch):
    observed={}
    async def two_passes(name,step,*,startup=None,shutdown=None):
        if startup:
            await startup()
        try:
            observed[name]=[await step(),await step()]
        finally:
            if shutdown:
                await shutdown()
    monkeypatch.setattr(scheduling.scheduler,"periodic",two_passes)
    return observed


async def test_supertrend_closed_then_open_and_bar_alignment(monkeypatch,passes):
    from app.services.kite_engine import service as st
    from app.services.exchanges.kite import accounts
    cfg=SimpleNamespace(horizon_mode="intraday",signal_timeframe_minutes=15)
    monkeypatch.setattr(st,"_mode_deadline_loop",AsyncMock())
    monkeypatch.setattr(st,"is_management_session",Mock(side_effect=[False,True]))
    monkeypatch.setattr(st,"_closed_market_scan_due",lambda:False)
    monkeypatch.setattr(st,"_scan_all_connected_once",AsyncMock())
    monkeypatch.setattr(accounts,"_load_from_db",lambda:[SimpleNamespace(user_id="u",connected=True,is_active=True)])
    monkeypatch.setattr(st.state,"get_effective_config",lambda uid:cfg)
    from app.core import mode_execution
    monkeypatch.setattr(mode_execution,"timeframe_minutes",lambda *args:15)
    monkeypatch.setattr(st,"next_bar_close_delay_s",lambda now,minutes:7.25)
    await st.auto_scan_loop(300)
    assert passes["supertrend"]==[30,7.25]
    st._scan_all_connected_once.assert_awaited_once()
    assert not st.is_auto_running()


async def test_gamma_and_ema_reconcile_once_then_preserve_each_poll(monkeypatch,passes):
    from app.services import gamma_move_runner as gamma
    from app.services.ema_trend import runner as ema
    monkeypatch.setattr(gamma,"reconcile_all",AsyncMock())
    monkeypatch.setattr(gamma,"scan_all_once",AsyncMock(side_effect=[RuntimeError(),{}]))
    await gamma.auto_scan_loop(300)
    gamma.reconcile_all.assert_awaited_once()
    assert [c.kwargs for c in gamma.scan_all_once.await_args_list]==[{"respect_interval":True}]*2
    monkeypatch.setattr(ema.repo,"owners",lambda:["tenant"])
    scans=Mock(return_value=[])
    monkeypatch.setattr(ema.repo,"list_documents",scans)
    monkeypatch.setattr(ema,"run_user",AsyncMock(return_value={"status":"OVERLAP_SUPPRESSED"}))
    await ema.run_loop()
    scans.assert_called_once()
    assert ema.run_user.await_count==2
    assert passes=={"gamma.unwind":[5,5],"ema.trend":[2,2]}


async def test_snapback_board_and_prospective_remain_independent(monkeypatch,passes):
    from app.services import snapback_board_loop as board, snapback_runner as runner
    monkeypatch.setattr(board,"refresh_all_once",AsyncMock())
    monkeypatch.setattr(runner,"tick",AsyncMock())
    await board.auto_scan_loop()
    await runner.run_forever()
    assert passes=={"snapback.board":[900,900],"snapback.prospective":[30,30]}
    assert board.refresh_all_once.await_count==runner.tick.await_count==2


async def test_stepup_drain_context_and_signal_supervisor(monkeypatch,passes):
    from app.services import stepup_dynamic_scan as dynamic,stepup_signals as signals
    monkeypatch.setattr(signals.db,"is_available",lambda:False)
    monkeypatch.setattr(dynamic,"_states",{})
    monkeypatch.setattr(dynamic,"active_accounts",Mock(side_effect=[set(),{("u","a",1)}]))
    monkeypatch.setattr(signals,"_account_matches",lambda *args:False)
    monkeypatch.setattr(dynamic.ticker_book,"prune",AsyncMock())
    monkeypatch.setattr(dynamic.ticker_book,"drain_active",Mock())
    await signals.supervise()
    await dynamic.supervise()
    await dynamic.drain_supervise()
    assert passes=={"stepup.signals":[15,15],"stepup.context":[15,5],"stepup.drain":[1,1]}
    assert dynamic.ticker_book.drain_active.call_count==2


async def test_apex_and_gti_are_still_gated(monkeypatch,passes):
    from app.services import apex_signals as apex,gti_approx_collector as gti
    monkeypatch.setattr(apex,"_states",{})
    monkeypatch.setattr(apex,"supervise_once",AsyncMock())
    monkeypatch.setattr(gti,"capture_once",AsyncMock())
    monkeypatch.delenv("STERLING_GTI_RESEARCH_SCOPE",raising=False)
    await gti.supervise()
    assert not passes
    monkeypatch.setenv("STERLING_GTI_RESEARCH_SCOPE","a"*64)
    await gti.supervise()
    await apex.supervise()
    assert passes=={"gti.research":[60,60],"apex.scanner":[15,15]}
    assert gti.capture_once.await_count==apex.supervise_once.await_count==2


async def test_standard_stock_pcr_shares_only_the_same_account_and_symbol(monkeypatch):
    from app.api.v1.endpoints import pcr,kite
    from app.services.exchanges.kite import accounts
    monkeypatch.setattr(pcr,"_STOCK_CACHE",{})
    monkeypatch.setattr(pcr,"session_phase",lambda *a,**k:"continuous")
    monkeypatch.setattr(accounts,"get_active",lambda uid:uid)
    monkeypatch.setattr(accounts,"_client_identity",lambda acct:acct)
    calls=[]
    async def chain(symbol,user):
        calls.append((symbol,user.user_id))
        await asyncio.sleep(0)
        return {"expiries":[{"date":"d"}],"chain":{"d":[{"call":{"oi":20},"put":{"oi":25}}]}}
    monkeypatch.setattr(kite,"option_chain",chain)
    out=await asyncio.gather(*(pcr.stock_pcr("TEST",SimpleNamespace(user_id=u)) for u in ("u","u","v")))
    assert len(calls)==2 and all(r["ratio"]==1.25 for r in out)
    assert not scheduling.scheduler._gates
