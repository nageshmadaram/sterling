from copy import deepcopy
from datetime import date,datetime,timedelta
from types import SimpleNamespace
import pytest

from app.services import pcr_kite_context as context
from app.engines.pcr.sampled_replay import ReplayError

TODAY=date(2026,11,17)
DAYS=[date(2026,11,d) for d in (16,13,12,11,10)]
NOW=int(datetime.fromisoformat("2026-11-17T10:00:05+05:30").timestamp()*1000)
MASTER={"AXISBANK":123,"ICICIBANK":456,"SBIN":789}
FUTURES={"exchange":"NFO","source":"authenticated_broker_instrument_master",
         "listing_scope":"all_rows_in_returned_broker_master","count":4,
         "instruments":[{"name":n,"exchange":"NFO","segment":"NFO-FUT","instrument_type":"FUT"}
                        for n in [*MASTER,"NIFTY"]]}
CASH=[{"tradingsymbol":n,"exchange":"NSE","segment":"NSE","instrument_type":"EQ","instrument_token":t}
      for n,t in MASTER.items()]


def fixture():
    quotes={"NSE:"+n:{"instrument_token":t,"timestamp":"2026-11-17T10:00:00+05:30",
                      "last_price":102 if n!="SBIN" else 98,"ohlc":{"close":100},
                      "average_price":100,"volume":20000} for n,t in MASTER.items()}
    bars=[]
    for d in [TODAY,*DAYS]:
        for i in range(9):
            instant=datetime.fromisoformat(str(d)+"T09:15:00+05:30")+timedelta(minutes=i*5)
            bars.append([instant.isoformat(),100,101,99,100,200 if d==TODAY else 100])
    return quotes,bars


def build(quotes=None,bars=None):
    q,b=fixture()
    return context.build("AXISBANK",MASTER,q if quotes is None else quotes,b if bars is None else bars,
                         now_ms=NOW,days=DAYS)


def test_cash_context_uses_real_fields_and_identical_completed_volume_slots():
    assert context.universe(FUTURES,CASH,"AXISBANK")==MASTER
    x=build()
    assert (x.provider,x.underlying,x.exchange)==("kite","AXISBANK","NFO")
    assert x.opening_low==99 and x.opening_high==101 and x.vwap==100
    assert x.relative_volume==2 and x.advancing_fraction==pytest.approx(2/3)
    assert x.regime=="trend_up" and len(x.source_id)==64
    q,b=fixture()
    # Last 09:55 bar is intentionally excluded despite being closed.
    for r in b:
        if "09:55:" in r[0]:r[-1]=9999999
    assert build(q,b)==x


@pytest.mark.parametrize("change",[
    lambda q,b:q.pop("NSE:SBIN"),
    lambda q,b:q["NSE:SBIN"].update(timestamp="2026-11-17T09:59:00+05:30"),
    lambda q,b:q["NSE:AXISBANK"].update(average_price=0),
    lambda q,b:q["NSE:ICICIBANK"].update(instrument_token=789),
    lambda q,b:b.pop(0),
    lambda q,b:b.append(b[0]),
])
def test_incomplete_context_is_not_imputed(change):
    q,b=fixture()
    change(q,b)
    with pytest.raises(ReplayError):build(q,b)


def test_master_cannot_label_index_as_cash_or_accept_duplicate_tokens():
    with pytest.raises(ReplayError):context.universe(FUTURES,CASH,"NIFTY")
    cash=deepcopy(CASH)
    cash[1]["instrument_token"]=123
    with pytest.raises(ReplayError):context.universe(FUTURES,cash,"AXISBANK")


@pytest.mark.asyncio
async def test_provider_reads_only_owned_client_methods_and_no_fallback(monkeypatch):
    import time
    q,b=fixture()
    calls=[]
    async def futures(venue):
        calls.append(("futures",venue))
        return FUTURES
    async def cash(venue):
        calls.append(("cash",venue))
        return CASH
    async def historical(token,interval,frm,to):
        calls.append(("historical",token,interval))
        assert frm.startswith(str(min(DAYS))) and to.startswith(str(TODAY))
        return {"candles":b}
    async def quotes(keys):
        calls.append(("quotes",keys))
        return q
    client=SimpleNamespace(get_research_futures_universe=futures,get_apex_instrument_master=cash,
                           get_historical=historical,get_quote=quotes)
    monkeypatch.setattr(context.market_hours,"is_trading_day",lambda *a:True)
    monkeypatch.setattr(context.market_hours,"special_session",lambda *a:None)
    monkeypatch.setattr(context,"previous_sessions",lambda d:DAYS)
    monkeypatch.setattr(time,"time",lambda:NOW/1000)
    assert await context.acquire(client,"AXISBANK",now_ms=NOW)==build()
    assert calls==[("futures","NFO"),("cash","NSE"),("historical",123,"5minute"),("quotes",["NSE:"+n for n in sorted(MASTER)])]
