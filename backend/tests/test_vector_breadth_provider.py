from datetime import datetime,timedelta,time
from dataclasses import replace
from zoneinfo import ZoneInfo
import pytest
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed,Series,GeometryPolicy
from app.engines.vector.kite_data import Underlying
from app.engines.vector.breadth_provider import BreadthBuffer,VolumeObservation,STEP,BUCKET

T=datetime(2026,12,4,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
GRID=tuple(T+i*STEP for i in range(75))
BINDING=Underlying("NIFTY MIDSMALLCAP 400",123,"", "INDEX")
GEOMETRY=GeometryPolicy("fixture",1,3,1,1,.8,2,.1,1.1)

def buffer(**kwargs):
    args=dict(volume_source_id="verified-fixture",geometry=GEOMETRY,base_bars=6,
              trading_day=lambda d,e:True,special_session=lambda d:None,
              close_time=lambda d,e:time(15,30))
    args.update(kwargs)
    return BreadthBuffer(BINDING,GRID,**args)

def inputs(n,at,*,source="verified-fixture"):
    starts=GRID[:n]
    prices=Series(tuple(Closed(Bar(t,100,101,99,100,None),at) for t in starts),
                  STEP,at,starts)
    volume=tuple(VolumeObservation(t,at,10,source) for t in starts)
    return prices,volume

def test_aggregation_preserves_receipt_and_actual_volume():
    b=buffer()
    at=T+BUCKET+timedelta(seconds=3)
    snap=b.ingest(*inputs(5,at),at)
    assert snap.series.bars[0].bar.volume==50
    assert snap.series.bars[0].known_at==at
    assert snap.series.interval==BUCKET and snap.breaks=={}
    later=T+2*BUCKET+timedelta(seconds=3)
    snap=b.ingest(*inputs(10,later),later)
    assert [r.known_at for r in snap.series.bars]==[at,later]

def test_bulk_bootstrap_does_not_invent_cross():
    b=buffer()
    at=T+8*BUCKET+timedelta(seconds=3)
    snap=b.ingest(*inputs(40,at),at)
    assert all(x.known_at==at for x in snap.series.bars)
    assert not snap.breaks
    assert b.environment(at,confirmation_bars=2,max_age_seconds=1500).regime.value=="UNKNOWN"

def test_missing_volume_and_wrong_source_fail_closed():
    at=T+BUCKET+timedelta(seconds=3)
    b=buffer()
    p,v=inputs(5,at)
    assert b.ingest(p,v[:-1],at) is None and b.blocked
    b=buffer()
    assert b.ingest(*inputs(5,at,source="unapproved"),at) is None
    assert b.reason=="BREADTH_VOLUME_UNVERIFIED"

def test_revision_and_truncation_block():
    at=T+BUCKET+timedelta(seconds=3)
    p,v=inputs(5,at)
    b=buffer()
    assert b.ingest(p,v,at)
    assert b.ingest(p,(replace(v[0],volume=11),*v[1:]),at) is None
    assert b.reason=="BREADTH_HISTORY_REVISED"
    b=buffer()
    assert b.ingest(p,v,at)
    assert b.ingest(*inputs(4,at),at) is None
    assert b.reason=="BREADTH_HISTORY_TRUNCATED"

def test_unknown_calendar_refused():
    with pytest.raises(ValueError,match="unknown breadth trading day"):
        buffer(trading_day=lambda d,e:None)

def test_missing_grid_slot_refused():
    with pytest.raises(ValueError,match="incomplete breadth session calendar"):
        BreadthBuffer(BINDING,GRID[:-1],volume_source_id="verified-fixture",
            geometry=GEOMETRY,base_bars=6,trading_day=lambda d,e:True,
            special_session=lambda d:None,close_time=lambda d,e:time(15,30))

def test_unfinished_bucket_is_not_emitted():
    b=buffer()
    at=T+STEP*4+timedelta(seconds=3)
    assert b.ingest(*inputs(4,at),at) is None
    assert not b.blocked
