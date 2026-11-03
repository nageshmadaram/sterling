"""Contract regressions: upstream errors never reveal secrets through HTTP responses."""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints import kite
from app.core.auth import UserContext


_SENSITIVE = "db-password=super-secret-example request_token=do-not-expose"


def _run(coro):
    return asyncio.run(coro)


def test_kite_client_acquisition_redacts_internal_exception(monkeypatch):
    monkeypatch.setattr(kite.kite_accounts, "get_active", lambda _uid: object())

    async def fail(_acct):
        raise RuntimeError(_SENSITIVE)

    monkeypatch.setattr(kite.kite_accounts, "acquire_client", fail)
    with pytest.raises(HTTPException) as caught:
        _run(kite._run(UserContext(user_id="test-user"), lambda _client: None))
    assert caught.value.status_code == 503
    assert caught.value.detail == "Kite service unavailable"
    assert _SENSITIVE not in str(caught.value.detail)


def test_kite_unexpected_broker_failure_redacts_internal_exception(monkeypatch):
    monkeypatch.setattr(kite.kite_accounts, "get_active", lambda _uid: object())

    async def acquire(_acct):
        return object()

    async def fail(_client):
        raise RuntimeError(_SENSITIVE)

    monkeypatch.setattr(kite.kite_accounts, "acquire_client", acquire)
    with pytest.raises(HTTPException) as caught:
        _run(kite._run(UserContext(user_id="test-user"), fail))
    assert caught.value.status_code == 502
    assert caught.value.detail == "Kite broker request failed"
    assert _SENSITIVE not in str(caught.value.detail)


def test_kite_expired_token_does_not_reveal_upstream_error(monkeypatch):
    from app.services.exchanges.kite.errors import KiteTokenError

    monkeypatch.setattr(kite.kite_accounts, "get_active", lambda _uid: object())

    async def acquire(_acct):
        return object()

    async def token_failure(_client):
        raise KiteTokenError(_SENSITIVE)

    async def not_renewed(_uid, _acct):
        return False

    monkeypatch.setattr(kite.kite_accounts, "acquire_client", acquire)
    monkeypatch.setattr(kite.kite_auth, "renew", not_renewed)
    with pytest.raises(HTTPException) as caught:
        _run(kite._run(UserContext(user_id="test-user"), token_failure))
    assert caught.value.status_code == 401
    assert caught.value.detail == "Kite session expired; sign in again"
    assert _SENSITIVE not in str(caught.value.detail)


def test_datalake_status_redacts_backend_failure(monkeypatch):
    from app.api.v1.endpoints import datalake

    class FailingLake:
        @staticmethod
        def lake_status():
            raise RuntimeError(_SENSITIVE)

    monkeypatch.setattr(datalake, "_kitelake", lambda: FailingLake())
    response = datalake.get_status(_user=UserContext(user_id="tenant-user"))
    assert response["available"] is False
    assert response["reason"] == "Could not inspect the data folder"
    assert _SENSITIVE not in repr(response)


def test_datalake_volumes_redacts_backend_failure(monkeypatch):
    from app.api.v1.endpoints import datalake

    class FailingLake:
        @staticmethod
        def list_volumes():
            raise RuntimeError(_SENSITIVE)

    monkeypatch.setattr(datalake, "_kitelake", lambda: FailingLake())
    response = datalake.list_volumes(_user=UserContext(user_id="tenant-user"))
    assert response["volumes"] == []
    assert response["error"] == "Could not enumerate volumes"
    assert _SENSITIVE not in repr(response)


def test_datalake_browse_redacts_backend_failure(monkeypatch):
    from app.api.v1.endpoints import datalake

    class FailingLake:
        @staticmethod
        def browse(path, *, show_hidden):
            raise RuntimeError(_SENSITIVE)

    monkeypatch.setattr(datalake, "_kitelake", lambda: FailingLake())
    response = datalake.browse(
        path="/tmp", show_hidden=False,
        _user=UserContext(user_id="operator", role="admin"),
    )
    assert response["error"] == "Could not list that folder"
    assert _SENSITIVE not in repr(response)


def test_kite_engine_expiry_calendar_redacts_provider_error(monkeypatch):
    from app.api.v1.endpoints import kite_engine
    from app.services.exchanges.kite.errors import KiteError

    class FailingClient:
        async def search_instruments(self, *_args, **_kwargs):
            raise KiteError(_SENSITIVE)

    async def acquire(_user):
        return FailingClient()

    monkeypatch.setattr(kite_engine, "_client", acquire)
    with pytest.raises(HTTPException) as caught:
        _run(kite_engine.expiry_calendar(user=UserContext(user_id="tenant-user")))
    assert caught.value.status_code == 502
    assert caught.value.detail == "Kite instrument fetch failed"
    assert _SENSITIVE not in str(caught.value.detail)
