"""Offline scope and source assertions for Sterling Extended futures enumeration.

Read-only authenticated Kite instrument-master paths only. No broker network
calls, order submissions or synthetic live prices.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from app.services.exchanges.kite.client import KiteClient
from app.services.exchanges.kite.errors import KiteError, KiteTokenError


def future(exchange, name, symbol, expiry="2026-11-26"):
    return {
        "exchange": exchange,
        "segment": f"{exchange}-FUT",
        "instrument_type": "FUT",
        "name": name,
        "tradingsymbol": symbol,
        "expiry": expiry,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("exchange", ["NFO", "BFO"])
async def test_research_futures_enumerates_all_returned_master_rows(exchange,monkeypatch):
    c=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    rows=[
        future(exchange, "NAMEB", "NAMEBDEC"),
        future(exchange, "NAMEA", "NAMEANOV"),
        future(exchange, "NAMEA", "NAMEADEC"),
        future("BFO" if exchange=="NFO" else "NFO", "FOREIGN", "FOREIGNNOV"),
        dict(future(exchange,"OPTION","OPTIONCE"),instrument_type="CE",segment=exchange+"-OPT"),
        {"exchange":exchange,"segment":exchange+"-FUT","instrument_type":"FUT","name":"","tradingsymbol":""},
    ]
    load=AsyncMock(return_value=rows)
    monkeypatch.setattr(c._instruments,"load",load)
    res=await c.get_research_futures_universe(exchange)
    load.assert_awaited_once_with(exchange)
    assert res["exchange"]==exchange
    assert res["source"]=="authenticated_broker_instrument_master"
    assert res["listing_scope"]=="all_rows_in_returned_broker_master"
    assert res["master_rows"]==len(rows)
    assert res["count"]==4
    assert len(res["instruments"])==res["count"]
    assert [r["tradingsymbol"] for r in res["instruments"]]==[
        "","NAMEADEC","NAMEANOV","NAMEBDEC",
    ]
    assert all(r["exchange"]==exchange for r in res["instruments"])
    assert all(r["instrument_type"]=="FUT" for r in res["instruments"])


@pytest.mark.asyncio
async def test_research_futures_needs_real_session_not_paper_placeholder(monkeypatch):
    c=KiteClient(is_paper=True)
    load=AsyncMock(return_value=[future("NFO","NIFTY","NIFTYNOV")])
    monkeypatch.setattr(c._instruments,"load",load)
    with pytest.raises(KiteTokenError):
        await c.get_research_futures_universe("NFO")
    load.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_master_never_attests_complete_listing(monkeypatch):
    c=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    monkeypatch.setattr(c._instruments,"load",AsyncMock(return_value=[]))
    with pytest.raises(KiteError):
        await c.get_research_futures_universe("BFO")


@pytest.mark.asyncio
async def test_invalid_exchange_fails_before_fetch(monkeypatch):
    c=KiteClient(api_key="offline-test",access_token="offline-test",is_paper=True)
    load=AsyncMock()
    monkeypatch.setattr(c._instruments,"load",load)
    with pytest.raises(ValueError):
        await c.get_research_futures_universe("NSE")
    load.assert_not_awaited()


@pytest.mark.asyncio
async def test_research_route_is_distinct_from_legacy_instruments_and_fail_closed(monkeypatch):
    from app.api.v1.endpoints import kite as endpoint
    read=AsyncMock(return_value={
        "source":"authenticated_broker_instrument_master",
        "listing_scope":"all_rows_in_returned_broker_master",
        "exchange":"BFO","master_rows":1,"count":1,"instruments":[future("BFO","SENSEX","SENSEXNOV")],
    })
    client=SimpleNamespace(get_research_futures_universe=read)
    async def fake_run(_user,fn):
        return await fn(client)
    monkeypatch.setattr(endpoint,"_run",fake_run)
    response=await endpoint.research_futures(exchange="BFO",user=object())
    assert response["count"]==1
    read.assert_awaited_once_with("BFO")
    with pytest.raises(HTTPException) as invalid:
        await endpoint.research_futures(exchange="NSE",user=object())
    assert invalid.value.status_code==400
    read.assert_awaited_once()
    async def fake_old(_user,fn):
        return await fn(SimpleNamespace())
    monkeypatch.setattr(endpoint,"_run",fake_old)
    with pytest.raises(HTTPException) as unavailable:
        await endpoint.research_futures(exchange="NFO",user=object())
    assert unavailable.value.status_code==503
