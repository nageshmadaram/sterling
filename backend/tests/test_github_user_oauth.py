"""Offline security and authorization tests; no GitHub or broker calls."""
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.v1.endpoints import pull_request_report as routes
from app.core.auth import UserContext, get_current_user
from app.services import github_user_oauth as oauth
from app.services import github_delivery as delivery

SHA = "a" * 40
TOKEN_A = "ghu_synthetic_personal_token_alice"
TOKEN_B = "ghu_synthetic_personal_token_bob"
REFRESH = "ghr_synthetic_refresh_token_alice"


@pytest.fixture
def world(monkeypatch):
    memory = {}
    calls = []
    now = SimpleNamespace(value=10000.0)
    monkeypatch.setenv("STERLING_SECRET_KEY", "synthetic-strong-fernet-key-" + "x" * 45)
    monkeypatch.setenv("STERLING_GITHUB_CLIENT_ID", "Iv1.syntheticClient")
    monkeypatch.setenv("STERLING_GITHUB_CLIENT_SECRET", "synthetic-client-secret-value-" + "x" * 50)
    monkeypatch.setattr(delivery, "_read", lambda key: memory.get(key, ""))
    monkeypatch.setattr(delivery, "_write", lambda key, value: memory.__setitem__(key, value))
    monkeypatch.setattr(delivery, "_REPO_CACHE", {})
    monkeypatch.setattr(oauth.time, "time", lambda: now.value)

    def remote(url, **kwargs):
        calls.append((url, kwargs))
        if url == "https://github.com/login/oauth/access_token":
            if kwargs.get("form", {}).get("grant_type") == "refresh_token":
                return {"access_token": TOKEN_B, "token_type": "bearer",
                        "expires_in": 28800, "refresh_token": REFRESH,
                        "refresh_token_expires_in": 1600000}
            return {"access_token": TOKEN_A, "token_type": "bearer",
                    "expires_in": 28000, "refresh_token": REFRESH,
                    "refresh_token_expires_in": 1600000}
        if url == "https://api.github.com/user":
            return {"id": 42, "login": "sterling-user"}
        raise AssertionError("Unallowlisted provider URL " + url)

    monkeypatch.setattr(delivery, "_request", remote)
    monkeypatch.setattr(delivery, "repo_get", lambda path, token:
        {"commit": {"sha": SHA}} if path == "/branches/main"
        else [] if path.startswith("/pulls?") else pytest.fail("Unknown repository path"))
    return SimpleNamespace(store=memory, calls=calls, clock=now)


def test_web_flow_state_pkce_and_encrypted_per_user_tokens(world):
    url, cookie = oauth.start("alice")
    parsed = urlsplit(url)
    assert parsed.scheme == "https" and parsed.netloc == "github.com"
    assert parsed.path == "/login/oauth/authorize"
    query = parse_qs(parsed.query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == ["offline_access"]
    assert query["redirect_uri"] == [oauth.CALLBACK]
    state = query["state"][0]
    assert state not in cookie and cookie not in json.dumps(world.store)
    assert query["code_challenge"][0] not in json.dumps(world.store)
    assert not oauth.status("alice")["connected"]
    assert oauth.complete(state, "github-code-123456", cookie, lambda uid: assert_uid(uid, "alice")) == {
        "connected": True, "login": "sterling-user"}
    assert oauth.status("alice")["connected"] and oauth.status("alice")["login"] == "sterling-user"
    assert not oauth.status("bob")["connected"]
    for secret in (TOKEN_A, REFRESH):
        assert secret not in str(world.store)
    assert oauth.token_for("alice") == TOKEN_A
    assert oauth.token_for("bob") == ""
    with pytest.raises(delivery.Unavailable):
        oauth.complete(state, "github-code-123456", cookie, lambda uid: None)


def assert_uid(value, expected):
    assert value == expected


def test_state_cookie_binding_expiry_and_replacement(world):
    first_url, first_cookie = oauth.start("alice")
    first_state = parse_qs(urlsplit(first_url).query)["state"][0]
    with pytest.raises(delivery.Unavailable):
        oauth.complete(first_state, "github-code-123456", "unrelated-cookie-" + "z" * 40,
                       lambda uid: None)
    assert not world.calls
    second_url, second_cookie = oauth.start("alice")
    second_state = parse_qs(urlsplit(second_url).query)["state"][0]
    with pytest.raises(delivery.Unavailable):
        oauth.complete(first_state, "github-code-123456", first_cookie, lambda uid: None)
    assert not world.calls
    world.clock.value += oauth.LIFETIME_SECONDS + 1
    with pytest.raises(delivery.Unavailable):
        oauth.complete(second_state, "github-code-123456", second_cookie, lambda uid: None)
    assert not world.calls


def test_provider_and_permission_fail_closed_without_storing_auth(world, monkeypatch):
    url, cookie = oauth.start("member")
    state = parse_qs(urlsplit(url).query)["state"][0]
    with pytest.raises(HTTPException) as error:
        oauth.complete(state, "github-code-123456", cookie,
                       lambda uid: (_ for _ in ()).throw(HTTPException(403, "Access revoked")))
    assert error.value.status_code == 403
    assert not world.calls
    assert not oauth.status("member")["connected"]
    url, cookie = oauth.start("member")
    state = parse_qs(urlsplit(url).query)["state"][0]
    monkeypatch.setattr(delivery, "repo_get", lambda *a, **kw:
        (_ for _ in ()).throw(delivery.Unavailable("Private repository denied")))
    with pytest.raises(delivery.Unavailable):
        oauth.complete(state, "github-code-123456", cookie, lambda uid: None)
    assert not oauth.status("member")["connected"]


def test_expired_token_rotates_per_user_refresh_and_disconnect(world):
    url, cookie = oauth.start("alice")
    oauth.complete(parse_qs(urlsplit(url).query)["state"][0], "github-code-123456", cookie,
                   lambda uid: None)
    world.clock.value += 28000
    assert oauth.token_for("alice") == TOKEN_B
    assert oauth.token_for("bob") == ""
    oauth.disconnect("alice")
    assert not oauth.status("alice")["connected"]
    assert oauth.token_for("alice") == ""
    assert oauth.status("bob")["configured"]


def test_legacy_device_tokens_are_not_personal_oauth_and_are_scrubbed(world):
    # Historical device auth cannot silently authorize the newer OAuth UI.
    delivery._save("alice", "auth", {"token": TOKEN_A, "expires_at": None})
    assert not oauth.status("alice")["connected"]
    assert oauth.token_for("alice") == ""
    url, cookie = oauth.start("alice")
    state = parse_qs(urlsplit(url).query)["state"][0]
    oauth.complete(state, "github-code-123456", cookie, lambda uid: None)
    assert delivery._load("alice", "auth") == {}
    assert oauth.token_for("alice") == TOKEN_A
    oauth.disconnect("alice")
    assert delivery._load("alice", "auth") == {}
    assert delivery._load("alice", "oauth_auth") == {}


def test_callback_is_provider_only_and_does_not_grant_kite_access():
    from app.core.feature_access import route_policy
    assert route_policy("/api/v1/ops/github-connection/callback", "GET") == "provider"
    assert route_policy("/api/v1/ops/github-connection/start", "POST") == "configuration"
    assert route_policy("/api/v1/ops/github-connection", "DELETE") == "configuration"
    assert route_policy("/api/v1/ops/github-connection/not-a-route", "POST") == "kite"


def test_releases_only_grant_allows_linking_but_not_other_integrations(monkeypatch):
    def require(user, section, *args, **kwargs):
        if section == "integrations":
            raise HTTPException(403, "Not granted")
        assert section == "releases"
        return {"visible": True}
    monkeypatch.setattr(routes, "require_configuration", require)
    assert routes._require_releases_page_access(UserContext(user_id="member")) == {"visible": True}
    monkeypatch.setattr(routes, "require_configuration",
                        lambda user, section, *a, **kw: (_ for _ in ()).throw(HTTPException(403)))
    with pytest.raises(HTTPException) as exc:
        routes._require_releases_page_access(UserContext(user_id="member"))
    assert exc.value.status_code == 403


def test_auth_routes_require_sterling_access_except_cookie_bound_callback(world, monkeypatch):
    monkeypatch.setattr(routes, "require_configuration", lambda user,*a,**kw: None)
    app=FastAPI()
    app.include_router(routes.router,prefix="/api/v1")
    actor=[UserContext(user_id="alice",role="user")]
    app.dependency_overrides[get_current_user]=lambda:actor[0]
    with TestClient(app,base_url="https://www.sterlinghq.me") as client:
        initial=client.get("/api/v1/ops/github-connection")
        assert initial.json()["access_allowed"] and not initial.json()["connected"]
        started=client.post("/api/v1/ops/github-connection/start")
        assert started.status_code==200 and "httponly" in started.headers["set-cookie"].lower()
        assert "secure" in started.headers["set-cookie"].lower()
        query=parse_qs(urlsplit(started.json()["authorization_url"]).query)
        state=query["state"][0]
        # Actual OAuth callback has NO Authorization/Bearer and cannot choose a
        # Sterling user. The server decrypts the UID from the state only.
        completed=client.get("/api/v1/ops/github-connection/callback",
              params={"state":state,"code":"github-code-123456"},follow_redirects=False)
        assert completed.status_code==303
        assert completed.headers["location"]=="/github?view=setup&github=connected"
        assert "github-code" not in completed.headers["location"]
        assert client.get("/api/v1/ops/github-connection").json()["login"]=="sterling-user"
        assert client.delete("/api/v1/ops/github-connection").json()["connected"] is False
        assert not client.get("/api/v1/ops/github-connection").json()["connected"]
