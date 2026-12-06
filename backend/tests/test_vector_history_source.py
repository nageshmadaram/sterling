from dataclasses import replace
from datetime import datetime,date,time,timedelta
from zoneinfo import ZoneInfo
import asyncio
from app.engines.vector.features import Bar
from app.engines.vector.structure import Series,Closed
from app.engines.vector.kite_data import Underlying
from app.engines.vector.history import TradingDay,DAY
from app.engines.vector import history_source as source

IST=ZoneInfo("Asia/Kolkata")
T=datetime(2026,12,4,10,tzinfo=IST)
FIRST=date(2026,10,5)
BINDING=Underlying("FIXTURE",123,"FIXTURE","STOCK")
DAYS=tuple(TradingDay(d,datetime.combine(d,time(15,30),IST))
           for i in range((T.date()-FIRST).days)
           if (d:=FIRST+timedelta(days=i)).weekday()<5)
CAL=source.Calendar(FIRST,T.date(),DAYS,"synthetic-calendar")
REVIEW=source.Review(BINDING,"fixture-basis","fixture-close",T+timedelta(hours=1))

def daily(at=T,days=DAYS,close=100):
    starts=tuple(datetime.combine(d.day,time(0),IST) for d in days)
    return Series(tuple(Closed(Bar(t,100,max(101,close),99,close,10),at)
                        for t in starts),DAY,at,starts,tuple(d.close for d in days))

def test_completed_week_excludes_current_partial_week():
    h=source.derive(daily(),CAL,REVIEW,T)
    assert h.previous_session==date(2026,12,3)
    assert len(h.weekly.bars)==8
    assert h.weekly.bars[-1].bar.start.date()==date(2026,11,23)
    assert h.weekly.bars[-1].known_at==T
    assert h.daily.bars[-1].bar.start.date()==date(2026,12,3)

def test_missing_week_and_unverified_semantics_refused():
    days=tuple(d for d in DAYS if not date(2026,10,12)<=d.day<=date(2026,10,16))
    assert source.derive(daily(days=days),replace(CAL,days=days),REVIEW,T) is None
    assert source.derive(daily(),CAL,replace(REVIEW,price_basis_revision=""),T) is None

def test_exact_calendar_and_review_expiration():
    assert source.derive(daily(days=DAYS[:-1]),CAL,REVIEW,T) is None
    assert source.derive(daily(),CAL,replace(REVIEW,valid_until=T),T) is None

def test_cached_read_is_bound_to_identity_and_revised_history_blocks(monkeypatch):
    calls=[]
    clock=[T]
    value=[100]
    class Client:
        def current(self):
            return None
    async def bootstrap(*args,**kwargs):
        calls.append(clock[0])
        return daily(clock[0],close=value[0])
    monkeypatch.setattr(source,"daily_bootstrap",bootstrap)
    s=source.Source(Client(),CAL,(REVIEW,),clock=lambda:clock[0],
                    min_request_seconds=1,max_cache_seconds=10)
    async def run():
        h=await s(BINDING)
        assert h is not None
        assert await s(BINDING) is h
        assert await s(replace(BINDING,symbol="OTHER")) is None
        assert len(calls)==1
        clock[0]+=timedelta(seconds=11)
        value[0]=102
        assert await s(BINDING) is None
        clock[0]+=timedelta(seconds=11)
        assert await s(BINDING) is None
        assert len(calls)==2
    asyncio.run(run())
