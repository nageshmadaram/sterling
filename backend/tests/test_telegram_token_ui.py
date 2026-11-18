"""Replacing a Telegram bot token from the UI, e.g. after a BotFather /revoke."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import admin_connections, kite_telegram as api
from app.core.auth import UserContext, get_current_user
from app.core.security import decrypt, encrypt
from app.services.notifications import kite_telegram_store as store, telegram as transport

NEW = "123456789:" + "A" * 35


@pytest.fixture
def configs(monkeypatch):
    values = {}
    monkeypatch.setattr(store.db, "get_config", lambda key, default="": values.get(key, default))
    monkeypatch.setattr(store.db, "set_config_strict", lambda key, value: values.__setitem__(key, value))
    monkeypatch.setattr(store.db, "get_all_configs", lambda: dict(values))
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", "999:old-token")
    monkeypatch.setattr(transport, "TELEGRAM_CHAT_ID", "4242")
    return values


@pytest.fixture
def client():
    # These route-only clients still need the durable Telegram route/lease
    # tables normally initialized by the application's account startup.
    from app.services.auth import user_store
    user_store._init_table()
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


def test_outbound_system_delivery_probes_without_changing_credentials(configs, client, monkeypatch):
    monkeypatch.setattr(transport, 'TELEGRAM_TOKEN', 'synthetic-secret-token')
    monkeypatch.setattr(transport, 'TELEGRAM_CHAT_ID', '4242')
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(store, 'send_via', send)
    response = client.post('/api/v1/kite/telegram/system/test')
    assert response.status_code == 200
    assert response.json()['ok'] is True
    assert 'sending only' in send.await_args.args[2].lower()
    assert send.await_args.args[:2] == ('synthetic-secret-token', '4242')
    assert not configs and 'synthetic-secret-token' not in response.text


def test_outbound_system_delivery_failure_is_explicit(configs, client, monkeypatch):
    monkeypatch.setattr(store, 'send_via', AsyncMock(return_value=False))
    response = client.post('/api/v1/kite/telegram/system/test')
    assert response.status_code == 200
    assert response.json()['ok'] is False
    assert response.json()['error_code'] == 'SEND_FAILED'
    assert not configs


def test_system_delivery_test_is_admin_only(configs, client, monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(store, 'send_via', send)
    client.app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id='USR-T', username='other', role='user')
    assert client.post('/api/v1/kite/telegram/system/test').status_code == 403
    send.assert_not_awaited()


REVOKED = "123456789:" + "R" * 35   # same bot as NEW, token killed by /revoke


def test_replacing_a_destination_token_also_rotates_the_system_bot(configs, monkeypatch):
    configs["telegram_bot_token"] = encrypt(REVOKED)
    configs["telegram_chat_id"] = "4242"
    transport.restore_legacy_config_from_store()
    other = store.add("USR-T", label="other user", bot_token=REVOKED, chat_id="88")
    unrelated = store.add("USR-T", label="other bot", bot_token="555:" + "U" * 35, chat_id="99")
    t = store.add("default", label="phone", bot_token=REVOKED, chat_id="77")

    store.update("default", t.id, bot_token=NEW)

    assert decrypt(configs["telegram_bot_token"]) == NEW and transport.TELEGRAM_TOKEN == NEW
    assert store.get("USR-T", other.id).bot_token == NEW
    assert store.get("USR-T", unrelated.id).bot_token == "555:" + "U" * 35


def test_a_rotated_destination_token_does_not_shadow_an_environment_token(configs, monkeypatch):
    configs["telegram_bot_token"] = encrypt(REVOKED)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:env")
    store.rotate_bot_token(NEW)
    assert transport.TELEGRAM_TOKEN == "1:env"


def test_replacing_the_system_token_rotates_destinations_on_the_same_bot(configs, client, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=True))
    t = store.add("default", label="phone", bot_token=REVOKED, chat_id="77")
    assert client.put("/api/v1/kite/telegram/system", json={"bot_token": NEW}).status_code == 200
    assert store.get("default", t.id).bot_token == NEW
