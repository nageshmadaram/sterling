from datetime import datetime,timedelta,time
from dataclasses import replace
from zoneinfo import ZoneInfo
import asyncio
import pytest
from app.engines.vector.candles import Session
from app.engines.vector.features import Bar
from app.engines.vector.structure import Series,Closed
from app.engines.vector.group_events import GroupMembership,measure_group
from app.engines.vector.kite_data import Underlying
from app.engines.vector import sector_source as s

T=datetime(2026,12,4,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
END=T+timedelta(minutes=375)
A=Underlying("A",1,"A","STOCK")
B=Underlying("B",2,"B","STOCK")
C=Underlying("C",3,"C","STOCK")
IDX=Underlying("INDEX",4,"","INDEX")
M=s.Membership(tuple(GroupMembership(x.symbol,"G",T,END,"fixture") for x in (A,B,C)),
               "fixture",T,END)

class Client:
    def __init__(self):
        self.master=[dict(exchange="NSE",segment="NSE",instrument_type="EQ",
                          tradingsymbol=b.symbol,instrument_token=b.token) for b in (A,B,C)]
        self.valid=True
    def current(self):
        if not self.valid:
            raise ValueError("account generation changed")
    async def get_apex_instrument_master(self,exchange):
        assert exchange=="NSE"
        return self.master

def series(starts,at,price):
    return Series(tuple(Closed(Bar(t,100,max(101,price),99,price,10),at)
                        for t in starts),s.STEP,at,starts)

def make_source(client,clock,**kw):
    args=dict(clock=lambda:clock[0],settle_seconds=1,min_request_seconds=1,
        max_age_seconds=300,trading_day=lambda *a:True,
        special_session=lambda *a:None,close_time=lambda *a:time(15,30),
        revision="fixture-policy")
    args.update(kw)
    return s.Source(client,M,(A,B,C),IDX,Session(T,END),**args)

def test_exact_master_binding_and_missing_member():
    c=Client()
    assert asyncio.run(s.resolve_members(c,M,T))==(A,B,C)
    c.master.pop()
    with pytest.raises(ValueError,match="coverage"):
        asyncio.run(s.resolve_members(c,M,T))

def test_reject_missing_and_misaligned_series():
    at=T+timedelta(minutes=10,seconds=2)
    starts=(T,T+s.STEP)
    assert s.move_from_series(B,series(starts,at,102),starts,at).end==T+2*s.STEP
    assert s.move_from_series(B,series(starts[:1],at,102),starts,at) is None
    shifted=(T+s.STEP,T+2*s.STEP)
    assert s.move_from_series(B,series(shifted,at+2*s.STEP,102),starts,at+2*s.STEP) is None

def test_complete_peers_only_and_shared_cache(monkeypatch):
    clock=[T+timedelta(minutes=10,seconds=2)]
    client=Client()
    src=make_source(client,clock)
    calls=[]
    async def bootstrap(client,binding,interval,starts,*,clock):
        calls.append(binding.symbol)
        return series(starts,clock(),101 if binding==IDX else 103)
    monkeypatch.setattr(s,"historical_bootstrap",bootstrap)
    async def run():
        assert await src(A) is None
        assert await src(A) is None
        clock[0]+=timedelta(seconds=2)
        assert await src(A) is None
        clock[0]+=timedelta(seconds=2)
        snap=await src(A)
        assert snap is not None
        assert [m.symbol for m in snap.moves]==["B","C"]
        assert calls==["INDEX","B","C"]
        measured=measure_group("A",snap.members,snap.moves,snap.benchmark,
            clock[0],coverage_verified=True,min_peers=2,max_age_seconds=300)
        assert measured.peers==2
        assert measured.relative_return_pct==pytest.approx(2)
        assert await src(A) is not None
        assert len(calls)==3
        client.valid=False
        with pytest.raises(ValueError,match="generation"):
            await src(A)
        client.valid=True
        clock[0]+=timedelta(minutes=5)
        assert await src(A) is None
        assert calls[-1]=="INDEX"
    asyncio.run(run())

def test_invalid_calendar_and_membership_expiry():
    clock=[T+timedelta(minutes=10)]
    with pytest.raises(ValueError,match="regular NSE session"):
        make_source(Client(),clock,trading_day=lambda *a:None)
    assert not M.valid(END)
    assert not replace(M,rows=M.rows+(M.rows[0],)).valid(T)
