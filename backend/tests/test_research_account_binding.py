"""Offline adversarial research identity/GET bounds; no broker credentials/network."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from app.api.v1.endpoints import kite as endpoint


@pytest.mark.asyncio
async def test_expected_account_refused_before_client_acquisition(monkeypatch):
    user = SimpleNamespace(user_id='owner-a')
    active = SimpleNamespace(id='broker-b')
    monkeypatch.setattr(endpoint.kite_accounts, 'get_active', lambda owner: active if owner == 'owner-a' else None)
    acquire = AsyncMock()
    monkeypatch.setattr(endpoint.kite_accounts, 'acquire_client', acquire)
    read = AsyncMock()
    with pytest.raises(HTTPException) as error:
        await endpoint._run(user, read, expected_account_id='broker-a')
    assert error.value.status_code == 409
    acquire.assert_not_awaited()
    read.assert_not_awaited()
    with pytest.raises(HTTPException) as error:
        await endpoint._run(SimpleNamespace(user_id='owner-b'), read, expected_account_id='broker-b')
    assert error.value.status_code == 409
    acquire.assert_not_awaited()


@pytest.mark.asyncio
async def test_switch_during_acquire_keeps_original_client_identity(monkeypatch):
    active = [SimpleNamespace(id='broker-a')]
    client_a = SimpleNamespace(identity='broker-a')
    monkeypatch.setattr(endpoint, '_require_active', lambda user: active[0])
    async def acquire(account):
        active[0] = SimpleNamespace(id='broker-b')
        assert account.id == 'broker-a'
        await asyncio.sleep(0)
        return client_a
    monkeypatch.setattr(endpoint.kite_accounts, 'acquire_client', acquire)
    read = AsyncMock(side_effect=lambda client: client.identity)
    assert await endpoint._run(object(), read, expected_account_id='broker-a') == 'broker-a'
    read.assert_awaited_once_with(client_a)


@pytest.mark.asyncio
async def test_research_quote_account_envelope_and_read_only_bound(monkeypatch):
    read = AsyncMock(return_value={'NFO:NIFTY26NOVFUT': {'oi': 0}})
    client = SimpleNamespace(get_quote=read)
    async def run(user, fn, *, expected_account_id):
        assert expected_account_id == 'broker-a'
        return await fn(client)
    monkeypatch.setattr(endpoint, '_run', run)
    result = await endpoint.research_quotes(i=['NFO:NIFTY26NOVFUT'], account_id='broker-a', user=object())
    assert result == {'account_id':'broker-a','quotes':{'NFO:NIFTY26NOVFUT':{'oi':0}}}
    for symbols in [[], ['NSE:INFY'], ['NFO:X']*2, ['NFO:'+str(i) for i in range(26)], ['BFO:X&account_id=other']]:
        with pytest.raises(HTTPException) as error:
            await endpoint.research_quotes(i=symbols, account_id='broker-a', user=object())
        assert error.value.status_code == 400
    read.assert_awaited_once()


def test_research_routes_require_auth_dependency():
    for path in ['/kite/research-futures','/kite/research-option-chain','/kite/research-quotes']:
        route = next(route for route in endpoint.router.routes if route.path == path)
        assert route.methods == {'GET'}
        assert any(dep.call == endpoint.get_current_user for dep in route.dependant.dependencies)


@pytest.mark.asyncio
@pytest.mark.parametrize("spot", [0.0, -1.0, float("nan"), float("inf")])
async def test_invalid_research_spot_fails_closed_without_nonfinite_json(spot,monkeypatch):
    async def run(user, fn, **kwargs):
        return spot, [], True, None
    monkeypatch.setattr(endpoint, '_run', run)
    with pytest.raises(HTTPException) as error:
        await endpoint.research_option_chain(underlying='SENSEX', user=object())
    assert error.value.status_code == 503


@pytest.mark.asyncio
async def test_research_chain_and_master_require_expected_account_for_attestation(monkeypatch):
    client=SimpleNamespace(get_index_price=AsyncMock(return_value=80000.0),
        get_research_option_chain=AsyncMock(return_value=[]),
        get_research_futures_universe=AsyncMock(return_value={"count":0,"instruments":[]}))
    seen=[]
    async def run(user, fn, *, expected_account_id):
        seen.append(expected_account_id)
        return await fn(client)
    monkeypatch.setattr(endpoint, '_run', run)
    chain=await endpoint.research_option_chain(underlying='SENSEX',user=object(),account_id='broker-a')
    master=await endpoint.research_futures(exchange='BFO',user=object(),account_id='broker-a')
    assert chain['account_id']==master['account_id']=='broker-a'
    assert seen==['broker-a','broker-a']
