"""Read-only, current-SHA release evidence for the existing Sterling PR page.

The caller chooses only a numeric PR or main. No arbitrary GitHub URL, repository,
broker command, deploy command, or merge operation is accepted. Unknown evidence
remains unknown; a workflow conclusion is never interpreted as a test assertion.
"""
from __future__ import annotations

from datetime import datetime, timezone
import copy
import hashlib
import re
import threading
import time

from app.services import github_delivery as github

MAX_RUNS = 10
MAX_JOBS = 100
MAX_ANNOTATIONS = 20
_CACHE_TTL_SECONDS = 30
_CACHE_LOCK = threading.RLock()
_EVIDENCE_CACHE: dict[tuple[str, str, str], tuple[float, dict]] = {}
_SHA = re.compile(r"[a-f0-9]{40}\Z")


def _safe_text(value, limit=800):
    if not isinstance(value, str):
        return ""
    # Preserve explicit diagnostic lines but suppress any line that might
    # contain a secret. Full provider logs are linked, never proxied.
    lines = []
    for line in value[:limit].replace("\x00", "").splitlines():
        if re.search(r"(?i)authorization|access[_ -]?token|api[_ -]?key|secret|password|private[_ -]?key|gh[pousr]_[a-z0-9]", line):
            lines.append("[redacted: potentially sensitive provider output]")
        else:
            lines.append(line)
    return "\n".join(lines)


def _url(value):
    # Reuse the existing allowlisted GitHub/Travis link sanitizer.
    return github._external_url(value)


def _classification(conclusion, steps, annotations, diagnostic=""):
    descriptions = (" ".join(_safe_text(a.get("message"), 300).lower() for a in annotations)
                    + " " + _safe_text(diagnostic, 600).lower())
    # Only direct, provider-supplied diagnostics justify infrastructure subtypes.
    # Failed tests/steps and GitHub workflow conclusions alone do not.
    spending = bool(re.search(
        r"\b(spending[- ]limit|spending[- ]cap|budget limit exceeded)\b", descriptions))
    payment = bool(re.search(
        r"\b(payment(?:s)? (?:have )?failed|payment required|payment method|card declined)\b",
        descriptions))
    if spending and payment:
        # A standard GitHub Actions message lists two *alternative* account
        # causes. Do not select one as if the provider confirmed it.
        return "infrastructure/billing-or-spending"
    if payment:
        return "infrastructure/payment"
    if spending:
        return "infrastructure/spending-limit"
    if re.search(r"\b(billing issue|billing account|billing disabled|billing suspended)\b", descriptions):
        return "infrastructure/billing"
    if re.search(
        r"\b(no runner|runner unavailable|waiting for a runner|could not assign a runner)\b",
        descriptions):
        return "infrastructure/no-runner"
    if re.search(r"\b(no space left on device|disk quota exceeded|out of disk space|package registry unavailable|network outage)\b", descriptions):
        return "environment"
    # A failed step *named* tests may still be a package install, runner
    # outage, missing dependency, or environment error. Classify assertions
    # only when a bounded provider annotation explicitly describes them.
    if any(re.search(r"(?i)assertionerror|assertion failed|failed assertion|expect\(.+\).*to|pytest .*failed|test failed:", _safe_text(a.get("message"), 300))
           for a in annotations):
        return "application-test"
    failed = [str(s.get("name") or "").lower() for s in steps
              if s.get("conclusion") in {"failure", "timed_out"}]
    if any(re.search(r"\b(tests?|vitest|pytest|playwright|jest|unit|integration|e2e)\b", name)
           for name in failed):
        return "test-step-failed"
    return "unclassified"


def _checks(sha, token, get=github.repo_get):
    value = get(f"/commits/{sha}/check-runs?per_page=100", token)
    raw = value.get("check_runs")
    if not isinstance(raw, list):
        raise github.Unavailable("Check-run evidence is malformed")
    complete = isinstance(value.get("total_count"), int) and value["total_count"] <= len(raw)
    results = []
    for check in raw[:100]:
        if not isinstance(check, dict):
            raise github.Unavailable("Check-run evidence is malformed")
        annotations = []
        if check.get("conclusion") in {"failure", "timed_out", "startup_failure"}:
            identifier = check.get("id")
            if type(identifier) is int and identifier > 0:
                try:
                    items = get(f"/check-runs/{identifier}/annotations?per_page={MAX_ANNOTATIONS}", token)
                    if isinstance(items, list):
                        annotations = [{"path": _safe_text(item.get("path"), 180),
                                        "line": item.get("start_line") if type(item.get("start_line")) is int else None,
                                        "message": _safe_text(item.get("message"), 1200)}
                                       for item in items[:MAX_ANNOTATIONS] if isinstance(item, dict)]
                except github.Unavailable:
                    pass
        output = check.get("output") or {}
        results.append({
            "name": _safe_text(check.get("name"), 160),
            "status": _safe_text(check.get("status"), 40),
            "conclusion": _safe_text(check.get("conclusion"), 40) or None,
            "url": _url(check.get("html_url")) or _url(check.get("details_url")),
            "title": _safe_text(output.get("title"), 300) if isinstance(output, dict) else "",
            "summary": _safe_text(output.get("summary"), 1800) if isinstance(output, dict) else "",
            "annotations": annotations,
            "classification": _classification(check.get("conclusion"), [], annotations, "\n".join((str(output.get("title") or ""), str(output.get("summary") or ""))) if isinstance(output, dict) else ""),
        })
    return results, complete


def _pr_snapshot(pr, pr_number):
    if pr is None:
        return None
    return {
        "number": pr_number, "draft": pr.get("draft") is True,
        "state": _safe_text(pr.get("state"), 30),
        "merged": pr.get("merged") is True,
        "mergeable": pr.get("mergeable") if isinstance(pr.get("mergeable"), bool) else None,
        "mergeable_state": _safe_text(pr.get("mergeable_state"), 40),
        "updated_at": pr.get("updated_at"),
        "merged_at": pr.get("merged_at") if pr.get("merged") else None,
        "merge_sha": pr.get("merge_commit_sha") if pr.get("merged") else None,
    }


def collect(pr_number: int | None, token: str, repository: str = "sterling"):
    if repository not in ("sterling", "sterling-v2"):
        raise github.Unavailable("Repository is not in the read-only allowlist")
    full_repo = "nageshmadaram/" + repository

    def get(path: str, credential: str):
        if repository == "sterling":
            return github.repo_get(path, credential)
        if not path.startswith("/") or any(part in path for part in ("://", "..", "\\", "#")):
            raise github.Unavailable("Invalid upstream path")
        return github._request("https://api.github.com/repos/" + full_repo + path,
                               token=credential)

    if not token:
        raise github.Unavailable("Connect the shared GitHub App for release evidence")
    main = get("/branches/main", token)
    main_sha = (main.get("commit") or {}).get("sha") if isinstance(main, dict) else None
    if not _SHA.fullmatch(str(main_sha or "")):
        raise github.Unavailable("Could not resolve current main commit")
    pr = None
    sha = main_sha
    if pr_number is not None:
        if type(pr_number) is not int or not 1 <= pr_number <= 1000000000:
            raise github.Unavailable("Invalid PR number")
        pr = get(f"/pulls/{pr_number}", token)
        sha = (pr.get("head") or {}).get("sha") if isinstance(pr, dict) else None
        if (not isinstance(pr, dict) or pr.get("number") != pr_number
                or (pr.get("base") or {}).get("ref") != "main"
                or ((pr.get("base") or {}).get("repo") or {}).get("full_name") != full_repo
                or not _SHA.fullmatch(str(sha or ""))):
            raise github.Unavailable("Could not resolve PR head targeting Sterling main")
    cache_key = (repository, "main" if pr_number is None else f"pr:{pr_number}", sha,
                 hashlib.sha256(token.encode()).hexdigest())
    # Each call *first* resolves the current GitHub head. Cache only the
    # expensive job/annotation snapshot, scoped by exact head and token.
    with _CACHE_LOCK:
        cached = _EVIDENCE_CACHE.get(cache_key)
        if cached and time.monotonic() - cached[0] <= _CACHE_TTL_SECONDS:
            snapshot = copy.deepcopy(cached[1])
            # Draft, review and merge state can change without any head change.
            # Reuse only CI observations: PR lifecycle is fetched anew above.
            snapshot["pr"] = _pr_snapshot(pr, pr_number)
            snapshot["main_sha"] = main_sha
            return snapshot
    runs_data = get(f"/actions/runs?head_sha={sha}&per_page=100", token)
    raw_runs = runs_data.get("workflow_runs") if isinstance(runs_data, dict) else None
    if not isinstance(raw_runs, list):
        raise github.Unavailable("Workflow evidence is unavailable")
    # We never silently claim exhaustive workflow coverage from a truncated page.
    complete = isinstance(runs_data.get("total_count"), int) and runs_data["total_count"] <= len(raw_runs)
    workflows = []
    for run in raw_runs[:MAX_RUNS]:
        if not isinstance(run, dict) or run.get("head_sha") != sha:
            complete = False
            continue
        identifier = run.get("id")
        jobs = []
        jobs_complete = False
        if type(identifier) is int and identifier > 0:
            try:
                payload = get(f"/actions/runs/{identifier}/jobs?per_page=100", token)
                raw_jobs = payload.get("jobs") if isinstance(payload, dict) else None
                if isinstance(raw_jobs, list):
                    jobs_complete = isinstance(payload.get("total_count"), int) and payload["total_count"] <= len(raw_jobs)
                    for job in raw_jobs[:MAX_JOBS]:
                        if not isinstance(job, dict):
                            jobs_complete = False
                            continue
                        steps = [{"name": _safe_text(s.get("name"), 160),
                                  "status": _safe_text(s.get("status"), 40),
                                  "conclusion": _safe_text(s.get("conclusion"), 40) or None}
                                 for s in (job.get("steps") or [])[:100] if isinstance(s, dict)]
                        jobs.append({
                            "name": _safe_text(job.get("name"), 180),
                            "status": _safe_text(job.get("status"), 40),
                            "conclusion": _safe_text(job.get("conclusion"), 40) or None,
                            "runner_name": _safe_text(job.get("runner_name"), 80),
                            "started_at": job.get("started_at"),
                            "completed_at": job.get("completed_at"),
                            "steps": steps,
                            "classification": _classification(job.get("conclusion"), steps, []),
                            "url": _url(job.get("html_url")),
                        })
            except github.Unavailable:
                jobs_complete = False
        if not jobs_complete:
            complete = False
        workflows.append({
            "id": identifier,
            "name": _safe_text(run.get("name"), 180),
            "status": _safe_text(run.get("status"), 40),
            "conclusion": _safe_text(run.get("conclusion"), 40) or None,
            "created_at": run.get("created_at"),
            "updated_at": run.get("updated_at"),
            "url": _url(run.get("html_url")),
            "jobs": jobs,
            "jobs_complete": jobs_complete,
            "classification": _classification(run.get("conclusion"), [], []),
        })
    if len(raw_runs) > MAX_RUNS:
        complete = False
    checks, checks_complete = _checks(sha, token, get)
    if not checks_complete:
        complete = False
    try:
        required = get("/branches/main/protection/required_status_checks", token)
        if not isinstance(required, dict):
            raise ValueError()
        required_names = sorted(set(
            str(x.get("context")) for x in required.get("checks", [])
            if isinstance(x, dict) and isinstance(x.get("context"), str)
        ) | set(str(x) for x in required.get("contexts", []) if isinstance(x, str)))
    except (github.Unavailable, TypeError, ValueError):
        required_names = None  # Never treat missing policy permission as zero checks.
    rulesets_checked = False
    ruleset_requires_review = False
    merge_queue_required = False
    try:
        rules = get("/rules/branches/main", token)
        if not isinstance(rules, list):
            raise ValueError("Rule set response is not a list")
        rulesets_checked = True
        additional = set()
        for rule in rules:
            if not isinstance(rule, dict):
                rulesets_checked = False
                continue
            rule_type = rule.get("type")
            if rule_type == "merge_queue":
                merge_queue_required = True
            if rule_type == "pull_request":
                ruleset_requires_review = True
            if rule_type == "required_status_checks":
                parameters = rule.get("parameters")
                if not isinstance(parameters, dict):
                    rulesets_checked = False
                    continue
                checks_data = parameters.get("required_status_checks", [])
                if not isinstance(checks_data, list):
                    rulesets_checked = False
                    continue
                for item in checks_data:
                    if isinstance(item, dict) and isinstance(item.get("context"), str):
                        additional.add(item["context"])
                    else:
                        rulesets_checked = False
        if required_names is not None:
            required_names = sorted(set(required_names) | additional)
        elif additional:
            # Rule names are visible but branch policy remains unavailable;
            # do not imply the union is exhaustive.
            rulesets_checked = False
    except (github.Unavailable, ValueError, TypeError):
        rulesets_checked = False
    status_data = get(f"/commits/{sha}/status?per_page=100", token)
    raw_status = status_data.get("statuses") if isinstance(status_data, dict) else None
    if not isinstance(raw_status, list):
        raise github.Unavailable("Commit status evidence is unavailable")
    if not isinstance(status_data.get("total_count"), int) or status_data["total_count"] > len(raw_status):
        complete = False
    statuses = []
    for status in raw_status[:100]:
        if isinstance(status, dict):
            statuses.append({
                "name": _safe_text(status.get("context"), 160),
                "status": _safe_text(status.get("state"), 40),
                "description": _safe_text(status.get("description"), 500),
                "url": _url(status.get("target_url")),
                "classification": _classification(status.get("state"), [], [], status.get("description") or ""),
            })
    evidence = {
        "repository": full_repo,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "stale": False,
        "main_sha": main_sha,
        "target": "main" if pr_number is None else f"pr:{pr_number}",
        "head_sha": sha,
        "pr": _pr_snapshot(pr, pr_number),
        "complete": complete,
        "required_checks": required_names,
        "rulesets_checked": rulesets_checked,
        "ruleset_requires_review": ruleset_requires_review,
        "merge_queue_required": merge_queue_required,
        "workflows": workflows,
        "check_runs": checks,
        "commit_statuses": statuses,
    }
    with _CACHE_LOCK:
        if len(_EVIDENCE_CACHE) >= 32:
            oldest = min(_EVIDENCE_CACHE, key=lambda key: _EVIDENCE_CACHE[key][0])
            _EVIDENCE_CACHE.pop(oldest, None)
        _EVIDENCE_CACHE[cache_key] = (time.monotonic(), copy.deepcopy(evidence))
    return evidence
