from datetime import date
import pytest
from app.services import pcr_universe_scan as u, research_workspace as store

TODAY=date(2026,11,17)
EXP="2026-11-26"

def cash(ex,name,token,segment):
    return {"exchange":ex,"tradingsymbol":name,"instrument_token":token,
            "segment":segment,"instrument_type":"EQ" if segment!="INDICES" else "INDEX"}

def options(ex,name,start,expiry=EXP):
    return [{"exchange":ex,"segment":ex+"-OPT","instrument_type":side,"name":name,
             "tradingsymbol":name+str(k)+side,"instrument_token":start+i*2+j,
             "expiry":expiry,"strike":k,"lot_size":50,"tick_size":.05}
            for i,k in enumerate((100,110)) for j,side in enumerate(("CE","PE"))]

def fixture():
    masters={"NSE":[cash("NSE","AXISBANK",1,"NSE"),cash("NSE","OTHER",2,"NSE"),
                    cash("NSE","NIFTY 50",3,"INDICES")],
             "BSE":[cash("BSE","SENSEX",4,"INDICES")],
             "NFO":options("NFO","AXISBANK",100)+options("NFO","OTHER",200)+options("NFO","NIFTY",300),
             "BFO":options("BFO","SENSEX",400)}
    cfg={"indices":[{"option_exchange":"NFO","option_name":"NIFTY","spot_symbol":"NIFTY 50","spot_token":3},
                    {"option_exchange":"BFO","option_name":"SENSEX","spot_symbol":"SENSEX","spot_token":4}]}
    return masters,cfg

def discover(masters,cfg):
    return u.catalog(masters,today=TODAY,classes=["stock","index"],cfg=cfg,approved_stocks=["AXISBANK"])

def test_discovery_preserves_registry_and_paginates_exact_identity():
    masters,cfg=fixture()
    x=discover(masters,cfg)
    assert x["listed_families"]==4 and x["eligible_families"]==3 and x["excluded_families"]==1
    assert x["market_wide"] is False
    assert [r["underlying"] for r in x["rows"] if r["status"]=="eligible"]==["SENSEX","AXISBANK","NIFTY"]
    g={"account":"a","page_size":2,"assumptions":{}}
    plans,cov=u.page(x,g,0,None)
    assert [p["underlying"] for p in plans]==["SENSEX","AXISBANK"]
    assert cov["page_count"]==2 and cov["not_enrolled_this_job"]==1 and cov["excluded"][0]["underlying"]=="OTHER"
    plans,cov=u.page(x,g,1,x["universe_id"])
    assert [p["underlying"] for p in plans]==["NIFTY"]
    with pytest.raises(store.ResearchError):u.page(x,g,1,None)
    with pytest.raises(store.ResearchError):u.page(x,g,1,"0"*64)
    masters["NFO"][0]["lot_size"]=100
    y=discover(masters,cfg)
    assert y["universe_id"]!=x["universe_id"] and y["eligible_families"]==2

def test_discovery_refuses_expiry_day_and_ambiguous_master_tokens():
    masters,cfg=fixture()
    for r in masters["NFO"]:
        if r["name"]=="AXISBANK":r["expiry"]=TODAY.isoformat()
    masters["BSE"].append(dict(masters["BSE"][0]))
    x=discover(masters,cfg)
    assert x["eligible_families"]==1
    assert all(r["status"]=="excluded" for r in x["rows"] if r["underlying"] in ("AXISBANK","SENSEX"))


def test_explicit_all_listed_stock_research_does_not_change_default_registry():
    masters,cfg=fixture()
    default=discover(masters,cfg)
    expanded=u.catalog(masters,today=TODAY,classes=["stock","index"],cfg=cfg,
                       approved_stocks=["AXISBANK"],include_all_listed_stocks=True)
    assert expanded["eligible_families"]==4
    assert expanded["universe_id"]!=default["universe_id"]
    assert default["eligible_families"]==3
    masters["NSE"].append(dict(masters["NSE"][1]))
    ambiguous=u.catalog(masters,today=TODAY,classes=["stock","index"],cfg=cfg,
                        approved_stocks=["AXISBANK"],include_all_listed_stocks=True)
    assert next(r for r in ambiguous["rows"] if r["underlying"]=="OTHER")["status"]=="excluded"
    with pytest.raises(store.ResearchError):
        u.catalog(masters,today=TODAY,classes=["stock"],cfg=cfg,include_all_listed_stocks="true")


def test_sweep_enrolls_all_pages_without_truncation():
    masters,cfg=fixture()
    x=discover(masters,cfg)
    g={"account":"a","page_size":1,"assumptions":{}}
    with pytest.raises(store.ResearchError):u.sweep(x,g)
    plans,cov=u.sweep(x,{**g,"allow_full_sweep":True})
    assert len(plans)==3 and cov["eligible_families"]==cov["selected_families"]==3
    assert [p["underlying"] for p in plans]==["SENSEX","AXISBANK","NIFTY"]
    assert cov["market_wide"] is False and cov["excluded"][0]["underlying"]=="OTHER"


def test_market_board_discovers_both_classes_and_freezes_selection(monkeypatch):
    from app.services import pcr_market_board as board
    masters,cfg=fixture()
    monkeypatch.setattr(u,'load_cfg',lambda:cfg)
    board_data=board.discover(masters,TODAY,['NFO','BFO'])
    assert len(board_data['items'])==4
    assert {x['row']['instrument_class'] for x in board_data['items']}=={'stock','index'}
    board.freeze(board_data,{},0)
    assert all('failure' in x for x in board_data['items'])
    nfo=board.discover(masters,TODAY,['NFO'])
    assert all(x['row']['exchange']=='NFO' for x in nfo['items'])


@pytest.mark.parametrize('venue,name,spot',[
    ('BFO','FOCIT','BSE FOCUSED IT'),('BFO','SENSEX50','SNSX50'),
    ('NFO','MIDCPNIFTY','NIFTY MID SELECT'),('NFO','NIFTYNXT50','NIFTY NEXT 50'),
    ('NFO','NIFTYFPI','NIFTY FPI 150')])
def test_board_index_alias_requires_unique_matching_spot(monkeypatch,venue,name,spot):
    from app.services import pcr_market_board as board
    masters,cfg=fixture()
    monkeypatch.setattr(u,'load_cfg',lambda:cfg)
    exchange='NSE' if venue=='NFO' else 'BSE'
    masters[venue].extend(options(venue,name,500))
    def selected():
        return [x for x in board.discover(masters,TODAY,[venue])['items'] if x['row']['underlying']==name]
    assert not selected()
    masters[exchange].append(cash(exchange,spot,600,'INDICES'))
    item,=selected()
    assert item['spot']==exchange+':'+spot and item['row']['instrument_class']=='index'
    masters[exchange].append(cash(exchange,spot,601,'INDICES'))
    assert not selected()
