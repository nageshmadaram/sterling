import json
from types import SimpleNamespace
import pytest

from app.engines.pcr.sampled_replay import ReplayError
from app.services import pcr_btst_exchange as exchange, pcr_foreground_btst as btst, pcr_mode_rotation

T=1794909000000
plan=SimpleNamespace(entry_start_ms=T-1000,exit_cutoff_ms=T+64800000)


def delivery(name,venue,count):
    return dict(index=name,exchange=venue,source_id="authorized-fixture",sector="Bank",
        membership=dict(effective_date=exchange.day(T),complete=True,rows=[
            dict(symbol=f"S{i}",sector="Bank" if i<3 else "Other") for i in range(count)]),
        calendar=dict(complete=True,scope="index_and_all_members",asof_ms=T-2000,
            from_ms=T-10000,through_ms=plan.exit_cutoff_ms,count=0,events=[]))


@pytest.fixture
def read(monkeypatch,tmp_path):
    monkeypatch.setattr(pcr_mode_rotation,"enrollment",lambda o,a:("BTST",) if (o,a)==("u","a") else ())
    path=tmp_path/"review.json"
    monkeypatch.setenv(btst.REVIEW_FILE_ENV,str(path))
    def current(feed,account="a"):
        path.write_text(json.dumps(dict(schema=exchange.SCHEMA,deliveries=[feed])))
        path.chmod(0o600)
        venue="NFO" if feed["exchange"]=="NSE" else "BFO"
        return btst.grant("u",account,feed["index"],venue,plan,T)
    return current


@pytest.mark.parametrize("name,venue,count",[("NIFTY","NSE",50),("SENSEX","BSE",30)])
def test_scoped_mapping(read,name,venue,count):
    feed=delivery(name,venue,count)
    with pytest.raises(ReplayError):read(feed,"other")
    g=read(feed)
    assert g["event_status"]=="clear" and len(g["sector_members"])==3
    rows=[dict(segment=venue,exchange=venue,instrument_type="EQ",tradingsymbol=f"S{i}",
               instrument_token=i+1) for i in range(count)]
    def join(data):
        return exchange.map_members(data,venue,g["exchange_symbols"])
    assert len(join(rows))==count and join(rows)[venue+":S2"]==3
    for invalid in [rows[:-1],rows+[rows[0]],rows[:-1]+[dict(rows[-1],instrument_token=1)]]:
        with pytest.raises(ReplayError):join(invalid)
    feed["membership"]["rows"].pop()
    with pytest.raises(ReplayError):read(feed)


@pytest.mark.parametrize("patch",[
    {"count":1}, {"complete":False}, {"asof_ms":T-1800001},{"asof_ms":T+1},
    {"from_ms":T},{"through_ms":plan.exit_cutoff_ms-1},{"scope":"headlines"},
    {"count":1,"events":[dict(symbol="S1",start_ms=T,end_ms=T+1)]},
    {"count":1,"events":[dict(symbol="*",start_ms=plan.exit_cutoff_ms,end_ms=plan.exit_cutoff_ms)]},
])
def test_event_coverage_is_explicit(read,patch):
    feed=delivery("NIFTY","NSE",50)
    feed["calendar"].update(patch)
    with pytest.raises(ReplayError):read(feed)
