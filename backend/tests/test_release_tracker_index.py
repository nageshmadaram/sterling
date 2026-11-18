"""No network and no broker interaction in these release index tests."""
from __future__ import annotations
from app.services import release_tracker_index as index
from app.services import github_delivery as github

A = "a" * 40
B = "b" * 40


def fake(repo, path, token):
    assert token == "test-read-only"
    if repo == "sterling-v2":
        raise github.Unavailable("not installed")
    if path == "/branches/main":
        return {"commit": {"sha": A}}
    if path == "/pulls?state=open&per_page=100&page=1":
        return [{"number": 465, "head": {"sha": B}, "title": "Safe review",
                 "draft": True, "state": "open", "updated_at": "2026-11-14T00:00:00Z"}]
    if path in ("/pulls/567", "/pulls/568"):
        return {"number": int(path.rsplit("/",1)[1]), "head": {"sha": B},
                "title": "Review", "draft": True, "state": "open"}
    raise AssertionError(path)


def test_index_enumerates_latest_heads_with_partial_repo_access(monkeypatch):
    with index.LOCK:
        index.CACHE.clear()
    monkeypatch.setattr(index, "_get", fake)
    result = index.collect("test-read-only")
    main, v2 = result["repositories"]
    assert main["accessible"] and main["complete"]
    assert len(main["items"]) == 4
    assert main["items"][0]["head_sha"] == A
    assert main["items"][1]["draft"] is True
    assert not v2["accessible"] and not v2["items"] and not v2["complete"]
    assert result["observed_at"]


def test_index_rejects_arbitrary_repos_and_unsafe_sha():
    assert index._item("sterling", {"number": 1, "head": {"sha": "fake"}}) is None
    assert index._item("sterling", {"number": -1, "head": {"sha": A}}) is None
    from pytest import raises
    with raises(github.Unavailable):
        index._get("evil", "/branches/main", "token")


def test_tracker_index_route_enforces_github_permission_and_no_store(monkeypatch):
    import pytest
    from fastapi import HTTPException, Response
    from app.api.v1.endpoints import pull_request_report as api
    from app.services.github_app_connection import token as old_token
    from app.services import github_app_connection as app
    monkeypatch.setattr(api, "_github_visible", lambda user: False)
    with pytest.raises(HTTPException) as exc:
        api.release_tracker_index(Response(), user=object())
    assert exc.value.status_code == 403
    monkeypatch.setattr(api, "_github_visible", lambda user: True)
    monkeypatch.setattr(app, "token", lambda write=False: "test-read-only" if not write else pytest.fail("write token requested"))
    monkeypatch.setattr(index, "collect", lambda token: {"read_only": token})
    response = Response()
    result = api.release_tracker_index(response, user=object())
    assert result == {"read_only": "test-read-only"}
    assert response.headers["Cache-Control"] == "no-store, private"


def test_v2_exact_head_uses_only_v2_read_transport(monkeypatch):
    from copy import deepcopy
    from app.services import github_release_control as release
    with release._CACHE_LOCK:
        release._EVIDENCE_CACHE.clear()
    def fake_get(path, token):
        assert token == "synthetic-token"
        if path == "/branches/main":
            return {"commit": {"sha": A}}
        if path == "/pulls/555":
            return {"number": 555, "head": {"sha": B}, "draft": True, "state": "open",
                    "base": {"ref": "main", "repo": {"full_name": "nageshmadaram/sterling-v2"}},
                    "updated_at": "2026-11-14T00:00:00Z"}
        if path.startswith("/actions/runs?head_sha="):
            return {"total_count": 0, "workflow_runs": []}
        if path.startswith("/commits/") and "/check-runs" in path:
            return {"total_count": 0, "check_runs": []}
        if path == "/branches/main/protection/required_status_checks":
            return {"checks": [], "contexts": []}
        if path == "/rules/branches/main":
            return []
        if path.startswith("/commits/") and "/status?" in path:
            return {"total_count": 0, "statuses": []}
        raise AssertionError(path)
    def v2_transport(url, *, token="", **kwargs):
        prefix = "https://api.github.com/repos/nageshmadaram/sterling-v2"
        assert url.startswith(prefix)
        path = url[len(prefix):]
        value = deepcopy(fake_get(path, token))
        if path == "/pulls/555":
            value["base"]["repo"]["full_name"] = "nageshmadaram/sterling-v2"
        return value
    monkeypatch.setattr(github, "_request", v2_transport)
    result = release.collect(555, "synthetic-token", "sterling-v2")
    assert result["repository"] == "nageshmadaram/sterling-v2"
    assert result["target"] == "pr:555"
    assert result["pr"]["draft"] is True
    assert result["head_sha"] == B
