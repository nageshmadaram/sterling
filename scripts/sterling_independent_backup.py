#!/usr/bin/env python3
"""Copy an already verified Sterling backup to independent encrypted media.

No format, mount, deletion, credential rotation or broker action is performed.
Run with the Sterling Python runtime; the destination must already exist on
a mounted encrypted physical device. Refuse loop-backed destinations and
same-disk copies. The original backup and its manifest remain unchanged.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

RESERVE = 2 * 1024**3


def command(*args: str) -> str:
    return subprocess.check_output(args, text=True, timeout=15).strip()


def canonical_directory(path: Path) -> Path:
    if not path.is_absolute() or not path.is_dir() or path.resolve() != path:
        raise ValueError("existing canonical directory required")
    return path


def mount_source(path: Path) -> str:
    source = command("findmnt", "-rn", "-T", str(path), "-o", "SOURCE")
    if not source.startswith("/dev/") or "\n" in source or "[" in source:
        raise ValueError("unsupported or ambiguous block mount")
    return source


def block_chain(device: str) -> list[tuple[str, str]]:
    rows = [tuple(line.split()) for line in command(
        "lsblk", "-snrpo", "NAME,TYPE", device
    ).splitlines()]
    if not rows or any(len(row) != 2 for row in rows):
        raise ValueError("ambiguous block ancestry")
    return rows


def physical_disks(path: Path, *, destination: bool = False,
                   visited: frozenset[str] = frozenset()) -> set[str]:
    device = mount_source(path)
    if device in visited:
        raise ValueError("recursive block ancestry")
    chain = block_chain(device)
    if destination and (
        not any(kind == "crypt" for _, kind in chain)
        or any(kind == "loop" for _, kind in chain)
    ):
        raise ValueError("destination must use encryption on a physical device")
    disks = {os.path.realpath(name) for name, kind in chain if kind == "disk"}
    for name, kind in chain:
        if kind == "loop":
            image = command("losetup", "--list", "--noheadings",
                            "--output", "BACK-FILE", name)
            if not Path(image).is_file():
                raise ValueError("loop backing file not resolved")
            disks |= physical_disks(Path(image), visited=visited | {device})
    if not disks:
        raise ValueError("physical device identity unavailable")
    return disks


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(directory: Path) -> dict[str, tuple[int, str]]:
    result = {}
    for path in directory.rglob("*"):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("non-regular backup artifact")
        name = path.relative_to(directory).as_posix()
        if name.endswith(("-wal", "-journal")) and info.st_size:
            raise ValueError("nonempty SQLite sidecar; backup is not quiescent")
        result[name] = (info.st_size, digest(path))
    if "manifest.json" not in result:
        raise ValueError("backup manifest absent")
    return result


def copy_verified(source: Path, destination: Path, *, prove, read_manifest) -> Path:
    source = canonical_directory(source)
    destination = canonical_directory(destination)
    if source.is_relative_to(destination) or destination.is_relative_to(source):
        raise ValueError("source and destination overlap")
    source_disks = physical_disks(source)
    destination_disks = physical_disks(destination, destination=True)
    if source_disks & destination_disks:
        raise ValueError("source and destination share physical storage")
    if not os.access(destination, os.W_OK):
        raise ValueError("destination not writable")

    lock = os.open(destination / ".sterling-independent-backup.lock",
                   os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        files = inventory(source)
        manifest = read_manifest(source / "manifest.json")
        if manifest.restore_test_status != "PASSED":
            raise ValueError("source has no passing restore proof")
        if not manifest.release_sha or not manifest.file_checksums:
            raise ValueError("source backup identity incomplete")
        for name, expected in manifest.file_checksums.items():
            if name not in files or files[name][1] != expected:
                raise ValueError("source backup checksum mismatch")
        final = destination / source.name
        if final.exists() or final.is_symlink():
            raise ValueError("destination backup already exists; refusing overwrite")
        size = sum(size for size, _ in files.values())
        if shutil.disk_usage(destination).free < 2 * size + RESERVE:
            raise ValueError("insufficient independent copy and restore workspace")
        device = destination.stat().st_dev
        with tempfile.TemporaryDirectory(prefix=".sterling-copy-", dir=destination) as scratch:
            work = Path(scratch)
            copied = work / source.name
            copied.mkdir(mode=0o700)
            for name in files:
                target = copied / name
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with (source / name).open("rb") as inp, target.open("xb") as out:
                    os.fchmod(out.fileno(), 0o600)
                    shutil.copyfileobj(inp, out)
                    out.flush()
                    os.fsync(out.fileno())
            if inventory(copied) != files or inventory(source) != files:
                raise ValueError("backup changed during copy")
            proof = prove(copied, destination=work / "isolated-restore")
            if not proof.passed:
                raise ValueError("independent restore verification failed")
            if destination.stat().st_dev != device or physical_disks(
                    destination, destination=True) != destination_disks:
                raise ValueError("destination changed during verification")
            if final.exists() or final.is_symlink():
                raise ValueError("destination backup appeared concurrently")
            copied.rename(final)
            fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        return final
    finally:
        os.close(lock)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.core.backup_manifest import prove_restore, read_backup_manifest
    try:
        result = copy_verified(args.source, args.destination,
                               prove=prove_restore, read_manifest=read_backup_manifest)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Independent backup refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"result": "verified_independent_copy",
                      "destination": str(result),
                      "original_preserved": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
