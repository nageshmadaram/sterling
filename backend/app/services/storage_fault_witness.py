"""Optional independent, cross-process storage-fault latch.

Each incident owns a unique marker. Only its originating process may remove it
after reopening SQLite and establishing durable SAFE_MODE. An abandoned marker
requires offline operator recovery; a different process must not clear it.
"""
from __future__ import annotations

import os
import re
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path

ENV_KEY = "STERLING_STORAGE_FAULT_WITNESS_DIR"
IDENTITY_ENV_KEY = "STERLING_STORAGE_FAULT_WITNESS_ID"
IDENTITY_FILE = ".sterling-storage-witness-id"


def _require_current_directory(path: Path, fd: int) -> None:
    opened = os.fstat(fd)
    current = os.stat(path, follow_symlinks=False)
    if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino):
        raise ValueError("independent storage fault witness directory changed")


def _require_identity(directory_fd: int, identity: str) -> None:
    # Never provision at runtime: a missing volume can leave an empty directory.
    fd = os.open(IDENTITY_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("invalid independent storage fault witness identity file")
        if os.read(fd, 34) != (identity + "\n").encode("ascii"):
            raise ValueError("independent storage fault witness identity mismatch")
    finally:
        os.close(fd)


@contextmanager
def _verified_directory():
    configured = os.environ.get(ENV_KEY)
    identity = os.environ.get(IDENTITY_ENV_KEY)
    if configured is None and identity is None:
        yield None
        return
    if not configured or not identity or not re.fullmatch(r"[0-9a-f]{32}", identity):
        raise ValueError("independent storage fault witness identity not configured")
    path = Path(configured)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("independent storage fault witness directory unavailable")
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _require_identity(fd, identity)
        _require_current_directory(path, fd)
        yield path, fd
        # Reject a change detected during the operation; never reopen the
        # configured path for marker I/O or directory fsync.
        if os.environ.get(ENV_KEY) != configured or os.environ.get(IDENTITY_ENV_KEY) != identity:
            raise ValueError("storage fault witness configuration changed")
        _require_identity(fd, identity)
        _require_current_directory(path, fd)
    finally:
        os.close(fd)


def root() -> Path | None:
    with _verified_directory() as directory:
        return directory[0] if directory is not None else None


def begin() -> str | None:
    with _verified_directory() as directory:
        if directory is None:
            return None
        path, directory_fd = directory
        name = "storage-fault-" + uuid.uuid4().hex + ".pending"
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
        try:
            os.write(fd, b"unresolved storage fault\n")
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(directory_fd)
        return str(path / name)


def blocker() -> str:
    """Any pending marker (even malformed) blocks all cooperating readers."""
    try:
        with _verified_directory() as directory:
            if directory is not None:
                _, directory_fd = directory
                with os.scandir(directory_fd) as entries:
                    if any(e.name.startswith("storage-fault-") and e.name.endswith(".pending")
                           for e in entries):
                        return "independent storage fault witness remains pending"
            return ""
    except (OSError, ValueError) as exc:
        return f"independent storage fault witness unavailable ({type(exc).__name__})"


def finish(marker: str | None) -> None:
    """Remove only the incident marker passed by its owner after durable halt."""
    if marker is None:
        return
    with _verified_directory() as directory:
        path = Path(marker)
        if directory is None or path.parent != directory[0]:
            raise ValueError("storage fault witness configuration changed")
        if not path.name.startswith("storage-fault-") or not path.name.endswith(".pending"):
            raise ValueError("invalid storage fault witness identity")
        os.unlink(path.name, dir_fd=directory[1])
        os.fsync(directory[1])
