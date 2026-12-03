from dataclasses import replace
from datetime import datetime,timedelta,date
from zoneinfo import ZoneInfo
import pytest

from app.engines.vector.journal import Journal,Entry,Progress
from app.engines.vector.scanner import Scanner,ScanPolicy,Spot
from app.engines.vector.option_reference import ContractQuote
from app.engines.vector.lifecycle import Expansion
from app.engines.vector.position_management import Evidence,Policy
from app.engines.vector.managed import observe

T=datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
P=Policy("fixture",0.5,5)

def scanner(path):
    return Scanner(Journal(path),"owner","account",ScanPolicy("fixture",5,2,5,3))

def entry():
    return Entry("episode","FIXTURE","STOCK","BURST","BURST","CE",2,
                 "FIXTURE-CE",100,"2026-12-31",int(T.timestamp()*1000),
                 int(T.timestamp()*1000)+5000,10,9.9,101,99,75,"fixture",
                 lot_size=25,underlying_token=1)

def observation(at,**kw):
    d=dict(at=at,spot=999,bid=999,fresh_paired_book=True,bid_quantity=999,
           pivot_lost=False,strength_confirmed=True,expansion=Expansion.STRONG,
           entry_session_ending=False,intraday_exit_deadline=False,sessions_held=1,
           proposed_structural_trail=None,trail_confirmed=False,protection_feasible=True)
    d.update(kw)
    return Evidence(**d)

def prices(at,spot=105,bid=12,token=1):
    return (Spot("FIXTURE",token,spot,at,at),
            ContractQuote(2,"FIXTURE","FIXTURE-CE","CE",100,date(2026,12,31),
                          25,bid,bid+0.1,100,100,at,at))

def test_restart_preserves_partial_protection_and_terminal_state(tmp_path):
    path=tmp_path/"vector.sqlite3"
    s=scanner(path)
    sid,_=s.journal.admit(s.owner,s.account,entry())
    a=observe(s,sid,observation(T+M),*prices(T+M),P,max_age_seconds=5)
    assert a.kind=="PARTIAL" and a.option_bid==12
    assert a.management["state"]["remaining_lots"]==2
    s=scanner(path)
    b=observe(s,sid,observation(T+2*M,entry_session_ending=True),
              *prices(T+2*M),P,max_age_seconds=5)
    assert b.kind=="PROTECTION" and b.management["state"]["option_protection_reference"]==10
    s=scanner(path)
    c=observe(s,sid,observation(T+3*M,proposed_structural_trail=103,trail_confirmed=True),
              *prices(T+3*M),P,max_age_seconds=5)
    assert c.management["state"]["underlying_stop"]==103
    d=observe(scanner(path),sid,observation(T+4*M),*prices(T+4*M,spot=102),P,max_age_seconds=5)
    assert d.kind=="EXIT" and d.management["lots"]==2
    with pytest.raises(ValueError,match="terminal"):
        observe(scanner(path),sid,observation(T+5*M),*prices(T+5*M),P,max_age_seconds=5)

def test_wrong_token_or_missing_book_never_records_fictional_prices(tmp_path):
    s=scanner(tmp_path/"vector.sqlite3")
    sid,_=s.journal.admit(s.owner,s.account,entry())
    a=observe(s,sid,observation(T+M),*prices(T+M,token=99),P,max_age_seconds=5)
    assert a.kind=="UNCONFIRMED" and a.option_bid is None
    b=observe(s,sid,observation(T+2*M,pivot_lost=True),None,None,P,max_age_seconds=5)
    assert b.kind=="EXIT" and b.option_bid is None

def test_scope_and_policy_mismatch_are_rejected(tmp_path):
    s=scanner(tmp_path/"vector.sqlite3")
    sid,_=s.journal.admit(s.owner,s.account,entry())
    observe(s,sid,observation(T+M),*prices(T+M),P,max_age_seconds=5)
    with pytest.raises(ValueError,match="policy mismatch"):
        observe(s,sid,observation(T+2*M),*prices(T+2*M),
                replace(P,partial_fraction=0.25),max_age_seconds=5)
    with pytest.raises(ValueError,match="cannot mix"):
        s.journal.append(s.owner,s.account,sid,Progress(2,int((T+2*M).timestamp()*1000),
                         "TRACKING","LEGACY",12,105))
    other=Scanner(s.journal,"other","account",s.policy)
    with pytest.raises(ValueError,match="unavailable"):
        observe(other,sid,observation(T+2*M),*prices(T+2*M),P,max_age_seconds=5)
