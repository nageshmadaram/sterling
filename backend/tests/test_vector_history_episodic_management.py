from dataclasses import replace
from datetime import date,datetime,timedelta,time
from zoneinfo import ZoneInfo

from app.engines.vector.context import Nature
from app.engines.vector.history import TradingDay,parse_daily,completed_weeks,daily_rvol
from app.engines.vector.kite_data import Underlying
from app.engines.vector.episodic import EPContext,classify,ep_entry
from app.engines.vector.playbook_patterns import EarningsEvent
from app.engines.vector.entry_features import ORBTrigger
from app.engines.vector.structure import Closed,Series
from app.engines.vector.features import Bar
from app.engines.vector.position_management import Policy,PositionState,Evidence,advance
from app.engines.vector.lifecycle import Expansion

IST=ZoneInfo("Asia/Kolkata")
T=datetime(2026,12,3,10,0,tzinfo=IST)
M=timedelta(minutes=1)


def test_daily_weekly_coverage_and_index_volume_unknown():
    first=date(2026,11,23)
    days=tuple(TradingDay(first+timedelta(days=i),
                   datetime.combine(first+timedelta(days=i),time(15,15),IST))
               for i in (0,1,2,3,4,7,8,9,10,11))
    raw={"candles":[[d.day.isoformat()+"T00:00:00+05:30",100,103,99,102,100]
                    for d in days]}
    now=days[-1].close+M
    b=Underlying("FIXTURE",1,"FIXTURE","STOCK")
    s=parse_daily(raw,b,days,now,price_basis_verified=True,provider_close_verified=True)
    assert s is not None
    w=completed_weeks(s,days,first,first+timedelta(days=13))
    assert w is not None and len(w.bars)==2 and w.bars[-1].bar.volume==500
    assert w.bars[-1].known_at==now
    assert parse_daily(raw,b,days,now,price_basis_verified=False,provider_close_verified=True) is None
    assert parse_daily(raw,b,days,days[-1].close-M,price_basis_verified=True,provider_close_verified=True) is None
    assert parse_daily({"candles":raw["candles"][:-1]},b,days,now,price_basis_verified=True,provider_close_verified=True) is None
    idx=parse_daily(raw,replace(b,asset="INDEX"),days,now,price_basis_verified=True,provider_close_verified=True)
    assert idx is not None and all(x.bar.volume is None for x in idx.bars)
    assert daily_rvol(200,s,now.date(),20) is None


def context():
    event=EarningsEvent("FIXTURE",T-timedelta(days=1),T-timedelta(days=1),"fixture")
    return EPContext("FIXTURE",T,event,True,Nature("LINEAR",3,3,0,0),
                     True,False,False,True,T-M,"fixture")


def test_ep_sip_classification_is_not_universal_intraday_fallback():
    c=context()
    assert classify(c).classification=="SWING_EP"
    assert classify(replace(c,extended=True)).classification=="SIP"
    assert classify(replace(c,opening_near_resistance=True)).classification=="AVOID"
    assert classify(replace(c,immediate_room=None)).classification=="UNKNOWN"
    assert classify(replace(c,fresh_daily_base=False)).classification=="UNKNOWN"
    assert classify(replace(c,nature=Nature("CHOPPY",3,0,0,3))).classification=="SIP"


def test_ep_entry_uses_only_known_day_low():
    start=T-4*M
    rows=tuple(Closed(Bar(start+i*M,100,103,98+i/2,102,100),start+(i+1)*M)
               for i in range(4))
    s=Series(rows,M,T,tuple(x.bar.start for x in rows))
    o=ORBTrigger(101,99,102,T)
    e=ep_entry(context(),o,s,start,opening_minutes=3)
    assert e and e.setup=="SWING_EP" and e.invalidation==98
    assert ep_entry(context(),o,s,start,opening_minutes=1) is None


def state(lots=3):
    return PositionState("fixture","CE","BURST",lots,lots,25,10,99,None,False,T)


def evidence(**kw):
    d=dict(at=T+M,spot=105,bid=12,fresh_paired_book=True,bid_quantity=100,
           pivot_lost=False,strength_confirmed=True,expansion=Expansion.STRONG,
           entry_session_ending=False,intraday_exit_deadline=False,sessions_held=1,
           proposed_structural_trail=None,trail_confirmed=False,protection_feasible=True)
    d.update(kw)
    return Evidence(**d)


def test_partial_whole_lots_protection_and_terminal_stop():
    p=Policy("fixture",0.5,5)
    s=state()
    a=advance(s,evidence(),p)
    assert a.action=="SELL_PARTIAL" and a.lots==1 and a.state.remaining_lots==2
    assert advance(state(1),evidence(),p).action=="HOLD"
    b=advance(a.state,evidence(at=T+2*M,entry_session_ending=True),p)
    assert b.action=="PROTECT_AT_ENTRY_REFERENCE" and b.state.option_protection_reference==10
    c=advance(b.state,evidence(at=T+3*M,spot=98,bid=None,fresh_paired_book=False),p)
    assert c.action=="SELL_TO_CLOSE" and c.lots==2 and c.bid_reference is None
    assert c.state.remaining_lots==0


def test_weak_expansion_and_tighten_only():
    p=Policy("fixture",0.5,5)
    s=state()
    weak=evidence(entry_session_ending=True,expansion=Expansion.WEAK)
    assert advance(s,weak,p).action=="SELL_TO_CLOSE"
    alt=advance(s,weak,replace(p,weak_expansion_reduce_two_thirds=True))
    assert alt.lots==2 and alt.state.remaining_lots==1 and alt.state.awaiting_fresh_setup
    t=advance(s,evidence(proposed_structural_trail=103,trail_confirmed=True),p)
    assert t.action=="TIGHTEN_STRUCTURAL_TRAIL" and t.state.underlying_stop==103
    assert advance(t.state,evidence(at=T+2*M,proposed_structural_trail=100,trail_confirmed=True,
                                   strength_confirmed=False),p).state.underlying_stop==103
