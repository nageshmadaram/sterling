"""The administrator links each user's Telegram chat; the shared system bot delivers.

Users have no bot and cannot change anything; they only see whether they are linked.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import admin_connections, kite_telegram as api
from app.core.auth import UserContext, get_current_user
from app.services.notifications import kite_telegram_store as store, telegram as transport, telegram_lifecycle

SYSTEM = "123456789:" + "S" * 35
ADMIN = UserContext(user_id="default", username="operator", role="admin")
FAMILY = UserContext(user_id="USR-F", username="family", role="user")


@pytest.fixture
def configs(monkeypatch):
    values = {}
    monkeypatch.setattr(store.db, "get_config", lambda key, default="": values.get(key, default))
    monkeypatch.setattr(store.db, "set_config_strict", lambda key, value: values.__setitem__(key, value))
    monkeypatch.setattr(store.db, "get_all_configs", lambda: dict(values))
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", SYSTEM)
    monkeypatch.setattr(transport, "TELEGRAM_CHAT_ID", "4242")
    monkeypatch.setattr(api, "_bot_username", AsyncMock(return_value="SterlingBot"))
    monkeypatch.setattr(admin_connections.user_store, "get_by_id", lambda uid: SimpleNamespace(is_active=True))
    # This is the legacy chat config UI contract with a fake provider store.
    # The actual DB-backed cutover/lease admission is tested separately.
    from contextlib import asynccontextmanager
    from app.services.auth import telegram_user_policy
    from app.services.notifications import telegram_legacy_delivery_guard
    monkeypatch.setattr(telegram_user_policy,'alert_route_status',
                        lambda uid:{'mode':'legacy','activated_ms':None})
    @asynccontextmanager
    async def allow_legacy(uid):
        yield True
    monkeypatch.setattr(telegram_legacy_delivery_guard,'legacy_send',allow_legacy)
    return values


@pytest.fixture
def expire(monkeypatch):
    mock = MagicMock(return_value=0)
    monkeypatch.setattr(telegram_lifecycle, "expire_backlog", mock)
    return mock


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(admin_connections, "_admin", lambda user: None)
    app = FastAPI()
    app.include_router(api.router, prefix="/api/v1")
    app.include_router(admin_connections.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: ADMIN
    with TestClient(app) as c:
        yield c


BASE = "/api/v1/admin/users/USR-F/telegram"


def test_admin_links_a_users_chat_with_no_bot_token(configs, client, expire, monkeypatch):
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(store, "send_via", send)
    r = client.post(BASE, json={"label": "Family phone", "chat_id": "55501234"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["system_bot"] and body["reachable"] and body["chat_id"] == "55501234"
    assert send.await_args.args[:2] == (SYSTEM, "55501234")
    [t] = store.enabled_targets("USR-F")
    assert t.system_bot and t.bot_token == SYSTEM and t.bot_token_enc == "" and t.label == "Family phone"
    assert SYSTEM not in r.text
    assert expire.call_count == 0            # linking must NOT discard protective events


def test_a_chat_linked_before_start_is_kept_but_not_reachable(configs, client, expire, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=False))
    r = client.post(BASE, json={"label": "Family", "chat_id": "55501234"})
    assert r.status_code == 200 and r.json()["reachable"] is False
    tid = r.json()["id"]
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=True))
    assert client.post(f"{BASE}/{tid}/test").json()["reachable"] is True


def test_relinking_repoints_and_an_admin_pause_survives(configs, client, expire, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=True))
    tid = client.post(BASE, json={"label": "Family", "chat_id": "55501234"}).json()["id"]
    assert client.patch(f"{BASE}/{tid}", json={"enabled": False}).json()["enabled"] is False
    assert store.enabled_targets("USR-F") == []
    client.post(BASE, json={"label": "Family", "chat_id": "55509999"})
    [t] = store.list_targets("USR-F")
    assert t.chat_id == "55509999" and t.enabled is False
    assert expire.call_count == 0          # no event expiry during legacy chat changes
    client.patch(f"{BASE}/{tid}", json={"enabled": True})
    assert expire.call_count == 0          # resume never drops previously queued events


def test_bad_chat_ids_and_a_missing_system_bot_are_refused(configs, client, expire, monkeypatch):
    monkeypatch.setattr(store, "send_via", AsyncMock(return_value=True))
    assert client.post(BASE, json={"label": "x", "chat_id": "@someone"}).status_code == 400
    monkeypatch.setattr(transport, "TELEGRAM_TOKEN", "")
    assert client.post(BASE, json={"label": "x", "chat_id": "55501234"}).status_code == 409
    assert store.list_targets("USR-F") == []


def test_users_see_only_a_masked_read_only_status(configs, client, expire, monkeypatch):
    client.app.dependency_overrides[get_current_user] = lambda: FAMILY
    assert client.get("/api/v1/kite/telegram/me").json() == {
        "linked": False, "chat_id_masked": "", "reachable": False, "paused": False,
        "bot_username": "SterlingBot", "bot_link": "https://t.me/SterlingBot"}
    store.set_own_chat("USR-F", "55501234", reachable=True)
    body = client.get("/api/v1/kite/telegram/me").json()
    assert body["linked"] and body["chat_id_masked"] == "••••1234" and "55501234" not in str(body)
    # No self-service writes: "me" is not a destination the user may edit.
    assert client.put("/api/v1/kite/telegram/me", json={"chat_id": "1"}).status_code >= 400
    assert client.delete("/api/v1/kite/telegram/me").status_code >= 400
    assert client.post("/api/v1/kite/telegram/me/test").status_code >= 400
    assert store.own_chat("USR-F").chat_id == "55501234"


def test_simulation_view_cannot_read_telegram_status(configs, client):
    client.app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id="sim:USR-F", username="family", role="user", view="simulation", owner_uid="USR-F")
    assert client.get("/api/v1/kite/telegram/me").status_code == 403


def test_system_view_carries_the_bot_link(configs, client):
    from app.services.notifications import telegram_kite
    client.app.dependency_overrides[get_current_user] = lambda: UserContext(
        user_id=telegram_kite.UID, username="operator", role="admin")
    assert client.get("/api/v1/kite/telegram/system").json()["bot_link"] == "https://t.me/SterlingBot"


def test_linked_chats_follow_a_rotated_system_token(configs):
    store.set_own_chat("USR-F", "55501234", reachable=True)
    rotated = "123456789:" + "N" * 35
    store.rotate_bot_token(rotated)
    transport.TELEGRAM_TOKEN = rotated
    [t] = store.enabled_targets("USR-F")
    assert t.bot_token_enc == "" and t.bot_token == rotated


def test_admin_bot_never_replies_to_unauthorized_telegram_users(configs,monkeypatch):
    import asyncio
    from app.services.notifications import telegram_bot
    sent=AsyncMock(return_value={'ok':True})
    monkeypatch.setattr(telegram_bot,'_send',sent)
    asyncio.run(telegram_bot._handle_update(
        {'message':{'chat':{'id':55501234,'type':'private'},
                    'from':{'id':55501234},'text':'/start'}}))
    sent.assert_not_awaited()  # Only the distinct user bot helps its own users.


def test_customer_destination_cannot_send_into_admin_controller_chat(configs):
    from app.core.auth import DEFAULT_USER_ID
    # A historic, otherwise enabled destination is preserved but not routable.
    store.set_own_chat("USR-F", "4242", reachable=True)
    assert store.list_targets("USR-F")[0].chat_id == "4242"
    assert store.enabled_targets("USR-F") == []
    # The real controller remains able to receive the admin's own alerts.
    store.set_own_chat(DEFAULT_USER_ID, "4242", reachable=True)
    assert len(store.enabled_targets(DEFAULT_USER_ID)) == 1
