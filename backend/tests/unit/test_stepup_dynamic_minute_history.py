"""Control-flow and synthetic candle fixtures, not trading performance evidence."""
from datetime import datetime,timedelta
from unittest.mock import patch
from types import SimpleNamespace
import asyncio
import os

import pytest

from app.services import stepup_dynamic_minute_history as h

DAY="2026-12-11"


def candles(prices):
    start=datetime.fromisoformat(DAY+"T09:15:00+05:30")
    return [[(start+timedelta(minutes=i)).isoformat(),p,p,p,p,100] for i,p in enumerate(prices)]


def test_compact_grid_is_complete_and_does_not_invent_intrabar_path():
    raw=candles([100.0]*375)
    assert h.compact_bars(DAY,raw)=={"open":100.0,"closes":[100.0]*375}
    assert h.compact_bars(DAY,raw[:-1]) is None
    assert h.compact_bars(DAY,raw[:3]+raw[2:]) is None
    assert h.compact_bars(DAY,raw[:2]+raw[3:]) is None


def test_trend_never_reads_future_close():
    past=[100,101,102,103,104,105]
    assert h.trend(past,4)=={}
    assert h.trend(past+[500],5)==h.trend(past+[1],5)
    assert h.trend(past,5)["data_eligible"] is True


def test_peer_context_requires_persistence_and_excludes_candidate():
    refs={"own":"NSE:OWN","a":"NSE:A","b":"NSE:B"}
    rising={"data_eligible":True,"trend_ready":True,"trend_direction":"BUY","trend_return":.01}
    falling={**rising,"trend_direction":"SELL","trend_return":-.01}
    current={"NSE:OWN":falling,"NSE:A":rising,"NSE:B":rising}
    assert h.peer_state(current,current,refs,"own")[0]=="BUY"
    previous={k:falling for k in current}
    assert h.peer_state(current,previous,refs,"own")[0]=="TRANSITION"
    assert h.peer_state({"NSE:A":rising},current,refs,"own")[0]=="UNKNOWN"


def archive(scope="a"*24):
    return {"schema":h.SCHEMA,"policy":h.POLICY,"scope":scope,"day":DAY,
        "live_execution":False,"membership":"CURRENT_UNIVERSE_PROXY",
        "membership_as_of":"2026-12-14T01:00:00+05:30",
        "universe_fingerprint":"test","classification_digest":None,
        "candidate_count":1,"supported":{"NSE:NEW":{"symbol":"NEW","kind":"stock","identity":"own"}},
        "unsupported":{},"quarantined_count":0,"references":{},"sectors":{},"sector_coverage":None,
        "listings":{"NSE:NEW":{"token":123,"symbol":"NEW","kind":"stock"}},
        "bars":{},"errors":{},"report":None}


def test_dynamic_replay_explicit_type_and_no_live_admission():
    doc=archive()
    doc["bars"]["NSE:NEW"]={"open":100.0,"closes":[100.0]*375}
    # A stock outside legacy membership must be accepted by the real engine.
    result=h.replay(doc)
    assert result["candidate_covered"]==1
    assert result["row_count"]==0
    assert result["research_only"] is True
    assert result["actionable"] is False
    assert result["live_execution"] is False


def test_replay_never_treats_missing_market_context_as_qualified():
    doc=archive()
    doc["bars"]["NSE:NEW"]={"open":100.0,"closes":[100.0]*375}
    sample={"signal_id":"test","symbol":"NEW","direction":"BUY","watch_side":"CE",
        "qualified_at":DAY+"T09:17:00+05:30","ltp":101.0,"entry":100.0,"stop":97.0,
        "target":110.0,"transitions":1,"reward_risk":2.0,"momentum_r":.5,
        "data_eligible":False,"status":"HISTORICAL","outcome":"SESSION_END_CLOSE_PROXY"}
    with patch.object(h,"replay_completed_minutes",return_value=[sample]):
        result=h.replay(doc)
    assert result["context_counts"]["CONTEXT_UNAVAILABLE"]==1
    assert result["context_counts"]["QUALIFIED_PROXY"]==0
    assert result["rows"][0]["actionable"] is False
    assert result["rows"][0]["rank"] is None


def test_archive_checkpoint_and_passive_read_without_broker(tmp_path,monkeypatch):
    fd=os.open(tmp_path,os.O_RDONLY|os.O_DIRECTORY)
    try:
        monkeypatch.setattr(h,"MIN_FREE",0)
        doc=archive()
        h._save(fd,doc)
        assert h._read(fd,doc["scope"],DAY)==doc
        assert h.public(doc,DAY)["status"]=="RECOVERING"
        doc["errors"]["NSE:NEW"]="INCOMPLETE_MINUTE_GRID"
        h._save(fd,doc)
        assert h.public(h._read(fd,doc["scope"],DAY),DAY)["status"]=="FINALIZATION_PENDING"
        doc["report"]=h.replay(doc)
        h._save(fd,doc)
        assert h.public(h._read(fd,doc["scope"],DAY),DAY)["status"]=="PARTIAL"
        with pytest.raises(ValueError):
            h._read(fd,"b"*24,DAY)
        assert (tmp_path/(DAY+".json")).stat().st_mode&0o077==0
    finally:
        os.close(fd)


def test_get_does_not_replay_or_contact_broker(tmp_path,monkeypatch):
    acct=SimpleNamespace(id="account",last_login_at_ms=1)
    user=SimpleNamespace(user_id="owner",view="real")
    monkeypatch.setattr(h.signals,"_connection_reason",lambda user:(acct,None))
    monkeypatch.setattr(h,"_day",lambda day:datetime.fromisoformat(day).date())
    monkeypatch.setattr(h,"_open",lambda scope,create=False:os.open(tmp_path,os.O_RDONLY|os.O_DIRECTORY))
    def forbidden(*args,**kwargs):
        pytest.fail("archive read must not call broker, recompute, or write")
    monkeypatch.setattr(h.universe,"context",forbidden)
    monkeypatch.setattr(h,"replay",forbidden)
    monkeypatch.setattr(h,"_save",forbidden)
    result=asyncio.run(h.get(user,DAY,"account"))
    assert result["status"]=="NOT_RETAINED"
    assert result["live_execution"] is False
