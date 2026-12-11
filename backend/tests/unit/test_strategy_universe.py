from datetime import date, datetime, timedelta
import pytest

from app.services.strategy_universe import discover, default_config, selected_keys, fingerprint, validate_config
from app.services.stepup_dynamic_book import DynamicSnapshotBook

DAY = date(2026,12,11)

def row(ex, ts, typ, token, *, name="", segment=None, expiry="", strike=0):
    return {"exchange":ex,"tradingsymbol":ts,"instrument_type":typ,
            "instrument_token":token,"name":name,"segment":segment or ex,
            "expiry":expiry,"strike":strike}


def test_discovery_is_dynamic_and_does_not_conflate_exchange_keys():
    master = [
        row("NSE","NEWCO","EQ",1),
        row("BSE","NEWCO","EQ",2),
        row("NSE","NEW INDEX","INDEX",3,segment="INDICES"),
        row("NFO","NEWCO CE","CE",4,name="NEWCO",expiry="2026-12-31",strike=100),
        row("NFO","NEWCO PE","PE",5,name="NEWCO",expiry="2026-12-31",strike=100),
        row("MCX","METAL FUT","FUT",6,name="METAL",expiry="2026-12-31"),
        row("MCX","METAL CE","CE",7,name="METAL",expiry="2026-12-31",strike=100),
        row("MCX","METAL PE","PE",8,name="METAL",expiry="2026-12-31",strike=100),
    ]
    catalog=discover(master,[{"tradingsymbol":"INTEST","name":"Fund"}],DAY)
    assert catalog["NSE:NEWCO"]["option_eligible"]
    assert not catalog["BSE:NEWCO"]["fno"]
    assert catalog["MCX:FAMILY:METAL"]["quote_key"]=="MCX:METAL FUT"
    assert catalog["MCX:FAMILY:METAL"]["option_eligible"]
    assert not catalog["MF:INTEST"]["option_eligible"]
    assert selected_keys(catalog,default_config())=={"NSE:NEWCO","NSE:NEW INDEX"}
    cfg=default_config()
    cfg.update(segments=["NSE","NFO","BSE","BFO","MF","MCX"],include=["MF:INTEST"],exclude=["NSE:NEWCO"])
    assert selected_keys(catalog,cfg)=={"MF:INTEST","NSE:NEW INDEX","MCX:FAMILY:METAL"}
    assert fingerprint(catalog,selected_keys(catalog,cfg))!=fingerprint(catalog,selected_keys(catalog,default_config()))
    cfg.update(mode="custom",segments=["MF"])
    assert selected_keys(catalog,cfg)=={"MF:INTEST"}


def test_options_need_nonexpired_same_strike_pair():
    master=[row("NSE","NEWCO","EQ",1),
            row("NFO","X CE","CE",2,name="NEWCO",expiry="2026-12-31",strike=100),
            row("NFO","X PE","PE",3,name="NEWCO",expiry="2026-12-31",strike=110)]
    catalog=discover(master,[],DAY)
    assert catalog["NSE:NEWCO"]["fno"] and not catalog["NSE:NEWCO"]["option_eligible"]


def test_expired_derivative_family_not_discovered():
    catalog=discover([row("MCX","OLD","FUT",1,name="OLD",expiry="2026-12-10")],[],DAY)
    assert not catalog


def test_conflicting_includes_and_excludes_rejected():
    cfg=default_config()
    cfg.update(include=["NSE:X"],exclude=["NSE:X"])
    with pytest.raises(ValueError):
        validate_config(cfg)


def test_dynamic_book_handles_unseen_symbols_and_arbitrary_membership():
    symbols=["NSE:NEWCO","BSE:NEWCO","NSE:NEW INDEX"]
    book=DynamicSnapshotBook(DAY.isoformat(),symbols)
    start=datetime.fromisoformat("2026-12-11T11:00:00+05:30")
    for i in range(12):
        t=start+timedelta(seconds=15*i)
        book.observe({"NSE:NEWCO":{"last_price":1000+i%2*2,"exchange_timestamp":t.isoformat()}},t)
    t=start+timedelta(seconds=180)
    book.observe({"NSE:NEWCO":{"last_price":1003,"exchange_timestamp":t.isoformat()}},t)
    t+=timedelta(seconds=15)
    book.observe({"NSE:NEWCO":{"last_price":1003.05,"exchange_timestamp":t.isoformat()}},t)
    rows=book.rows(t)
    assert set(rows)==set(symbols)
    assert rows["NSE:NEWCO"]["status"]=="WATCH"
    assert not rows["BSE:NEWCO"]["data_eligible"]
    assert not DynamicSnapshotBook(DAY.isoformat(),["NSE:OTHER"]).rows(t)["NSE:OTHER"]["data_eligible"]
