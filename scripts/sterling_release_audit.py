#!/usr/bin/env python3
"""Read-only Sterling runtime parity audit; never grants live trading authority.

Checks the exact Git commit, the running backend boot SHA, and the gateway's
published frontend SHA. Optional doctor check is informational and cannot
release a kill switch or certify a deployment. No Git fetch, broker writes,
mode changes, or credential-bearing data are performed or reported.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SHA = re.compile(r"^[a-f0-9]{40,64}$")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def git_sha(ref: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", ref],
                                capture_output=True, text=True, timeout=5, check=False)
        value = result.stdout.strip().lower()
        return value if result.returncode == 0 and SHA.fullmatch(value) else None
    except (OSError, subprocess.SubprocessError):
        return None


def probe(url: str, field: str) -> tuple[str, str | None]:
    """Return status and exact release SHA without echoing remote content."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Sterling-Release-Audit/1"})
        with OPENER.open(req, timeout=5) as response:
            if response.status != 200:
                return "HTTP_ERROR", None
            payload: Any = json.loads(response.read(65536))
        value = payload.get(field) if isinstance(payload, dict) else None
        if not isinstance(value, str) or not SHA.fullmatch(value):
            return "INVALID_RELEASE_ID", None
        return "READ", value
    except (OSError, ValueError, TypeError, urllib.error.URLError):
        return "UNAVAILABLE", None


def doctor_status() -> str:
    tool = ROOT / "scripts/sterlingctl"
    if not tool.is_file():
        return "UNAVAILABLE"
    try:
        result = subprocess.run([str(tool), "doctor"], cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=120, check=False)
        return "PASS" if result.returncode == 0 else ("BLOCKED" if result.returncode == 1 else "UNKNOWN")
    except (OSError, subprocess.SubprocessError):
        return "UNKNOWN"


def audit(expected_ref: str, *, doctor: bool = False,
          backend_url: str = "http://127.0.0.1:8000/api/v1/health/live",
          ui_url: str = "http://127.0.0.1:5180/sterling-build.json") -> dict[str, Any]:
    expected = git_sha(expected_ref)
    checkout = git_sha("HEAD")
    backend_result, backend = probe(backend_url, "backend_sha")
    frontend_result, frontend = probe(ui_url, "sha")
    checks = {
        "checkout": "PASS" if expected and checkout == expected else "BLOCKED",
        "backend": "PASS" if expected and backend == expected else backend_result if backend_result != "READ" else "MISMATCH",
        "frontend": "PASS" if expected and frontend == expected else frontend_result if frontend_result != "READ" else "MISMATCH",
        "doctor": doctor_status() if doctor else "NOT_RUN",
        "ci": "UNVERIFIED",
        "alert_delivery": "UNVERIFIED",
        "backup_restore": "UNVERIFIED",
        "failure_drills": "UNVERIFIED",
        "broker_flatness": "UNVERIFIED",
        "live_acceptance": "UNVERIFIED",
    }
    parity = all(checks[key] == "PASS" for key in ("checkout", "backend", "frontend"))
    return {
        "expected_ref": expected_ref,
        "expected_sha": expected,
        "checkout_sha": checkout,
        "backend_sha": backend,
        "frontend_sha": frontend,
        "runtime_parity": "PASS" if parity else "BLOCKED",
        "checks": checks,
        "live_trading_authority": "NOT_AUTHORIZED",
        "release_certification": "NOT_ESTABLISHED",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-ref", default="origin/main")
    parser.add_argument("--doctor", action="store_true", help="also invoke read-only sterlingctl doctor")
    args = parser.parse_args(argv)
    result = audit(args.expected_ref, doctor=args.doctor)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0 if result["runtime_parity"] == "PASS" and (
        not args.doctor or result["checks"]["doctor"] == "PASS") else 1


if __name__ == "__main__":
    sys.exit(main())
