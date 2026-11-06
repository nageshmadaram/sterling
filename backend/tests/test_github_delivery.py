"""Offline tests: encrypted per-user authorization and truthful publication evidence."""
import json
import os
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services import github_delivery as g
from app.api.v1.endpoints import pull_request_report as report
from app.core.auth import UserContext, get_current_user

SHA = "a" * 40
TOKEN = "synthetic-github-user-access"


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.setattr(report, "require_configuration", lambda *a, **kw: {})
    store, calls = {}, []
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(g, "time", SimpleNamespace(time=lambda: clock.now, monotonic=lambda: clock.now))
    monkeypatch.setattr(g, "_read", lambda key: store.get(key, ""))
    monkeypatch.setattr(g, "_write", lambda key, value: store.__setitem__(key, value))
    monkeypatch.setattr(g, "STACK", tmp_path)
    monkeypatch.setenv("STERLING_SECRET_KEY", "synthetic-github-encryption-" + "x" * 40)
    monkeypatch.delenv("STERLING_GITHUB_CLIENT_ID", raising=False)
    monkeypatch.setattr(g, "_REPO_CACHE", {})
    monkeypatch.setattr(g, "_RUNTIME_CACHE", {})
    def request(url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/login/device/code"):
            return {"device_code": "private-device-code", "user_code": "ABCD-EFGH",
                    "verification_uri": "https://github.com/login/device", "expires_in": 900, "interval": 5}
        if url.endswith("/login/oauth/access_token"):
            return {"access_token": TOKEN, "expires_in": 100}
        if url.endswith("/branches/main"):
            return {"commit": {"sha": SHA}}
        raise AssertionError("Unmocked upstream request")
    monkeypatch.setattr(g, "_request", request)
    return SimpleNamespace(store=store, calls=calls, clock=clock, root=tmp_path)


def begin(world):
    g.configure("alice", "Iv1.syntheticClient")
    return g.start("alice")


def test_device_sign_in_never_exposes_private_codes_or_tokens(world):
    result = begin(world)
    assert result["verification_uri"] == "https://github.com/login/device"
    assert "private-device-code" not in json.dumps(result)
    assert "device_code" not in result
    assert "private-device-code" not in " ".join(world.store.values())
    world.clock.now += 5
    assert g.poll("alice") == {"state": "connected"}
    assert TOKEN not in " ".join(world.store.values())
    assert g.token_for("alice") == TOKEN
    assert TOKEN not in json.dumps(g.connection_status("alice"))
    assert not g.connection_status("bob")["connected"]


def test_poll_interval_and_slow_down_are_honored(world, monkeypatch):
    begin(world)
    assert g.poll("alice")["state"] == "pending"
    assert len(world.calls) == 1
    monkeypatch.setattr(g, "_request", lambda *a, **kw: {"error": "slow_down"})
    world.clock.now += 5
    assert g.poll("alice")["interval"] == 10
    monkeypatch.setattr(g, "_request", lambda *a, **kw: pytest.fail("polled too early"))
    world.clock.now += 9
    assert g.poll("alice")["state"] == "pending"


def test_pending_reuse_disconnect_and_expiration(world):
    first = begin(world)
    assert g.start("alice")["user_code"] == first["user_code"]
    assert len(world.calls) == 1
    g.disconnect("alice")
    assert g.poll("alice")["state"] == "expired"
    begin(world)
    world.clock.now += 901
    assert g.poll("alice")["state"] == "expired"
    assert not g.connection_status("alice")["connected"]


def test_expired_access_never_uses_prior_cached_github_data(world):
    begin(world); world.clock.now += 5; g.poll("alice")
    world.clock.now += 101
    assert g.token_for("alice") == ""
    assert g.connection_status("alice")["needs_reconnect"]
    assert g.repository_snapshot("alice") is None


def test_refuses_insecure_or_obfuscated_token_storage(world, monkeypatch):
    monkeypatch.delenv("STERLING_SECRET_KEY")
    with pytest.raises(g.Unavailable, match="secure server storage"):
        g._save("alice", "auth", {"token": TOKEN})
    assert not world.store


def test_client_id_field_rejects_tokens_and_secrets(world):
    for value in ["ghp_syntheticToken1234567890", "github_pat_syntheticToken1234567890", "a" * 40]:
        with pytest.raises(g.Unavailable):
            g.configure("alice", value)
    assert not world.store


def test_check_evidence_links_strip_queries_and_reject_foreign_hosts():
    assert g._external_url("https://app.travis-ci.com/github/nageshmadaram/sterling/jobs/1?log.token=synthetic") == "https://app.travis-ci.com/github/nageshmadaram/sterling/jobs/1"
    for value in ["https://invalid.test", "https://github.com:broken/test", "https://user:pass@github.com/test", "javascript:alert(1)"]:
        assert g._external_url(value) is None


def test_rejects_unexpected_github_approval_host(world, monkeypatch):
    g.configure("alice", "Iv1.syntheticClient")
    monkeypatch.setattr(g, "_request", lambda *a, **kw: {
        "device_code": "private", "user_code": "ABCD-EFGH", "verification_uri": "https://invalid.test"})
    with pytest.raises(g.Unavailable):
        g.start("alice")


def test_refuses_repository_mismatch_and_redacts_upstream_failure(world, monkeypatch):
    begin(world); world.clock.now += 5
    def reject(path, token):
        raise g.Unavailable("upstream " + TOKEN)
    monkeypatch.setattr(g, "repo_get", reject)
    with pytest.raises(g.Unavailable, match="Install the GitHub App") as error:
        g.poll("alice")
    assert TOKEN not in str(error.value)
    assert not g.connection_status("alice")["connected"]


def test_connection_and_repository_cache_are_scoped_to_the_user(world, monkeypatch):
    begin(world); world.clock.now += 5; g.poll("alice")
    monkeypatch.setattr(report, "_collect", lambda: {"main_sha": SHA, "pull_requests": []})
    def source(path, token):
        assert token == TOKEN
        if path.startswith("/pulls?"): return []
        if path.endswith("required_status_checks"): raise g.Unavailable("permission refused")
        if "/check-runs?" in path: return {"total_count": 0, "check_runs": []}
        if "/status?" in path: return {"total_count": 0, "statuses": []}
        raise AssertionError(path)
    monkeypatch.setattr(g, "repo_get", source)
    result = g.repository_snapshot("alice")
    assert result["required_checks"] is None  # Permission failure is not 'advisory'.
    assert g.repository_snapshot("bob") is None
    assert g.AUTH_TOKEN.get() == ""
    assert TOKEN not in json.dumps(result)
    monkeypatch.setattr(report, "_collect", lambda: (_ for _ in ()).throw(RuntimeError(TOKEN)))
    world.clock.now += 61
    stale = g.repository_snapshot("alice")
    assert stale["stale"] is True and stale["fetched_at"] == result["fetched_at"]
    assert TOKEN not in json.dumps(stale)


def test_only_allowlisted_get_urls_receive_the_bearer(world):
    for path in ["https://invalid.test", "/../secrets", "/\\bad", "/path#fragment"]:
        with pytest.raises(g.Unavailable):
            g.repo_get(path, TOKEN)
    assert not world.calls


def test_provider_failure_is_not_assumed_to_be_a_test_failure(world, monkeypatch):
    def source(path, token):
        if "/status?" in path: return {"total_count": 0, "statuses": []}
        if "/annotations" in path:
            return [{"message": "The job was not started because account payments have failed."}]
        return {"total_count": 1, "check_runs": [{"id": 1, "name": "Work record",
            "app": {"slug": "github-actions"}, "status": "completed", "conclusion": "failure",
            "details_url": "https://github.com/nageshmadaram/sterling/actions/runs/1"}]}
    monkeypatch.setattr(g, "repo_get", source)
    assert g._checks(SHA, TOKEN)[0]["execution"] == "not_started"


def test_runtime_observes_each_address_instead_of_inferring_deploy_from_merge(world, monkeypatch):
    state = {"urls": {"cloudflare": "https://current-words.trycloudflare.com"},
             "dev_mode": "published_alias", "release_target_commit": SHA,
             "release_update_pending": True,
             "release_failure_reason": "DISK_RESERVE_BELOW_2_GIB"}
    file = world.root / "status.json";file.write_text(json.dumps(state));os.utime(file, (1000, 1000))
    probed = []
    def probe(url):
        probed.append(url)
        return SHA if url.endswith(":5180") else "b" * 40 if url.endswith(":5174") else None
    monkeypatch.setattr(g, "_probe", probe)
    result = g.runtime_snapshot()
    assert result["sites"][0]["sha"] == SHA
    assert result["sites"][1]["sha"] == "b" * 40
    assert result["sites"][2]["sha"] is None
    assert result["blocker"] == "Disk reserve below 2 GiB"
    assert not result["build_ready"]
    assert len(probed) == 3
    g.runtime_snapshot();assert len(probed) == 3  # 10-second cache.


def test_runtime_refuses_arbitrary_public_probe_and_stale_supervisor_activity(world, monkeypatch):
    file = world.root / "status.json"
    file.write_text(json.dumps({"urls": {"cloudflare": "http://127.0.0.1:8000"}, "release_update_pending": True}))
    os.utime(file, (500, 500))
    probed = []
    monkeypatch.setattr(g, "_probe", lambda url: probed.append(url))
    result = g.runtime_snapshot()
    assert result["update_pending"] is None
    assert result["sites"][2]["url"] is None
    assert probed == ["http://127.0.0.1:5180", "http://127.0.0.1:5174"]


def test_routes_require_app_auth_and_users_configure_only_themselves(world, monkeypatch):
    app = FastAPI();app.include_router(report.router, prefix="/api/v1")
    def signed_out():
        from fastapi import HTTPException
        raise HTTPException(401, "Sign in")
    app.dependency_overrides[get_current_user] = signed_out
    with TestClient(app) as client:
        assert client.put("/api/v1/ops/github-connection/config", json={"client_id": "Iv1.syntheticClient"}).status_code == 401
        assert client.get("/api/v1/ops/github-connection").status_code == 401
        assert client.get("/api/v1/ops/delivery-view").status_code == 401
        assert client.post("/api/v1/ops/github-connection/start").status_code == 401
        app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="alice", role="user")
        assert client.put("/api/v1/ops/github-connection/config", json={"client_id": "Iv1.syntheticClient"}).status_code == 200
        assert g.client_id("alice") == "Iv1.syntheticClient"
        assert not g.client_id("bob")
        status = client.get("/api/v1/ops/github-connection")
        assert status.headers["cache-control"] == "no-store, private"
        assert status.json()["can_configure"] is True


@pytest.mark.parametrize("mutation", [None, "frontend", "backend", "method", "future", "source", "bootstrap"])
def test_compatibility_requires_matching_publisher_evidence(world, monkeypatch, mutation):
    from app.core import runtime_identity
    backend = "c" * 40
    monkeypatch.setattr(runtime_identity, "running_sha", lambda: backend)
    monkeypatch.setattr(g, "_probe", lambda url: SHA)
    proof = {"status": "verified", "method": "immutable_source", "frontend_sha": SHA,
             "backend_sha": backend, "verified_at_ms": 999_000, "publisher_source_sha256": "d" * 64}
    if mutation == "frontend": proof["frontend_sha"] = "b" * 40
    if mutation == "backend": proof["backend_sha"] = "b" * 40
    if mutation == "method": proof["method"] = "unverified"
    if mutation == "future": proof["verified_at_ms"] = 1_001_000
    if mutation == "source": proof["publisher_source_sha256"] = "unknown"
    if mutation == "bootstrap": proof.update(status="not_checked", method="first_release")
    (world.root / "published.json").write_text(json.dumps({"sha": SHA, "compatibility_proof": proof}))
    result = g.runtime_snapshot()["compatibility_proof"]
    if mutation is None:
        assert result["frontend_sha"] == SHA and result["backend_sha"] == backend
        assert "publisher_source_sha256" not in result
    else:
        assert result is None


@pytest.mark.parametrize("state", ["pending", "success", "failure", "error"])
def test_travis_commit_status_keeps_real_context_and_pending_is_not_running(world, monkeypatch, state):
    context = "continuous-integration/travis-ci/pr"
    def source(path, token):
        if "/check-runs?" in path: return {"total_count": 0, "check_runs": []}
        return {"total_count": 1, "statuses": [{"context": context, "state": state,
                "creator": {"login": "travis-ci"}, "target_url": "https://app.travis-ci.com/build/1"}]}
    monkeypatch.setattr(g, "repo_get", source)
    result = g._checks(SHA, TOKEN)
    assert result[0]["name"] == context
    assert result[0]["provider"] == "travis-ci"
    assert result[0]["status"] == ("pending" if state == "pending" else "completed")
    assert result[0]["conclusion"] == (None if state == "pending" else "success" if state == "success" else "failure")


def test_inaccessible_commit_statuses_do_not_make_checks_look_complete(world, monkeypatch):
    def source(path, token):
        if "/status?" in path: raise g.Unavailable("missing Commit statuses permission")
        return {"total_count": 0, "check_runs": []}
    monkeypatch.setattr(g, "repo_get", source)
    assert g._checks(SHA, TOKEN) is None


def test_client_id_change_clears_only_own_authorization_and_pending_grant(world):
    begin(world);world.clock.now += 5;g.poll("alice")
    g.configure("bob", "Iv1.bobClient")
    g._save("bob", "auth", {"token": "synthetic-bob-token", "expires_at": 2000})
    g.configure("alice", "Iv1.otherClient")
    assert not g.token_for("alice")
    assert g.poll("alice")["state"] == "expired"
    assert g.token_for("bob") == "synthetic-bob-token"
    assert g.client_id("bob") == "Iv1.bobClient"
    assert "github_delivery_client_id" not in world.store
    g.start("alice")
    assert world.calls[-1][1]["form"]["client_id"] == "Iv1.otherClient"


def test_shared_default_is_preserved_when_user_saves_own_client_id(world, monkeypatch):
    monkeypatch.setenv("STERLING_GITHUB_CLIENT_ID", "Iv1.sharedClient")
    g.configure("alice", "Iv1.personalClient")
    assert g.client_id("alice") == "Iv1.personalClient"
    assert g.client_id("bob") == "Iv1.sharedClient"
