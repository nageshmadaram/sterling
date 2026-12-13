"""Bound admission to managed transient storage; never delete historical evidence."""
import os
from pathlib import Path
import stat

GIB = 1024**3
DEFAULT_LIMIT = 2 * GIB


def allocated_bytes(root):
    """Count allocated blocks without following symlinks or double-counting links."""
    root = Path(root)
    if root.is_symlink():
        raise ValueError("scratch root is a symlink")
    if not root.exists():
        return 0
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("scratch root is not a directory")
    device = info.st_dev
    seen = set()
    pending = [root]
    total = 0
    while pending:
        path = pending.pop()
        info = path.lstat()
        if info.st_dev != device:
            raise ValueError("scratch contains another filesystem")
        identity = (info.st_dev, info.st_ino)
        if identity in seen:
            continue
        seen.add(identity)
        total += info.st_blocks * 512
        if stat.S_ISDIR(info.st_mode):
            with os.scandir(path) as entries:
                pending.extend(Path(entry.path) for entry in entries)
    return total


def require_scratch_budget(root, limit=DEFAULT_LIMIT):
    if type(limit) is not int or limit <= 0:
        raise ValueError("positive scratch budget required")
    used = allocated_bytes(root)
    if used >= limit:
        raise ValueError("transient storage budget exhausted; preserve and review")
    return used
