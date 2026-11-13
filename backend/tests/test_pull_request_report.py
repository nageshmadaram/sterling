"""Offline PR report contract: GitHub is mocked, never contacted in tests."""
from __future__ import annotations

from types import SimpleNamespace

from fastapi import HTTPException, Response
import pytest

from app.api.v1.endpoints import pull_request_report as report
from app.core.auth import UserContext

REAL_GET_JSON = report._get_json
SHA = "a" * 40


def _pr(number: int, draft: bool, sha: str = SHA):
    return {"number": number, "title": f"Safety fix #{number}", "draft": draft,
            "updated_at": "2026-11-03T08:00:00Z", "head": {"sha": sha}}


def _source(path: str):
    if path.startswith("/pulls?"):
        return [_pr(437, True), _pr(409, True), _pr(408, True), _pr(407, True)]
    if path == "/branches/main":
        return {"commit": {"sha": "b" * 40}}
    if path.startswith("/pulls/"):
        n = int(path.split("/")[-1])
        return {"number": n, "mergeable": n != 409,
                "mergeable_state": "dirty" if n == 409 else "clean"}
    if path.startswith("/actions/runs?"):
        return {"total_count": 4, "workflow_runs": [
            {"status": "completed", "conclusion": "failure"},
            {"status": "completed", "conclusion": "failure"},
            {"status": "completed", "conclusion": "failure"},
            {"status": "completed", "conclusion": "failure"},
        ]}
    raise AssertionError("Unrecognized GitHub request: " + path)


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    # Cache tests use an already-admitted GitHub viewer; HTTP scopes have separate tests.
    monkeypatch.setattr(report, "require_configuration", lambda *a, **kw: None)
    monkeypatch.setattr(report.app_connection, "status", lambda: {"connected": False, "configured": False})
    monkeypatch.setattr(report, "time", SimpleNamespace(monotonic=lambda: 10_000.0))
    monkeypatch.setattr(report, "_CACHE", {"at": 0.0, "report": None, "failed_until": 0.0})
    monkeypatch.setattr(report, "_get_json", _source)


def test_counts_and_links_are_derived_not_hardcoded():
    item = report._collect()
    assert item["repository"] == "nageshmadaram/sterling"
    assert item["open_count"] == 4 and item["draft_count"] == 4
    assert item["failed_workflows"] == 16 and item["in_progress_workflows"] == 0
    assert item["ci_complete"] is True
    assert [p["number"] for p in item["pull_requests"]] == [437, 409, 408, 407]
    assert item["pull_requests"][0]["url"] == "https://github.com/nageshmadaram/sterling/pull/437"
    assert item["pull_requests"][0]["mergeable"] is True
    assert item["pull_requests"][1]["mergeable"] is False
    assert item["pull_requests"][1]["mergeable_state"] == "dirty"


def test_missing_ci_never_counts_as_zero(monkeypatch):
    def unavailable(path):
        if path.startswith("/actions/runs?"):
            raise report.GitHubReportUnavailable("unavailable")
        return _source(path)
    monkeypatch.setattr(report, "_get_json", unavailable)
    result = report._collect()
    assert result["ci_complete"] is False
    assert result["failed_workflows"] is None
    assert all(p["ci"]["failed"] is None for p in result["pull_requests"])


def test_running_and_failed_are_distinct(monkeypatch):
    def mixed(path):
        if path.startswith("/actions/runs?"):
            return {"total_count": 3, "workflow_runs": [
                {"status": "queued", "conclusion": None},
                {"status": "in_progress", "conclusion": None},
                {"status": "completed", "conclusion": "failure"},
            ]}
        return _source(path)
    monkeypatch.setattr(report, "_get_json", mixed)
    result = report._collect()
    assert result["in_progress_workflows"] == 8
    assert result["failed_workflows"] == 4
    assert result["pull_requests"][0]["ci"]["status"] == "in_progress"


def test_partial_workflow_pagination_is_unavailable(monkeypatch):
    def partial(path):
        if path.startswith("/actions/runs?"):
            return {"total_count": 110, "workflow_runs": [
                {"status": "completed", "conclusion": "failure"}
            ]}
        return _source(path)
    monkeypatch.setattr(report, "_get_json", partial)
    data = report._collect()
    assert data["ci_complete"] is False and data["failed_workflows"] is None


def test_cache_no_store_and_upstream_failure_uses_clearly_stale_snapshot(monkeypatch):
    response = Response()
    first = report.pull_request_report(response, UserContext(user_id="owner"))
    assert first["open_count"] == 4 and not first["stale"]
    assert response.headers["cache-control"] == "no-store, private"
    calls = []
    def fail(path):
        calls.append(path)
        raise report.GitHubReportUnavailable("offline")
    monkeypatch.setattr(report, "_get_json", fail)
    cached = report.pull_request_report(Response(), UserContext(user_id="owner"))
    assert cached["stale"] is False and not calls
    report._CACHE["at"] = 0
    stale = report.pull_request_report(Response(), UserContext(user_id="owner"))
    assert stale["stale"] is True and stale["open_count"] == 4


def test_unavailable_without_a_snapshot_does_not_fabricate_counts(monkeypatch):
    monkeypatch.setattr(report, "_get_json", lambda path: (_ for _ in ()).throw(report.GitHubReportUnavailable("offline")))
    with pytest.raises(HTTPException) as error:
        report.pull_request_report(Response(), UserContext(user_id="owner"))
    assert error.value.status_code == 503


def test_rejects_nonfixed_upstream_paths(monkeypatch):
    # Exercise the real URL guard, not the collection fixture's upstream double.
    monkeypatch.setattr(report, "_get_json", REAL_GET_JSON)
    for path in ["http://invalid.test", "/../secrets", "/example\\bad"]:
        with pytest.raises(report.GitHubReportUnavailable):
            report._get_json(path)


def test_mergeability_request_failure_does_not_claim_clean(monkeypatch):
    def partial(path):
        if path == "/pulls/409":
            raise report.GitHubReportUnavailable("GitHub throttled")
        return _source(path)
    monkeypatch.setattr(report, "_get_json", partial)
    data=report._collect()
    problematic=data["pull_requests"][1]
    assert problematic["mergeable"] is None
    assert problematic["mergeable_state"] == "unknown"
    assert data["ci_complete"] is True  # check status independent of mergeability


def test_negative_cache_limits_failed_unauthenticated_requests(monkeypatch):
    calls=[]
    def fail(path):
        calls.append(path)
        raise report.GitHubReportUnavailable("offline")
    monkeypatch.setattr(report, "_get_json", fail)
    with pytest.raises(HTTPException):
        report.pull_request_report(Response(), UserContext(user_id="owner"))
    with pytest.raises(HTTPException):
        report.pull_request_report(Response(), UserContext(user_id="owner"))
    assert len(calls) == 1


def test_full_pr_changelog_is_included_verbatim_without_new_github_calls(monkeypatch):
    body = ('# Full release changelog\n\n## Access controls\n'
            '- Admin is not a Kite account owner\n'
            '- User-owned Kite preference cannot authorize trading\n\n'
            '## Deployment status\n- NOT DEPLOYED\n')
    calls = []
    def source(path):
        calls.append(path)
        data = _source(path)
        if path.startswith('/pulls?'):
            data[0]['body'] = body
        return data
    monkeypatch.setattr(report, '_get_json', source)
    result = report._collect()
    first = result['pull_requests'][0]
    assert first['body'] == body
    assert first['body_truncated'] is False
    assert result['pull_requests'][1]['body'] is None
    assert len([v for v in calls if v.startswith('/pulls/')]) == 4


def test_oversize_pr_body_reports_truncation_instead_of_claiming_completeness(monkeypatch):
    def source(path):
        data = _source(path)
        if path.startswith('/pulls?'):
            data[0]['body'] = 'x' * 65_540
        return data
    monkeypatch.setattr(report, '_get_json', source)
    item = report._collect()['pull_requests'][0]
    assert len(item['body']) == 65_536
    assert item['body_truncated'] is True


def test_unexpected_pr_body_types_do_not_inject_or_crash(monkeypatch):
    def source(path):
        data = _source(path)
        if path.startswith('/pulls?'):
            data[0]['body'] = {'html': '<script>alert(1)</script>'}
        return data
    monkeypatch.setattr(report, '_get_json', source)
    item = report._collect()['pull_requests'][0]
    assert item['body'] is None
    assert item['body_truncated'] is False


def test_recent_merged_release_pr_remains_visible_after_github_merge(monkeypatch):
    changelog='## Telegram and Broker Studio\n- 10 commits\n- Source merged; production deployment pending.'
    def upstream(path):
        if path.startswith('/pulls?state=closed'):
            return [
                {**_pr(644,False), 'merged_at':'2026-11-13T00:20:00Z',
                 'body':changelog, 'title':'Release: Telegram and Broker Studio'},
                {**_pr(643,False), 'merged_at':None,
                 'body':'This closed PR was not merged'},
            ]
        return _source(path)
    monkeypatch.setattr(report,'_get_json',upstream)
    r=report._collect()
    assert r['open_count']==4
    assert r['recent_merged_count']==1
    assert r['merged_history_available'] is True
    assert r['draft_count']==4
    assert r['failed_workflows']==16  # merged PRs do not inflate OPEN CI totals
    merged=r['pull_requests'][-1]
    assert merged['number']==644 and merged['state']=='merged'
    assert merged['merged_at']=='2026-11-13T00:20:00Z'
    assert merged['body']==changelog
    assert merged['ci']['status']=='not_checked'
    assert merged['url']=='https://github.com/nageshmadaram/sterling/pull/644'
    assert all(p['state']=='open' for p in r['pull_requests'][:-1])


def test_recent_merged_history_failure_is_unknown_not_false_zero(monkeypatch):
    def upstream(path):
        if path.startswith('/pulls?state=closed'):
            raise report.GitHubReportUnavailable('upstream unavailable')
        return _source(path)
    monkeypatch.setattr(report,'_get_json',upstream)
    r=report._collect()
    assert r['open_count']==4
    assert r['recent_merged_count'] is None
    assert r['merged_history_available'] is False
    assert r['ci_complete'] is True
    assert len(r['pull_requests'])==4


def test_recent_merged_history_is_bounded_and_does_not_include_unmerged_closures(monkeypatch):
    def upstream(path):
        if path.startswith('/pulls?state=closed'):
            return [{**_pr(800-i,False), 'merged_at': '2026-11-13T00:20:00Z'} for i in range(18)]
        return _source(path)
    monkeypatch.setattr(report,'_get_json',upstream)
    r=report._collect()
    assert r['recent_merged_count']==report._RECENT_MERGED==8
    assert len(r['pull_requests'])==12
