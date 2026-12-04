from dataclasses import replace
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
import pytest

from app.engines.vector.candles import Session
from app.engines.vector.session_policy import SessionPolicy,Timing

IST=ZoneInfo("Asia/Kolkata")
START=datetime(2026,12,7,9,15,tzinfo=IST)
END=START.replace(hour=15,minute=40)
P=SessionPolicy(Session(START,END),300)

# Synthetic schedule only; actual calendar integration is separately tested.
def trading(d,exchange):
    return d.weekday()<5

def close(d,exchange):
    return time(15,40)

def special(d):
    return None

def ms(d):
    return int(d.timestamp()*1000)

def test_regular_session_and_explicit_cutoff():
    P.verify(trading_day=trading,close_time=close,special=special)
    assert P.timing(ms(START),END-timedelta(seconds=301),
                    trading_day=trading,special=special)==Timing(1,False,False)
    assert P.timing(ms(START),END-timedelta(seconds=300),
                    trading_day=trading,special=special)==Timing(1,True,True)
    assert P.timing(ms(START-timedelta(days=3)),END-timedelta(seconds=300),
                    trading_day=trading,special=special)==Timing(2,False,True)

def test_unverified_session_fails_closed():
    for p in (replace(P,exit_buffer_seconds=0),
              replace(P,session=Session(START,END-timedelta(minutes=10)))):
        with pytest.raises(ValueError):
            p.verify(trading_day=trading,close_time=close,special=special)
    with pytest.raises(ValueError):
        P.verify(trading_day=trading,close_time=close,special=lambda d:object())
    with pytest.raises(ValueError):
        P.timing(ms(START),START,trading_day=lambda d,e:None,special=special)
    with pytest.raises(ValueError):
        P.timing(ms(START+timedelta(minutes=1)),START,trading_day=trading,special=special)
    with pytest.raises(ValueError):
        P.timing(ms(START),END,trading_day=trading,special=special)
