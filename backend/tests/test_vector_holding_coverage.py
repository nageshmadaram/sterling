"""Regression boundaries for holding horizon and restart coverage."""
from dataclasses import replace
from datetime import datetime,date,timedelta,timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import pytest

from app.engines.vector.journal import Entry
from app.engines.vector.kite_data import Underlying,ListedOption
from app.engines.vector.position_management import PositionState,Evidence,Policy,advance
from app.engines.vector.lifecycle import Expansion
from app.engines.vector.research_cycle import Cycle

IST=ZoneInfo("Asia/Kolkata")
T=datetime(2026,12,3,10,tzinfo=IST)
DUE=date(2026,12,4)
POLICY=Policy("fixture",.5,5)

def entry():
    return Entry("episode","FIXTURE","STOCK","SWING","SWING","CE",2,
        "FIXTURE-CE",100,"2026-12-31",int(T.timestamp()*1000),
        int(T.timestamp()*1000)+5000,10,9.9,101,99,75,"fixture",
        lot_size=25,underlying_token=1,last_holding_date=DUE.isoformat())

def state():
    return PositionState("sid","CE","SWING",3,2,25,10,99,None,True,T)

def evidence():
    return Evidence(datetime(2026,12,4,15,10,tzinfo=IST),105,12,True,50,
        False,False,Expansion.UNKNOWN,False,True,2,None,False,False)

def test_immutable_holding_date_and_stock_settlement_boundary():
    e=entry()
    e.validate()
    for d in ("2026-12-02","2026-12-03","2026-12-31","2027-01-01","unknown"):
        with pytest.raises(ValueError):
            replace(e,last_holding_date=d).validate()
    replace(e,horizon="INTRADAY",last_holding_date=T.date().isoformat()).validate()
    with pytest.raises(ValueError):
        replace(e,horizon="INTRADAY").validate()

def test_last_holding_session_closes_only_remaining_lots():
    s=state(); e=evidence()
    a=advance(s,e,POLICY,last_holding_date=DUE)
    assert a.action=="SELL_TO_CLOSE" and a.lots==2 and a.bid_reference==12
    assert a.state.remaining_lots==0
    assert advance(s,replace(e,bid_quantity=49),POLICY,last_holding_date=DUE).bid_reference is None
    assert advance(s,replace(e,fresh_paired_book=False),POLICY,last_holding_date=DUE).bid_reference is None
    assert advance(s,replace(e,intraday_exit_deadline=False),POLICY,last_holding_date=DUE).action=="HOLD"
    assert advance(s,e,POLICY,last_holding_date=DUE+timedelta(days=3)).action=="HOLD"
    pe=replace(s,side="PE",underlying_stop=110)
    assert advance(pe,e,POLICY,last_holding_date=DUE).action=="SELL_TO_CLOSE"

def test_late_exit_reference_is_unresolved_in_exchange_local_time():
    e=replace(evidence(),at=datetime(2026,12,4,20,tzinfo=timezone.utc))
    a=advance(state(),e,POLICY,last_holding_date=DUE)
    assert a.reason=="HOLDING_DEADLINE_MISSED" and a.bid_reference is None
    assert a.state.remaining_lots==0

def test_restart_requires_exact_contract_subscription_and_holding_policy():
    e=entry()
    u=Underlying("FIXTURE",1,"FIXTURE","STOCK")
    q=ListedOption(2,"FIXTURE","FIXTURE-CE","CE",100,date(2026,12,31),25)
    feed=SimpleNamespace(underlyings={1:u},contracts={2:q})
    def uncovered(row=e,f=feed):
        return Cycle._coverage(None,f,(("sid",row),))
    assert uncovered()==()
    assert uncovered(replace(e,last_holding_date=None))==("sid",)
    for change in ({"symbol":"WRONG"},{"side":"PE"},{"strike":110},
                   {"expiry":date(2027,1,31)},{"lot_size":50}):
        assert uncovered(f=SimpleNamespace(underlyings={1:u},
                                           contracts={2:replace(q,**change)}))==("sid",)
    assert uncovered(f=SimpleNamespace(underlyings={1:u},contracts={}))==("sid",)
