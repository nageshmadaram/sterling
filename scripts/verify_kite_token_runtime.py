#!/usr/bin/env python3
"""Read-only KITE token-release receipt. Never requests MFA or a real token.

Run only after an independently authorized broker-safe backend deployment.
No live order entry, no credential handling, no blind restart.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

_SHA = re.compile(r"^[0-9a-f]{40}$")
_OPENAPI = {
    "/api/v1/kite/accounts/{account_id}/session-token-mfa": "get",
    "/api/v1/kite/accounts/{account_id}/session-token-mfa/enroll": "post",
    "/api/v1/kite/accounts/{account_id}/session-token-mfa/confirm": "post",
    "/api/v1/kite/accounts/{account_id}/session-token/challenge": "post",
    "/api/v1/kite/accounts/{account_id}/session-token/reveal": "post",
}


def require(condition: bool, failure: str) -> None:
    if not condition:
        raise SystemExit("STOP: " + failure)


def get_json(url: str) -> dict:
    try:
        from release_probe import probe_headers  # invoked as scripts/*.py
    except ModuleNotFoundError:
        from scripts.release_probe import probe_headers  # imported as module in tests
    request = urllib.request.Request(url, headers={"User-Agent": "Sterling-Kite-ReadOnly-Release-Probe/1",
                                                    "Cache-Control": "no-store", **probe_headers(url)})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=8) as resp:
        require(resp.status == 200, "unverified response for " + urlsplit(url).path)
        body = resp.read(1_000_001)
        require(len(body) <= 1_000_000, "oversize release response")
        value = json.loads(body)
        require(isinstance(value, dict), "malformed release response")
        return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify release SHAs without accessing any broker credentials.")
    parser.add_argument("--backend-sha", required=True, help="operator-reviewed running backend SHA")
    parser.add_argument("--frontend-sha", required=True, help="operator-reviewed published frontend SHA")
    args = parser.parse_args()
    for label, value in [("backend", args.backend_sha), ("frontend", args.frontend_sha)]:
        require(bool(_SHA.fullmatch(value)), f"{label} must be an exact 40-character commit SHA")

    backend = get_json("http://127.0.0.1:8000/api/v1/health/live")
    require(backend.get("backend_sha") == args.backend_sha, "running backend SHA is not the reviewed release")
    print("BACKEND_SHA_OK", args.backend_sha)

    spec = get_json("http://127.0.0.1:8000/openapi.json")
    paths = spec.get("paths") or {}
    for path, method in _OPENAPI.items():
        require(isinstance(paths.get(path), dict) and method in paths[path],
                f"missing authenticated token endpoint shape: {method.upper()} {path}")
    print("BACKEND_TOKEN_ROUTES_PRESENT", len(_OPENAPI))

    def verify_ui(url: str, label: str) -> None:
        status = get_json(url + "/__sterling_web_health")
        require(status.get("service") == "sterling-web" and status.get("ready") is True
                and status.get("release_commit") == args.frontend_sha,
                f"{label} frontend health release does not match reviewed SHA")
        build = get_json(url + "/sterling-build.json")
        require(build.get("sha") == args.frontend_sha,
                f"{label} frontend manifest does not match reviewed SHA")
        print(label + "_FRONTEND_SHA_OK", args.frontend_sha)

    verify_ui("http://127.0.0.1:5180", "LOCAL")

    # The host's supervisor is the only source for an ephemeral quick tunnel.
    try:
        raw = subprocess.check_output(["./sterling.sh", "urls"], timeout=15, text=True)
        urls = json.loads(raw)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as exc:
        raise SystemExit("STOP: supervisor could not supply current Cloudflare URL") from None
    cloudflare = str(urls.get("cloudflare") or "").rstrip("/")
    parsed = urlsplit(cloudflare)
    require(parsed.scheme == "https" and bool(parsed.hostname) and
            parsed.hostname.endswith(".trycloudflare.com") and not parsed.username and not parsed.password
            and not parsed.port and not parsed.query and not parsed.fragment and parsed.path in ("", "/"),
            "current Cloudflare quick-tunnel URL unavailable or unexpected")
    verify_ui(cloudflare, "CLOUDFLARE")

    print("READ_ONLY_RELEASE_RECEIPT_PASSED")
    print("BROKER_FLATNESS_NOT_VERIFIED")
    print("MFA_TOKEN_COPY_AND_MOBILE_BEHAVIOR_NOT_VERIFIED")
    print("LIVE_TRADING_NOT_AUTHORIZED")


if __name__ == "__main__":
    main()
