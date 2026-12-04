"""Index provider-to-journal synthetic integration fixtures, not market results."""
from dataclasses import replace
from datetime import datetime,timedelta,date
from zoneinfo import ZoneInfo
import pytest

from app.engines.vector import Fact,Regime
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,GeometryPolicy
from app.engines.vector.kite_data import Underlying
from app.engines.vector.provider_history import HistoryBuffer
from app.engines.vector.index_pipeline import IndexContext,consider_index_structure
from app.engines.vector.index_research import IndexProfile
from app.engines.vector.scanner import Scanner,ScanPolicy,Spot
from app.engines.vector.option_reference import ContractQuote,Policy
from app.engines.vector.journal import Journal

T=datetime(2026,12,3,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
GEOMETRY=GeometryPolicy("fixture",1,3,1,0.5,0.8,6,0.5,2)

def fixture(direction,orb=False):
    def transform(b):
        if direction=="UP":
            return b
        return Bar(b.start,200-b.open,200-b.low,200-b.high,200-b.close,None)
    prices=(101,95,100,90,100.1,96,100.2,99.5) if orb else (98,100,90,100.1,96,100.2,99.5)
    GRID=tuple(T+i*M for i in range(len(prices)+1))
    known=T+len(prices)*M
    pre=tuple(Closed(transform(Bar(t,p,p+0.2,p-0.2,p,None)),known)
              for t,p in zip(GRID,prices))
    b=HistoryBuffer(Underlying("IDX",1,"IDX","INDEX"),M,GRID)
    assert b.ingest(Series(pre,M,known,GRID[:-1])).accepted
    at=known+M
    trigger=Closed(transform(Bar(GRID[-1],99.5,102.5,99.4,102,None)),at)
    assert b.ingest(Series(pre+(trigger,),M,at,GRID)).accepted
    keys=("index_identity_verified","causal_data","regime_confirmed",
          "index_structure_reviewed","room_for_trade","not_chasing",
          "fresh_expansion","calendar_verified")
    c=IndexContext("IDX",at,Regime.BULL if direction=="UP" else Regime.BEAR,
                   {k:Fact(True,at,"synthetic reviewed fixture") for k in keys},"fixture")
    side="CE" if direction=="UP" else "PE"
    spot=Spot("IDX",1,trigger.bar.close,at,at)
    q=ContractQuote(2,"IDX","IDX-"+side,side,100,date(2026,12,31),
                    25,10,10.1,100,100,at,at)
    return b,c,spot,q,at

@pytest.mark.parametrize("direction,side",[("UP","CE"),("DOWN","PE")])
def test_index_structure_admission_and_alias_dedup(tmp_path,direction,side):
    b,c,spot,q,at=fixture(direction)
    s=Scanner(Journal(tmp_path/"index.sqlite3"),"owner","account",
              ScanPolicy("fixture",5,2,5,3,reduced_risk_max_premium_cost=1000))
    profile=IndexProfile("fixture",("INDEX_VCP","INDEX_ORB"),True,5)
    opt=Policy("fixture",5,5,1000,5,at.date(),1)
    def run(context=c,playbook="INDEX_VCP",p=profile,minutes=None):
        return consider_index_structure(b,s,context,playbook,GEOMETRY,7,
            spot,(q,),opt,p,at,opening_minutes=minutes)
    missing=replace(c,facts={k:v for k,v in c.facts.items() if k!="room_for_trade"})
    assert "UNCONFIRMED:room_for_trade" in run(missing).reasons
    if direction=="DOWN":
        assert not run(p=replace(profile,allow_bearish_mirror=False)).new
    r=run()
    assert r.new and r.research_only
    e=s.journal.read_entry(s.owner,s.account,r.signal_id)
    assert e.asset=="INDEX" and e.side==side and e.underlying_token==1
    assert not run().new
    assert not run(playbook="INDEX_ORB",minutes=3).new
    assert len(s.journal.open_entries(s.owner,s.account))==1

@pytest.mark.parametrize("direction",["UP","DOWN"])
def test_index_orb_uses_opening_range_reference(tmp_path,direction):
    b,c,spot,q,at=fixture(direction,orb=True)
    s=Scanner(Journal(tmp_path/"orb.sqlite3"),"owner","account",
              ScanPolicy("fixture",5,2,5,3,reduced_risk_max_premium_cost=1000))
    profile=IndexProfile("fixture",("INDEX_ORB",),True,5)
    r=consider_index_structure(b,s,c,"INDEX_ORB",GEOMETRY,8,spot,(q,),
        Policy("fixture",5,5,1000,5,at.date(),1),profile,at,opening_minutes=3)
    assert r.new, r.reasons
