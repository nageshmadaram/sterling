"""No live GitHub or broker required. Proves the read-only evidence parser is fail closed."""
from __future__ import annotations

import pytest

from app.services import github_release_control as release
from app.services import github_delivery as github

A = "a" * 40
B = "b" * 40


@pytest.fixture(autouse=True)
def reset_release_evidence_cache():
    with release._CACHE_LOCK:
        release._EVIDENCE_CACHE.clear()
    yield
    with release._CACHE_LOCK:
        release._EVIDENCE_CACHE.clear()


def fake_get(path, token):
    assert token == "synthetic-token"
    assert path.startswith("/")
    if path == "/branches/main":
        return {"commit": {"sha": A}}
    if path == "/pulls/555":
        return {"number": 555, "head": {"sha": B},
                "base": {"ref": "main", "repo": {"full_name": github.REPOSITORY}},
                "draft": True, "state": "open", "merged": False,
                "updated_at": "2026-11-07T00:00:00Z"}
    if path.startswith("/actions/runs?head_sha="):
        sha = B if B in path else A
        return {"total_count": 1, "workflow_runs": [
            {"id": 42, "name": "checks", "head_sha": sha,
             "status": "completed", "conclusion": "failure",
             "html_url": "https://github.com/nageshmadaram/sterling/actions/runs/42",
             "created_at": "2026-11-07T00:00:00Z",
             "updated_at": "2026-11-07T00:01:00Z"}]}
    if path == "/actions/runs/42/jobs?per_page=100":
        return {"total_count": 1, "jobs": [
            {"name": "frontend test", "status": "completed",
             "conclusion": "failure", "runner_name": "ci-agent",
             "started_at": "2026-11-07T00:00:10Z",
             "completed_at": "2026-11-07T00:00:50Z",
             "steps": [
                 {"name": "Install", "status": "completed", "conclusion": "success"},
                 {"name": "Run tests", "status": "completed", "conclusion": "failure"},
             ],
             "html_url": "https://github.com/nageshmadaram/sterling/actions/jobs/42"}]}
    if path.startswith("/commits/") and "/check-runs" in path:
        return {"total_count": 1, "check_runs": [{
            "id": 5, "name": "unit-tests", "status": "completed",
            "conclusion": "failure",
            "output": {"title": "3 test failures", "summary": "Test suite failed"},
            "html_url": "https://github.com/nageshmadaram/sterling/actions/jobs/42"}]}
    if path == "/check-runs/5/annotations?per_page=20":
        return [{"path": "frontend/test.ts", "start_line": 5,
                 "message": "expected 1, got 2"}]
    if path == "/branches/main/protection/required_status_checks":
        return {"checks": [{"context": "unit-tests"}], "contexts": []}
    if path == "/rules/branches/main":
        return []
    if path.startswith("/commits/") and "/status?" in path:
        return {"total_count": 0, "statuses": []}
    raise AssertionError("unexpected GitHub path: " + path)


def test_classification_does_not_assume_all_provider_failures_are_tests():
    assert release._classification("startup_failure", [], []) == "unclassified"
    assert release._classification("failure", [], []) == "unclassified"
    assert release._classification("failure", [{"name": "Run tests", "conclusion": "failure"}], []) == "test-step-failed"
    assert release._classification("failure", [], [{"message": "AssertionError: expected 1 == 2"}]) == "application-test"
    assert release._classification("failure", [], [{"message": "Job was not started"}]) == "unclassified"


def test_main_and_draft_pr_resolve_fresh_head_and_steps(monkeypatch):
    monkeypatch.setattr(github, "repo_get", fake_get)
    main = release.collect(None, "synthetic-token")
    assert main["target"] == "main" and main["head_sha"] == A
    assert main["complete"] is True
    assert main["workflows"][0]["jobs"][0]["classification"] == "test-step-failed"
    assert main["check_runs"][0]["annotations"][0]["message"] == "expected 1, got 2"
    pr = release.collect(555, "synthetic-token")
    assert pr["target"] == "pr:555" and pr["head_sha"] == B
    assert pr["pr"]["draft"] is True and pr["pr"]["merged"] is False
    assert pr["required_checks"] == ["unit-tests"]


def test_incomplete_job_coverage_never_becomes_complete(monkeypatch):
    def partial(path, token):
        if path == "/actions/runs/42/jobs?per_page=100":
            return {"total_count": 2, "jobs": []}
        return fake_get(path, token)
    monkeypatch.setattr(github, "repo_get", partial)
    result = release.collect(None, "synthetic-token")
    assert result["complete"] is False
    assert result["workflows"][0]["jobs_complete"] is False


def test_invalid_pr_or_missing_token_fails_closed(monkeypatch):
    monkeypatch.setattr(github, "repo_get", fake_get)
    with pytest.raises(github.Unavailable):
        release.collect(0, "synthetic-token")
    with pytest.raises(github.Unavailable):
        release.collect(None, "")


def test_sanitizes_status_text_and_provider_links():
    assert "redacted" in release._safe_text("secret=do-not-leak")
    assert release._url("https://evil.example/trace") is None
    assert release._url("https://github.com/nageshmadaram/sterling/actions/runs/42?token=secret").endswith("/42")

def test_current_head_is_resolved_before_cache_reuse(monkeypatch):
    seen = []
    def counting(path, token):
        seen.append(path)
        return fake_get(path, token)
    monkeypatch.setattr(github, "repo_get", counting)
    result1 = release.collect(None, "synthetic-token")
    result2 = release.collect(None, "synthetic-token")
    assert result1["head_sha"] == result2["head_sha"] == A
    assert seen.count("/branches/main") == 2
    assert seen.count("/actions/runs?head_sha=" + A + "&per_page=100") == 1


def test_rulesets_unavailable_is_not_zero_required_checks(monkeypatch):
    def missing_rules(path, token):
        if path == "/rules/branches/main":
            raise github.Unavailable("insufficient permissions")
        return fake_get(path, token)
    monkeypatch.setattr(github, "repo_get", missing_rules)
    result = release.collect(None, "synthetic-token")
    assert result["rulesets_checked"] is False
    assert result["required_checks"] == ["unit-tests"]


def test_additional_ruleset_contexts_and_merge_queue(monkeypatch):
    def extra_rules(path, token):
        if path == "/rules/branches/main":
            return [
                {"type": "required_status_checks", "parameters": {
                    "required_status_checks": [{"context": "browser-suite"}]}},
                {"type": "merge_queue"}, {"type": "pull_request"},
            ]
        return fake_get(path, token)
    monkeypatch.setattr(github, "repo_get", extra_rules)
    result = release.collect(555, "synthetic-token")
    assert result["required_checks"] == ["browser-suite", "unit-tests"]
    assert result["rulesets_checked"] is True
    assert result["merge_queue_required"] is True
    assert result["ruleset_requires_review"] is True

def test_http_route_refuses_hidden_github_access(monkeypatch):
    from fastapi import HTTPException, Response
    from app.api.v1.endpoints import pull_request_report as routes
    monkeypatch.setattr(routes, "_github_visible", lambda user: False)
    with pytest.raises(HTTPException) as exc:
        routes.release_control_evidence(Response(), pr_number=None, user=object())
    assert exc.value.status_code == 403


def test_http_route_rejects_out_of_range_pr_before_network(monkeypatch):
    from fastapi import HTTPException, Response
    from app.api.v1.endpoints import pull_request_report as routes
    monkeypatch.setattr(routes, "_github_visible", lambda user: True)
    with pytest.raises(HTTPException) as exc:
        routes.release_control_evidence(Response(), pr_number=0, user=object())
    assert exc.value.status_code == 422


def test_http_route_uses_authorized_read_token_and_sets_no_store(monkeypatch):
    from fastapi import Response
    from app.api.v1.endpoints import pull_request_report as routes
    from app.core.auth import UserContext
    monkeypatch.setattr(routes, "_github_visible", lambda user: True)
    monkeypatch.setattr(routes, "_github_user_token", lambda uid: "synthetic-token" if uid == "alice" else pytest.fail("another user"))
    monkeypatch.setattr(github, "repo_get", fake_get)
    response = Response()
    result = routes.release_control_evidence(response, pr_number=555, user=UserContext(user_id="alice"))
    assert result["head_sha"] == B and result["pr"]["draft"] is True
    assert response.headers["Cache-Control"] == "no-store, private"

def test_draft_transition_is_fresh_even_if_job_evidence_is_cached(monkeypatch):
    state = {"draft": True}
    def source(path, token):
        result = fake_get(path, token)
        if path == "/pulls/555":
            result["draft"] = state["draft"]
        return result
    monkeypatch.setattr(github, "repo_get", source)
    before = release.collect(555, "synthetic-token")
    assert before["pr"]["draft"] is True
    state["draft"] = False
    after = release.collect(555, "synthetic-token")
    assert after["pr"]["draft"] is False
    assert before["head_sha"] == after["head_sha"]


def test_explicit_infrastructure_diagnostics_are_not_application_failures():
    cases = {
        "Your spending limit has been reached": "infrastructure/spending-limit",
        "The job was not started because recent account payments have failed or your spending limit needs to be increased. Please check the Billing & plans section": "infrastructure/billing-or-spending",
        "Job was not started": "unclassified",
        "Billing account suspended": "infrastructure/billing",
        "Payment method was rejected": "infrastructure/payment",
        "No runner available": "infrastructure/no-runner",
        "No space left on device": "environment",
        "A workflow execution failed": "unclassified",
    }
    for diagnostic, expected in cases.items():
        assert release._classification("failure", [], [], diagnostic) == expected


def test_commit_status_carries_provider_diagnostic_classification(monkeypatch):
    def source(path, token):
        if path.startswith("/commits/") and "/status?" in path:
            return {"total_count": 1, "statuses": [{"context": "Travis CI", "state": "failure",
              "description": "Spending limit reached", "target_url": "https://app.travis-ci.com/github/nageshmadaram/sterling/builds/123"}]}
        return fake_get(path, token)
    monkeypatch.setattr(github, "repo_get", source)
    result = release.collect(None, "synthetic-token")
    assert result["commit_statuses"][0]["classification"] == "infrastructure/spending-limit"


def test_invalid_repository_is_rejected_without_upstream_calls(monkeypatch):
    monkeypatch.setattr(github, "repo_get", lambda *_: pytest.fail("network attempted"))
    with pytest.raises(github.Unavailable):
        release.collect(None, "synthetic-token", "evil")
