"""Delivery evidence with per-user GitHub authorization and scoped credentials.

Fixed-origin transport and encrypted installation authorization. The sole repository
write is a head-pinned merge, exposed only by the separately authorized merge
service. No deploy, broker, restart or arbitrary-URL operation is available.
Legacy device-code helpers remain internal and are not exposed by the HTTP API.
User access tokens are encrypted per identity; merge has a separate administrator-only App token.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

REPOSITORY = "nageshmadaram/sterling"
AUTH_TOKEN: ContextVar[str] = ContextVar("github_delivery_token", default="")
STACK = Path(__file__).resolve().parents[3] / ".runtime/stack"
_LOCK = threading.RLock()
_REPO_LOCK = threading.RLock()
_RUNTIME_LOCK = threading.RLock()
_REPO_CACHE: dict = {}
_RUNTIME_CACHE: dict = {}
_SHA = re.compile(r"[a-f0-9]{40}\Z")


class Unavailable(RuntimeError):
    """A deliberately credential-free error safe for a client response."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _now():
    return datetime.now(timezone.utc).isoformat()


def _request(url, *, token="", form=None, json_body=None, method=None, timeout=5, limit=2_000_000):
    headers = {"Accept": "application/json", "User-Agent": "Sterling-Delivery-View"}
    if token:
        headers.update(Authorization="Bearer " + token,
                       **{"X-GitHub-Api-Version": "2022-11-28"})
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, headers=headers, data=data, method=method)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            raw = response.read(limit + 1)
        if len(raw) > limit:
            raise Unavailable("Response exceeded the supported size")
        return json.loads(raw)
    except (OSError, ValueError, urllib.error.HTTPError) as exc:
        raise Unavailable("GitHub could not be reached or access was refused") from None


def repo_get(path, token):
    if not path.startswith("/") or any(s in path for s in ("://", "..", "\\", "#")):
        raise Unavailable("Invalid upstream path")
    return _request("https://api.github.com/repos/" + REPOSITORY + path, token=token)


def _key(uid, suffix):
    return "github_delivery:" + hashlib.sha256(uid.encode()).hexdigest() + ":" + suffix


def _read(key):
    from app.services import db
    try:
        return db.get_config_strict(key, "")
    except Exception:
        raise Unavailable("Connection storage is unavailable") from None


def _write(key, value):
    from app.services import db
    try:
        db.set_config_strict(key, value)
    except Exception:
        raise Unavailable("Connection storage is unavailable") from None


def _seal(value):
    from app.core import security
    secret = os.environ.get("STERLING_SECRET_KEY", "")
    if len(secret) < 32 or secret in security.DEV_FALLBACK_VALUES:
        raise Unavailable("An operator must configure secure server storage before connecting GitHub")
    encrypted = security.encrypt(json.dumps(value))
    if not encrypted.startswith("fernet:"):
        raise Unavailable("Secure server encryption is unavailable")
    return encrypted


def _load(uid, suffix):
    raw = _read(_key(uid, suffix))
    if not raw:
        return {}
    from app.core import security
    try:
        if not raw.startswith("fernet:"):
            raise ValueError()
        value = json.loads(security.decrypt(raw))
        if not isinstance(value, dict):
            raise ValueError()
        return value
    except Exception:
        raise Unavailable("Reconnect GitHub; the saved authorization could not be read") from None


def _save(uid, suffix, value):
    _write(_key(uid, suffix), _seal(value))


def client_id(uid):
    return _read(_key(uid, "client_id")) or os.environ.get("STERLING_GITHUB_CLIENT_ID", "").strip() or _read("github_delivery_client_id")


def has_own_client_id(uid):
    return bool(_read(_key(uid, "client_id")))


def configure(uid, value):
    if not re.fullmatch(r"(?:Iv1\.|Iv23)[A-Za-z0-9]{6,100}", value):
        raise Unavailable("Enter the GitHub App client ID, not its numeric App ID or a secret")
    with _LOCK:
        if client_id(uid) != value:
            disconnect(uid)
        _write(_key(uid, "client_id"), value)


def token_for(uid):
    from app.services.github_user_oauth import token_for as own_token
    return own_token(uid)


def connection_status(uid):
    from app.services.github_user_oauth import status
    return status(uid)


def _legacy_token_for(uid):
    auth = _load(uid, "auth")
    if auth.get("expires_at") and time.time() >= auth["expires_at"]:
        return ""
    return str(auth.get("token") or "")


def _legacy_connection_status(uid):
    try:
        auth = _load(uid, "auth")
        configured = bool(client_id(uid))
        expired = bool(auth.get("expires_at") and time.time() >= auth["expires_at"])
        return {"connected": bool(auth.get("token")) and not expired,
                "configured": configured, "expires_at": auth.get("expires_at"),
                "needs_reconnect": expired, "repository": REPOSITORY, "error": None}
    except Unavailable as exc:
        return {"connected": False, "configured": False, "repository": REPOSITORY,
                "error": str(exc), "needs_reconnect": False, "expires_at": None}


def start(uid):
    with _LOCK:
        existing = _load(uid, "pending")
        if existing.get("expires_at", 0) > time.time():
            return _public_pending(existing)
        identifier = client_id(uid)
        if not identifier:
            raise Unavailable("One-time GitHub App setup is required before signing in")
        value = _request("https://github.com/login/device/code", form={"client_id": identifier})
        if (not isinstance(value, dict) or value.get("verification_uri") != "https://github.com/login/device"
                or not isinstance(value.get("device_code"), str)
                or not re.fullmatch(r"[A-Z0-9-]{6,16}", str(value.get("user_code", "")))):
            raise Unavailable("GitHub device sign-in is unavailable; check that Device Flow is enabled")
        try:
            lifetime = max(1, min(900, int(value["expires_in"])))
            interval = max(5, int(value.get("interval", 5)))
        except (KeyError, ValueError, TypeError):
            raise Unavailable("GitHub returned an invalid sign-in response") from None
        pending = {"client_id": identifier, "device_code": value["device_code"],
                   "user_code": value["user_code"], "expires_at": time.time() + lifetime,
                   "interval": interval, "next_poll": time.time() + interval}
        _save(uid, "pending", pending)
        return _public_pending(pending)


def _public_pending(pending):
    return {"state": "pending", "verification_uri": "https://github.com/login/device",
            "user_code": pending["user_code"], "expires_at": pending["expires_at"],
            "interval": pending["interval"]}


def poll(uid):
    with _LOCK:
        pending = _load(uid, "pending")
        if not pending or time.time() >= pending.get("expires_at", 0):
            _write(_key(uid, "pending"), "")
            return {"state": "expired"}
        if time.time() < pending["next_poll"]:
            return _public_pending(pending)
        value = _request("https://github.com/login/oauth/access_token", form={
            "client_id": pending["client_id"], "device_code": pending["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if not isinstance(value, dict):
            raise Unavailable("GitHub returned an invalid authorization response")
        error = value.get("error")
        if error in {"authorization_pending", "slow_down"}:
            if error == "slow_down":
                pending["interval"] += 5
            pending["next_poll"] = time.time() + pending["interval"]
            _save(uid, "pending", pending)
            return _public_pending(pending)
        token = value.get("access_token")
        if not isinstance(token, str) or not token or len(token) > 4096:
            _write(_key(uid, "pending"), "")
            return {"state": "denied" if error == "access_denied" else "expired"}
        try:
            repository = repo_get("/branches/main", token)
        except Unavailable:
            raise Unavailable("Install the GitHub App for Sterling and grant Contents read access, then reconnect") from None
        if not isinstance(repository, dict) or not _SHA.fullmatch(str((repository.get("commit") or {}).get("sha", ""))):
            raise Unavailable("Install the GitHub App for the Sterling repository, then reconnect")
        expires = value.get("expires_in")
        try:
            expires_at = time.time() + max(1, int(expires)) if expires is not None else None
        except (ValueError, TypeError):
            raise Unavailable("GitHub returned an invalid token lifetime") from None
        _save(uid, "auth", {"token": token, "expires_at": expires_at})
        _write(_key(uid, "pending"), "")
        _REPO_CACHE.pop(uid, None)
        return {"state": "connected"}


def disconnect(uid):
    with _LOCK:
        _write(_key(uid, "auth"), "")
        _write(_key(uid, "pending"), "")
        _REPO_CACHE.pop(uid, None)


def _checks(sha, token):
    if not _SHA.fullmatch(str(sha or "")):
        return None
    try:
        value = repo_get(f"/commits/{sha}/check-runs?per_page=100", token)
        runs = value["check_runs"]
        if not isinstance(runs, list) or value.get("total_count", len(runs)) > len(runs):
            return None
        seen, result = set(), []
        for check in runs:
            provider = str((check.get("app") or {}).get("slug") or "unknown")
            key = (str(check.get("name", "")), provider)
            if key in seen:
                continue
            seen.add(key)
            result.append({"name": key[0][:160], "provider": provider[:60],
                           "provider_id": (check.get("app") or {}).get("id"),
                           "status": check.get("status"), "conclusion": check.get("conclusion"),
                           "url": _external_url(check.get("details_url")), "execution": "unknown"})
            if key[0] == "Work record" and check.get("conclusion") == "failure":
                try:
                    annotations = repo_get(f'/check-runs/{int(check["id"])}/annotations', token)
                    if any("job was not started" in str(a.get("message", "")).lower() for a in annotations):
                        result[-1]["execution"] = "not_started"
                except (Unavailable, TypeError, ValueError):
                    pass
        # Some CI integrations (including Travis installations) publish commit
        # statuses instead of check runs. Preserve those real context names too.
        combined = repo_get(f"/commits/{sha}/status?per_page=100", token)
        statuses = combined["statuses"]
        if not isinstance(statuses, list) or combined.get("total_count", len(statuses)) > len(statuses):
            return None
        for item in statuses:
            state = item.get("state")
            if state not in {"pending", "success", "failure", "error"}:
                return None
            result.append({"name": str(item.get("context", ""))[:160],
                           "provider": str((item.get("creator") or {}).get("login") or "commit-status")[:60],
                           "status": "pending" if state == "pending" else "completed",
                           "conclusion": None if state == "pending" else "success" if state == "success" else "failure",
                           "url": _external_url(item.get("target_url")), "execution": "unknown"})
        return result
    except (Unavailable, KeyError, TypeError, AttributeError):
        return None


def _external_url(value):
    if not isinstance(value, str):
        return None
    try:
        p = urllib.parse.urlsplit(value)
        if p.scheme == "https" and p.hostname in {"github.com", "app.travis-ci.com"} and not p.username and not p.password and not p.port:
            return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))
    except ValueError:
        pass
    return None


def repository_snapshot(uid):
    token = token_for(uid)
    if not token:
        return None
    with _REPO_LOCK:
        previous = _REPO_CACHE.get(uid)
        fingerprint = hashlib.sha256(token.encode()).hexdigest()
        if previous and previous["credential"] == fingerprint and time.monotonic() - previous["at"] < 60:
            return previous["value"]
        from app.api.v1.endpoints import pull_request_report as report
        context = AUTH_TOKEN.set(token)
        try:
            inventory = report._collect()
            recent = repo_get("/pulls?state=closed&sort=updated&direction=desc&per_page=6", token)
            recent = [{"number": p["number"], "title": str(p["title"])[:300],
                       "head_sha": p["head"]["sha"], "merge_sha": p.get("merge_commit_sha"),
                       "merged_at": p.get("merged_at"), "state": "merged",
                       "url": f'https://github.com/{REPOSITORY}/pull/{int(p["number"])}'}
                      for p in recent if p.get("merged_at")]
            main = inventory["main_sha"]
            commits = list(dict.fromkeys([main] + [p["head_sha"] for p in inventory["pull_requests"][:4]]))
            checks = {sha: _checks(sha, token) for sha in commits}
            try:
                policy = repo_get("/branches/main/protection/required_status_checks", token)
                required = [str(c["context"])[:160] for c in policy["checks"]]
            except (Unavailable, KeyError, TypeError):
                required = None  # Missing permission is never 'no required checks'.
            try:
                from app.services.github_merge import last_decision
                decisions = {str(p["number"]): last_decision(uid, p["number"])
                             for p in inventory["pull_requests"] + recent}
            except Unavailable:
                decisions = None
            value = {"manual_decisions": decisions, "inventory": inventory, "recent": recent, "checks": checks,
                     "required_checks": required, "policy_scope": "branch protection; additional rulesets may apply",
                     "fetched_at": _now(), "stale": False}
            if len(_REPO_CACHE) >= 64:
                _REPO_CACHE.pop(next(iter(_REPO_CACHE)))
            _REPO_CACHE[uid] = {"at": time.monotonic(), "value": value, "credential": fingerprint}
            return value
        except Exception:
            if previous and previous["credential"] == fingerprint:
                return {**previous["value"], "stale": True}
            raise Unavailable("GitHub data is unavailable; check the App installation and read permissions") from None
        finally:
            AUTH_TOKEN.reset(context)


def _probe(origin):
    try:
        value = _request(origin + "/sterling-build.json", timeout=2, limit=64_000)
        sha = value.get("sha")
        return sha if _SHA.fullmatch(str(sha or "")) else None
    except (Unavailable, AttributeError):
        return None


def runtime_snapshot():
    """Fresh static probes, not guessed deployment from a GitHub merge."""
    with _RUNTIME_LOCK:
        if _RUNTIME_CACHE and time.monotonic() - _RUNTIME_CACHE["at"] < 10:
            return _RUNTIME_CACHE["value"]
        try:
            file = STACK / "status.json"
            state = json.loads(file.read_text())
            fresh = 0 <= time.time() - file.stat().st_mtime < 90
            if not isinstance(state, dict):
                raise ValueError()
        except (OSError, ValueError, TypeError):
            state, fresh = {}, False
        urls = state.get("urls")
        public = urls.get("cloudflare", "") if isinstance(urls, dict) else ""
        if not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", str(public)):
            public = ""
        origins = {"local": "http://127.0.0.1:5180", "dev": "http://127.0.0.1:5174", "cloudflare": public}
        with ThreadPoolExecutor(max_workers=3) as pool:
            observed = dict(zip(origins, pool.map(lambda url: _probe(url) if url else None, origins.values())))
        from app.core.runtime_identity import running_sha
        backend_sha = running_sha()
        proof = None
        try:
            manifest_file = STACK / "published.json"
            if not manifest_file.is_symlink():
                manifest = json.loads(manifest_file.read_text())
                candidate = manifest.get("compatibility_proof")
                if (isinstance(candidate, dict) and candidate.get("status") == "verified"
                        and candidate.get("method") in {"git_ancestry", "immutable_source"}
                        and candidate.get("frontend_sha") == manifest.get("sha") == observed.get("local")
                        and candidate.get("backend_sha") == backend_sha and backend_sha
                        and isinstance(candidate.get("verified_at_ms"), int)
                        and 0 < candidate["verified_at_ms"] <= time.time() * 1000
                        and re.fullmatch(r"[a-f0-9]{64}", str(candidate.get("publisher_source_sha256", "")))):
                    proof = {key: candidate[key] for key in (
                        "status", "method", "frontend_sha", "backend_sha", "verified_at_ms")}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        target = state.get("release_target_commit")
        target = target if _SHA.fullmatch(str(target or "")) else None
        build_ready = False
        if target:
            try:
                release = STACK / "releases" / target
                if not release.is_symlink():
                    meta = json.loads((release / "sterling-build.json").read_text())
                    build_ready = meta.get("sha") == target and (release / "index.html").is_file()
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        blockers = {"DISK_RESERVE_BELOW_2_GIB": "Disk reserve below 2 GiB",
                    "BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND": "Backend source compatibility needs verification",
                    "BACKEND_COMPATIBILITY_UNVERIFIED_CHECK_BACKEND": "Backend compatibility is unknown",
                    "FRONTEND_BUILD_FAILED_CHECK_RELEASE_BUILD_LOG": "Frontend build failed"}
        raw_reason = state.get("release_failure_reason")
        raw_reason = raw_reason if isinstance(raw_reason, str) else ""
        value = {"observed_at": _now(), "supervisor_fresh": fresh,
                 "target_sha": target, "build_ready": build_ready if fresh else None,
                 "update_pending": bool(state.get("release_update_pending")) if fresh else None,
                 "blocker": (blockers.get(raw_reason, "Publisher reported an error") if raw_reason else None) if fresh else None,
                 "backend_sha": backend_sha, "compatibility_proof": proof,
                 "dev_mode": state.get("dev_mode") if fresh else None,
                 "sites": [{"id": key, "url": url or None, "sha": observed[key],
                            "verified": bool(observed[key])} for key, url in origins.items()]}
        _RUNTIME_CACHE.update(at=time.monotonic(), value=value)
        return value


def repo_merge(number, token, payload):
    """The sole repository write: a head-pinned standard PR merge, never a bypass."""
    if type(number) is not int or number < 1 or not _SHA.fullmatch(str(payload.get("sha", ""))):
        raise Unavailable("Invalid merge identity")
    if set(payload) != {"sha", "merge_method", "commit_title", "commit_message"} or payload["merge_method"] != "squash":
        raise Unavailable("Unsupported merge operation")
    return _request(f"https://api.github.com/repos/{REPOSITORY}/pulls/{number}/merge",
                    token=token, json_body=payload, method="PUT", timeout=15)
