#!/usr/bin/env python3
"""Build an isolated, unvalidated reconciliation candidate; never publish it.

Use the existing audit and phase-2 plan. All automatic selections are conservative:
a path must be a first-party frontend source/test regular file, without a competing
overlapping hunk in main or any remaining candidate. All other work stays open.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SHA = re.compile(r"^[0-9a-f]{40}$")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", re.M)
ALLOWED = ("frontend/src/", "frontend/media/", "frontend/tests/", "frontend/e2e/")
MIN_FREE = 2 * 1024**3

def invoke(repo, *args, check=True, data=None, timeout=180):
    return subprocess.run(
        ["git", "--literal-pathspecs", "-C", str(repo), "-c", "gc.auto=0", "-c",
         "maintenance.auto=false", *args],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=check, timeout=timeout,
    )

def git(repo, *args):
    return invoke(repo, *args).stdout.decode("utf-8", "surrogateescape").strip()

def paths(repo, a, b):
    return set(filter(None, invoke(repo, "diff", "--no-renames", "--name-only",
        "-z", a, b).stdout.decode("utf-8", "surrogateescape").split("\0")))

def hunks(repo, a, b, path):
    patch = invoke(repo, "diff", "--no-renames", "--no-ext-diff", "--no-textconv",
        "--unified=0", a, b, "--", path).stdout.decode("utf-8", "replace")
    if not patch:
        return []
    if "Binary files " in patch or "GIT binary patch" in patch:
        return None
    ranges = [(int(m[1]), int(m[2]) if m[2] is not None else 1)
              for m in HUNK.finditer(patch)]
    return ranges or None

def overlaps(a, b):
    # Conservative closed ranges: even adjacent edits/insertions at the same
    # boundary need review rather than a timestamp-based winner.
    return a[0] <= b[0] + b[1] and b[0] <= a[0] + a[1]

def overlap_paths(repo, ancestor, left, right, shared):
    conflicts = []
    distinct = paths(repo, left, right)
    for path in sorted(shared):
        # Identical end states are not competing edits.
        if path not in distinct:
            continue
        a = hunks(repo, ancestor, left, path)
        b = hunks(repo, ancestor, right, path)
        if a is None or b is None or any(overlaps(x, y) for x in a for y in b):
            conflicts.append(path)
    return conflicts

def ordinary_source(repo, tree, path):
    parts = Path(path).parts
    if (not path.startswith(ALLOWED) or any(
            x.startswith(".") or x.lower() in
            {"secrets", "credentials", "node_modules", "dist", "runtime"}
            for x in parts)):
        return False
    if re.search(r"(?i)(auth|login|broker|execution|order|risk|safety|token|session|vault|release|gateway|preferences|account|admin|trade|kill.switch|secret|credential)", path):
        return False
    if Path(path).suffix.lower() not in {".ts", ".tsx", ".js", ".jsx", ".css", ".mjs"}:
        return False
    entry = git(repo, "ls-tree", tree, "--", path)
    return entry.startswith("100644 blob ")

def save(path, payload):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(path)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audit", type=Path, required=True)
    ap.add_argument("--evidence", type=Path, required=True)
    ap.add_argument("--stage", action="store_true", help="write an isolated candidate ref")
    args = ap.parse_args()
    os.umask(0o077)
    repo = args.audit.resolve()
    evidence = args.evidence.resolve()
    assert repo.name == "repo" and repo.parent.name.startswith("sterling-reconciliation-")
    assert repo.parent.parent == (Path.home()/".local/share").resolve()
    assert (repo/".git").is_dir() and not (repo/".git").is_symlink()
    assert evidence.is_dir() and not evidence.is_relative_to(repo)
    assert shutil.disk_usage(evidence).free >= MIN_FREE
    plan = json.loads((evidence/"consolidated-integration-plan.json").read_text())
    audited = json.loads((evidence/"branch-audit.json").read_text())
    base_rows = [x for x in audited if x["ref"] == "refs/remotes/origin/main"]
    assert len(base_rows) == 1
    base = base_rows[0]["sha"]
    assert SHA.fullmatch(base)
    assert git(repo, "rev-parse", "refs/remotes/origin/main") == base
    assert git(repo, "ls-remote", "origin", "refs/heads/main").split()[0] == base
    assert shutil.disk_usage(repo).free >= MIN_FREE
    todo = plan["unique_candidates"]
    assert all(SHA.fullmatch(x["sha"]) for x in todo)
    assert len({x["sha"] for x in todo}) == len(todo)
    # Order is a queue heuristic only. Neither commit date nor branch tip
    # age authorizes replacing a current section.
    ordered = sorted(todo, key=lambda x: (
        int(git(repo, "show", "-s", "--format=%ct", x["sha"])), x["sha"]),
        reverse=True)
    current = base
    results = []
    # Keep candidate history outside any public branch. No caller can use
    # this ref as a release authorization.
    owners = collections.defaultdict(set)
    # Pre-index all competing paths; path ownership is deliberately conservative
    # across unrelated histories, where common-base line coordinates differ.
    for row in ordered:
        sha = row["sha"]
        assert SHA.fullmatch(sha)
        mb = invoke(repo, "merge-base", "--all", base, sha, check=False)
        ancestors = mb.stdout.decode().split()
        if mb.returncode == 0 and len(ancestors) == 1:
            for path in paths(repo, ancestors[0], sha) & paths(repo, base, sha):
                owners[path].add(sha)
    ref = "refs/audit/section-reconciliation-candidate"
    if args.stage:
        assert invoke(repo, "show-ref", "--verify", "--quiet", ref, check=False).returncode == 1, \
            "Existing candidate ref; preserve it and inspect its ledger before another run"
    for i, row in enumerate(ordered, 1):
        assert shutil.disk_usage(repo).free >= MIN_FREE
        sha = row["sha"]
        result = {"sha": sha, "references": row["references"], "against": current}
        try:
            mb = invoke(repo, "merge-base", "--all", current, sha, check=False)
            ancestors = mb.stdout.decode().split()
            if mb.returncode or len(ancestors) != 1:
                result["state"] = "HISTORY_REVIEW"
            else:
                ancestor = ancestors[0]
                p = invoke(repo, "merge-tree", "--write-tree", "--no-messages",
                           "--name-only", current, sha, check=False)
                lines = p.stdout.decode("utf-8", "replace").splitlines()
                if p.returncode == 1:
                    result.update(state="CONFLICT_REVIEW", conflicts=lines[1:])
                elif p.returncode != 0 or not lines or not SHA.fullmatch(lines[0]):
                    result["state"] = "MERGE_ERROR_REVIEW"
                else:
                    tree = lines[0]
                    result["tree"] = tree
                    delta = paths(repo, current, tree)
                    result["paths"] = sorted(delta)
                    if not delta:
                        result["state"] = "NOOP_AGAINST_CANDIDATE"
                    else:
                        shared = paths(repo, ancestor, current) & paths(repo, ancestor, sha)
                        overlap = overlap_paths(repo, ancestor, current, sha, shared & delta)
                        competing = sorted(p for p in delta if len(owners[p] - {sha}) > 0)
                        result.update(overlapping_sections=overlap, competing_paths=competing)
                        remote_only = all(x.startswith("refs/remotes/origin/")
                                          for x in row["references"])
                        allowed = all(ordinary_source(repo, tree, p)
                                      and ordinary_source(repo, current, p) for p in delta)
                        if overlap or competing:
                            result["state"] = "LATEST_SECTION_REVIEW"
                        elif not remote_only or not allowed:
                            result["state"] = "SCOPE_REVIEW"
                        elif not args.stage:
                            result["state"] = "ELIGIBLE_FOR_ISOLATED_STAGE"
                        else:
                            msg = ("candidate: non-overlapping source reconciliation\n\n"
                                   f"Original-source: {sha}\n"
                                   "Unvalidated integration candidate; not deployable.\n")
                            commit = invoke(repo, "-c", "user.name=Sterling reconciliation",
                                "-c", "user.email=reconciliation@localhost",
                                "commit-tree", tree, "-p", current, "-F", "-",
                                data=msg.encode()).stdout.decode().strip()
                            assert SHA.fullmatch(commit)
                            git(repo, "update-ref", ref, commit,
                                current if current != base else "0"*40)
                            current = commit
                            result.update(state="STAGED_UNVALIDATED", candidate_commit=commit)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
            result.update(state="INSPECTION_ERROR", error=type(err).__name__)
        results.append(result)
        if i % 10 == 0 or i == len(ordered):
            assert shutil.disk_usage(evidence).free >= MIN_FREE
            save(evidence/"section-reconciliation-ledger.json",
                 {"baseline": base, "candidate": current, "processed": i,
                  "total": len(ordered), "results": results,
                  "dirty_worktrees": len(plan["dirty_worktrees"]),
                  "stashes": len(plan["unique_stashes"]),
                  "unresolved_stash_inspections": len(plan["inspection_errors"])})
            print(f"{i}/{len(ordered)}", dict(collections.Counter(x["state"] for x in results)),
                  flush=True)
    print("Baseline:", base)
    print("Unvalidated candidate:", current)
    print("Candidate ref:", ref if current != base else "(none)")
    print("Local changes/stashes and all held decisions remain open.")
    print("No push, checkout, production deployment or safety change performed.")

if __name__ == "__main__":
    main()
