"""Browser-origin regression tests for the canonical Sterling API.

No backend lifespan, Kite connection, database or network service is started.
CORS is not an authorization system; backend identity/RBAC remain mandatory.
"""
from pathlib import Path

import pytest

from app.core.config import Settings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient


MAIN_SOURCE = Path(__file__).resolve().parents[2] / "main.py"
EXPECTED_PUBLIC_ORIGIN = "https://www.sterlinghq.me"


def _browser_origin_test_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[EXPECTED_PUBLIC_ORIGIN],
        allow_origin_regex=None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/private-fixture")
    def fixture():
        return {"ok": True}

    return TestClient(app)


def test_canonical_api_uses_explicit_cors_only():
    text = MAIN_SOURCE.read_text(encoding="utf-8")
    assert "allow_origins=settings.cors_origins" in text
    assert "allow_origin_regex=None" in text
    assert "allow_origin_regex=r" not in text


def test_named_public_origin_is_allowed():
    client = _browser_origin_test_client()
    response = client.get(
        "/private-fixture", headers={"Origin": EXPECTED_PUBLIC_ORIGIN}
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == EXPECTED_PUBLIC_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"


def test_arbitrary_cloudflare_and_lan_origins_not_trusted():
    client = _browser_origin_test_client()
    for origin in (
        "https://attacker.trycloudflare.com",
        "http://127.0.0.1:5180",
        "http://192.168.1.11:5173",
        "https://evil.example",
        "null",
    ):
        response = client.get("/private-fixture", headers={"Origin": origin})
        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers


def test_untrusted_preflight_cannot_grant_credentials():
    client = _browser_origin_test_client()
    response = client.options(
        "/private-fixture",
        headers={
            "Origin": "https://attacker.trycloudflare.com",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert "access-control-allow-origin" not in response.headers
    assert response.status_code == 400


def test_trusted_preflight_may_use_authorization_header():
    client = _browser_origin_test_client()
    response = client.options(
        "/private-fixture",
        headers={
            "Origin": EXPECTED_PUBLIC_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == EXPECTED_PUBLIC_ORIGIN


@pytest.mark.parametrize("origin", [
    "*",
    "null",
    "https://*.trycloudflare.com",
    "https://example.com/path",
    "https://example.com/",
    "https://user:password@example.com",
    "https://example.com?redirect=https://evil.example",
    "https://example.com#fragment",
    "http://evil.example",
    "http://192.168.1.5:9000",
    "javascript:alert(1)",
    "https://example.com:bogus",
])
def test_config_rejects_wildcard_and_untrusted_cors_origins(origin):
    with pytest.raises(ValueError):
        Settings(cors_origins=[origin])


def test_config_only_accepts_explicit_named_and_loopback_origins():
    config = Settings(cors_origins=[
        "https://www.sterlinghq.me",
        "https://www.sterlinghq.me",
        "https://sterlinghq.me",
        "http://localhost:5173",
        "http://127.0.0.1:5180",
    ])
    assert config.cors_origins == [
        "https://www.sterlinghq.me",
        "https://sterlinghq.me",
        "http://localhost:5173",
        "http://127.0.0.1:5180",
    ]
