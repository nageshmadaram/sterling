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


def require_independent_path(path, *, reserve=RESERVE_BYTES):
    """Require separate physical encrypted media; never accept a root-backed loop."""
    path = Path(path)
    if not path.is_absolute():
        raise StorageError("absolute independent workspace path required")
    parent = path.resolve()
    while not parent.exists():
        parent = parent.parent
    if parent.stat().st_dev == Path("/").stat().st_dev:
        raise StorageError("independent workspace must not use the root filesystem")
    def chain(target):
        source = subprocess.check_output(
            ["findmnt", "-rn", "-T", str(target), "-o", "SOURCE"],
            text=True, timeout=10).strip()
        if not source.startswith("/dev/") or "\n" in source or "[" in source:
            raise StorageError("unsupported or ambiguous workspace block mount")
        rows = [line.split() for line in subprocess.check_output(
            ["lsblk", "-snrpo", "NAME,TYPE", source],
            text=True, timeout=10).splitlines()]
        if not rows or any(len(row)!=2 for row in rows):
            raise StorageError("ambiguous workspace block ancestry")
        return rows
    ancestry = chain(parent)
    if not any(kind=="crypt" for _,kind in ancestry) or any(kind=="loop" for _,kind in ancestry):
        raise StorageError("independent workspace requires encryption on physical media")
    disks = {os.path.realpath(name) for name,kind in ancestry if kind=="disk"}
    root_disks = {os.path.realpath(name) for name,kind in chain(Path("/")) if kind=="disk"}
    if not disks or not root_disks or disks & root_disks:
        raise StorageError("independent workspace shares root physical storage or ancestry is unknown")
    options = subprocess.check_output(
        ["findmnt", "-rn", "-T", str(parent), "-o", "OPTIONS"],
        text=True, timeout=10).strip().split(",")
    if "rw" not in options or "ro" in options or shutil.disk_usage(parent).free < reserve:
        raise StorageError("independent workspace is read-only or below reserve")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-independent", action="store_true")
    parser.add_argument("--required-bytes", type=int, default=0)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        config = load_config(Path.home()/".config/sterling/storage-card.json")
        if args.required_bytes<0:
            raise StorageError("negative workspace size")
        reserve=RESERVE_BYTES+args.required_bytes
        mount=Path(config["mountpoint"])
        for path in args.paths:
            if args.allow_independent and not path.resolve().is_relative_to(mount):
                require_independent_path(path,reserve=reserve)
            else:
                require_workspace_paths(config,[path],reserve=reserve)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("CARD_WORKSPACE_BLOCKED:", str(exc) if isinstance(exc, StorageError)
              else type(exc).__name__, file=sys.stderr)
        return 2
    print("CARD_WORKSPACE=VERIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
