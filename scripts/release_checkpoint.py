"""Atomic observations of presentation deployment phases, not authorization.

A checkpoint never permits skipping live identity or safety checks. It lets
an operator distinguish an installed release from an unverified public route.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

SHA = re.compile(r"[a-f0-9]{40}")
PHASES = frozenset({
    "preflight", "staged", "activating", "local_verified",
    "public_unverified", "verified", "blocked",
})


@contextmanager
def web_release_lock(state: Path):
    if state.is_symlink() or not state.is_dir():
        raise ValueError("Web release state directory is not trusted")
    fd = os.open(state / "release-v2.lock",
                 os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise ValueError("Unsafe web release lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another web release operation holds the lock") from None
        os.fchmod(fd, 0o600)
        yield
    finally:
        os.close(fd)


def record(state: Path, target: str, backend: str, phase: str) -> Path:
    if not SHA.fullmatch(target) or not SHA.fullmatch(backend) or phase not in PHASES:
        raise ValueError("Invalid release checkpoint identity or phase")
    if state.is_symlink() or not state.is_dir():
        raise ValueError("Web release state directory is not trusted")
    directory = state / "release-checkpoints"
    directory.mkdir(mode=0o700, exist_ok=True)
    st = directory.lstat()
    if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
            or st.st_mode & 0o077):
        raise ValueError("Unsafe release checkpoint directory")
    path = directory / (target + ".json")
    payload = {
        "schema": 1,
        "observed_at_unix_ms": int(time.time() * 1000),
        "target": target,
        "backend": backend,
        "phase": phase,
        "authorizes_new_entries": False,
    }
    fd, name = tempfile.mkstemp(prefix=".checkpoint-", dir=directory)
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(payload, out, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
        dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return path
