"""Authenticated, read-only, bounded cross-repository release index.

There are exactly two permitted repositories. No client-supplied GitHub URL,
credential, order command, merge action or deployment action is accepted.
Unavailable/incomplete coverage is explicit, not interpreted as passing CI.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import re
import threading
import time

from app.services import github_delivery as github

REPOS = ("sterling", "sterling-v2")
PINNED = {"sterling": (465, 567, 568), "sterling-v2": (15, 46)}
SHA = re.compile(r"^[0-9a-f]{40}$")
LOCK = threading.Lock()
CACHE: dict[str, tuple[float, dict]] = {}
TTL_SECONDS = 45


def _get(repo: str, path: str, token: str):
    if repo not in REPOS or not path.startswith("/") or any(x in path for x in ("://", "..", "\\", "#")):
        raise github.Unavailable("Invalid release evidence scope")
    if repo == "sterling":
        return github.repo_get(path, token)
    return github._request("https://api.github.com/repos/nageshmadaram/sterling-v2" + path, token=token)


def _item(repo: str, pr: dict):
    number = pr.get("number")
    sha = ((pr.get("head") or {}).get("sha") if isinstance(pr.get("head"), dict) else None)
    if type(number) is not int or not 1 <= number <= 1_000_000_000 or not isinstance(sha, str) or not SHA.fullmatch(sha):
        return None
    title = pr.get("title")
    title = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", " ", title)[:220] if isinstance(title, str) else ""
    return {
        "repository": "nageshmadaram/" + repo,
        "target": "pr:" + str(number),
        "head_sha": sha,
        "title": title,
        "draft": pr.get("draft") is True,
        "state": "merged" if pr.get("merged_at") else str(pr.get("state") or "unknown")[:30],
        "updated_at": pr.get("updated_at") if isinstance(pr.get("updated_at"), str) else None,
        "url": "https://github.com/nageshmadaram/" + repo + "/pull/" + str(number),
    }


def _repo_index(repo: str, token: str):
    full = "nageshmadaram/" + repo
    branch = _get(repo, "/branches/main", token)
    sha = ((branch.get("commit") or {}).get("sha") if isinstance(branch, dict) else None)
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise github.Unavailable("Main HEAD unavailable")
    items = [{"repository": full, "target": "main", "head_sha": sha,
              "title": "main", "draft": False, "state": "branch",
              "updated_at": None, "url": "https://github.com/" + full + "/tree/main"}]
    seen: set[int] = set()
    complete = True
    for page in range(1, 4):
        payload = _get(repo, f"/pulls?state=open&per_page=100&page={page}", token)
        if not isinstance(payload, list):
            raise github.Unavailable("Malformed pull request list")
        for pr in payload:
            if not isinstance(pr, dict):
                complete = False
                continue
            item = _item(repo, pr)
            if item is None:
                complete = False
                continue
            number = pr["number"]
            if number not in seen:
                items.append(item)
                seen.add(number)
        if len(payload) < 100:
            break
        if page == 3:
            complete = False
    for number in PINNED[repo]:
        if number in seen:
            continue
        try:
            pr = _get(repo, f"/pulls/{number}", token)
            item = _item(repo, pr) if isinstance(pr, dict) else None
            if item is None:
                complete = False
            else:
                items.append(item)
        except github.Unavailable:
            # A missing, inaccessible or deleted PR cannot be asserted to exist.
            complete = False
    return {"repository": full, "accessible": True, "complete": complete, "items": items}


def collect(token: str):
    if not token:
        raise github.Unavailable("GitHub App viewing connection required")
    key = hashlib.sha256(token.encode()).hexdigest()
    with LOCK:
        cached = CACHE.get(key)
        if cached and time.monotonic() - cached[0] < TTL_SECONDS:
            return copy.deepcopy(cached[1])
    repos = []
    for repo in REPOS:
        try:
            repos.append(_repo_index(repo, token))
        except github.Unavailable:
            repos.append({"repository": "nageshmadaram/" + repo, "accessible": False,
                          "complete": False, "items": []})
    result = {"observed_at": datetime.now(timezone.utc).isoformat(), "repositories": repos}
    with LOCK:
        if len(CACHE) >= 4:
            CACHE.pop(next(iter(CACHE)))
        CACHE[key] = (time.monotonic(), copy.deepcopy(result))
    return result
