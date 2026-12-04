"""Research-cycle sequencing fixtures; no real broker or production state."""
import asyncio
from datetime import datetime,timedelta,date
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.engines.vector import Play,Regime
from app.engines.vector.pipeline import Context
from app.engines.vector.kite_data import Underlying
from app.engines.vector.option_reference import Policy as OptionPolicy,ContractQuote
from app.engines.vector.position_management import Policy as ManagementPolicy
from app.engines.vector.scanner import Scanner,ScanPolicy,Spot,Result
from app.engines.vector.journal import Journal
from app.engines.vector.provider_history import PollResult
from app.engines.vector.research_cycle import Cycle,StockPlan
import app.engines.vector.research_cycle as cycle_module

T=datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
B=Underlying("FIXTURE",1,"FIXTURE","STOCK")


def test_cycle_waits_for_post_trigger_socket_frame(tmp_path,monkeypatch):
    clock=[T]
    trigger=SimpleNamespace(known_at=T)
    buf=SimpleNamespace(binding=B,blocked=False,latest_trigger_window=lambda n:(object(),trigger))
    plan=StockPlan(buf,"minute",7,object(),(Play.BURST,),
                   OptionPolicy("fixture",5,5,1000,5,date(2026,12,4),1))
    scanner=Scanner(Journal(tmp_path/"research.sqlite3"),"owner","account",
                    ScanPolicy("fixture",10,2,5,3))
    calls=[]
    async def poll(*args,**kwargs):
        calls.append("poll")
        return PollResult(True,"OBSERVED",(trigger,))
    async def context(*args):
        calls.append("context")
        return Context("FIXTURE",clock[0],Regime.BULL,{},{},"fixture")
    def admit(*args,**kwargs):
        calls.append("admit")
        return Result("fixture",True,())
    monkeypatch.setattr(cycle_module,"poll",poll)
    monkeypatch.setattr(cycle_module,"consider_stock_structure",admit)
    cycle=Cycle(scanner,object(),(plan,),context,lambda *a:None,
                ManagementPolicy("fixture",0.5,5),clock=lambda:clock[0],
                poll_seconds=30,settle_seconds=1,management_seconds=1,
                max_quote_age_seconds=5,active_limit=10)
    stamp=[T-timedelta(seconds=1)]
    def paired(*args,**kw):
        at=stamp[0]
        return Spot("FIXTURE",1,102,at,at),(ContractQuote(
            2,"FIXTURE","FIXTURE-CE","CE",100,date(2026,12,31),
            25,10,10.1,100,100,at,at),)
    feed=SimpleNamespace(underlyings={1:B},paired=paired)
    async def run():
        await cycle(feed,clock[0],lambda at:True,lambda:True)
        assert calls==["poll"] and 1 in cycle.pending
        clock[0]=T+timedelta(seconds=1)
        await cycle(feed,clock[0],lambda at:True,lambda:True)
        assert calls==["poll"]
        stamp[0]=clock[0]
        await cycle(feed,clock[0],lambda at:True,lambda:True)
        assert calls==["poll","context","admit"] and not cycle.pending
    asyncio.run(run())


def test_cycle_does_not_admit_after_account_change_during_poll(tmp_path,monkeypatch):
    connected=[True]
    trigger=SimpleNamespace(known_at=T)
    buf=SimpleNamespace(binding=B,blocked=False,latest_trigger_window=lambda n:(object(),trigger))
    plan=StockPlan(buf,"minute",7,object(),(Play.BURST,),
                   OptionPolicy("fixture",5,5,1000,5,date(2026,12,4),1))
    scanner=Scanner(Journal(tmp_path/"research.sqlite3"),"owner","account",
                    ScanPolicy("fixture",10,2,5,3))
    async def poll(*args,**kwargs):
        connected[0]=False
        return PollResult(True,"OBSERVED",(trigger,))
    async def unexpected(*args):
        raise AssertionError("context should not run")
    monkeypatch.setattr(cycle_module,"poll",poll)
    cycle=Cycle(scanner,object(),(plan,),unexpected,lambda *a:None,
                ManagementPolicy("fixture",0.5,5),clock=lambda:T,
                poll_seconds=30,settle_seconds=1,management_seconds=1,
                max_quote_age_seconds=5,active_limit=10)
    asyncio.run(cycle(SimpleNamespace(underlyings={1:B}),T,
                      lambda at:True,lambda:connected[0]))
    assert not cycle.pending
