from dataclasses import replace
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

from app.engines.vector.candles import Session,SampledBars,aggregate_authoritative
from app.engines.vector.features import Bar
from app.engines.vector.structure import Closed
from app.engines.vector.scanner import Spot
from app.engines.vector.evidence import episode_key

T=datetime(2026,12,3,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
S=Session(T,T+timedelta(hours=6))

def spot(seconds,price=100):
    at=T+timedelta(seconds=seconds)
    return Spot("FIXTURE",1,price,at,at)

def test_sampled_bars_discard_initial_bucket_and_never_certify_volume():
    b=SampledBars(1,S,30)
    assert b.accept(spot(5)) is None
    assert b.accept(spot(30,101)) is None
    assert b.accept(spot(40,104)) is None
    assert b.accept(spot(50,99)) is None
    result=b.accept(spot(60,102))
    assert result is not None and result.samples==3
    assert result.closed.bar.open==101 and result.closed.bar.high==104
    assert result.closed.bar.low==99 and result.closed.bar.close==99
    assert result.closed.bar.volume is None
    assert result.closed.known_at==T+timedelta(seconds=60)
    assert not result.authoritative_ohlc and not result.volume_verified

def test_gaps_and_out_of_order_samples_reset():
    b=SampledBars(1,S,30)
    for i in (0,30,60):
        b.accept(spot(i))
    assert len(b.closed)==1
    assert b.accept(spot(120)) is None
    assert not b.closed
    assert b.accept(spot(150)) is None
    assert b.accept(spot(180)) is not None
    assert b.accept(spot(170)) is None and not b.closed

def rows():
    return tuple(Closed(Bar(T+timedelta(minutes=i),100+i,102+i,99+i,101+i,100),
                        T+timedelta(minutes=i+1,seconds=1)) for i in range(3))

def test_aggregate_only_complete_authoritative_constituents():
    r=rows()
    now=T+timedelta(minutes=3,seconds=1)
    actual=aggregate_authoritative(r,60,180,S,now)
    assert len(actual)==1
    b=actual[0]
    assert (b.bar.open,b.bar.high,b.bar.low,b.bar.close,b.bar.volume)==(100,104,99,103,300)
    assert b.known_at==now
    assert not aggregate_authoritative(r[:-1],60,180,S,now)
    assert not aggregate_authoritative(r+(r[-1],),60,180,S,now)
    assert not aggregate_authoritative(r,60,180,S,now-timedelta(seconds=1))
    missing=r[:2]+(replace(r[-1],bar=replace(r[-1].bar,volume=None)),)
    assert aggregate_authoritative(missing,60,180,S,now)[0].bar.volume is None

def test_episode_identity_not_playbook_specific():
    a=episode_key("FIXTURE","UP",T,"frozen-base")
    assert a==episode_key("FIXTURE","UP",T,"frozen-base")
    assert a!=episode_key("FIXTURE","DOWN",T,"frozen-base")
    assert a!=episode_key("FIXTURE","UP",T+timedelta(minutes=1),"frozen-base")
    assert a!=episode_key("FIXTURE","UP",T,"fresh-base")
