"""Browser-origin regression tests for the canonical Sterling API.

No backend lifespan, Kite connection, database or network service is started.
CORS is not an authorization system; backend identity/RBAC remain mandatory.
"""
from pathlib import Path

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
