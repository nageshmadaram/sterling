"""Independent drawdown record witness, explicitly enrolled by an operator.

Only configured installations use this extra authority. Keep its directory
outside the database restore scope, on independently retained storage. Never
re-enroll or restore it from the same snapshot to conceal a mismatch.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

ENV_KEY = "STERLING_DRAWDOWN_WITNESS_DIR"


def configured_root() -> Path | None:
    configured = os.environ.get(ENV_KEY)
    if not configured:
        return None
    root = Path(configured)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("drawdown witness directory unavailable")
    return root


def _path(root: Path, key: str) -> Path:
    return root / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".sha256")


def _digest(raw: str | None) -> str:
    if raw is None:
        return "absent"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify(root: Path, key: str, raw: str | None) -> None:
    if _path(root, key).read_text(encoding="ascii") != _digest(raw) + "\n":
        raise ValueError("drawdown witness mismatch; controlled recovery required")


def _sync_directory(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def enroll(root: Path, key: str, raw: str | None) -> None:
    """Create an initial witness once; callers must verify the offline baseline."""
    path = _path(root, key)
    with path.open("x", encoding="ascii") as fh:
        fh.write(_digest(raw) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    _sync_directory(root)


def advance(root: Path, key: str, expected: str | None, payload: str) -> None:
    """Advance before DB commit, while its writer transaction is held.

    A crash or rollback between stores leaves a mismatch that blocks admission.
    Never auto-repair a mismatch, even if the database is otherwise healthy.
    """
    verify(root, key, expected)
    path = _path(root, key)
    fd, staging = tempfile.mkstemp(prefix=path.name + ".", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(_digest(payload) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(staging, path)
        _sync_directory(root)
        verify(root, key, payload)
    finally:
        try:
            os.unlink(staging)
        except FileNotFoundError:
            pass


def verify_configured(key: str, raw: str | None) -> None:
    root = configured_root()
    if root is not None:
        verify(root, key, raw)


def advance_configured(key: str, expected: str | None, payload: str) -> None:
    root = configured_root()
    if root is not None:
        advance(root, key, expected, payload)
