from app.services.stepup_market_breadth import (
    equity_identities, scanner_plan, summarize_breadth, Regime,
    gate_watches, sector_plan, sector_watches, valid_isin,
)


def item(ex,symbol,*,isin=None,fno=True,eligible=True,kind="stock",name=None,sector=None):
    key=ex+":"+symbol
    return key,{"key":key,"exchange":ex,"symbol":symbol,"name":name or symbol,
                "isin":isin,"fno":fno,"option_eligible":eligible,
                "kind":kind,"quote_supported":True,"sector":sector}


def test_nse_first_common_and_bse_exclusive_remain_unique():
    catalog=dict([item("NSE","ACME",isin="INE002A01018"),
                  item("BSE","500001",isin="INE002A01018"),
                  item("BSE","OTHER"),
                  item("NSE","NIFTY",kind="index"),
                  item("BSE","SENSEX",kind="index")])
    assert valid_isin("INE002A01018") is not None
    plan=scanner_plan(catalog,set(catalog))
    assert set(plan["references"].values())=={"NSE:ACME","BSE:OTHER"}
    assert set(plan["candidates"].values())=={"NSE:ACME","BSE:OTHER","NSE:NIFTY","BSE:SENSEX"}
    assert plan["candidate_venues"]=={"NSE":2,"BSE":2}


def test_nse_reference_and_bfo_only_candidate():
    catalog=dict([item("NSE","ACME",isin="INE002A01018",fno=False,eligible=False),
                  item("BSE","500001",isin="INE002A01018")])
    plan=scanner_plan(catalog,set(catalog))
    assert list(plan["references"].values())==["NSE:ACME"]
    assert list(plan["candidates"].values())==["BSE:500001"]


def test_ambiguous_same_name_listings_do_not_double_count():
    catalog=dict([item("NSE","ACME",name="ACME INDUSTRIES"),
                  item("BSE","500001",name="ACME INDUSTRIES")])
    _,refs,quarantine,_=equity_identities(catalog)
    assert not refs and len(quarantine)==2


def trend(side, strength=2):
    return {"data_eligible":True,"trend_ready":True,"trend_direction":side,
            "trend_return":.01 if side=="BUY" else -.01 if side=="SELL" else 0,
            "trend_strength":strength,"status":"WATCH","direction":side,"reward_risk":2}


def test_majority_freshness_and_neutral_participation():
    refs={str(i):str(i) for i in range(10)}
    rows={str(i):trend("BUY" if i<6 else "SELL") for i in range(10)}
    b=summarize_breadth(rows,refs)
    assert b["candidate"]=="BUY" and b["majority"]==.6
    r=Regime()
    assert r.update(b,1000)["admitted_side"] is None
    assert r.update(b,1000)["admitted_side"] is None
    for at in (16000,31000,46000):
        assert r.update(b,at)["admitted_side"] is None
    assert r.update(b,61000)["admitted_side"]=="BUY"
    assert r.update(b,100000)["admitted_side"] is None
    assert summarize_breadth({k:v for k,v in list(rows.items())[:7]},refs)["candidate"] is None
    rows={str(i):trend("BUY" if i==0 else None) for i in range(10)}
    assert summarize_breadth(rows,refs)["candidate"] is None


def test_top_five_and_sector_top_two_with_opposing_market_veto():
    refs={str(i):str(i) for i in range(12)}
    rows={str(i):trend("BUY" if i<6 else "SELL",i+1) for i in range(12)}
    assert len(gate_watches(rows,refs,{"admitted_side":"BUY"}))==5
    p={"references":{"IT":{str(i):str(i) for i in range(6)},
                     "FIN":{str(i):str(i) for i in range(6,12)}},
       "candidates":{"IT":{str(i):str(i) for i in range(6)},
                     "FIN":{str(i):str(i) for i in range(6,12)}},"coverage":1}
    regimes={}
    for at in (0,15000,30000,45000,60000):
        result=sector_watches(rows,p,{"coverage":1,"candidate":None},regimes,at)
    assert {s["sector"]:len(s["watches"]) for s in result}=={"FIN":2,"IT":2}
    result=sector_watches(rows,p,{"coverage":1,"candidate":"SELL"},regimes,75000)
    assert {s["sector"]:len(s["watches"]) for s in result}=={"FIN":2,"IT":0}
    result=sector_watches(rows,p,{"coverage":.2,"candidate":None},regimes,90000)
    assert all(not s["watches"] for s in result)


def test_sector_mapping_not_guessed():
    c=dict([item("NSE","A",sector="FINANCIALS"),item("NSE","B")])
    p=scanner_plan(c,set(c))
    s=sector_plan(c,p)
    assert s["mapped"]==1 and s["coverage"]==.5
