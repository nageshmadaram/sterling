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


@pytest.mark.parametrize("side,opening,high,low,stop,target,expected",[
    (-1,140,150,90,130,100.3,("SL",140)),
    (1,80,120,75,90,110,("SL",80)),
    (-1,95,150,90,130,100.3,("TP",95)),
    (1,120,125,80,90,110,("TP",120)),
    (1,100,120,80,90,110,("SL",90)),
    (-1,119,150,90,130,100.3,("SL",130)),
])
def test_index_exit_gap_precedes_ambiguity(side,opening,high,low,stop,target,expected):
    from app.engines.gti_approx import index_exit
    assert index_exit(bar(datetime(2026,12,1,9,15,tzinfo=IST),opening,high,low,opening),side,stop,target)==expected

def test_account_universe_suitability_no_fallback():
    from app.services.gti_approx_universe import suitability
    from app.services.strategy_universe import default_config
    def item(key,symbol,kind="index"):
        return dict(key=key,symbol=symbol,name=symbol,kind=kind,exchange="NSE",
                    segments=["NSE","NFO"],quote_supported=True,option_eligible=True,
                    default_selected=True,option_families=[dict(exchange="NFO",name=symbol,paired_options=True)])
    cat={"NSE:NIFTY 50":item("NSE:NIFTY 50","NIFTY 50"),
         "NSE:NIFTY BANK":item("NSE:NIFTY BANK","NIFTY BANK")}
    c=default_config()
    assert suitability(cat,c,{})["supported_keys"]==["NSE:NIFTY 50"]
    assert suitability(cat,c,{})["unsupported_count"]==1
    c["exclude"]=["NSE:NIFTY 50"]
    result=suitability(cat,c,{})
    assert result["supported_keys"]==[] and result["unsupported_count"]==1
    c["exclude"]=[];c["mode"]="custom";c["include"]=["NSE:NIFTY BANK"]
    assert suitability(cat,c,{})["supported_keys"]==[]
    c["include"]=["NSE:NIFTY 50"];c["segments"]=["NSE"]
    assert suitability(cat,c,{})["supported_keys"]==[]
