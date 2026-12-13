from types import SimpleNamespace

from scripts.compare_stepup_unified_php_paper import common_keys, geometry, rank, receipt_veto


def test_common_keys_never_mix_exchanges_or_duplicate_listing():
    candidates={"a":"NSE:NIFTY BANK","b":"BSE:SENSEX","c":"BSE:INFY",
                "d":"NSE:INFY","e":"NSE:INFY-DUP"}
    catalog={k:{"symbol":s} for k,s in zip(candidates.values(),
        ["NIFTY BANK","SENSEX","INFY","INFY","INFY"])}
    result=common_keys(SimpleNamespace(plan={"candidates":candidates},catalog=catalog))
    assert result=={"NSE:NIFTY BANK":("BANKNIFTY","a"),"BSE:SENSEX":("SENSEX","b")}


def test_receipt_recheck_can_veto_never_admit():
    r=lambda k,seq,side:{"key":k,"transitions":seq,"direction":side}
    before=[r("a",1,"BUY"),r("b",2,"SELL"),r("c",3,"BUY")]
    after=[r("a",1,"BUY"),r("b",3,"SELL"),r("c",3,"SELL"),r("d",1,"BUY")]
    assert receipt_veto(before,after)==[r("a",1,"BUY")]


def test_common_rank_and_directional_geometry():
    rows=[{"reward_risk":1,"economic_id":str(i)} for i in range(7)]
    assert [r["economic_id"] for r in rank(rows)]==["0","1","2","3","4"]
    assert geometry({"direction":"BUY","ltp":100,"entry":99,"stop":98,"target":105})
    assert geometry({"direction":"SELL","ltp":100,"entry":101,"stop":102,"target":95})
    assert not geometry({"direction":"SELL","ltp":100,"entry":101,"stop":99,"target":95})
    assert not geometry({"direction":"BUY","ltp":100,"entry":106,"stop":98,"target":105})
