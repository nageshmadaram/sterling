"""Offline contract tests for exchange-correct Kite option-chain research.

Never sends requests to Zerodha and never enables an order path. Fixture
quotes are explicit test data; no runtime synthetic option prices.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from fastapi import HTTPException

import pytest

from app.schemas.instruments import InstrumentMeta
from app.services.exchanges.kite.client import KiteClient, _research_option_matches_underlying

IST = timezone(timedelta(hours=5, minutes=30))


def _index(*, underlying: str, spot_symbol: str) -> InstrumentMeta:
    return InstrumentMeta(
        underlying=underlying,
        index_name=underlying,
        zerodha_index_symbol=spot_symbol,
        exchange="zerodha",
        exchange_currency="INR",
        tick_size=0.05,
        strike_step=100.0,
        has_options=True,
        min_dte=0,
    )


def _row(*, underlying: str, option_exchange: str, side: str, expiry: str, strike: float):
    return {
        "name": underlying,
        "exchange": option_exchange,
        "segment": option_exchange + "-OPT",
        "instrument_type": side,
        "tradingsymbol": underlying + "FIXTURE" + side,
        "expiry": expiry,
        "strike": strike,
    }


def _quotes(exchange: str, underlying: str):
    timestamp=datetime.now(IST).isoformat(sep=" ",timespec="seconds")
    return {
        f"{exchange}:{underlying}FIXTURECE": {
            "timestamp":timestamp,
            "last_price": 100.0,
            "oi": 1000,
            "volume": 50,
            "implied_volatility": 16.0,
            "depth": {"buy": [{"price": 99.5}], "sell": [{"price": 100.5}]},
        },
        f"{exchange}:{underlying}FIXTUREPE": {
            "timestamp":timestamp,
            "last_price": 90.0,
            "oi": 800,
            "volume": 40,
            "implied_volatility": 17.0,
            "depth": {"buy": [{"price": 89.5}], "sell": [{"price": 90.5}]},
        },
    }


@pytest.mark.asyncio
async def test_bfo_chain_uses_bfo_master_and_quote_symbols_not_nfo(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    load=AsyncMock(return_value=[
        _row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000),
        _row(underlying="SENSEX",option_exchange="BFO",side="PE",expiry=expiry,strike=80000),
        _row(underlying="SENSEX",option_exchange="NFO",side="CE",expiry=expiry,strike=80000),
    ])
    load_nfo=AsyncMock(return_value=[])
    get_quote=AsyncMock(return_value=_quotes("BFO","SENSEX"))
    monkeypatch.setattr(client._instruments,"load",load)
    monkeypatch.setattr(client,"_load_nfo_instruments",load_nfo)
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    monkeypatch.setattr(client,"get_quote",get_quote)

    result=await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))

    load.assert_awaited_once_with("BFO")
    load_nfo.assert_not_awaited()
    get_quote.assert_awaited_once()
    supplied=get_quote.await_args.args[0]
    assert set(supplied)=={"BFO:SENSEXFIXTURECE","BFO:SENSEXFIXTUREPE"}
    assert all(symbol.startswith("BFO:") for symbol in supplied)
    assert len(result)==2
    assert {row.option_type for row in result}=={"call","put"}
    assert {row.open_interest for row in result}=={1000.0,800.0}


@pytest.mark.asyncio
async def test_nfo_chain_keeps_original_nfo_instrument_and_quote_path(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    load=AsyncMock()
    load_nfo=AsyncMock(return_value=[
        _row(underlying="NIFTY",option_exchange="NFO",side="CE",expiry=expiry,strike=25000),
        _row(underlying="NIFTY",option_exchange="NFO",side="PE",expiry=expiry,strike=25000),
    ])
    get_quote=AsyncMock(return_value=_quotes("NFO","NIFTY"))
    monkeypatch.setattr(client._instruments,"load",load)
    monkeypatch.setattr(client,"_load_nfo_instruments",load_nfo)
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=25000.0))
    monkeypatch.setattr(client,"get_quote",get_quote)

    result=await client.get_option_chain(_index(underlying="NIFTY",spot_symbol="NSE:NIFTY 50"))

    load.assert_not_awaited()
    load_nfo.assert_awaited_once()
    supplied=get_quote.await_args.args[0]
    assert set(supplied)=={"NFO:NIFTYFIXTURECE","NFO:NIFTYFIXTUREPE"}
    assert len(result)==2


@pytest.mark.asyncio
async def test_bfo_missing_or_cross_exchanged_options_fail_closed(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=[
        _row(underlying="SENSEX",option_exchange="NFO",side="CE",expiry=expiry,strike=80000),
        _row(underlying="OTHER",option_exchange="BFO",side="PE",expiry=expiry,strike=80000),
    ]))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    quote=AsyncMock(return_value=_quotes("NFO","SENSEX"))
    monkeypatch.setattr(client,"get_quote",quote)

    result=await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))

    assert result==[]
    quote.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_trading_chain_remains_nfo_only_for_bse_instrument(monkeypatch):
    """The explicit BFO research extension must not alter strategy/risk data."""
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    nfo=AsyncMock(return_value=[])
    bfo=AsyncMock()
    quote=AsyncMock()
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    monkeypatch.setattr(client,"_load_nfo_instruments",nfo)
    monkeypatch.setattr(client._instruments,"load",bfo)
    monkeypatch.setattr(client,"get_quote",quote)

    original=await client.get_option_chain(_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))

    assert original==[]
    nfo.assert_awaited_once()
    bfo.assert_not_awaited()
    quote.assert_not_awaited()


@pytest.mark.asyncio
async def test_bfo_research_does_not_fill_missing_open_interest_with_zero(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=[
        _row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000),
        _row(underlying="SENSEX",option_exchange="BFO",side="PE",expiry=expiry,strike=80000),
    ]))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    quotes=_quotes("BFO","SENSEX")
    quotes["BFO:SENSEXFIXTURECE"].pop("oi")
    monkeypatch.setattr(client,"get_quote",AsyncMock(return_value=quotes))

    rows=await client.get_research_option_chain(_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))
    assert len(rows)==1
    assert rows[0].option_type=="put"
    assert rows[0].open_interest==800.0

    for missing_oi in (None,-1,1.2,float("nan"),float("inf"),2**65):
        bad=_quotes("BFO","SENSEX")
        bad["BFO:SENSEXFIXTURECE"]["oi"]=missing_oi
        bad["BFO:SENSEXFIXTUREPE"]["oi"]=missing_oi
        monkeypatch.setattr(client,"get_quote",AsyncMock(return_value=bad))
        assert await client.get_research_option_chain(_index(
            underlying="SENSEX",spot_symbol="BSE:SENSEX"
        ))==[]


@pytest.mark.asyncio
async def test_research_quotes_require_fresh_provider_timestamp_not_server_receipt(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=[
        _row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000),
        _row(underlying="SENSEX",option_exchange="BFO",side="PE",expiry=expiry,strike=80000),
    ]))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    original_quote=_quotes("BFO","SENSEX")
    get_quote=AsyncMock(return_value=original_quote)
    monkeypatch.setattr(client,"get_quote",get_quote)
    current=await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))
    assert len(current)==2
    oldest=int((datetime.now(IST)-timedelta(minutes=6)).timestamp()*1000)
    for bad_timestamp in (None, "", "not-a-time",
                          (datetime.now(IST)-timedelta(minutes=6)).isoformat(sep=" "),
                          (datetime.now(IST)+timedelta(minutes=3)).isoformat(sep=" ")):
        bad=_quotes("BFO","SENSEX")
        for value in bad.values():
            value["timestamp"]=bad_timestamp
        get_quote.return_value=bad
        assert await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))==[]
    assert oldest<min(row.last_updated_ms for row in current)
    assert all(row.last_updated_ms<=int(datetime.now(IST).timestamp()*1000) for row in current)


def test_research_empty_option_names_require_exact_monthly_contract_identity():
    expiry="2026-11-26"
    row=_row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000)
    row.update(name="",tradingsymbol="SENSEX26NOV80000CE")
    assert _research_option_matches_underlying(row,"SENSEX")
    assert not _research_option_matches_underlying(row,"SENSEX50")
    assert not _research_option_matches_underlying({**row,"expiry":"2026-12-24"},"SENSEX")
    assert not _research_option_matches_underlying({**row,"strike":81000},"SENSEX")
    assert not _research_option_matches_underlying({**row,"tradingsymbol":"SENSEX26N2680000CE"},"SENSEX")
    assert not _research_option_matches_underlying({**row,"tradingsymbol":"SENSEX26NOV80000PE"},"SENSEX")


@pytest.mark.asyncio
async def test_bfo_research_uses_validated_monthly_option_symbols_when_broker_name_blank(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    fragment=datetime.strptime(expiry,"%Y-%m-%d").strftime("%y%b").upper()
    ce="SENSEX"+fragment+"80000CE"
    pe="SENSEX"+fragment+"80000PE"
    rows=[]
    for side,symbol in (("CE",ce),("PE",pe)):
        record=_row(underlying="SENSEX",option_exchange="BFO",
                    side=side,expiry=expiry,strike=80000)
        record.update(name="",tradingsymbol=symbol)
        rows.append(record)
    # A similarly-prefixed different underlying must not be admitted.
    extra=_row(underlying="SENSEX50",option_exchange="BFO",
               side="CE",expiry=expiry,strike=80000)
    extra.update(name="",tradingsymbol="SENSEX50"+fragment+"80000CE")
    rows.append(extra)
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=rows))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    sample=_quotes("BFO","SENSEX")
    buy=sample.pop("BFO:SENSEXFIXTURECE")
    sell=sample.pop("BFO:SENSEXFIXTUREPE")
    get_quote=AsyncMock(return_value={"BFO:"+ce:buy,"BFO:"+pe:sell})
    monkeypatch.setattr(client,"get_quote",get_quote)
    result=await client.get_research_option_chain(_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))
    assert len(result)==2
    assert {r.instrument_name for r in result}=={ce,pe}
    supplied=get_quote.await_args.args[0]
    assert set(supplied)=={"BFO:"+ce,"BFO:"+pe}


@pytest.mark.asyncio
async def test_authenticated_read_endpoint_uses_separate_bfo_research_reader(monkeypatch):
    from app.api.v1.endpoints import kite as endpoint
    bfo=AsyncMock(return_value=[])
    original=AsyncMock(return_value=[])
    fake=SimpleNamespace(
        get_index_price=AsyncMock(return_value=80000.0),
        get_option_chain=original,
        get_research_option_chain=bfo,
    )

    async def _run_fake(_user,build):
        return await build(fake)

    monkeypatch.setattr(endpoint,"_run",_run_fake)
    monkeypatch.setattr(endpoint,"_resolve_chain_instrument",lambda _symbol:_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))
    response=await endpoint.research_option_chain(underlying="SENSEX",user=object())
    assert response["option_exchange"]=="BFO"
    assert response["research_adapter_version"] == 1
    assert response["expiries"]==[]
    bfo.assert_awaited_once()
    original.assert_not_awaited()


@pytest.mark.asyncio
async def test_bfo_endpoint_without_research_capability_fails_closed(monkeypatch):
    from app.api.v1.endpoints import kite as endpoint
    original=AsyncMock(return_value=[])
    fake=SimpleNamespace(
        get_index_price=AsyncMock(return_value=80000.0),
        get_option_chain=original,
    )

    async def _run_fake(_user,build):
        return await build(fake)

    monkeypatch.setattr(endpoint,"_run",_run_fake)
    monkeypatch.setattr(endpoint,"_resolve_chain_instrument",lambda _symbol:_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))
    with pytest.raises(HTTPException) as exc:
        await endpoint.research_option_chain(underlying="SENSEX",user=object())
    assert exc.value.status_code == 503
    original.assert_not_awaited()


@pytest.mark.asyncio
async def test_original_kite_option_chain_keeps_its_legacy_reader_and_shape(monkeypatch):
    from app.api.v1.endpoints import kite as endpoint
    original=AsyncMock(return_value=[])
    research=AsyncMock(return_value=[])
    client=SimpleNamespace(
        get_index_price=AsyncMock(return_value=80000.0),
        get_option_chain=original,
        get_research_option_chain=research,
    )

    async def fake_run(_user, fn):
        return await fn(client)

    monkeypatch.setattr(endpoint,"_run",fake_run)
    monkeypatch.setattr(endpoint,"_resolve_chain_instrument",lambda _symbol:_index(
        underlying="SENSEX",spot_symbol="BSE:SENSEX"
    ))
    legacy=await endpoint.option_chain(underlying="SENSEX",user=object())
    assert set(legacy)=={
        "underlying","spot","atm_strike","strike_step","expiries","chain",
    }
    assert "option_exchange" not in legacy
    assert "research_adapter_version" not in legacy
    original.assert_awaited_once()
    research.assert_not_awaited()


@pytest.mark.asyncio
async def test_nfo_research_does_not_call_classic_chain_reader(monkeypatch):
    from app.api.v1.endpoints import kite as endpoint
    original=AsyncMock(return_value=[])
    research=AsyncMock(return_value=[])
    client=SimpleNamespace(
        get_index_price=AsyncMock(return_value=25000.0),
        get_option_chain=original,
        get_research_option_chain=research,
    )
    async def fake_run(_user, fn):
        return await fn(client)
    monkeypatch.setattr(endpoint,"_run",fake_run)
    monkeypatch.setattr(endpoint,"_resolve_chain_instrument",lambda _symbol:_index(
        underlying="NIFTY",spot_symbol="NSE:NIFTY 50"
    ))
    payload=await endpoint.research_option_chain(underlying="NIFTY",user=object())
    assert payload["option_exchange"]=="NFO"
    assert payload["research_adapter_version"] == 1
    research.assert_awaited_once()
    original.assert_not_awaited()


@pytest.mark.asyncio
async def test_extended_research_refuses_unobserved_option_greeks(monkeypatch):
    """Research-only: missing quote IV cannot manufacture directional delta."""
    from app.api.v1.endpoints import kite as endpoint

    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=[
        _row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000),
        _row(underlying="SENSEX",option_exchange="BFO",side="PE",expiry=expiry,strike=80000),
    ]))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    quotes=_quotes("BFO","SENSEX")
    for quote in quotes.values():
        quote.pop("implied_volatility")
    get_quote=AsyncMock(return_value=quotes)
    monkeypatch.setattr(client,"get_quote",get_quote)

    instrument=_index(underlying="SENSEX",spot_symbol="BSE:SENSEX")
    raw=await client.get_research_option_chain(instrument)
    assert len(raw)==2
    assert all(o.mark_iv==0 and o.delta==0 for o in raw)

    async def fake_run(_user, fn):
        return await fn(client)
    monkeypatch.setattr(endpoint,"_run",fake_run)
    monkeypatch.setattr(endpoint,"_resolve_chain_instrument",lambda _symbol:instrument)
    result=await endpoint.research_option_chain(underlying="SENSEX",user=object())
    rows=next(iter(result["chain"].values()))
    assert len(rows)==1
    for leg in (rows[0]["call"],rows[0]["put"]):
        assert leg is not None
        assert leg["oi"]>0
        assert leg["iv"]==0
        assert all(leg[greek] is None for greek in ("delta","theta","vega","gamma"))

    # Even nonfinite upstream IV values must not turn into finite-looking Greeks.
    for quote in quotes.values():
        quote["implied_volatility"]=float("nan")
    raw=await client.get_research_option_chain(instrument)
    assert len(raw)==2
    assert all(o.mark_iv==0 and o.delta==0 for o in raw)


@pytest.mark.asyncio
async def test_research_ignores_even_finite_undocumented_iv_and_invalid_master_strikes(monkeypatch):
    expiry=(datetime.now(IST).date()+timedelta(days=10)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    row=_row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry=expiry,strike=80000)
    rows=[row, {**row,"strike":float("nan")}, {**row,"strike":-1},
          {**row,"exchange":"NFO"}, {**row,"strike":float("inf")}]
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=rows))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    monkeypatch.setattr(client,"get_quote",AsyncMock(return_value=_quotes("BFO","SENSEX")))
    got=await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))
    assert len(got)==1
    assert got[0].mark_iv==0 and got[0].delta==0


@pytest.mark.asyncio
async def test_research_expiry_session_uses_ist_cutoff_not_midnight(monkeypatch):
    import app.services.exchanges.kite.client as adapter
    class Clock(datetime):
        current=datetime(2026,11,26,10,0,tzinfo=IST)
        @classmethod
        def now(cls,tz=None):
            return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)
    monkeypatch.setattr(adapter,"datetime",Clock)
    monkeypatch.setattr(adapter.time,"time",lambda:Clock.current.timestamp())
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    row=_row(underlying="SENSEX",option_exchange="BFO",side="CE",expiry="2026-11-26",strike=80000)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=[row]))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(return_value=80000.0))
    quote=_quotes("BFO","SENSEX")
    quote['BFO:SENSEXFIXTURECE']['timestamp']=Clock.current.isoformat()
    monkeypatch.setattr(client,"get_quote",AsyncMock(return_value=quote))
    got=await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))
    assert len(got)==1 and got[0].dte==0
    Clock.current=datetime(2026,11,26,15,30,tzinfo=IST)
    assert await client.get_research_option_chain(_index(underlying="SENSEX",spot_symbol="BSE:SENSEX"))==[]


def test_research_metadata_requires_valid_book_and_master():
    from app.services.exchanges.kite.client import _research_contract_metadata
    book = {"buy": [{"price": 10, "quantity": 100, "orders": 2}],
            "sell": [{"price": 10.05, "quantity": 50, "orders": 1},
                     {"price": 0, "quantity": 0, "orders": 0}]}
    meta = _research_contract_metadata({"lot_size": 50, "tick_size": 0.05}, {"depth": book})
    assert meta["lot_size"] == 50
    assert meta["tick_size"] == 0.05
    assert len(meta["depth"]["sell"]) == 1
    assert _research_contract_metadata({"lot_size": True, "tick_size": float("nan")}, {}) == {
        "lot_size": None, "tick_size": None, "depth": None, "ohlc": None}
    for bad in ({"buy": [{"price": 11, "quantity": 1, "orders": 1}], "sell": book["sell"]},
                {"buy": [{"price": 10, "quantity": -1, "orders": 1}], "sell": book["sell"]},
                {"buy": [{"price": 10}], "sell": book["sell"]}):
        assert _research_contract_metadata({}, {"depth": bad})["depth"] is None


@pytest.mark.asyncio
async def test_research_spot_requires_exact_source_timestamp_and_token(monkeypatch):
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    inst=_index(underlying="NIFTY",spot_symbol="NSE:NIFTY 50")
    inst.zerodha_token=123
    timestamp=datetime.now(IST).isoformat()
    quote={"instrument_token":123,"last_price":25000,"timestamp":timestamp,
           "ohlc":{"open":24990,"high":25010,"low":24980,"close":24950}}
    get_quote=AsyncMock(return_value={"NSE:NIFTY 50":quote})
    monkeypatch.setattr(client,"get_quote",get_quote)
    value=await client.get_research_spot_quote(inst)
    assert value["price"]==25000
    assert value["timestamp_ms"]==int(datetime.fromisoformat(timestamp).timestamp()*1000)
    assert value["ohlc"]==quote["ohlc"]
    for patch in ({"timestamp":None},{"instrument_token":124},{"last_price":float("nan")}):
        get_quote.return_value={"NSE:NIFTY 50":{**quote,**patch}}
        assert await client.get_research_spot_quote(inst) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("name,venue", [("SENSEX","BFO"),("NIFTY","NFO")])
async def test_scheduled_index_window_precedes_quote_limit_and_freezes_strikes(name,venue,monkeypatch):
    today=datetime.now(IST).date()
    expiry=(today+timedelta(days=10)).isoformat()
    later=(today+timedelta(days=17)).isoformat()
    client=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    instrument=_index(underlying=name,spot_symbol="BSE:SENSEX" if venue=="BFO" else "NSE:NIFTY 50")
    master=[]
    for d,ks in [(later,range(19800,20001)),(expiry,range(19700,20301,100))]:
        for k in ks:
            for side in ("CE","PE"):
                row=_row(underlying=name,option_exchange=venue,side=side,expiry=d,strike=k)
                row["tradingsymbol"]=name+d.replace("-","")+str(k)+side
                master.append(row)
    monkeypatch.setattr(client._instruments,"load",AsyncMock(return_value=master))
    monkeypatch.setattr(client,"_load_nfo_instruments",AsyncMock(return_value=master))
    monkeypatch.setattr(client,"get_index_price",AsyncMock(side_effect=[20000.,20100.,20100.]))
    calls=[]
    async def quote(keys):
        calls.append(keys)
        q=_quotes(venue,name)
        return {key:q[venue+":"+name+"FIXTURE"+key[-2:]] for key in (keys[:-1] if len(calls)==3 else keys)}
    monkeypatch.setattr(client,"get_quote",quote)
    first=await client.get_research_option_chain(instrument,window=(expiry,()))
    assert len(first)==10 and {x.expiry_date for x in first}=={expiry}
    strikes=tuple(sorted({x.strike for x in first}))
    assert strikes==(19800,19900,20000,20100,20200)
    second=await client.get_research_option_chain(instrument,window=(expiry,strikes))
    assert len(second)==10 and calls[0]==calls[1]
    assert await client.get_research_option_chain(instrument,window=(expiry,strikes))==[]
