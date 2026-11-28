#!/usr/bin/env python3
"""Reduce historical variants using exact, post-fork canonical history witnesses.

No date-based overwrite, checkout, push, or deployment. Build only a private
candidate and evidence. Retain all ambiguous, structural and local work.
"""
import argparse
import collections
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from reconcile_branch_sections import SHA, MIN_FREE, git, invoke, save
from reconcile_branch_patches import tree_entries, resolve_path, hunk_key

OLD_REF = "refs/audit/patch-reconciliation-candidate"
NEW_REF = "refs/audit/history-reconciliation-candidate"
HOLD = {"frontend/src/hooks/useKite.ts", "frontend/src/hooks/useSterlingKiteEngine.ts"}

def history_witnesses(raw, wanted):
    """Map exact (path, mode, object) to its most recent main introduction."""
    found = {}
    tokens = iter(raw.split(b"\0"))
    commit = None
    for token in tokens:
        if not token:
            continue
        meta = token.lstrip(b"\n")
        if meta.startswith(b"COMMIT:"):
            commit = meta[7:].decode("ascii")
            if not SHA.fullmatch(commit):
                raise ValueError("invalid history commit")
            continue
        if not meta.startswith(b":") or commit is None:
            raise ValueError("unexpected raw history token")
        oldmode, mode, oldoid, oid, status = meta[1:].decode("ascii").split()
        if status.startswith(("R", "C")):
            raise ValueError("rename/copy records forbidden")
        path = next(tokens).decode("utf-8", "surrogateescape")
        key = (path, mode, oid)
        if key in wanted and key not in found:
            found[key] = commit
    return found

def historical_variant(path, variant, witnesses, is_ancestor, allowed):
    """Only a remote exact version, canonically introduced after every fork.

    This accounts for a previously integrated historical version, not proof
    that every behavior of the older implementation is still desirable.
    """
    new = variant["new"]
    if new is None or new[:2] != ["100644", "blob"]:
        return None
    if not variant["sources"] or not all(s in allowed for s in variant["sources"]):
        return None
    witness = witnesses.get((path, new[0], new[2]))
    ancestors = variant["ancestors"]
    if not witness or not ancestors:
        return None
    if all(a != witness and is_ancestor(a, witness) for a in ancestors):
        return witness
    return None

def stage_candidate(repo, base, selected):
    with tempfile.TemporaryDirectory(prefix="sterling-history-index-", dir=repo.parent) as td:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(td)/"index")}
        def index_git(*parts, data=None):
            return subprocess.run(["git", "--literal-pathspecs", "-C", str(repo),
                "-c", "gc.auto=0", *parts], env=env, input=data,
                capture_output=True, check=True, timeout=180).stdout
        index_git("read-tree", base)
        for path, data in sorted(selected.items()):
            oid = invoke(repo, "hash-object", "-w", "--stdin", data=data).stdout.decode().strip()
            index_git("update-index", "--cacheinfo", "100644", oid, path)
        tree = index_git("write-tree").decode().strip()
        commit = invoke(repo, "-c", "user.name=Sterling reconciliation",
            "-c", "user.email=reconciliation@localhost", "commit-tree", tree,
            "-p", base, "-F", "-", data=b"candidate: canonical history reconciliation\n\nUnvalidated; do not publish.\n").stdout.decode().strip()
        assert SHA.fullmatch(commit)
        git(repo, "update-ref", NEW_REF, commit, "0"*40)
        return commit

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--audit", type=Path, required=True)
    ap.add_argument("--evidence", type=Path, required=True)
    args = ap.parse_args()
    os.umask(0o077)
    repo, evidence = args.audit.resolve(), args.evidence.resolve()
    assert repo.name == "repo" and repo.parent.name.startswith("sterling-reconciliation-")
    assert repo.parent.parent == (Path.home()/".local/share").resolve()
    assert (repo/".git").is_dir() and not (repo/".git").is_symlink()
    assert evidence.is_dir() and not evidence.is_relative_to(repo)
    assert shutil.disk_usage(repo).free >= MIN_FREE
    assert shutil.disk_usage(evidence).free >= MIN_FREE
    old = json.loads((evidence/"patch-reconciliation-ledger.json").read_text())
    plan = json.loads((evidence/"consolidated-integration-plan.json").read_text())
    base = old["baseline"]
    assert SHA.fullmatch(base)
    assert old["processed"] == len(plan["unique_candidates"])
    assert git(repo, "rev-parse", "refs/remotes/origin/main") == base
    assert git(repo, "ls-remote", "origin", "refs/heads/main").split()[0] == base
    if old["candidate"] != base:
        assert git(repo, "rev-parse", OLD_REF) == old["candidate"]
    assert invoke(repo, "show-ref", "--verify", "--quiet", NEW_REF,
                  check=False).returncode == 1, "Existing history candidate; preserve it"
    allowed = {x["sha"] for x in plan["unique_candidates"] if any(
        ref.startswith("refs/remotes/origin/") for ref in x["references"])}
    wanted = {(row["path"], v["new"][0], v["new"][2])
              for row in old["paths"] for v in row["variants"]
              if v["new"] is not None and v["new"][:2] == ["100644", "blob"]}
    raw = invoke(repo, "log", "--first-parent", "--format=COMMIT:%H", "--raw",
                 "--no-abbrev", "--no-renames", "-z", base).stdout
    witnesses = history_witnesses(raw, wanted)
    print("Exact canonical history matches:", len(witnesses), flush=True)
    ancestor_cache = {}
    def is_ancestor(a, b):
        if (a, b) not in ancestor_cache:
            p = invoke(repo, "merge-base", "--is-ancestor", a, b, check=False)
            if p.returncode not in (0, 1):
                raise RuntimeError("unverified ancestry")
            ancestor_cache[a, b] = p.returncode == 0
        return ancestor_cache[a, b]
    baseline = tree_entries(repo, base)
    rows, selected = [], {}
    count = 0
    for i, row in enumerate(old["paths"], 1):
        path = row["path"]
        historical, remaining = [], {}
        for variant in row["variants"]:
            witness = historical_variant(path, variant, witnesses, is_ancestor, allowed)
            if witness:
                historical.append({**variant, "state": "HISTORICAL_CANONICAL",
                                   "canonical_witness": witness})
                count += 1
            else:
                v = dict(variant)
                v["old"] = tuple(v["old"]) if v["old"] is not None else None
                v["new"] = tuple(v["new"]) if v["new"] is not None else None
                remaining[hunk_key(path, v["old"], v["new"])] = v
        if not remaining:
            state, data, variants = "HISTORICAL_CANONICAL_ONLY", None, []
        else:
            state, data, variants = resolve_path(repo, base, path, remaining,
                                                baseline.get(path), allowed)
        if path in HOLD and data is not None:
            state, data = "BROKER_STATE_REVIEW", None
        if data is not None:
            selected[path] = data
        rows.append({"path": path, "state": state, "historical": historical,
                     "variants": variants})
        if i % 100 == 0 or i == len(old["paths"]):
            assert shutil.disk_usage(repo).free >= MIN_FREE
            assert shutil.disk_usage(evidence).free >= MIN_FREE
            print(f"Resolved {i}/{len(old['paths'])} paths; historical={count}; "
                  f"eligible={len(selected)}", flush=True)
    # Protect latest main against a moving release while processing evidence.
    assert git(repo, "ls-remote", "origin", "refs/heads/main").split()[0] == base
    candidate = stage_candidate(repo, base, selected) if selected else base
    report = {"baseline": base, "previous_candidate": old["candidate"],
              "candidate": candidate, "historical_variants": count,
              "paths": rows, "eligible_paths": sorted(selected),
              "dirty_worktrees": old["dirty_worktrees"], "stashes": old["stashes"]}
    save(evidence/"history-reconciliation-ledger.json", report)
    print("Path states:", dict(collections.Counter(x["state"] for x in rows)))
    print("Historical variants:", count)
    print("Eligible paths:", len(selected))
    for path in sorted(selected)[:40]:
        print("  ELIGIBLE:", path)
    print("Highest remaining conflict groups:")
    for row in sorted((x for x in rows if "REVIEW" in x["state"]),
                      key=lambda x: (-len(x["variants"]), x["path"]))[:20]:
        print(" ", len(row["variants"]), row["state"], row["path"])
    print("Candidate:", candidate)
    print("No publication performed; all local changes and stashes remain open.")

if __name__ == "__main__":
    main()
