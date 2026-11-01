"""Replacing a Telegram bot token from the UI, e.g. after a BotFather /revoke."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import admin_connections, kite_telegram as api
from app.core.auth import UserContext, get_current_user
from app.core.security import decrypt
from app.services.notifications import kite_telegram_store as store, telegram as transport

NEW = "123456789:" + "A" * 35


@pytest.fixture
def configs(monkeypatch):
    values = {}
    monkeypatch.setattr(store.db, "get_config", lambda key, default="": values.get(key, default))
    monkeypatch.setattr(store.db, "set_config_strict", lambda key, value: values.__setitem__(key, value))
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", "999:old-token")
    monkeypatch.setattr(transport, "TELEGRAM_CHAT_ID", "4242")
    return values


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(api.router, prefix="/api/v1")
    app.include_router(admin_connections.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="default", username="operator", role="admin")
    with TestClient(app) as c:
        yield c


def test_a_new_system_token_is_saved_encrypted_after_telegram_accepts_it(configs, client, monkeypatch):
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(store, "send_via", send)
    r = client.put("/api/v1/kite/telegram/system", json={"bot_token": NEW})
    assert r.status_code == 200, r.text
    assert send.await_args.args[:2] == (NEW, "4242")
    assert configs["telegram_bot_token"] != NEW and decrypt(configs["telegram_bot_token"]) == NEW
    assert transport.TELEGRAM_TOKEN == NEW                # live without a restart
    body = r.json()
    assert body["token_hint"] == NEW[-6:] and body["verified"] and NEW not in r.text


def test_nothing_is_saved_when_telegram_refuses(configs, client, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=False))
    r = client.put("/api/v1/kite/telegram/system", json={"bot_token": NEW})
    assert r.status_code == 400 and "Nothing was changed" in r.json()["detail"]
    assert "telegram_bot_token" not in configs and transport.TELEGRAM_TOKEN == "999:old-token"


def test_a_token_from_the_environment_is_not_silently_shadowed(configs, client, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:env")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(store, "send_via", send)
    r = client.put("/api/v1/kite/telegram/system", json={"bot_token": NEW})
    assert r.status_code == 409 and "backend/.env" in r.json()["detail"]
    send.assert_not_awaited()
    assert client.get("/api/v1/kite/telegram/system").json()["source"] == "environment"


def test_malformed_tokens_and_other_users_are_refused(configs, client):
    assert client.put("/api/v1/kite/telegram/system", json={"bot_token": "not-a-token"}).status_code == 400
    client.app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="USR-T", username="t", role="user")
    assert client.get("/api/v1/kite/telegram/system").status_code == 403
    assert client.put("/api/v1/kite/telegram/system", json={"bot_token": NEW}).status_code == 403


def test_admin_replaces_and_tests_a_users_destination(configs, client, monkeypatch):
    monkeypatch.setattr(admin_connections, "_admin", lambda user: None)
    monkeypatch.setattr(admin_connections.user_store, "get_by_id", lambda uid: SimpleNamespace(is_active=True))
    t = store.add("USR-T", label="phone", bot_token="999:old-token", chat_id="77")
    base = f"/api/v1/admin/users/USR-T/telegram/{t.id}"
    r = client.patch(base, json={"bot_token": NEW})
    assert r.status_code == 200 and r.json()["bot_token_hint"] == NEW[-6:] and NEW not in r.text
    assert store.get("USR-T", t.id).bot_token == NEW and store.get("USR-T", t.id).chat_id == "77"
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=True))
    assert client.post(base + "/test").json()["reachable"] is True
    assert client.patch("/api/v1/admin/users/USR-T/telegram/missing", json={"chat_id": "1"}).status_code == 404


def test_explicit_system_delivery_test_does_not_change_credentials(configs, client, monkeypatch):
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", "synthetic-secret-token")
    monkeypatch.setattr(transport, "TELEGRAM_CHAT_ID", "4242")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(store, "send_via", send)

    response = client.post("/api/v1/kite/telegram/system/test")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert "sending only" in send.await_args.args[2].lower()
    assert send.await_args.args[:2] == ("synthetic-secret-token", "4242")
    assert configs == {}
    assert "synthetic-secret-token" not in response.text


def test_failed_system_delivery_is_reported_without_false_success(configs, client, monkeypatch):
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", "synthetic-secret-token")
    monkeypatch.setattr(transport, "TELEGRAM_CHAT_ID", "4242")
    send = AsyncMock(return_value=False)
    monkeypatch.setattr(store, "send_via", send)

    response = client.post("/api/v1/kite/telegram/system/test")
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert response.json()["error_code"] == "SEND_FAILED"
    assert not configs


def test_system_delivery_test_requires_operator(configs, client, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock())
    client.app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id="USR-T", username="other", role="user",
    )
    assert client.post("/api/v1/kite/telegram/system/test").status_code == 403
    store.send_via.assert_not_awaited()
