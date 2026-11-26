#!/usr/bin/env python3
"""READ-ONLY Sterling personal-GitHub-OAuth rollout preflight.

Must run from the existing Sterling checkout. Does not connect to GitHub,
print/read token values into logs, modify environment files, restart services,
merge PRs, publish a build or change broker state.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

SHA = re.compile(r"[0-9a-f]{40}\Z")
CLIENT = re.compile(r"(?:Iv1\.|Iv23)[A-Za-z0-9]{6,100}\Z")
FALLBACK = {"sterling-dev-insecure-key", "sterling-dev-jwt-secret-key",
            "dev-secret", "secret", "change-me"}
CANONICAL_CALLBACK = "https://www.sterlinghq.me/api/v1/ops/github-connection/callback"
EXPECTED_RUNTIME_FILES = {
    "backend/app/api/v1/endpoints/pull_request_report.py",
    "backend/app/core/feature_access.py",
    "backend/app/services/github_delivery.py",
    "backend/app/services/github_user_oauth.py",
}
EXPECTED_TEST_FILES = {
    "backend/tests/test_configuration_policy.py",
    "backend/tests/test_github_app_connection.py",
    "backend/tests/test_github_release_control.py",
    "backend/tests/test_github_user_oauth.py",
    "backend/tests/test_pull_request_report.py",
    "backend/tests/test_release_tracker_index.py",
}


def backend_delta_allowed(changed: set[str]) -> bool:
    """Exact known source + regression-test inventory; no runtime allowances."""
    return changed == EXPECTED_RUNTIME_FILES | EXPECTED_TEST_FILES


def cmd(*args: str) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=25).strip()


def parse_env(path: Path) -> tuple[dict[str, str], bool, bool]:
    if not path.is_file() or path.is_symlink():
        return {}, False, False
    mode = stat.S_IMODE(path.stat().st_mode)
    safe = (mode & 0o077) == 0
    result: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,90}", key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        result[key] = value
    return result, True, safe


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not SHA.fullmatch(argv[1]):
        print("USAGE: python3 scripts/check_github_oauth_rollout.py <exact 40-character SHA>")
        return 2
    sha = argv[1]
    try:
        root = Path(cmd("git", "rev-parse", "--show-toplevel"))
        cmd("git", "-C", str(root), "cat-file", "-e", sha + "^{commit}")
        actual = cmd("git", "-C", str(root), "show", sha +
            ":backend/app/services/github_user_oauth.py")
    except (subprocess.SubprocessError, OSError):
        print("BLOCKED: exact candidate source is not available locally")
        return 2
    checks: dict[str, bool] = {}
    notes: list[str] = []

    checks["exact_https_oauth_callback_in_source"] = (
        'CALLBACK = "' + CANONICAL_CALLBACK + '"' in actual
    )
    checks["working_disk_reserve_at_least_2GiB"] = (
        shutil.disk_usage(root).free >= 2 * (1024 ** 3)
    )
    checks["backend_service_active"] = False
    checks["backend_process_identified"] = False
    checks["backend_running_commit_known"] = False
    checks["change_scope_limited_to_github_auth"] = False
    status: dict = {}
    try:
        checks["backend_service_active"] = (
            cmd("systemctl", "--user", "is-active", "sterling-backend.service") == "active"
        )
        checks["backend_process_identified"] = int(cmd(
            "systemctl", "--user", "show", "sterling-backend.service",
            "-p", "MainPID", "--value")) > 1
        status = json.loads(cmd(str(root / "sterling.sh"), "status"))
        backend = status.get("backend_runtime_sha")
        checks["backend_running_commit_known"] = (
            isinstance(backend, str) and bool(SHA.fullmatch(backend))
            and status.get("backend_ready") is True
            and status.get("backend_process_verified") is True
        )
        if checks["backend_running_commit_known"]:
            changed = set(filter(None, cmd("git", "-C", str(root), "diff",
                "--name-only", backend, sha, "--", "backend/").splitlines()))
            checks["change_scope_limited_to_github_auth"] = backend_delta_allowed(changed)
            if not checks["change_scope_limited_to_github_auth"]:
                unexpected = sorted(changed - (EXPECTED_RUNTIME_FILES | EXPECTED_TEST_FILES))
                missing = sorted((EXPECTED_RUNTIME_FILES | EXPECTED_TEST_FILES) - changed)
                notes.append("Backend diff does not match the reviewed OAuth inventory")
                if unexpected:
                    notes.append("Unexpected backend paths: " + ", ".join(unexpected))
                if missing:
                    notes.append("Missing expected backend paths: " + ", ".join(missing))
        else:
            notes.append("Backend health identity is unknown: no deployment allowed")
    except (ValueError, TypeError, subprocess.SubprocessError, OSError):
        notes.append("Backend or host-status evidence could not be read")
    # Do not print environment or secret values; this only checks candidate
    # protected configuration sources and cannot prove live process reload.
    backend_env, backend_exists, backend_safe = parse_env(root / "backend" / ".env")
    systemd_env, systemd_exists, systemd_safe = parse_env(
        Path.home() / ".config" / "sterling" / "sterling.env")
    candidate = {**backend_env, **systemd_env}
    checks["backend_config_file_found"] = backend_exists or systemd_exists
    checks["oauth_config_file_permissions_protected"] = (
        (not backend_exists or backend_safe) and
        (not systemd_exists or systemd_safe)
    )
    client = candidate.get("STERLING_GITHUB_CLIENT_ID", "")
    secret = candidate.get("STERLING_GITHUB_CLIENT_SECRET", "")
    key = candidate.get("STERLING_SECRET_KEY", "")
    checks["github_app_client_id_present_and_well_formed"] = bool(CLIENT.fullmatch(client))
    checks["github_app_client_secret_present"] = 24 <= len(secret) <= 512
    checks["encrypted_storage_key_present_and_strong"] = (
        len(key) >= 32 and key not in FALLBACK
    )

    print("STERLING_GITHUB_OAUTH_PREFLIGHT")
    for name, passed in checks.items():
        print(("PASS " if passed else "BLOCKED ") + name)
    if status:
        for name in ("backend_runtime_sha", "release_commit", "cloudflare_release_commit"):
            value = status.get(name)
            if isinstance(value, str) and SHA.fullmatch(value):
                print(name + ": " + value)
    for note in notes:
        print("NOTE: " + note)
    print("NOT TESTED: GitHub App installation, actual user OAuth, repository permission,")
    print("  database backup + isolated restore, fresh broker inventory, SAFE_MODE / HALT,")
    print("  uninterrupted protective monitoring, rollback or public backend promotion.")
    print("NO SECRETS PRINTED; NO HOST MUTATIONS")
    if all(checks.values()):
        print("CONFIGURATION_PREFLIGHT_PASS — not authorization to restart or deploy")
        return 0
    print("CONFIGURATION_PREFLIGHT_BLOCKED — leave production unchanged")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
