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


def root() -> Path | None:
    configured = os.environ.get(ENV_KEY)
    if not configured:
        return None
    path = Path(configured)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("independent storage fault witness directory unavailable")
    return path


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
