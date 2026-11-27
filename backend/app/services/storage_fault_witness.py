"""Optional independent, cross-process storage-fault latch.

Each incident owns a unique marker. Only its originating process may remove it
after reopening SQLite and establishing durable SAFE_MODE. An abandoned marker
requires offline operator recovery; a different process must not clear it.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

ENV_KEY = "STERLING_STORAGE_FAULT_WITNESS_DIR"
IDENTITY_ENV_KEY = "STERLING_STORAGE_FAULT_WITNESS_ID"
IDENTITY_FILE = ".sterling-storage-fault-id"


def _valid_identity(identity: str) -> bool:
    return len(identity) == 32 and all(c in "0123456789abcdef" for c in identity)


def root() -> Path | None:
    configured = os.environ.get(ENV_KEY)
    identity = os.environ.get(IDENTITY_ENV_KEY)
    if not configured and not identity:
        return None
    if not configured or not identity or not _valid_identity(identity):
        raise ValueError("independent storage fault witness configuration incomplete")
    path = Path(configured)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        raise ValueError("independent storage fault witness directory unavailable")
    # An unmounted volume may leave an existing but empty mountpoint. Do not
    # interpret that as evidence that no incident remains pending.
    anchor = path / IDENTITY_FILE
    if (anchor.is_symlink() or not anchor.is_file()
            or anchor.read_bytes() != (identity + "\n").encode("ascii")):
        raise ValueError("independent storage fault witness identity unavailable or mismatched")
    return path


def enroll_directory(directory: Path, identity: str) -> None:
    """Offline create-only provisioning; never replaces the retained identity."""
    if not _valid_identity(identity):
        raise ValueError("identity must be 32 lowercase hexadecimal characters")
    if not directory.is_absolute() or directory.is_symlink() or not directory.is_dir():
        raise ValueError("independent storage fault witness directory unavailable")
    anchor = directory / IDENTITY_FILE
    fd = os.open(anchor, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        payload = (identity + "\n").encode("ascii")
        if os.write(fd, payload) != len(payload):
            raise OSError("incomplete independent identity write")
        os.fsync(fd)
    finally:
        os.close(fd)
    _sync_directory(directory)


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def begin() -> str | None:
    directory = root()
    if directory is None:
        return None
    path = directory / ("storage-fault-" + uuid.uuid4().hex + ".pending")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, b"unresolved storage fault\n")
        os.fsync(fd)
    finally:
        os.close(fd)
    _sync_directory(directory)
    if root() != directory:
        raise ValueError("independent storage fault witness changed during write")
    return str(path)


def blocker() -> str:
    """Any pending marker (even malformed) blocks all cooperating readers."""
    try:
        directory = root()
        if directory is not None:
            with os.scandir(directory) as entries:
                if any(e.name.startswith("storage-fault-") and e.name.endswith(".pending")
                       for e in entries):
                    return "independent storage fault witness remains pending"
            if root() != directory:
                raise ValueError("independent storage fault witness changed during scan")
        return ""
    except (OSError, ValueError) as exc:
        return f"independent storage fault witness unavailable ({type(exc).__name__})"


def finish(marker: str | None) -> None:
    """Remove only the incident marker passed by its owner after durable halt."""
    if marker is None:
        return
    directory = root()
    path = Path(marker)
    if directory is None or path.parent != directory:
        raise ValueError("storage fault witness configuration changed")
    if not path.name.startswith("storage-fault-") or not path.name.endswith(".pending"):
        raise ValueError("invalid storage fault witness identity")
    path.unlink()
    _sync_directory(directory)
    if root() != directory:
        raise ValueError("independent storage fault witness changed during retirement")


def main() -> int:
    """Provision a new independent directory explicitly, never during startup."""
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--enroll-directory", required=True, type=Path)
    parser.add_argument("--confirm", required=True)
    args = parser.parse_args()
    if args.confirm != "VERIFIED_INDEPENDENT_STORAGE":
        parser.error("explicit independent storage verification required")
    identity = uuid.uuid4().hex
    enroll_directory(args.enroll_directory, identity)
    print(f"{IDENTITY_ENV_KEY}={identity}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
