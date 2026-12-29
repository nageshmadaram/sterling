"""Persistence and key validation for Studio edition/layout UI preferences."""
from __future__ import annotations

import json
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints import ui_preferences
from app.core import tokens
from app.services import db
from app.services.auth import user_store
from main import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "studio-ui-prefs.db")
    monkeypatch.setenv("STERLING_DB_PATH", db_path)
    monkeypatch.setattr(db, "_DB_PATH", db_path)
    monkeypatch.setattr(db, "_available", True)
    db.init()
    user_store.clear()
    user_store._init_table()
    from app.services.auth import mfa

    mfa.migrate()
    yield TestClient(create_app())
    user_store.clear()


def test_studio_edition_and_layout_keys_with_percent_encoding_permitted():
    assert ui_preferences.permitted("sterling.ui.edition.v1:live:member")
    assert ui_preferences.permitted("sterling.ui.edition.v1:simulation:sim%3Adefault")
    assert ui_preferences.permitted("sterling.ui.edition.v1:tenant%2Fa:user%3Ab")
    assert ui_preferences.permitted("sterling.ui.studio.layout.v1:live:user%40example.com")
    assert not ui_preferences.permitted("sterling.ui.edition.v1:live:bad key")
    assert not ui_preferences.permitted("sterling.ui.edition.v1:.token:live")
    assert not ui_preferences.permitted("sterling.ui.edition.v1:live:user.secret")


def test_studio_edition_preference_round_trips_per_account(client):
    alice = user_store.add("alice", "correct horse battery staple", role="user", user_id="alice:1")
    bob = user_store.add("bob", "correct horse battery staple", role="user", user_id="bob:2")
    alice_headers = {"Authorization": f"Bearer {tokens.mint_access(alice.id, alice.username, alice.role, alice.token_version)}"}
    bob_headers = {"Authorization": f"Bearer {tokens.mint_access(bob.id, bob.username, bob.role, bob.token_version)}"}

    me = client.get("/api/v1/auth/me", headers=alice_headers)
    assert me.status_code == 200
    tenant_id = me.json()["tenant_id"]
    key = f"sterling.ui.edition.v1:{tenant_id}:alice%3A1"
    layout_key = f"sterling.ui.studio.layout.v1:{tenant_id}:alice%3A1"
    edition_val = json.dumps({"schema": 1, "edition": "studio", "tone": "dark", "density": "compact", "inspectorWidth": 384, "pinned": False, "revision": 1})
    layout_val = json.dumps({"schema": 1, "density": "compact"})

    saved = client.patch("/api/v1/auth/preferences", headers=alice_headers, json={"values": {key: edition_val, layout_key: layout_val}})
    assert saved.status_code == 200
    assert saved.json()["rejected"] == {}
    assert saved.json()["values"][key] == edition_val
    assert saved.json()["values"][layout_key] == layout_val

    alice_read = client.get("/api/v1/auth/preferences", headers=alice_headers)
    assert alice_read.status_code == 200
    assert json.loads(alice_read.json()["values"][key])["edition"] == "studio"

    bob_read = client.get("/api/v1/auth/preferences", headers=bob_headers)
    assert bob_read.status_code == 200
    assert key not in bob_read.json()["values"]
