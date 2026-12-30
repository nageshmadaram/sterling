from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services import gamma_move as gamma
from app.services.exchanges.kite import accounts

@pytest.mark.asyncio
async def test_empty_master_is_not_cached_as_a_quiet_universe(monkeypatch):
    account=SimpleNamespace(id='master-account')
    client=SimpleNamespace(_account_generation='first',search_instruments=AsyncMock(side_effect=[[],[{'name':'ACTUAL'}]]))
    monkeypatch.setattr(accounts,'get_active',lambda uid:account);monkeypatch.setattr(accounts,'acquire_client',AsyncMock(return_value=client));monkeypatch.setattr(gamma,'_dump_cache',{})
    with pytest.raises(RuntimeError,match='unavailable'):await gamma.nfo_dump('master-owner')
    assert await gamma.nfo_dump('master-owner')==[{'name':'ACTUAL'}]
    assert client.search_instruments.await_count==2

@pytest.mark.asyncio
async def test_reconnected_account_does_not_reuse_previous_identity_master(monkeypatch):
    account=SimpleNamespace(id='master-account')
    first=SimpleNamespace(_account_generation='first',search_instruments=AsyncMock(return_value=[{'name':'OLD'}]))
    second=SimpleNamespace(_account_generation='second',search_instruments=AsyncMock(return_value=[{'name':'NEW'}]))
    monkeypatch.setattr(accounts,'get_active',lambda uid:account);acquire=AsyncMock(side_effect=[first,second,second]);monkeypatch.setattr(accounts,'acquire_client',acquire);monkeypatch.setattr(gamma,'_dump_cache',{})
    assert await gamma.nfo_dump('master-owner')==[{'name':'OLD'}]
    assert await gamma.nfo_dump('master-owner')==[{'name':'NEW'}]
    assert await gamma.nfo_dump('master-owner')==[{'name':'NEW'}]
    assert second.search_instruments.await_count==1
