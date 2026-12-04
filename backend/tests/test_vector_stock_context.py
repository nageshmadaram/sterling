from dataclasses import replace
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,GeometryPolicy
from app.engines.vector.weekly_study import StudyPolicy,weekly_study
from app.engines.vector.group_events import (GroupMembership,Move,EventRow,EventSnapshot,
    measure_group,event_for,earnings_event)

T=datetime(2026,12,4,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
W=timedelta(days=7)
H=timedelta(hours=1)

def test_group_uses_all_peers_and_synchronized_prices():
    members=tuple(GroupMembership(s,"GROUP",T-H,T+H,"fixture") for s in ("A","B","C"))
    moves=tuple(Move(s,T-H,T,T,100,p) for s,p in (("B",104),("C",102)))
    benchmark=Move("IDX",T-H,T,T,100,101)
    def run(rows=moves,group=members):
        return measure_group("A",group,rows,benchmark,T,coverage_verified=True,
                             min_peers=2,max_age_seconds=5)
    m=run()
    assert m and m.peers==2 and m.positive_fraction==1
    assert abs(m.relative_return_pct-2)<1e-8
    assert run(moves[:1]) is None
    assert run((moves[0],replace(moves[1],end=T-H/2))) is None
    assert run(group=(members[0],members[1],replace(members[2],known_at=T+H))) is None

def test_observed_earnings_not_schedule_or_future_data():
    row=EventRow("A",1,"EARNINGS_RELEASE",T-H,T-H,"exchange","record")
    s=EventSnapshot((row,),T,T+H,"fixture",True)
    def run(snapshot=s,token=1):
        return earnings_event(snapshot,"A",token,T,window_start=T-2*H)
    assert run().source_id=="exchange:record"
    assert run(token=2) is None
    assert run(replace(s,coverage_verified=False)) is None
    assert run(replace(s,rows=(replace(row,known_at=T-2*H),))) is None
    assert run(replace(s,rows=(replace(row,known_at=T+H),))) is None
    assert run(replace(s,rows=(row,row))) is None
    assert run(replace(s,valid_until=T)) is None

def weekly(prices):
    start=datetime(2026,6,1,tzinfo=T.tzinfo)
    starts=tuple(start+i*W for i in range(len(prices)))
    ends=tuple(t+timedelta(days=4,hours=15) for t in starts)
    bars=[]
    for i,(t,p) in enumerate(zip(starts,prices)):
        # Explicit expansion range at each historical trigger.
        width=1.5 if i%10==7 else .2
        bars.append(Closed(Bar(t,p,p+width,p-width,p,100),T))
    return Series(tuple(bars),W,T,starts,ends)

def test_weekly_study_repeated_disjoint_breakouts_and_incomplete_outcome():
    one=(98,100,90,100.1,96,100.2,99.5,102,106,110)
    two=tuple(x+20 for x in one)
    s=weekly(one+two)
    breadth=weekly(tuple(200+i for i in range(20)))
    geometry=GeometryPolicy("fixture",1,3,1,0.5,.8,6,.5,2)
    policy=StudyPolicy("fixture",7,2,2,5,.5,.1)
    result=weekly_study(s,breadth,geometry,policy,coverage_verified=True,underlying="A",token=1)
    assert result and result.nature.classification=="LINEAR",result
    assert result.nature.reviewed==2 and result.observed_at==T
    assert weekly_study(s,breadth,geometry,policy,coverage_verified=False,underlying="A",token=1) is None
    incomplete=weekly_study(weekly((one+two)[:-1]),weekly(tuple(200+i for i in range(19))),
                            geometry,policy,coverage_verified=True,underlying="A",token=1)
    assert incomplete and incomplete.nature.classification=="UNKNOWN"
    assert incomplete.episodes[-1].classification=="UNRESOLVED"
