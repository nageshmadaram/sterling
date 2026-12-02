"""Explicit offline batch migration: verify every import; never delete originals."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.core.recovery_store import (
    _directory, _disjoint, _encrypted_scratch, _credentials, _inventory,
    capture_lock, import_snapshot, recovery_job_lock,
)


def allocated_bytes(directory: Path) -> int:
    """Allocated bytes, counting each inode once (not apparent file length)."""
    total = 0
    seen = set()
    for root, dirs, files in os.walk(directory, followlinks=False):
        for name in [*dirs, *files]:
            st = (Path(root) / name).lstat()
            key = (st.st_dev, st.st_ino)
            if key not in seen:
                seen.add(key)
                total += st.st_blocks * 512
    return total


@recovery_job_lock()
def migrate(sources, repository, scratch, password_file, *, apply=False):
    repository, scratch = map(_directory, (repository, scratch))
    _disjoint(repository, scratch)
    password_file = _credentials(password_file, repository, scratch)
    _encrypted_scratch(scratch)
    before = allocated_bytes(repository)
    rows = []
    identities = {}
    with capture_lock(scratch):
        for raw in sources:
            try:
                source = _directory(Path(raw))
                _disjoint(source, scratch)
                _disjoint(source, repository)
                _credentials(password_file, source)
                if not (source / "manifest.json").is_file():
                    raise ValueError("No Sterling backup manifest; preserve separately")
                inventory = _inventory(source)
                identity = tuple(sorted(inventory.items()))
                row = {"source": str(source),
                       "logical_bytes": sum(size for _, size, _ in inventory.values()),
                       "allocated_bytes": allocated_bytes(source),
                       "source_retained": True}
                if identity in identities:
                    row["exact_content_match"] = identities[identity]
                else:
                    identities[identity] = str(source)
                if apply:
                    row.update(import_snapshot(source, repository, scratch, password_file))
                    row["status"] = "VERIFIED_IMPORT"
                else:
                    row["status"] = "INVENTORIED_NOT_RESTORED"
                rows.append(row)
            except Exception as exc:
                rows.append({"source": str(raw), "status": "PRESERVE_UNRESOLVED",
                             "reason": str(exc), "source_retained": True})
    after = allocated_bytes(repository)
    return {"mode": "import" if apply else "audit",
            "repository_allocated_before": before,
            "repository_allocated_after": after,
            "repository_allocated_delta": after - before,
            "sources": rows, "delete_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--password-file", required=True, type=Path)
    parser.add_argument("--apply", action="store_true",
                        help="Import into recovery repository; originals remain")
    parser.add_argument("sources", nargs="+", type=Path)
    args = parser.parse_args()
    result = migrate(args.sources, args.repository, args.scratch, args.password_file,
                     apply=args.apply)
    print(json.dumps(result, indent=2))
    return 1 if any(r["status"] == "PRESERVE_UNRESOLVED" for r in result["sources"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
