from datetime import date,datetime,timedelta
import pytest
from app.engines.gti_approx import IST
from app.engines.gti_approx_options import Contract
from app.services import gti_approx_archive as a, gti_approx_research as r
from app.services.gti_approx_collector import phase

DAY=date(2026,12,14)
START=datetime(2026,12,14,10,0,tzinfo=IST)
END=START+timedelta(minutes=5)
CUTOFF=START.replace(hour=15,minute=24)
C=Contract("NFO:NIFTY26DEC24950CE",1,"NIFTY",DAY,24950,"CE",65)
SNAP=(START.replace(hour=9),[C],"abc")
def base():
    return dict(research_only=True,live_execution=False,as_of=CUTOFF.isoformat(),
        session=dict(date=str(DAY),signals=[dict(signal_at=START.isoformat(),zone="daily_demand",
        side="CE",entry=25000,status="CLOSED",exit_bar=START.isoformat())]))
def payload():
    return {"candles":[[(START+timedelta(minutes=i)).isoformat(),100+i,102+i,98+i,101+i,100] for i in range(6)]}
def doc():
    return dict(schema=a.SCHEMA,interval=5,base=base(),catalog_sha256=SNAP[2],
        captured_at=CUTOFF.isoformat(),windows=[dict(signal_at=START.isoformat(),
        zone="daily_demand",contract_symbol=C.symbol,payload=payload())])

def test_archived_replay_without_current_broker_or_token():
    result=a.evaluate(doc(),SNAP,40,1)
    assert result["modeled_count"]==1
    assert result["complete_net_pnl"]==155
    assert result["live_execution"] is False

def test_archive_missing_minute_rejected():
    d=doc()
    d["windows"][0]["payload"]["candles"].pop(2)
    with pytest.raises(ValueError,match="missing or duplicate"):
        a.evaluate(d,SNAP,40,1)

def test_archive_catalog_mismatch_rejected():
    with pytest.raises(ValueError,match="catalog mismatch"):
        a.evaluate(doc(),(SNAP[0],SNAP[1],"different"),40,1)

def test_archive_immutable_scope_interval(tmp_path,monkeypatch):
    monkeypatch.setattr(r,"state_path",lambda _:tmp_path/"db.sqlite")
    monkeypatch.setattr(a,"require_space",lambda:None)
    original=a.save("a",doc())
    changed=doc()
    changed["captured_at"]=(CUTOFF+timedelta(minutes=1)).isoformat()
    assert a.save("a",changed)==original
    assert a.load("b",DAY,5) is None
    assert a.load("a",DAY,3) is None

def test_schedule_windows():
    assert phase(START.replace(hour=9,minute=0))=="catalog"
    assert phase(START.replace(hour=15,minute=24))=="archive"
    assert phase(START) is None
    assert phase(START.replace(hour=15,minute=30)) is None
