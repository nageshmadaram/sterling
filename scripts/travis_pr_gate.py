#!/usr/bin/env python3
"""Fail-closed committed work-record gate for Travis CI.

Travis validates the checkout of a PR's synthetic merge commit. Validate the
actual PR head commit's release metadata, not that synthetic merge message.
The pending work record is read from the tested merged source tree. No GitHub
credentials, broker access, production secrets, or network requests are used.

This does not validate the GitHub PR *description*, which needs a separately
authorized GitHub Actions run or independent review. It is not a status spoof.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys

from check_work_record import PENDING_PATH, validate, values, PENDING_ID

ROOT = Path(__file__).resolve().parents[1]
SHA = re.compile(r"[0-9a-f]{40}\Z")
PR_NUMBER = re.compile(r"[1-9][0-9]*\Z")


class GateError(RuntimeError):
    """A CI identity, repository, or record requirement is not established."""


def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(ROOT), *args],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise GateError("Required Git object is unavailable: " + " ".join(args[:2])) from exc


def reviewed_head(env: dict[str, str]) -> str:
    checked_out = git("rev-parse", "--verify", "HEAD").strip()
    if not SHA.fullmatch(checked_out):
        raise GateError("Invalid checked-out commit identity")
    pull_request = env.get("TRAVIS_PULL_REQUEST", "false")
    if pull_request == "false":
        # On main, a normal GitHub merge commit carries a generic message.
        # Validate the actual merged second-parent commit instead.
        parents = git("rev-list", "--parents", "-n", "1", "HEAD").strip().split()
        if not parents or parents[0] != checked_out or len(parents) not in (1, 2, 3):
            raise GateError('Unexpected mainline commit ancestry')
        return parents[2] if len(parents) == 3 else checked_out
    if not PR_NUMBER.fullmatch(pull_request):
        raise GateError("Travis pull-request number is missing or invalid")
    candidate = env.get("TRAVIS_PULL_REQUEST_SHA", "").strip()
    if not SHA.fullmatch(candidate):
        raise GateError("Travis PR head SHA is unavailable; refusing to validate a synthetic merge message")
    parents = git("rev-list", "--parents", "-n", "1", "HEAD").strip().split()
    if len(parents) != 3 or parents[0] != checked_out or parents[2] != candidate:
        raise GateError("Travis PR checkout is not the expected base + exact head merge")
    return candidate


def run(env: dict[str, str]) -> int:
    candidate = reviewed_head(env)
    message = git("show", "-s", "--format=%B", candidate)
    pending = any(PENDING_ID.fullmatch(value) for value in values(message, "Todo ID"))
    document = git("show", f"HEAD:{PENDING_PATH}") if pending else None
    errors = validate(message, document)
    if errors:
        for error in errors:
            print("FAIL: " + error, file=sys.stderr)
        return 1
    print("PASS: committed work-record fields validated against head " + candidate[:12])
    print("INFO: PR description still requires independent review; Travis does not claim it was checked.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run(dict(os.environ)))
    except GateError as error:
        print("BLOCKED: " + str(error), file=sys.stderr)
        raise SystemExit(1)
