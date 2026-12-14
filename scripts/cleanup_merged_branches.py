#!/usr/bin/env python3
"""Post-publication branch cleanup; no build, backup, or trading changes."""
from __future__ import annotations

import os
import fcntl
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.sterling_release import approved_origin, checked_public, status, verified_local

SHA = re.compile(r"[a-f0-9]{40}")
CANONICAL = {"main", "dev"}
# These are deliberate non-feature retention/release refs, not development
# branches. Tags are never enumerated or touched.
RETAINED_PREFIXES = ("release/", "recovery/", "archive/", "backup/", "preserve/")
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}


def git(*args, timeout=45, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], text=True,
                          capture_output=True, timeout=timeout, check=check, env=ENV)


def candidate(name):
    return name not in CANONICAL and not name.startswith(RETAINED_PREFIXES)


def ancestor(older, newer):
    if not SHA.fullmatch(older) or not SHA.fullmatch(newer):
        return False
    return git("merge-base", "--is-ancestor", older, newer, check=False, timeout=15).returncode == 0


def remote_heads():
    result = {}
    for line in git("ls-remote", "--heads", "origin").stdout.splitlines():
        sha, ref = line.split("\t", 1)
        if ref.startswith("refs/heads/") and SHA.fullmatch(sha):
            result[ref[len("refs/heads/"):]] = sha
    return result


def checked_out():
    return {line[len("branch refs/heads/"):] for line in
            git("worktree", "list", "--porcelain").stdout.splitlines()
            if line.startswith("branch refs/heads/")}


def local_heads():
    result = {}
    for line in git("for-each-ref", "--format=%(objectname)%09%(refname:strip=2)", "refs/heads").stdout.splitlines():
        sha, name = line.split("\t", 1)
        if SHA.fullmatch(sha):
            result[name] = sha
    return result


def main(target):
    if not SHA.fullmatch(target):
        raise ValueError("Invalid deployed target")
    remote = remote_heads()
    main_sha, dev_sha = remote.get("main", ""), remote.get("dev", "")
    # Only canonical published main and synchronized dev may authorize cleanup.
    # If the remote advanced during deployment, retry on the next routine poll.
    if main_sha != target or dev_sha != target:
        print("Branch cleanup deferred: remote main/dev do not both match the deployed target")
        return 0

    active = checked_out()
    local = local_heads()
    remote_candidates = {
        name: sha for name, sha in remote.items()
        if candidate(name) and name not in active and ancestor(sha, target)
        and (name not in local or ancestor(local[name], target))
    }
    local_candidates = {
        name: sha for name, sha in local.items()
        if candidate(name) and name not in active and ancestor(sha, target)
        and (name not in remote or name in remote_candidates)
    }
    if not remote_candidates and not local_candidates:
        return 0

    # A Git merge or an old checkpoint is not evidence of production publication.
    # Reuse the existing signed/local probe implementation, with no new test
    # suite, certification, backup, or service restart.
    current = status()
    if (current.get("release_ref") != "origin/main"
            or current.get("release_auto_fetch") is not True
            or current.get("release_commit") != target
            or not verified_local(target)
            or not checked_public(target, approved_origin(current))):
        print("Branch cleanup deferred: exact local/public deployment is not verified")
        return 0

    failures = False
    if remote_candidates:
        # The expected-head lease prevents deleting a branch that advanced since
        # the snapshot. Never force-update canonical branches or delete tags.
        leases = [f"--force-with-lease=refs/heads/{name}:{sha}"
                  for name, sha in remote_candidates.items()]
        deletions = [f":refs/heads/{name}" for name in remote_candidates]
        result = git("push", *leases, "origin", *deletions, timeout=120, check=False)
        if result.stdout:
            print(result.stdout.strip())
        if result.stderr:
            print(result.stderr.strip(), file=sys.stderr)
        failures = result.returncode != 0

    remaining = remote_heads()
    # Avoid deleting local branches when a remote deletion was rejected or
    # when a newer local commit or checked-out worktree appeared meanwhile.
    current_local = local_heads()
    active = checked_out()
    for name, sha in local_candidates.items():
        if (name in remaining or name in active or current_local.get(name) != sha
                or not ancestor(sha, target)):
            continue
        result = git("branch", "-d", "--", name, check=False)
        if result.returncode:
            print(f"Local branch retained: {name}", file=sys.stderr)
            failures = True
        else:
            print(f"Deleted local merged branch: {name}")
    removed = sorted(set(remote_candidates) - set(remaining))
    for name in removed:
        print(f"Deleted remote merged branch: {name}")
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("usage: cleanup_merged_branches.py DEPLOYED_SHA")
        common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
        with (common / "sterling-publication.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("Branch cleanup deferred: another Sterling Git writer is active")
                raise SystemExit(0)
            raise SystemExit(main(sys.argv[1]))
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as exc:
        print(f"Branch cleanup deferred: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1)
