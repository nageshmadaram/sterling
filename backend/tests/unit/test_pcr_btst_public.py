import json
import httpx
import pytest
from app.services import pcr_btst_public as p, pcr_foreground_btst as btst

now=p.datetime(2027,1,1,15,30,tzinfo=p.store.IST)
rows=[dict(symbol=f"S{i}",isin=f"IN{i:010}",series="EQ",industry="Test") for i in range(50)]
status=json.dumps(dict(updated="2027-01-01 15:00 IST",parts={"events":"ok"}))
csv="date,symbol,kind,text\n2027-01-04,S1,board,Results\n2027-01-05,S2,ex,Dividend\n"


def membership(items):
    return json.dumps(dict(meta=dict(source=dict(name="NSE index constituents",retrieved=now.isoformat())),
                           data=dict(id="nifty-50",count=50,members=items)))


@pytest.mark.asyncio
async def test_public_screen(monkeypatch):
    root=p.ROOT+"a"*40+"/"
    files={p.MEMBERS:membership(rows),p.HEAD:json.dumps({"sha":"a"*40}),
           root+"status.json":status,root+"events/events.csv":csv}
    def get(req):
        assert "authorization" not in req.headers
        return httpx.Response(200,text=files[str(req.url)])
    async with httpx.AsyncClient(transport=httpx.MockTransport(get)) as client:
        snap=await p.fetch(client,now)
        files[root+"events/events.csv"]=csv.split("2027-01-05")[0]
        assert (await p.fetch(client,now)).updated is None
    monkeypatch.setenv(p.ENV,"1")
    monkeypatch.setattr(p,"_snapshot",snap)
    monkeypatch.setattr(p,"_next",p.time.monotonic()+30)
    monkeypatch.setattr(btst,"next_session",lambda *_:"2027-01-04")
    master=[dict(exchange="NSE",segment="NSE",instrument_type="EQ",tradingsymbol=r["symbol"],
                 instrument_token=i+1) for i,r in enumerate(rows)]
    assert p.precheck(master,now)=="known_event"
    assert p.precheck(master[:-1],now)=="mapping"
    assert p.summary(now)["upcoming"][0]["symbol"]=="S1"
    monkeypatch.setattr(btst,"next_session",lambda *_:"2027-01-02")
    assert p.precheck(master,now)=="unconfirmed"
    assert p.summary(now)["clearance"] is False
    monkeypatch.delenv(p.ENV)
    assert p.summary(now) is None


def test_reject_invalid():
    for items in [rows[:-1],rows[:-1]+rows[:1]]:
        with pytest.raises(ValueError):
            p.constituents(membership(items),now)
    later=now+p.timedelta(days=8)
    with pytest.raises(ValueError):
        p.constituents(membership(rows),later)
    with pytest.raises(ValueError):
        p.calendar(status,csv,set(),later)


@pytest.mark.asyncio
async def test_single_refresh(monkeypatch):
    calls=[]
    async def run():
        calls.append(True)
    monkeypatch.setattr(p,"_refresh",run)
    monkeypatch.setattr(p,"_job",None)
    monkeypatch.setenv(p.ENV,"1")
    p.refresh()
    p.refresh()
    await p._job
    assert calls==[True]


def test_bse_screen_isolated_and_expires(monkeypatch):
    assert len(p.SENSEX)==30 and "SHRIRAMFIN" in p.SENSEX and "TRENT" not in p.SENSEX
    events=((p.date(2027,1,4),"TRENT","ex"),(p.date(2027,1,5),"TCS","board"))
    snap=p.Snapshot(frozenset(["TRENT"]),now.date(),events,now)
    monkeypatch.setenv(p.ENV,"1")
    monkeypatch.setattr(p,"_snapshot",snap)
    monkeypatch.setattr(p,"_next",p.time.monotonic()+60)
    master=[dict(exchange="BSE",segment="BSE",instrument_type="EQ",tradingsymbol=name,
                 instrument_token=i+1) for i,name in enumerate(p.SENSEX)]
    def session(day,venue):
        assert venue=="BFO"
        return "2027-01-04"
    monkeypatch.setattr(btst,"next_session",session)
    assert p.precheck(master,now,"BFO")=="unconfirmed"
    assert p.precheck(master[:-1],now,"BFO")=="mapping"
    monkeypatch.setattr(btst,"next_session",lambda *_:"2027-01-05")
    assert p.precheck(master,now,"BFO")=="known_event"
    assert p.summary(now)["sensex"]["upcoming"]==[dict(date="2027-01-05",symbol="TCS",kind="board")]
    assert p.summary(now)["clearance"] is False
    assert p.summary(now+p.timedelta(days=30))["sensex"] is None


@pytest.mark.parametrize("name,venue",[("NIFTY","NFO"),("SENSEX","BFO")])
def test_scoped_partial_research(monkeypatch,tmp_path,name,venue):
    from types import SimpleNamespace
    from app.services import pcr_mode_rotation
    from app.services.pcr_btst_exchange import digest
    members=p.SENSEX|frozenset(f"S{i}" for i in range(20))
    snap=p.Snapshot(members,now.date(),(),None,frozenset(["SBIN","AXISBANK"]))
    monkeypatch.setenv(p.ENV,"1")
    monkeypatch.setattr(p,"_snapshot",snap)
    monkeypatch.setattr(p,"_next",p.time.monotonic()+60)
    monkeypatch.setattr(pcr_mode_rotation,"enrollment",lambda *_:["BTST"])
    file=tmp_path/"review.json"
    monkeypatch.setenv(btst.REVIEW_FILE_ENV,str(file))
    monkeypatch.delenv(btst.ENV,raising=False)
    monkeypatch.setenv("STERLING_PCR_BTST_PARTIAL_SCOPE",digest(["a","b"]))
    t=int(now.timestamp()*1000)
    plan=SimpleNamespace(entry_start_ms=t-500,entry_cutoff_ms=t+500,exit_cutoff_ms=t+86400000)
    args=(name,venue,plan,t)
    g=btst.grant("a","b",*args)
    assert g["event_status"]=="partial" and g["event_coverage_through_ms"] is None
    assert len(g["exchange_symbols"])==(50 if venue=="NFO" else 30)
    with pytest.raises(p.ReplayError):btst.grant("a","other",*args)
    file.write_text("[]")
    file.chmod(0o600)
    with pytest.raises(p.ReplayError):btst.grant("a","b",*args)
    file.unlink()
    from dataclasses import replace
    monkeypatch.setattr(p,"_snapshot",replace(snap,events=((now.date(),"SBIN","ex"),)))
    with pytest.raises(p.ReplayError,match="overlaps"):btst.grant("a","b",*args)
