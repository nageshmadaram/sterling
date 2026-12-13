from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from app.engines.gti_approx import Bar, profile, replay, _target

IST=ZoneInfo("Asia/Kolkata")
def bar(t, o=100, h=102, l=98, c=101, v=10):
    return Bar(t,o,h,l,c,v)

def test_profile_tie_and_zero_volume():
    t=datetime(2026,12,1,9,15,tzinfo=IST)
    a=bar(t,100,100,100,100,0)
    b=bar(t+timedelta(minutes=5),110,110,110,110,0)
    poc,val,vah=profile([a,b],30)
    assert val==100
    assert poc<101
    assert vah>110

def test_reject_duplicate_and_unconfirmed():
    t=datetime(2026,12,1,9,15,tzinfo=IST)
    a=bar(t)
    with pytest.raises(ValueError,match="unconfirmed"):
        replay([a],interval=5,as_of=t)
    with pytest.raises(ValueError,match="duplicate"):
        replay([a,a],interval=5,as_of=t+timedelta(minutes=5))

def test_missing_bar_fails_closed():
    t=datetime(2026,12,1,9,15,tzinfo=IST)
    with pytest.raises(ValueError,match="missing"):
        replay([bar(t),bar(t+timedelta(minutes=10))],interval=5,as_of=t+timedelta(minutes=15))

def test_warmup_blocks_signals():
    t=datetime(2026,12,1,9,15,tzinfo=IST)
    result=replay([bar(t)],interval=5,as_of=t+timedelta(minutes=5))
    assert result["live_execution"] is False
    assert result["sessions"][0]["no_trade"]
    assert result["sessions"][0]["signals"]==[]

def test_nearest_target_or_fallback():
    assert _target(1,100,90,[(120,125),None,None,None],[],20)==(120,"zone")
    assert _target(1,100,90,[(105,110),None,(120,125),None],[],20)==(117,"RR")
