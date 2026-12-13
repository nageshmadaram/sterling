from datetime import date, datetime, timedelta
import pytest
from app.engines.gti_approx import IST
from app.services import gti_approx_research as r

DAY=date(2026,12,14)
T=datetime(2026,12,14,9,0,tzinfo=IST)

def master(side,token,strike):
    return dict(exchange="NFO",segment="NFO-OPT",name="NIFTY",instrument_type=side,
                tradingsymbol=f"NIFTY26DEC{strike}{side}",instrument_token=token,
                lot_size=65,strike=strike,expiry="2026-12-29")

def test_catalog_immutable_and_account_scoped(tmp_path,monkeypatch):
    monkeypatch.setattr(r,"state_path",lambda _:tmp_path/"catalog.sqlite")
    a=r.catalog([master("CE",1,24950),master("PE",2,25050)],DAY)
    b=r.catalog([master("CE",3,24900),master("PE",4,25100)],DAY)
    key=r.scope("a","x")
    initial=r.save(key,T,a)
    assert r.save(key,T+timedelta(minutes=1),b)==initial
    assert r.load(r.scope("b","x"),DAY) is None
    assert r.load(r.scope("a","y"),DAY) is None

def test_catalog_rejects_duplicates_and_missing_side():
    with pytest.raises(ValueError,match="ambiguous"):
        r.catalog([master("CE",1,24950),master("PE",1,25050)],DAY)
    with pytest.raises(ValueError,match="incomplete"):
        r.catalog([master("CE",1,24950)],DAY)

def test_reject_unconfirmed_broker_minute():
    row=[T.isoformat(),100,101,99,100,20]
    with pytest.raises(ValueError,match="unconfirmed"):
        r.minute_bars({"candles":[row]},T,T,T)
    assert len(r.minute_bars({"candles":[row]},T,T,T+timedelta(minutes=1)))==1

@pytest.mark.asyncio
async def test_missing_catalog_is_not_zero_pnl():
    s=dict(signals=[dict(signal_at=T.isoformat(),zone="daily_supply")])
    report=await r.evaluate(None,s,None,[],interval=5,cutoff=T,fees=40,slippage=1)
    assert report["complete_net_pnl"] is None
    assert report["modeled_subset_net_pnl"] is None
    assert report["unavailable_count"]==1 and report["live_execution"] is False


def test_catalog_selection_immutable_and_not_backfilled(tmp_path,monkeypatch):
    monkeypatch.setattr(r,"state_path",lambda _:tmp_path/"selection.sqlite")
    cs=r.catalog([master("CE",1,24950),master("PE",2,25050)],DAY)
    doc=dict(universe_revision="r1",universe_fingerprint="f1",reference_key="NSE:NIFTY 50",
             selected_keys=["NSE:NIFTY 50"],observed_at=T.isoformat())
    key=r.scope("owner","account")
    snap=r.save(key,T,cs,selection=doc)
    receipt=r.selection_receipt(key,DAY,snap[2])
    assert receipt["universe_revision"]=="r1" and receipt["selected_count"]==1
    r.save(key,T+timedelta(minutes=1),cs,selection={**doc,"universe_revision":"r2"})
    assert r.selection_receipt(key,DAY,snap[2])==receipt
    with pytest.raises(ValueError,match="mismatch"):
        r.selection_receipt(key,DAY,"wrong")
    legacy=r.scope("legacy","account")
    old=r.save(legacy,T,cs)
    r.save(legacy,T,cs,selection=doc)
    assert r.selection_receipt(legacy,DAY,old[2]) is None
    assert r.selection_receipt(r.scope("other","account"),DAY,snap[2]) is None
