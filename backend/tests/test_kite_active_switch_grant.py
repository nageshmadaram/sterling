"""Active broker execution selection needs explicit owner login-management grant.

The selection is NOT a preferred login and does not bypass broker flatness.
No broker calls: all identities, tokens, and state are synthetic.
"""
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core.auth import UserContext
from app.api.v1.endpoints import kite
from app.services.exchanges.kite import accounts

from tests.test_kite_login_preference import profiles, enable_owner


@pytest.mark.asyncio
async def test_unauthorized_user_cannot_activate_existing_broker_profile(profiles,monkeypatch):
    first,second,third=profiles
    monkeypatch.setattr(kite.ticker_manager,'stop',AsyncMock())
    owner=UserContext(user_id='owner',role='user')
    with pytest.raises(HTTPException) as denied:
        await kite.activate_account(first.id,owner)
    assert denied.value.status_code==403
    assert accounts.get_active('owner').id==first.id
    kite.ticker_manager.stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_approved_user_can_reselect_their_own_active_profile(profiles,monkeypatch):
    first,second,third=profiles
    enable_owner()
    monkeypatch.setattr(kite.ticker_manager,'stop',AsyncMock())
    owner=UserContext(user_id='owner',role='user')
    out=await kite.activate_account(first.id,owner)
    assert out.id==first.id and out.user_id=='owner'
    assert accounts.get('other',third.id) is not None
    kite.ticker_manager.stop.assert_awaited_once_with('owner')


@pytest.mark.asyncio
async def test_administrator_does_not_inherit_a_broker_login_permission(profiles,monkeypatch):
    first,second,third=profiles
    monkeypatch.setattr(kite.ticker_manager,'stop',AsyncMock())
    with pytest.raises(HTTPException) as denied:
        await kite.activate_account(first.id,UserContext(user_id='default',role='admin'))
    assert denied.value.status_code==403
    kite.ticker_manager.stop.assert_not_awaited()
