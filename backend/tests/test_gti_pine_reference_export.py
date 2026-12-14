from datetime import date,datetime,time,timedelta
import pytest
from app.engines.gti_approx import IST
from scripts import gti_pine_reference_export as x

class Rows(list):
    fieldnames=["time","open","high","low","close"]+[x.MARKER+n for n in (
        "active","bar_index","interval","chart_ok","alt_volume","volume","compression",
        "bias","no_trade","skipped","atr","weekly_poc","side","kind","zone",
        "entry","stop","target","exit","exit_price","default_rules")]

def rows():
    out=Rows()
    first=date(2026,11,1)
    for d in range(15):
        day=first+timedelta(days=d)
        for i in range(75):
            t=datetime.combine(day,time(9,15),IST)+timedelta(minutes=5*i)
            r=dict(time=t.isoformat(),open="25000",high="25010",low="24990",close="25005")
            vals=dict(active=1,bar_index=len(out),interval=5,chart_ok=1,alt_volume=1,
                volume=100,compression=0,bias=0,no_trade=1,skipped=0,atr=100,weekly_poc=25000,
                side="",kind="",zone="",entry="",stop="",target="",exit="",exit_price="",default_rules=1)
            r.update({x.MARKER+k:str(v) for k,v in vals.items()})
            out.append(r)
    return out,first+timedelta(days=14)

def test_complete_export_fixture(monkeypatch):
    monkeypatch.setattr(x,"regular",lambda _:True)
    r,d=rows()
    fixture=x.convert(r,5,d,d,"synthetic adapter test")
    assert len(fixture["bars"])==1125
    assert fixture["expected_sessions"][0]["signals"]==[]

@pytest.mark.parametrize("field,value,match",[
    ("bar_index","10","bar zero"),("chart_ok","0","standard chart"),
    ("interval","3","timeframe"),("default_rules","0","defaults")])
def test_reject_wrong_chart_or_truncated_history(monkeypatch,field,value,match):
    monkeypatch.setattr(x,"regular",lambda _:True)
    r,d=rows()
    r[0][x.MARKER+field]=value
    with pytest.raises(ValueError,match=match):
        x.convert(r,5,d,d,"synthetic adapter test")
