"""No network and no broker interaction in these release index tests."""
from __future__ import annotations
from app.services import release_tracker_index as index
from app.services import github_delivery as github

A = "a" * 40
B = "b" * 40


def fake(repo, path, token):
    assert token == "test-read-only"
    assert repo == "sterling"
    if path == "/branches/main":
        return {"commit": {"sha": A}}
    if path == "/pulls?state=open&per_page=100&page=1":
        return [{"number": 465, "head": {"sha": B}, "title": "Safe review",
                 "draft": True, "state": "open", "updated_at": "2026-11-14T00:00:00Z"}]
    if path in ("/pulls/567", "/pulls/568"):
        return {"number": int(path.rsplit("/",1)[1]), "head": {"sha": B},
                "title": "Review", "draft": True, "state": "open"}
    raise AssertionError(path)


def test_index_enumerates_only_active_sterling_heads(monkeypatch):
    with index.LOCK:
        index.CACHE.clear()
    monkeypatch.setattr(index, "_get", fake)
    result = index.collect("test-read-only")
    main, = result["repositories"]
    assert main["accessible"] and main["complete"]
    assert len(main["items"]) == 4
    assert main["items"][0]["head_sha"] == A
    assert main["items"][1]["draft"] is True
    assert main["repository"] == "nageshmadaram/sterling"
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


def test_dormant_repository_is_rejected_before_any_transport(monkeypatch):
    import pytest
    from app.services import github_release_control as release

    def forbidden(*args, **kwargs):
        pytest.fail("Dormant repository must not trigger an upstream request")

    monkeypatch.setattr(github, "repo_get", forbidden)
    monkeypatch.setattr(github, "_request", forbidden)
    with pytest.raises(github.Unavailable):
        index._get("sterling-v2", "/branches/main", "synthetic")
    with pytest.raises(github.Unavailable):
        release.collect(555, "synthetic", "sterling-v2")
