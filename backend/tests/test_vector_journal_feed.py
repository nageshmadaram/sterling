"""Synthetic scope, ordering and feed-gap tests, not market evidence."""
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
from types import SimpleNamespace
import pytest

from app.engines.vector.journal import Entry,Progress,Journal
from app.engines.vector.kite_data import Underlying,ListedOption
from app.engines.vector.feed import Feed

T=1760000000000

def entry(**kwargs):
    data=dict(episode="verified-structure-fixture",underlying="FIXTURE",asset="STOCK",
              setup="ORB",horizon="INTRADAY",side="CE",token=2,contract="FIXTURE-CE",
              strike=100,expiry="2026-12-31",timestamp_ms=T,entry_deadline_ms=T+5000,
              entry_ask=10,entry_bid=9.9,underlying_at_signal=101,underlying_stop=99,
              units=25,revision="fixture")
    data.update(kwargs)
    return Entry(**data)

def test_journal_scope_dedup_restart_and_terminal_exit(tmp_path):
    path=tmp_path/"vector.sqlite3"
    j=Journal(path)
    a,new=j.admit("owner-a","account-a",entry())
    assert new
    assert j.admit("owner-a","account-a",entry())==(a,False)
    with pytest.raises(ValueError):
        j.admit("owner-a","account-a",entry(entry_ask=11))
    b,new=j.admit("owner-b","account-b",entry())
    assert new and a!=b
    with pytest.raises(ValueError):
        j.read_entry("owner-b","account-b",a)
    p=Progress(1,T+1000,"TRACKING","OBSERVED",10.1,102)
    assert j.append("owner-a","account-a",a,p)
    assert not j.append("owner-a","account-a",a,p)
    with pytest.raises(ValueError):
        j.append("owner-a","account-a",a,replace(p,option_bid=10.2))
    with pytest.raises(ValueError):
        j.append("owner-a","account-a",a,Progress(3,T+2000,"EXIT","STOP"))
    exit_event=Progress(2,T+2000,"EXIT","PIVOT_LOST")
    assert j.append("owner-a","account-a",a,exit_event)
    with pytest.raises(ValueError):
        j.append("owner-a","account-a",a,Progress(3,T+3000,"TRACKING","OBSERVED",10,101))
    rows=Journal(path).recent("owner-a","account-a")
    assert len(rows)==1 and rows[0]["latest"]["kind"]=="EXIT"
    assert rows[0]["latest"]["option_bid"] is None
    assert Journal(path).recent("owner-b","account-b")[0]["latest"] is None

def test_missing_history_is_not_empty_history(tmp_path):
    j=Journal(tmp_path/"missing.sqlite3")
    with pytest.raises(Exception):
        j.recent("owner-a","account-a")
    assert not j.path.exists()

def frame(seq,token,*,epoch=1,mode="full",stamp=T//1000,**kw):
    tick=dict(instrument_token=token,mode=mode,exchange_timestamp=stamp,
              tradable=True,last_price=101)
    tick.update(kw)
    return SimpleNamespace(sequence=seq,received_unix_ms=T,
                           snapshot=SimpleNamespace(epoch=epoch,tick=tick))

def test_feed_scope_freshness_and_gap_invalidation():
    f=Feed((Underlying("FIXTURE",1,"FIXTURE","STOCK"),),
           (ListedOption(2,"FIXTURE","FIXTURE-CE","CE",100,date(2026,12,31),25),))
    now=datetime.fromtimestamp(T/1000,timezone.utc)
    depth={"buy":[{"price":9.9,"quantity":25}],"sell":[{"price":10,"quantity":25}]}
    assert f.accept(frame(1,1))
    assert f.accept(frame(2,2,depth=depth))
    spot,quotes=f.paired(1,now,max_age=5,max_skew=2)
    assert spot and len(quotes)==1
    assert f.paired(1,now+timedelta(seconds=6),max_age=5,max_skew=2)==(None,())
    assert f.accept(frame(4,1))
    assert not f.paired(1,now,max_age=5,max_skew=2)[1]
    assert f.accept(frame(5,2,depth=depth))
    assert not f.accept(frame(6,2,mode="quote",depth=depth))
    assert not f.paired(1,now,max_age=5,max_skew=2)[1]
    assert f.accept(frame(7,2,epoch=2,depth=depth))
    assert f.paired(1,now,max_age=5,max_skew=2)==(None,())

def test_cross_scope_progress_rejected(tmp_path):
    j=Journal(tmp_path/"vector.sqlite3")
    sid,_=j.admit("owner-a","account-a",entry())
    with pytest.raises(ValueError):
        j.append("owner-b","account-b",sid,Progress(1,T+1000,"EXIT","STOP"))
