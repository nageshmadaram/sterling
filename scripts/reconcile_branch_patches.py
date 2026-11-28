#!/usr/bin/env python3
"""Conservative path/patch reconciliation. Never publish or touch live worktrees.

A complete branch merge is not required to recover an independent section.
Equivalent branch changes are grouped by exact base/tip blobs. Conflicting
sections are retained in the ledger, not resolved by timestamp.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from reconcile_branch_sections import SHA, MIN_FREE, git, invoke, paths, ordinary_source, save

REF = "refs/audit/patch-reconciliation-candidate"

def tree_entries(repo, ref):
    entries = {}
    raw = invoke(repo, "ls-tree", "-r", "-z", ref).stdout
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, name = rec.split(b"\t", 1)
        mode, typ, oid = meta.decode("ascii").split()
        entries[name.decode("utf-8", "surrogateescape")] = (mode, typ, oid)
    return entries

def blob(repo, entry):
    if entry is None or entry[:2] != ("100644", "blob"):
        return None
    return invoke(repo, "cat-file", "blob", entry[2]).stdout

def merge_bytes(ours, base, theirs):
    """Return the exact clean three-way merge or a review disposition."""
    if any(x is None or b"\0" in x for x in (ours, base, theirs)):
        return "STRUCTURAL_REVIEW", None
    try:
        for data in (ours, base, theirs):
            data.decode("utf-8")
    except UnicodeDecodeError:
        return "STRUCTURAL_REVIEW", None
    if ours == theirs or base == theirs:
        return "PRESENT", ours
    if ours == base:
        return "CLEAN", theirs
    # merge-file has no repository/index side effects.
    with tempfile.TemporaryDirectory(prefix="sterling-merge-") as td:
        files = [Path(td)/x for x in ("ours", "base", "theirs")]
        for file, data in zip(files, (ours, base, theirs)):
            file.write_bytes(data)
        p = subprocess.run(["git", "merge-file", "-p", "--diff3",
                            *map(str, files)], capture_output=True, timeout=60)
        if p.returncode == 0:
            return ("PRESENT" if p.stdout == ours else "CLEAN"), p.stdout
        if 1 <= p.returncode <= 127:
            return "OVERLAP_REVIEW", None
        return "MERGE_ERROR_REVIEW", None

def combine_clean_results(baseline, results):
    """Combine independent changes relative to the same baseline.

    Two orderings must produce identical content. Any conflict or differing
    result is held for review rather than resolved by timestamp or file age.
    This is textual compatibility, not semantic or regression validation.
    """
    variants = sorted(set(results))
    def fold(order):
        current = baseline
        for proposed in order:
            state, merged = merge_bytes(current, baseline, proposed)
            if state not in ("PRESENT", "CLEAN"):
                return None
            current = merged
        return current
    forward = fold(variants)
    reverse = fold(reversed(variants))
    return forward if forward is not None and forward == reverse else None

def hunk_key(path, old, new):
    return (path, old, new)

def safe_candidate(repo, base, path, old, new):
    # No generated exports, credentials, new/deleted files, or sensitive areas.
    return (old is not None and new is not None and
            old[:2] == new[:2] == ("100644", "blob") and
            ordinary_source(repo, base, path))

def evaluate(repo, base, candidates, baseline):
    groups = collections.defaultdict(dict)
    branch_results = []
    cache = {base: baseline}
    for i, row in enumerate(candidates, 1):
        sha = row["sha"]
        if not SHA.fullmatch(sha):
            raise ValueError("invalid source SHA")
        mb = invoke(repo, "merge-base", "--all", base, sha, check=False)
        ancestors = mb.stdout.decode().split()
        if mb.returncode or len(ancestors) != 1:
            branch_results.append({"sha": sha, "state": "HISTORY_REVIEW"})
            continue
        ancestor = ancestors[0]
        # Trees are fetched once per unique commit. Bound memory by keeping
        # only the frequently reused merge-base trees.
        if ancestor not in cache:
            if len(cache) > 24:
                cache = {base: baseline}
            cache[ancestor] = tree_entries(repo, ancestor)
        original = cache[ancestor]
        tip = tree_entries(repo, sha)
        count = 0
        present = 0
        for path in sorted(paths(repo, ancestor, sha)):
            old, new, live = original.get(path), tip.get(path), baseline.get(path)
            if old == new or live == new:
                present += 1
                continue
            key = hunk_key(path, old, new)
            info = groups[path].setdefault(key, {
                "old": old, "new": new, "sources": [], "ancestors": []})
            info["sources"].append(sha)
            if ancestor not in info["ancestors"]:
                info["ancestors"].append(ancestor)
            count += 1
        branch_results.append({"sha": sha, "state": "PATCH_INVENTORIED",
                               "variants": count, "exact_present": present})
        if i % 25 == 0:
            print(f"Indexed {i}/{len(candidates)} branch tips; paths={len(groups)}", flush=True)
    return groups, branch_results

def resolve_path(repo, base, path, variants, live, allowed_sources):
    """Combine compatible clean variants; hold any unresolved overlap.

    Multiple variants of one file may represent partial versions of a single
    change. Selecting the newest timestamp would be unsafe. Preserve disjoint
    changes and require explicit review of incompatible alternatives.
    """
    rows = []
    clean = {}
    live_bytes = blob(repo, live)
    for variant in variants.values():
        old, new = variant["old"], variant["new"]
        record = {**variant}
        if not safe_candidate(repo, base, path, old, new):
            record["state"] = "SCOPE_REVIEW"
        elif live_bytes is None:
            record["state"] = "STRUCTURAL_REVIEW"
        else:
            status, result = merge_bytes(live_bytes, blob(repo, old), blob(repo, new))
            record["state"] = status
            if status == "CLEAN":
                # Local-only commits are never staged automatically.
                if not all(s in allowed_sources for s in variant["sources"]):
                    record["state"] = "LOCAL_REVIEW"
                else:
                    clean.setdefault(result, []).append(record)
        rows.append(record)
    if clean and all(r["state"] in ("CLEAN", "PRESENT") for r in rows):
        merged = combine_clean_results(live_bytes, clean)
        if merged is not None and merged != live_bytes:
            return "ELIGIBLE_UNVALIDATED", merged, rows
        if merged == live_bytes:
            return "PRESENT", None, rows
        return "COMPETING_VARIANTS_REVIEW", None, rows
    if all(r["state"] == "PRESENT" for r in rows):
        return "PRESENT", None, rows
    return "REVIEW_REQUIRED", None, rows

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audit", required=True, type=Path)
    ap.add_argument("--evidence", required=True, type=Path)
    ap.add_argument("--stage", action="store_true")
    args = ap.parse_args()
    os.umask(0o077)
    repo, evidence = args.audit.resolve(), args.evidence.resolve()
    assert repo.name == "repo" and repo.parent.name.startswith("sterling-reconciliation-")
    assert repo.parent.parent == (Path.home()/".local/share").resolve()
    assert (repo/".git").is_dir() and not (repo/".git").is_symlink()
    assert evidence.is_dir() and not evidence.is_relative_to(repo)
    assert shutil.disk_usage(repo).free >= MIN_FREE
    assert shutil.disk_usage(evidence).free >= MIN_FREE
    prior = json.loads((evidence/"section-reconciliation-ledger.json").read_text())
    plan = json.loads((evidence/"consolidated-integration-plan.json").read_text())
    base = prior["baseline"]
    assert SHA.fullmatch(base)
    assert prior["processed"] == prior["total"] == len(plan["unique_candidates"])
    assert git(repo, "rev-parse", "refs/remotes/origin/main") == base
    assert git(repo, "ls-remote", "origin", "refs/heads/main").split()[0] == base
    if args.stage:
        assert invoke(repo, "show-ref", "--verify", "--quiet", REF,
                      check=False).returncode == 1, "Existing candidate; preserve and review"
    baseline = tree_entries(repo, base)
    candidates = plan["unique_candidates"]
    # A local alias of an already-remote commit does not make its exact
    # immutable content local-only. Purely local commits remain held.
    allowed = {x["sha"] for x in candidates if any(
        ref.startswith("refs/remotes/origin/") for ref in x["references"])}
    groups, branches = evaluate(repo, base, candidates, baseline)
    ledger, selected = [], {}
    for i, (path, variants) in enumerate(sorted(groups.items()), 1):
        state, data, rows = resolve_path(repo, base, path, variants, baseline.get(path), allowed)
        ledger.append({"path": path, "state": state, "variants": rows})
        if data is not None:
            selected[path] = data
        if i % 100 == 0:
            assert shutil.disk_usage(repo).free >= MIN_FREE
            print(f"Reviewed {i}/{len(groups)} paths; eligible={len(selected)}", flush=True)
    candidate = base
    if args.stage and selected:
        # An isolated temporary index; never checkout or mutate the real index.
        with tempfile.TemporaryDirectory(prefix="sterling-patch-index-", dir=repo.parent) as td:
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(td)/"index")}
            def index_git(*parts, data=None):
                return subprocess.run(["git", "--literal-pathspecs", "-C", str(repo),
                    "-c", "gc.auto=0", *parts], input=data, env=env,
                    capture_output=True, check=True, timeout=180).stdout
            index_git("read-tree", base)
            for path, data in sorted(selected.items()):
                oid = invoke(repo, "hash-object", "-w", "--stdin", data=data).stdout.decode().strip()
                index_git("update-index", "--cacheinfo", "100644", oid, path)
            tree = index_git("write-tree").decode().strip()
            candidate = invoke(repo, "-c", "user.name=Sterling reconciliation",
                "-c", "user.email=reconciliation@localhost", "commit-tree", tree, "-p", base,
                "-F", "-", data=b"candidate: isolated unanimous patch reconciliation\n\nUnvalidated; do not publish.\n").stdout.decode().strip()
            assert SHA.fullmatch(candidate)
            git(repo, "update-ref", REF, candidate, "0"*40)
    report = {"baseline": base, "candidate": candidate, "processed": len(candidates),
              "branch_results": branches, "paths": ledger, "eligible_paths": sorted(selected),
              "dirty_worktrees": prior["dirty_worktrees"], "stashes": prior["stashes"]}
    save(evidence/"patch-reconciliation-ledger.json", report)
    print("Path states:", dict(collections.Counter(x["state"] for x in ledger)))
    print("Exact unique variants:", sum(len(x["variants"]) for x in ledger))
    print("Eligible paths:", len(selected))
    for path in sorted(selected)[:25]:
        print("  ELIGIBLE:", path)
    print("Top competing paths (max 20):")
    for row in sorted((x for x in ledger if "REVIEW" in x["state"]),
                      key=lambda x: (-len(x["variants"]), x["path"]))[:20]:
        print(" ", len(row["variants"]), row["state"], row["path"])
    print("Candidate:", candidate)
    print("All review items, local edits and stashes remain open. No publication performed.")

if __name__ == "__main__":
    main()
