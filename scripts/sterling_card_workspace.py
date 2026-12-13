#!/usr/bin/env python3
"""Verify local Sterling workload paths before creating any mutable artifacts.

This is a local managed-host guard, not a formatter or mount helper.
The existing storage-card configuration is mandatory. No fallback to /tmp
or the root filesystem is permitted.
"""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys

from sterling_storage_card import load_config, StorageError

RESERVE_BYTES = 5 * 1024**3


def require_workspace_paths(config, paths, *, reserve=RESERVE_BYTES):
    mount = Path(config["mountpoint"])
    if (not mount.is_absolute() or mount.resolve(strict=True) != mount
            or not mount.is_mount() or mount.stat().st_dev == Path("/").stat().st_dev):
        raise StorageError("configured card mount unavailable or on root filesystem")
    uuid = subprocess.check_output(
        ["findmnt", "-rn", "-M", str(mount), "-o", "UUID"],
        text=True, timeout=10).strip()
    if uuid != config["filesystem_uuid"]:
        raise StorageError("configured card filesystem identity mismatch")
    options = subprocess.check_output(
        ["findmnt", "-rn", "-M", str(mount), "-o", "OPTIONS"],
        text=True, timeout=10).strip().split(",")
    if "rw" not in options or "ro" in options:
        raise StorageError("configured card is not writable")
    if shutil.disk_usage(mount).free < reserve:
        raise StorageError("card free space below required reserve")
    device = mount.stat().st_dev
    for value in paths:
        path = Path(value)
        if not path.is_absolute():
            raise StorageError("absolute workspace path required")
        # Reject dangling links as well as redirects and nested mounts.
        resolved = path.resolve()
        if not resolved.is_relative_to(mount):
            raise StorageError("workspace path outside configured card")
        parent = resolved
        while not parent.exists():
            parent = parent.parent
        if parent.stat().st_dev != device:
            raise StorageError("workspace path on a different filesystem")
        if path.is_symlink() and not path.exists():
            raise StorageError("dangling workspace path")
    return mount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        config = load_config(Path.home()/".config/sterling/storage-card.json")
        require_workspace_paths(config, args.paths)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("CARD_WORKSPACE_BLOCKED:", str(exc) if isinstance(exc, StorageError)
              else type(exc).__name__, file=sys.stderr)
        return 2
    print("CARD_WORKSPACE=VERIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
