"""Per-user GitHub App web authorization; no browser tokens or shared reader credentials.

A separately registered GitHub App is configured ONCE on the operator host via
STERLING_GITHUB_CLIENT_ID and STERLING_GITHUB_CLIENT_SECRET. An authorized Sterling
user starts a short-lived state + PKCE flow and completes it with a top-level
GitHub redirect. The callback uses an HttpOnly same-browser cookie, not a JWT
or an arbitrary user ID supplied by the redirect. Per-user tokens are encrypted.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from urllib.parse import urlencode

from app.services import github_delivery as delivery

CALLBACK = "https://www.sterlinghq.me/api/v1/ops/github-connection/callback"
COOKIE = "sterling_github_oauth"
LIFETIME_SECONDS = 600
_LOCK = threading.RLock()
_STATE_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{5,256}$")
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,4096}$")
_LOGIN_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")


def _credentials() -> tuple[str, str]:
    client_id = os.environ.get("STERLING_GITHUB_CLIENT_ID", "").strip()
    client_secret = os.environ.get("STERLING_GITHUB_CLIENT_SECRET", "").strip()
    if not re.fullmatch(r"(?:Iv1\.|Iv23)[A-Za-z0-9]{6,100}", client_id) or not 24 <= len(client_secret) <= 512:
        raise delivery.Unavailable("GitHub authorization is not configured on this Sterling server")
    return client_id, client_secret


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _pending_key(state: str) -> str:
    return "github_oauth_pending:" + _sha(state)


def _read_pending(state: str) -> dict:
    if not _STATE_RE.fullmatch(state):
        return {}
    raw = delivery._read(_pending_key(state))
    if not raw:
        return {}
    from app.core.security import decrypt
    try:
        if not raw.startswith("fernet:"):
            raise ValueError()
        import json
        parsed = json.loads(decrypt(raw))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        raise delivery.Unavailable("GitHub authorization state is invalid") from None


def _clear_pending(state: str, uid: str) -> None:
    delivery._write(_pending_key(state), "")
    delivery._write(delivery._key(uid, "oauth_pending"), "")


def start(uid: str) -> tuple[str, str]:
    """Return an allowlisted GitHub URL and a same-browser callback-only nonce."""
    client_id, _ = _credentials()
    with _LOCK:
        old = delivery._load(uid, "oauth_pending")
        if isinstance(old.get("state"), str) and _STATE_RE.fullmatch(old["state"]):
            delivery._write(_pending_key(old["state"]), "")
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        now = time.time()
        record = {"uid": uid, "state": state, "nonce_hash": _sha(nonce),
                  "verifier": verifier, "expires_at": now + LIFETIME_SECONDS,
                  "client_id": client_id}
        delivery._write(_pending_key(state), delivery._seal(record))
        delivery._save(uid, "oauth_pending", {"state": state, "expires_at": record["expires_at"]})
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    query = urlencode({"client_id": client_id, "redirect_uri": CALLBACK,
                       "state": state, "code_challenge": challenge,
                       "code_challenge_method": "S256", "scope": "offline_access"})
    return "https://github.com/login/oauth/authorize?" + query, nonce


def _take(state: str, nonce: str, require_access) -> dict:
    if not _STATE_RE.fullmatch(state or "") or not _STATE_RE.fullmatch(nonce or ""):
        raise delivery.Unavailable("GitHub authorization expired. Connect again.")
    with _LOCK:
        value = _read_pending(state)
        uid = value.get("uid")
        expires = value.get("expires_at")
        if (not isinstance(uid, str) or not uid or not isinstance(expires, (float, int))
                or expires <= time.time() or value.get("state") != state
                or not isinstance(value.get("nonce_hash"), str)
                or not hmac.compare_digest(value["nonce_hash"], _sha(nonce))):
            raise delivery.Unavailable("GitHub authorization expired. Connect again.")
        user_pending = delivery._load(uid, "oauth_pending")
        if user_pending.get("state") != state:
            raise delivery.Unavailable("GitHub authorization was replaced. Connect again.")
        # Re-check current Sterling role/section grants; the initial POST is
        # not authorization to connect after the user was deactivated.
        require_access(uid)
        # One-time consumption happens before external requests. A duplicate
        # callback cannot reuse the code or silently rebind another account.
        _clear_pending(state, uid)
        return value


def _valid_token(value: object) -> bool:
    return isinstance(value, str) and bool(_TOKEN_RE.fullmatch(value))


def _expiry(value: object) -> float | None:
    if value is None:
        return None
    if type(value) not in (int, float) or not 0 < value <= 365 * 24 * 3600:
        raise delivery.Unavailable("GitHub supplied an invalid token lifetime")
    return time.time() + value


def _grant(data: dict) -> dict:
    token = data.get("access_token")
    if not _valid_token(token) or not isinstance(data.get("token_type"), str) or data["token_type"].lower() != "bearer":
        raise delivery.Unavailable("GitHub did not return a valid authorization")
    refresh = data.get("refresh_token")
    if refresh is not None and not _valid_token(refresh):
        raise delivery.Unavailable("GitHub returned an invalid refresh token")
    expires_at = _expiry(data.get("expires_in"))
    refresh_expires_at = _expiry(data.get("refresh_token_expires_in"))
    if expires_at is not None and not refresh:
        raise delivery.Unavailable("GitHub authorization did not include a refresh token")
    return {"token": token, "expires_at": expires_at,
            "refresh_token": refresh or "", "refresh_expires_at": refresh_expires_at}


def complete(state: str, code: str, nonce: str, require_access) -> dict:
    """Consume state, exchange code and verify PRIVATE repository access."""
    if not _CODE_RE.fullmatch(code or ""):
        raise delivery.Unavailable("GitHub returned an invalid authorization code")
    pending = _take(state, nonce, require_access)
    uid = pending["uid"]
    client_id, secret = _credentials()
    if pending.get("client_id") != client_id:
        raise delivery.Unavailable("The GitHub App configuration changed; connect again")
    payload = delivery._request("https://github.com/login/oauth/access_token",
        form={"client_id": client_id, "client_secret": secret, "code": code,
              "redirect_uri": CALLBACK, "code_verifier": pending["verifier"]},
        method="POST", timeout=8, limit=16_384)
    if not isinstance(payload, dict):
        raise delivery.Unavailable("GitHub authorization response was invalid")
    grant = _grant(payload)
    token = grant["token"]
    account = delivery._request("https://api.github.com/user", token=token, timeout=6, limit=32_768)
    if (not isinstance(account, dict) or not _LOGIN_RE.fullmatch(str(account.get("login") or ""))
            or type(account.get("id")) is not int or account["id"] < 1):
        raise delivery.Unavailable("Could not verify the authorized GitHub account")
    # No shared installation-token fallback: BOTH this GitHub identity AND the
    # registered App must have access to the requested private repository.
    main = delivery.repo_get("/branches/main", token)
    if not isinstance(main, dict) or not re.fullmatch(r"[a-f0-9]{40}",
            str((main.get("commit") or {}).get("sha") or "")):
        raise delivery.Unavailable("The GitHub account cannot access the Sterling repository")
    pulls = delivery.repo_get("/pulls?state=open&per_page=1", token)
    if not isinstance(pulls, list):
        raise delivery.Unavailable("GitHub pull-request read access is required")
    # Permission may be revoked while the provider request is in progress.
    require_access(uid)
    grant.update(login=account["login"], github_user_id=account["id"])
    with _LOCK:
        # Retire legacy device tokens for this identity on the first new grant.
        delivery._write(delivery._key(uid, "auth"), "")
        delivery._save(uid, "oauth_auth", grant)
        delivery._REPO_CACHE.pop(uid, None)
    return {"connected": True, "login": account["login"]}


def token_for(uid: str) -> str:
    """Return a user's own token or fail closed. Refresh in place as needed."""
    client_id, secret = _credentials()
    with _LOCK:
        auth = delivery._load(uid, "oauth_auth")
        token = auth.get("token")
        if not _valid_token(token):
            return ""
        expires_at = auth.get("expires_at")
        if expires_at is None:
            return token
        if type(expires_at) not in (float, int):
            raise delivery.Unavailable("Reconnect GitHub to renew authorization")
        if expires_at > time.time() + 90:
            return token
        refresh = auth.get("refresh_token")
        refresh_exp = auth.get("refresh_expires_at")
        if (not _valid_token(refresh) or (refresh_exp is not None and
                (type(refresh_exp) not in (int, float) or refresh_exp <= time.time()))):
            raise delivery.Unavailable("GitHub authorization expired. Reconnect GitHub.")
        payload = delivery._request("https://github.com/login/oauth/access_token",
            form={"client_id": client_id, "client_secret": secret,
                  "grant_type": "refresh_token", "refresh_token": refresh},
            method="POST", timeout=8, limit=16_384)
        if not isinstance(payload, dict):
            raise delivery.Unavailable("Could not renew GitHub authorization")
        fresh = _grant(payload)
        fresh.update(login=auth.get("login"), github_user_id=auth.get("github_user_id"))
        delivery._save(uid, "oauth_auth", fresh)
        delivery._REPO_CACHE.pop(uid, None)
        return fresh["token"]


def status(uid: str) -> dict:
    try:
        _credentials()
    except delivery.Unavailable:
        return {"connected": False, "configured": False, "can_connect": False,
                "needs_reconnect": False, "login": None, "error": "GitHub sign-in is not configured on this server"}
    try:
        auth = delivery._load(uid, "oauth_auth")
        if not auth.get("token"):
            return {"connected": False, "configured": True, "can_connect": True,
                    "needs_reconnect": False, "login": None, "error": None}
        connected = bool(token_for(uid))
        return {"connected": connected, "configured": True, "can_connect": True,
                "needs_reconnect": not connected,
                "login": auth.get("login") if connected else None, "error": None}
    except delivery.Unavailable as exc:
        return {"connected": False, "configured": True, "can_connect": True,
                "needs_reconnect": True, "login": None, "error": str(exc)}


def disconnect(uid: str) -> dict:
    """Forget this account's GitHub credentials, never another user's token."""
    with _LOCK:
        # Disconnect invalidates both current and retired credential formats.
        delivery._write(delivery._key(uid, "oauth_auth"), "")
        delivery._write(delivery._key(uid, "auth"), "")
        pending = delivery._load(uid, "oauth_pending")
        if isinstance(pending.get("state"), str) and _STATE_RE.fullmatch(pending["state"]):
            delivery._write(_pending_key(pending["state"]), "")
        delivery._write(delivery._key(uid, "oauth_pending"), "")
        delivery._REPO_CACHE.pop(uid, None)
    return {"connected": False}
