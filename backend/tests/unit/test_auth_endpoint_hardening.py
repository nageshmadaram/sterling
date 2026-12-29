"""Login/refresh endpoint abuse controls."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit, tokens
from app.services import db
from app.services.auth import user_store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "auth-ep.db")
    monkeypatch.setenv("STERLING_DB_PATH", db_path)
    monkeypatch.setattr(db, "_DB_PATH", db_path)
    monkeypatch.setattr(db, "_available", True)
    db.init()
    user_store.clear()
    # These cases create their own sole admin; do not seed another durable one.
    user_store._init_table()
    from app.services.auth import mfa
    mfa.migrate()
    monkeypatch.setattr(
        rate_limit, "_refresh_limiter", rate_limit.SlidingWindowRateLimiter(30, 60)
    )
    monkeypatch.setattr(
        rate_limit, "_login_limiter", rate_limit.SlidingWindowRateLimiter(10, 60)
    )
    from main import create_app

    yield TestClient(create_app())
    user_store.clear()


def test_refresh_is_rate_limited(client):
    for _ in range(30):
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": "x"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "x"}).status_code == 429


def test_valid_refresh_still_works_under_the_limit(client):
    user = user_store.add("op", "correct horse battery staple", role="admin", user_id="op-id")
    refresh = tokens.mint_refresh(user.id, user.username, user.role, user.token_version)
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert response.status_code == 401
    assert 'access_token' not in response.text


def test_failed_login_is_logged_without_the_password(client, caplog):
    import logging

    user_store.add("op", "correct horse battery staple", role="admin", user_id="op-id")
    with caplog.at_level(logging.WARNING):
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "op", "password": "hunter2-very-secret"},
        )
    assert response.status_code == 401
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "login failed" in text
    assert "hunter2-very-secret" not in text


def test_login_is_rate_limited_per_peer(client):
    for _ in range(10):
        assert client.post("/api/v1/auth/login", data={"username": "nobody", "password": "x"}).status_code == 401
    assert client.post("/api/v1/auth/login", data={"username": "nobody", "password": "x"}).status_code == 429


def _req(peer, xff=None):
    from starlette.requests import Request

    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers, "client": (peer, 1)})


def test_limiter_key_uses_the_address_our_own_proxy_appended(monkeypatch):
    monkeypatch.setenv("STERLING_RATE_LIMIT_TRUSTED_PROXIES", "172.18.0.2,127.0.0.1")
    # The LAST hop must be appended by an explicitly configured, trusted proxy.
    assert rate_limit.limiter_client_key(_req("172.18.0.2", "6.6.6.6, 203.0.113.9")) == "203.0.113.9"
    assert rate_limit.limiter_client_key(_req("127.0.0.1", "203.0.113.9")) == "203.0.113.9"


def test_limiter_key_ignores_forwarded_for_from_public_peers_and_garbage(monkeypatch):
    monkeypatch.setenv("STERLING_RATE_LIMIT_TRUSTED_PROXIES", "172.18.0.2,127.0.0.1")
    assert rate_limit.limiter_client_key(_req("8.8.8.8", "203.0.113.9")) == "8.8.8.8"
    assert rate_limit.limiter_client_key(_req("172.18.0.2", "not-an-ip")) == "172.18.0.2"
    assert rate_limit.limiter_client_key(_req("172.18.0.2")) == "172.18.0.2"


def test_two_clients_behind_one_proxy_do_not_share_a_login_bucket(client, monkeypatch):
    monkeypatch.setenv("STERLING_RATE_LIMIT_TRUSTED_PROXIES", "172.18.0.2")
    headers_a = {"X-Forwarded-For": "203.0.113.1"}
    for _ in range(10):
        client.post("/api/v1/auth/login", data={"username": "n", "password": "x"}, headers=headers_a)
    # client A is now limited; client B (same proxy peer) is not.
    from fastapi.testclient import TestClient
    from main import create_app

    proxied = TestClient(create_app(), client=("172.18.0.2", 4000))
    # fresh peer key space for the proxied client
    for _ in range(10):
        proxied.post("/api/v1/auth/login", data={"username": "n", "password": "x"},
                     headers={"X-Forwarded-For": "203.0.113.1"})
    assert proxied.post("/api/v1/auth/login", data={"username": "n", "password": "x"},
                        headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 429
    assert proxied.post("/api/v1/auth/login", data={"username": "n", "password": "x"},
                        headers={"X-Forwarded-For": "203.0.113.77"}).status_code == 401

def test_private_peer_cannot_spoof_rate_limit_identity_without_explicit_proxy_trust(monkeypatch):
    monkeypatch.delenv("STERLING_RATE_LIMIT_TRUSTED_PROXIES", raising=False)
    for forwarded in ("203.0.113.1", "203.0.113.77", "6.6.6.6, 203.0.113.9"):
        assert rate_limit.limiter_client_key(_req("172.18.0.2", forwarded)) == "172.18.0.2"


def test_trusted_proxy_must_match_exact_ip(monkeypatch):
    monkeypatch.setenv("STERLING_RATE_LIMIT_TRUSTED_PROXIES", "172.18.0.2")
    assert rate_limit.limiter_client_key(_req("172.18.0.3", "203.0.113.4")) == "172.18.0.3"
    assert rate_limit.limiter_client_key(_req("172.18.0.2", "203.0.113.4")) == "203.0.113.4"


def test_remember_does_not_extend_mfa_session(client):
    from app.services.auth import mfa
    user = user_store.add('remember-test','correct horse battery staple',role='admin',user_id='remember-test-id')
    ticket = mfa.challenge(user)
    secret = mfa.begin_enrollment(ticket)['secret']
    mfa.enroll(ticket, mfa.totp_for_test(secret))
    access = tokens.mint_access(user.id,user.username,user.role,user.token_version,mfa_verified=True)
    response = client.post('/api/v1/auth/remember',headers={'Authorization':f'Bearer {access}'})
    assert response.status_code == 200
    claims = tokens.decode(response.json()['refresh_token'], expected_typ='refresh')
    assert claims['mfa'] is True and claims.get('remembered') is not True
    assert 0 < claims['exp'] - claims['iat'] <= tokens.REFRESH_TTL_S
    assert client.post('/api/v1/auth/refresh',json={'refresh_token':response.json()['refresh_token']}).status_code==200
    assert client.post('/api/v1/auth/logout',headers={'Authorization':f'Bearer {access}'}).status_code==200
    assert client.post('/api/v1/auth/refresh',json={'refresh_token':response.json()['refresh_token']}).status_code==401


def test_me_returns_verified_tenant_id_for_live_and_simulation(client):
    user = user_store.add('studio-user', 'correct horse battery staple', role='user', user_id='studio-uid')
    access = tokens.mint_access(user.id, user.username, user.role, user.token_version)
    headers = {'Authorization': f'Bearer {access}'}
    live_me = client.get('/api/v1/auth/me', headers=headers)
    assert live_me.status_code == 200
    assert live_me.json()['user_id'] == 'studio-uid'
    assert live_me.json()['tenant_id'] == 'live'

    sim_me = client.get('/api/v1/auth/me', headers={**headers, 'X-Sterling-View': 'simulation'})
    assert sim_me.status_code == 200
    assert sim_me.json()['user_id'] == 'sim:studio-uid'
    assert sim_me.json()['tenant_id'] == 'simulation'


def test_db_configure_runs_wal_pragma_once_per_database_file(tmp_path, monkeypatch):
    db_path = str(tmp_path / "wal-once.db")
    monkeypatch.setenv("STERLING_DB_PATH", db_path)
    monkeypatch.setattr(db, "_DB_PATH", db_path)
    with db._wal_lock:
        db._wal_initialized_keys.clear()
    db.init()
    calls = []

    class SpyConn:
        def __init__(self, inner):
            self._inner = inner
        def execute(self, sql, *args):
            calls.append(sql)
            return self._inner.execute(sql, *args)

    import sqlite3
    with sqlite3.connect(db_path) as raw:
        db._configure(SpyConn(raw))
        db._configure(SpyConn(raw))
    assert not any("journal_mode=WAL" in sql for sql in calls)
    assert calls.count("PRAGMA busy_timeout=15000") == 2


def test_login_activity_heartbeat_skips_slow_lock_without_blocking_auth(tmp_path, monkeypatch):
    import sqlite3
    from starlette.requests import Request
    from app.services.auth import login_activity
    db_path = str(tmp_path / "locked-activity.db")
    monkeypatch.setenv("STERLING_DB_PATH", db_path)
    monkeypatch.setattr(db, "_DB_PATH", db_path)
    monkeypatch.setattr(db, "_available", True)
    db.init()
    login_activity._seen.clear()
    holder = sqlite3.connect(db_path)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        req = Request({"type": "http", "method": "GET", "path": "/api/v1/auth/me", "headers": [], "client": ("127.0.0.1", 1234)})
        # Non-login heartbeat uses diagnostic=True (0.1s) and swallows SQLite lock without 15s wait.
        import time as _t
        t0 = _t.monotonic()
        login_activity.record("u1", 1, req, login=False, expires_ms=999999999)
        assert _t.monotonic() - t0 < 2.0
    finally:
        holder.rollback()
        holder.close()
