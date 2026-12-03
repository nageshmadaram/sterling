from dataclasses import replace
from datetime import datetime,timedelta,date,time
from zoneinfo import ZoneInfo
from app.engines.vector import Regime
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,Base,Break
from app.engines.vector.environment import evaluate_environment
from app.engines.vector.watchlists import metrics,Watchlist,scan_membership,midmarket_due

IST=ZoneInfo("Asia/Kolkata")
T=datetime(2026,12,3,9,15,tzinfo=IST)
D=timedelta(minutes=25)

def series(closes):
    bars=tuple(Closed(Bar(T+i*D,v,v+1,v-1,v,None),T+(i+1)*D)
               for i,v in enumerate(closes))
    return Series(bars,D,bars[-1].known_at,tuple(x.bar.start for x in bars))

def structural(s,i,*,volume=True):
    row=s.bars[i]
    b=Base("fixture","HORIZONTAL_CONTRACTION",0,3,99,0,90,(5,2),
           volume,s.bars[i-1].known_at,"UP")
    return Break(b,99,90,row.bar.close,row.known_at,"UP")

def environment(s,breaks,**kwargs):
    options=dict(index_identity="fixture-breadth",expected_index="fixture-breadth",
                 confirmation_bars=2,max_age_seconds=1800,now=s.as_of,
                 calendar_verified=True,volume_source_verified=True)
    options.update(kwargs)
    return evaluate_environment(s,breaks,**options)

def test_confirmed_regime_persists_and_raw_opposite_cross_revokes():
    s=series((110,108,106,104,100,110,112))
    b={s.bars[5].bar.start:structural(s,5)}
    assert environment(s,b).regime is Regime.BULL
    assert environment(s,{}).regime is Regime.UNKNOWN
    opposite=series((110,108,106,104,100,110,112,95))
    assert environment(opposite,b).regime is Regime.UNKNOWN

def test_volume_and_identity_are_not_silently_substituted():
    s=series((110,108,106,104,100,110))
    b={s.bars[5].bar.start:structural(s,5)}
    assert environment(s,b,volume_source_verified=False).regime is Regime.UNKNOWN
    assert environment(s,b,index_identity="different").regime is Regime.UNKNOWN
    assert environment(s,b,now=s.as_of+timedelta(hours=1)).regime is Regime.UNKNOWN
    assert environment(s,{s.bars[5].bar.start:structural(s,5,volume=None)}).regime is Regime.UNKNOWN

def test_bulk_bootstrap_cannot_backdate_cross():
    s=series((110,108,106,104,100,110))
    b={s.bars[5].bar.start:structural(s,5)}
    bulk=replace(s,bars=tuple(replace(r,known_at=s.as_of) for r in s.bars))
    assert environment(bulk,b).regime is Regime.UNKNOWN

def test_prior_and_later_structure_confirm_same_cross():
    prior=series((120,118,116,114,110,112,120))
    b={prior.bars[5].bar.start:structural(prior,5)}
    assert environment(prior,b).regime is Regime.BULL
    later=series((110,108,106,104,100,110,112))
    base=structural(later,6)
    base=replace(base,base=replace(base.base,confirmed_at=later.bars[4].known_at))
    assert environment(later,{later.bars[6].bar.start:base}).regime is Regime.BULL

def test_distinct_daily_volume_windows_and_watchlist_lanes():
    first=date(2026,11,3)
    dates=tuple(first+timedelta(days=i) for i in range(30))
    # Synthetic calendar coverage for formula tests only, not an NSE calendar.
    starts=tuple(datetime.combine(d,time(0),IST) for d in dates)
    ends=tuple(datetime.combine(d,time(15,30),IST) for d in dates)
    day_start=datetime.combine(date(2026,12,3),time(9,15),IST)
    M=timedelta(minutes=1)
    daily=Series(tuple(Closed(Bar(t,100,105,99,100+i/10,100 if i<10 else 200),day_start)
                       for i,t in enumerate(starts)),
                 timedelta(days=1),day_start,starts,ends)
    day=Series((Closed(Bar(day_start,107,109,106,108,350),day_start+M),),
               M,day_start+M,(day_start,))
    now=day.as_of
    m=metrics("FIXTURE",daily,day,now,previous_session=dates[-1],calendar_verified=True)
    assert m and m.rvol20==1.75 and m.rvol30>2
    w=Watchlist(day_start,day_start+timedelta(hours=6),frozenset({"FIXTURE"}),
               frozenset({"FIXTURE"}),frozenset(),frozenset(),"fixture")
    lanes=scan_membership(m,w,now,max_age_seconds=90)
    assert "LEADER_READY_OR_NEAR_READY" in lanes and "MIDMARKET_RVOL30" in lanes
    assert "FOLLOW_THROUGH_RVOL20" not in lanes
    assert not scan_membership(m,w,now+timedelta(minutes=2),max_age_seconds=90)
    assert metrics("FIXTURE",daily,day,now,previous_session=dates[-2],calendar_verified=True) is None

def test_midmarket_scan_cadence():
    assert not midmarket_due(T+timedelta(minutes=29),T,None,cadence_minutes=20)
    assert midmarket_due(T+timedelta(minutes=30),T,None,cadence_minutes=20)
    assert not midmarket_due(T+timedelta(minutes=40),T,T+timedelta(minutes=30),cadence_minutes=20)
