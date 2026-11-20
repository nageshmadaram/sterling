"""GitHub delivery evidence and administrator-only App merges; never broker control.

All upstream URLs are fixed to the Sterling repository; callers cannot choose
a host, path, repo, access token or GitHub operation. Permitted viewers share the
administrator-managed App identity; the original public fallback is retained.
"""
from __future__ import annotations

from typing import Literal

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from app.services import github_user_oauth as user_oauth
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from app.core.auth import UserContext, get_current_user
from app.services import github_delivery as delivery
from app.services import github_app_connection as app_connection
from app.core.configuration_access import require_configuration

router = APIRouter(prefix="/ops", tags=["pr-report"])
log = logging.getLogger(__name__)
_REPO = "nageshmadaram/sterling"
_GITHUB = "https://api.github.com/repos/" + _REPO
_TTL_SECONDS = 1800  # bounded public API usage, 30-minute documented freshness
_MAX_PAGES = 5
_MAX_CHECKED = 10  # 2 calls/open PR + two listings/main, 30m public cache
_RECENT_MERGED = 8  # a bounded recent-history sample, not total merged count
_LOCK = threading.Lock()
_CACHE: dict = {"at": 0.0, "report": None, "failed_until": 0.0}


class GitHubReportUnavailable(RuntimeError):
    pass


def _get_json(path: str) -> dict | list:
    # No user-controlled URL. Reject anything except a local absolute path.
    if not path.startswith("/") or "://" in path or ".." in path or "\\" in path:
        raise GitHubReportUnavailable("Invalid upstream path")
    token = delivery.AUTH_TOKEN.get()
    if token:
        try:
            return delivery.repo_get(path, token)
        except delivery.Unavailable:
            raise GitHubReportUnavailable("Authenticated GitHub report is temporarily unavailable") from None
    request = urllib.request.Request(
        _GITHUB + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Sterling-ReadOnly-PR-Report",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            if response.status != 200:
                raise GitHubReportUnavailable("GitHub returned a non-success response")
            body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise GitHubReportUnavailable("GitHub response exceeded the size cap")
        value = json.loads(body)
        if not isinstance(value, (dict, list)):
            raise GitHubReportUnavailable("Unexpected GitHub payload")
        return value
    except (OSError, ValueError, urllib.error.HTTPError, TimeoutError) as exc:
        # Do not echo upstream bodies or URLs. They can contain credentials in
        # a misconfigured proxy/environment; only a short status is exposed.
        raise GitHubReportUnavailable("GitHub report is temporarily unavailable") from exc


def _runs(sha: str) -> dict:
    if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha.lower()):
        return {"status": "unknown", "failed": None, "in_progress": None, "total": None}
    payload = _get_json("/actions/runs?" + urllib.parse.urlencode(
        {"head_sha": sha, "per_page": 100}
    ))
    if not isinstance(payload, dict) or not isinstance(payload.get("workflow_runs"), list):
        raise GitHubReportUnavailable("Malformed workflow summary")
    runs = payload["workflow_runs"]
    total = payload.get("total_count")
    if not isinstance(total, int) or total > len(runs):
        return {"status": "incomplete", "failed": None, "in_progress": None, "total": total if isinstance(total, int) else None}
    # GitHub has multiple attempts of a run. Each run ID represents one workflow;
    # do not conflate completed failure with a failed *test assertion*.
    failed = sum(1 for w in runs if isinstance(w, dict) and w.get("status") == "completed" and w.get("conclusion") in {"failure", "timed_out", "action_required", "startup_failure"})
    ongoing = sum(1 for w in runs if isinstance(w, dict) and w.get("status") in {"queued", "in_progress", "requested", "waiting", "pending"})
    unknown = any(not isinstance(w, dict) or w.get("status") not in {"completed","queued","in_progress","requested","waiting","pending"} for w in runs)
    return {"status": "incomplete" if unknown else ("in_progress" if ongoing else "failed" if failed else "completed" if runs else "no_runs"),
            "failed": failed, "in_progress": ongoing, "total": len(runs)}


def _collect() -> dict:
    pulls = []
    truncated = False
    for page in range(1, _MAX_PAGES + 1):
        values = _get_json(f"/pulls?state=open&per_page=100&page={page}")
        if not isinstance(values, list):
            raise GitHubReportUnavailable("Malformed pull-request listing")
        pulls.extend(values)
        if len(values) < 100:
            break
        if page == _MAX_PAGES:
            truncated = True
    # If GitHub cannot enumerate *all* open PRs, avoid misleading totals.
    if truncated:
        raise GitHubReportUnavailable("Open PR list exceeds supported size")
    if not all(isinstance(p, dict) for p in pulls):
        raise GitHubReportUnavailable("Malformed pull-request item")
    # A merged release's PR is not in state=open. Keep a bounded recent merged
    # inventory so its changelog remains findable after the source merge.
    # Failure to fetch closed PRs does not fabricate a zero count or erase
    # open-PR evidence. This is not installed-runtime verification.
    recent_merged = []
    merged_history_available = False
    try:
        closed = _get_json('/pulls?state=closed&sort=updated&direction=desc&per_page=30&page=1')
        if not isinstance(closed,list) or not all(isinstance(p,dict) for p in closed):
            raise GitHubReportUnavailable('Malformed closed pull-request history')
        recent_merged = [p for p in closed if isinstance(p.get('merged_at'),str)
                         and p.get('merged_at')][: _RECENT_MERGED]
        merged_history_available = True
    except GitHubReportUnavailable:
        pass
    head = _get_json("/branches/main")
    main_sha = ((head.get("commit") or {}).get("sha") if isinstance(head, dict) else None)
    if not isinstance(main_sha, str) or len(main_sha) != 40:
        raise GitHubReportUnavailable("Main branch metadata unavailable")
    checked = 0
    items = []
    for p in pulls:
        number = p.get("number")
        sha = (p.get("head") or {}).get("sha") if isinstance(p.get("head"), dict) else None
        if type(number) is not int or number < 1 or not isinstance(sha, str):
            raise GitHubReportUnavailable("Invalid pull-request identifier")
        ci = {"status": "not_checked", "failed": None, "in_progress": None, "total": None}
        mergeable = None
        merge_state = "unknown"
        if checked < _MAX_CHECKED:
            try:
                ci = _runs(sha)
            except GitHubReportUnavailable:
                ci = {"status": "unavailable", "failed": None, "in_progress": None, "total": None}
            try:
                details = _get_json(f"/pulls/{number}")
                if isinstance(details, dict) and details.get("number") == number:
                    raw = details.get("mergeable")
                    mergeable = raw if isinstance(raw, bool) else None
                    label = details.get("mergeable_state")
                    merge_state = label if isinstance(label, str) and label in {
                        "clean", "dirty", "blocked", "behind", "unstable", "has_hooks",
                        "draft", "unknown"
                    } else "unknown"
            except GitHubReportUnavailable:
                pass  # merge conflict status unknown, not falsely 'clean'
            checked += 1
        # The GitHub PR-list payload already contains its submitted Markdown
        # body. Carry it through, without additional API calls or guessing
        # which draft changes are installed. Enforce an explicit size ceiling;
        # do not silently claim a truncated document is complete.
        raw_body = p.get('body')
        pr_body = raw_body if isinstance(raw_body,str) else None
        was_truncated = pr_body is not None and len(pr_body)>65_536
        if was_truncated:
            pr_body = pr_body[:65_536]
        items.append({
            "body": pr_body,
            "body_truncated": was_truncated,
            "number": number,
            "title": str(p.get("title") or "")[:300],
            "draft": p.get("draft") is True,
            "state": "open",
            "merged_at": None,
            "head_sha": sha,
            "updated_at": p.get("updated_at"),
            "url": f"https://github.com/{_REPO}/pull/{number}",
            # Mergeability requires a separately verified detail response.
            "mergeable": mergeable,
            "mergeable_state": merge_state,
            "ci": ci,
        })
    complete_ci = all(p["ci"]["failed"] is not None and p["ci"]["in_progress"] is not None for p in items)
    open_items=list(items)  # workflow counts describe OPEN PRs only
    for p in recent_merged:
        number=p.get('number')
        sha=((p.get('head') or {}).get('sha') if isinstance(p.get('head'),dict) else None)
        if type(number) is not int or number < 1 or not isinstance(sha,str) or len(sha)!=40:
            continue  # malformed merged PR is not a trustworthy display item
        raw_body=p.get('body')
        body=raw_body if isinstance(raw_body,str) else None
        truncated=body is not None and len(body)>65_536
        if truncated: body=body[:65_536]
        items.append({
            'body':body, 'body_truncated':truncated,
            'number':number, 'title':str(p.get('title') or '')[:300],
            'draft':False,'state':'merged','merged_at':p['merged_at'],
            'head_sha':sha,'updated_at':p.get('updated_at'),
            'url':f'https://github.com/{_REPO}/pull/{number}',
            'mergeable':None,'mergeable_state':'unknown',
            'ci':{'status':'not_checked','failed':None,'in_progress':None,'total':None},
        })
    return {
        "repository": _REPO,
        "main_sha": main_sha,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "stale": False,
        "open_count": len(open_items),
        "recent_merged_count": len(items)-len(open_items) if merged_history_available else None,
        "merged_history_available": merged_history_available,
        "draft_count": sum(1 for p in open_items if p["draft"]),
        "ci_complete": complete_ci,
        "failed_workflows": sum(p["ci"]["failed"] or 0 for p in open_items) if complete_ci else None,
        "in_progress_workflows": sum(p["ci"]["in_progress"] or 0 for p in open_items) if complete_ci else None,
        "pull_requests": items,
    }


@router.get("/pull-request-report")
def pull_request_report(response: Response, _user: UserContext = Depends(get_current_user)) -> dict:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    uid = _user.owner_uid or _user.user_id
    _require_releases_page_access(_user)
    if not user_oauth.status(uid)["connected"]:
        raise HTTPException(503, "Connect your GitHub account to view private pull requests")
    try:
        snapshot = delivery.repository_snapshot(uid)
        if snapshot is None:
            raise delivery.Unavailable("Connect GitHub before viewing private PRs")
        return {**snapshot["inventory"], "stale": snapshot["stale"]}
    except delivery.Unavailable as exc:
        raise HTTPException(503, str(exc)) from None
    now = time.monotonic()
    # The lock guards both the cache and upstream request budget across threads.
    with _LOCK:
        cached = _CACHE["report"]
        if cached is not None and now - _CACHE["at"] < _TTL_SECONDS:
            return dict(cached)
        if now < _CACHE.get("failed_until", 0):
            if cached is not None:
                return {**cached, "stale": True}
            raise HTTPException(503, "GitHub PR report unavailable; no verified snapshot")
        try:
            fresh = _collect()
        except GitHubReportUnavailable:
            _CACHE["failed_until"] = now + 60  # Bound repeated failed probes
            if cached is not None:
                return {**cached, "stale": True}
            raise HTTPException(503, "GitHub PR report unavailable; no verified snapshot") from None
        _CACHE.update({"at": now, "report": fresh, "failed_until": 0.0})
        return dict(fresh)


class GitHubClientConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_id: str = Field(min_length=6, max_length=120)
    private_key: str = Field(min_length=1, max_length=20000, repr=False)


def _delivery_call(action):
    try:
        return action()
    except delivery.Unavailable as exc:
        raise HTTPException(503, str(exc)) from None


def _github_user_token(uid: str) -> str:
    token = user_oauth.token_for(uid)
    if not token:
        raise delivery.Unavailable("Connect your GitHub account to view private release evidence")
    return token


def _require_releases_page_access(user):
    """Either admin-granted Releases visibility path permits personal GitHub
    connection. Separate action permissions still protect merge and fetch."""
    try:
        return require_configuration(user, "integrations")
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
    return require_configuration(user, "releases")


def _github_visible(user):
    try:
        _require_releases_page_access(user)
        return True
    except HTTPException as exc:
        if exc.status_code == 403:
            return False
        raise


def _can_edit_github(user):
    try:
        require_configuration(user, "integrations", administrator_only=True)
        return True
    except HTTPException as exc:
        if exc.status_code == 403:
            return False
        raise


@router.get("/github-connection")
def github_connection(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store, private"
    if not _github_visible(user):
        return {"connected": False, "configured": False, "can_configure": False,
                "access_allowed": False, "needs_reconnect": False, "error": None}
    return {**user_oauth.status(user.user_id),
            "access_allowed": True, "can_merge": _github_can_merge(user),
            "can_configure": False}


@router.put("/github-connection/config")
def github_connection_config(body: GitHubClientConfig, response: Response, user: UserContext = Depends(get_current_user)):
    require_configuration(user, "integrations", administrator_only=True)
    response.headers["Cache-Control"] = "no-store, private"
    _delivery_call(lambda: app_connection.configure(body.client_id.strip(), body.private_key))
    return {"configured": True}


@router.post("/github-connection/start")
def github_connection_start(response: Response, user: UserContext = Depends(get_current_user)):
    _require_releases_page_access(user)
    response.headers["Cache-Control"] = "no-store, private"
    url, nonce = _delivery_call(lambda: user_oauth.start(user.user_id))
    response.set_cookie(user_oauth.COOKIE, nonce, max_age=user_oauth.LIFETIME_SECONDS,
                        secure=True, httponly=True, samesite="lax",
                        path="/api/v1/ops/github-connection/callback")
    return {"authorization_url": url}


@router.get("/github-connection/callback")
def github_connection_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    """GitHub redirects without Sterling's Bearer header. The state is bound
    to a short-lived HttpOnly cookie and the user's current configuration grant.
    No code, state, token or provider message is echoed into the redirect."""
    result = "failed"
    if error:
        result = "denied"
    else:
        def require_user_access(uid: str):
            _require_releases_page_access(UserContext(user_id=uid))
        try:
            user_oauth.complete(state, code, request.cookies.get(user_oauth.COOKIE, ""),
                                require_user_access)
            result = "connected"
        except HTTPException:
            result = "access-denied"
        except delivery.Unavailable:
            result = "failed"
    redirect = RedirectResponse(url="/github?view=setup&github=" + result, status_code=303)
    redirect.headers["Cache-Control"] = "no-store, private"
    redirect.headers["Referrer-Policy"] = "no-referrer"
    redirect.headers["X-Content-Type-Options"] = "nosniff"
    redirect.delete_cookie(user_oauth.COOKIE, path="/api/v1/ops/github-connection/callback",
                           secure=True, httponly=True, samesite="lax")
    return redirect


@router.post("/github-connection/poll")
def github_connection_poll(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store, private"
    require_configuration(user, "integrations", administrator_only=True)
    raise HTTPException(410, "Personal sign-in is retired. Configure the shared GitHub App in Administration → GitHub.")


@router.delete("/github-connection")
def github_connection_disconnect(response: Response, user: UserContext = Depends(get_current_user)):
    _require_releases_page_access(user)
    response.headers["Cache-Control"] = "no-store, private"
    return _delivery_call(lambda: user_oauth.disconnect(user.user_id))


@router.get("/delivery-view")
def delivery_view(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store, private"
    uid = user.owner_uid or user.user_id
    _require_releases_page_access(user)
    connection = user_oauth.status(uid)
    repository, error = None, connection.get("error")
    if connection["connected"]:
        try:
            repository = delivery.repository_snapshot(uid)
        except delivery.Unavailable as exc:
            error = str(exc)
    return {"repository": _REPO, "connection": connection,
            "github": repository, "github_error": error,
            "runtime": delivery.runtime_snapshot(), "github_cache_seconds": 60,
            "runtime_cache_seconds": 10}


def _github_admin_target(user, target_uid):
    require_configuration(user, "integrations", administrator_only=True)
    from app.services.auth import configuration_policy, account_policy
    try:
        target = configuration_policy.read(target_uid)
    except account_policy.PolicyUnavailable:
        raise HTTPException(503, "Account policy unavailable; access denied.") from None
    if not target["active"]:
        raise HTTPException(422, "Choose an active Sterling account.")
    return target



@router.get("/github-connections/{target_uid}")
def github_admin_connection(target_uid: str, response: Response, user: UserContext = Depends(get_current_user)):
    _github_admin_target(user, target_uid)
    response.headers["Cache-Control"] = "no-store, private"
    return app_connection.status()


@router.put("/github-connections/{target_uid}")
def github_admin_config(target_uid: str, body: GitHubClientConfig, response: Response, user: UserContext = Depends(get_current_user)):
    _github_admin_target(user, target_uid)
    response.headers["Cache-Control"] = "no-store, private"
    raise HTTPException(410, "Per-user Client IDs are retired. Configure the shared App in Administration → GitHub.")


def _github_can_merge(user):
    try:
        require_configuration(user, "integrations", "merge", "github", administrator_only=True)
        return True
    except HTTPException as exc:
        if exc.status_code == 403:
            return False
        raise


class GitHubMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_head_sha: str = Field(pattern=r"^[a-f0-9]{40}$")
    manual_ci: StrictBool = False
    reason: str = Field(default="", max_length=1000)


@router.get("/github-merge/{number}")
def github_merge_preview(number: int, response: Response, user: UserContext = Depends(get_current_user)):
    require_configuration(user, "integrations", "merge", "github", administrator_only=True)
    if number < 1:
        raise HTTPException(422, "Choose a valid PR number")
    response.headers["Cache-Control"] = "no-store, private"
    from app.services import github_merge
    return _delivery_call(lambda: github_merge.public_preview(user.user_id, number))


@router.post("/github-merge/{number}")
def github_merge_submit(number: int, body: GitHubMergeRequest, response: Response, user: UserContext = Depends(get_current_user)):
    require_configuration(user, "integrations", "merge", "github", administrator_only=True)
    if number < 1:
        raise HTTPException(422, "Choose a valid PR number")
    response.headers["Cache-Control"] = "no-store, private"
    from app.services import github_merge
    try:
        return _delivery_call(lambda: github_merge.merge(user.user_id, number, body.expected_head_sha, body.manual_ci, body.reason))
    except PermissionError:
        raise HTTPException(403, "GitHub merge permission changed; refresh access") from None


@router.get("/release-control")
def release_control_evidence(
    response: Response,
    pr_number: int | None = None,
    repository: Literal["sterling", "sterling-v2"] = "sterling",
    user: UserContext = Depends(get_current_user),
):
    """On-demand, read-only evidence. No browser-provided URL, SHA or repo."""
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not _github_visible(user):
        raise HTTPException(403, "GitHub viewing permission required")
    if pr_number is not None and not 1 <= pr_number <= 1000000000:
        raise HTTPException(422, "Invalid pull request number")
    from app.services import github_release_control
    return _delivery_call(lambda: github_release_control.collect(pr_number, _github_user_token(user.user_id), repository))


@router.get("/release-tracker/index")
def release_tracker_index(response: Response, user: UserContext = Depends(get_current_user)):
    """Fresh bounded HEAD listing; no mutation and no implied release approval."""
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not _github_visible(user):
        raise HTTPException(403, "GitHub viewing permission required")
    from app.services import release_tracker_index as index
    return _delivery_call(lambda: index.collect(_github_user_token(user.user_id)))
