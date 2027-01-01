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
