"""Regression gates for the non-authorizing OpenAlgo migration catalog."""
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import pytest

from app.api.v1.endpoints import platform_catalog as endpoint
from app.core import runtime_env
from app.core.auth import UserContext, get_current_user
from app.services.platform_catalog import SURFACES, surface_snapshot


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(endpoint.router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="owner")
    monkeypatch.setattr(endpoint, "require_feature", lambda _user, _feature: None)
    with TestClient(app) as test_client:
        yield test_client


def test_catalog_is_read_only_and_does_not_mount_planned_routes(client):
    response = client.get("/api/v1/platform/surfaces")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, private"
    body = response.json()
    assert body["catalog_authorizes_execution"] is False
    assert body["catalog_mounts_planned_routes"] is False
    assert body["contract_version"] == "0.1.0"
    assert {row["key"] for row in body["surfaces"]} == {
        "broker_api", "python", "flow", "strategy", "tools", "trading", "scalping"
    }
    assert len({row["path"] for row in body["surfaces"]}) == len(body["surfaces"])
    assert next(row for row in body["surfaces"] if row["key"] == "broker_api")["state"] == "existing_partial"
    assert all(row["state"] == "planned" for row in body["surfaces"] if row["kind"] == "ui")
    for path in ("/python", "/flow", "/strategy", "/tools", "/trading", "/scalping"):
        assert client.get(path).status_code == 404
    assert client.post("/api/v1/platform/surfaces").status_code == 405


def test_registry_returns_independent_snapshots():
    before = surface_snapshot()
    before[0]["label"] = "modified"
    assert surface_snapshot()[0]["label"] == SURFACES[0].label


def test_feature_denial_is_not_ignored(client, monkeypatch):
    def deny(_user, _feature):
        raise HTTPException(status_code=403, detail="Kite access denied")
    monkeypatch.setattr(endpoint, "require_feature", deny)
    assert client.get("/api/v1/platform/surfaces").status_code == 403


def test_production_requires_real_operator_auth(client, monkeypatch):
    monkeypatch.setattr(runtime_env, "is_production", lambda: True)
    client.app.dependency_overrides.clear()
    assert client.get("/api/v1/platform/surfaces").status_code == 401
