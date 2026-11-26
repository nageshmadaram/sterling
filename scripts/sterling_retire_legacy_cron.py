#!/usr/bin/env python3
"""Retire exactly the two removed pre-Arc cron entrypoints.

The modern simulation and prospective services are backend-owned. Never
re-enable the removed scripts or translate their schedules into live orders.
Default is a dry run; applying requires a protected, existing backup directory
and a matching second read of the crontab.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import tempfile

PAUSE = ("# PAUSED-STORAGE-MIGRATION ", "# PAUSED-MISSING-IMPLEMENTATION ")


def retire(text: str, home: Path) -> tuple[str, int]:
    root = str(home / "Sterling")
    optimizer = (
        "0 0 * * 0 cd " + root +
        " && /usr/bin/python3 backend/optimizer_cron.py >> " +
        root + "/backend/optimizer_cron.log 2>&1"
    )
    paper = "*/30 * * * * " + root + "/backend/study/paper_cron.sh"
    accepted = {optimizer, paper}
    result = []
    removed = 0
    for raw in text.splitlines(keepends=True):
        line = raw.strip()
        for prefix in PAUSE:
            if line.startswith(prefix):
                line = line[len(prefix):]
                break
        if line in accepted:
            removed += 1
            continue
        result.append(raw)
    return "".join(result), removed


def read_cron() -> str:
    result = subprocess.run(["crontab", "-l"], text=True,
                            capture_output=True, check=False)
    if result.returncode != 0:
        # An empty or inaccessible crontab is not permission to overwrite it.
        raise RuntimeError("crontab could not be read; no changes made")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    original = read_cron()
    new, count = retire(original, Path.home())
    print(f"Removed legacy job candidates: {count}")
    if not count or not args.apply:
        return 0
    path = args.backup_directory
    if (path is None or not path.is_absolute() or not path.is_dir()
            or path.resolve() != path or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o077):
        raise ValueError("existing owner-only backup directory required")
    fd, backup = tempfile.mkstemp(prefix="legacy-cron-", suffix=".txt", dir=path)
    with os.fdopen(fd, "w") as stream:
        stream.write(original)
        stream.flush()
        os.fsync(stream.fileno())
    if read_cron() != original:
        raise RuntimeError("crontab changed; preserved original, not applying")
    subprocess.run(["crontab", "-"], input=new, text=True, check=True)
    if read_cron() != new:
        raise RuntimeError("installed crontab differs; inspect preserved original")
    print(f"Retired {count} exact legacy entries; original saved at {backup}")
    print("Modern backend-managed simulation and research configuration unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
