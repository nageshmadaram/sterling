"""Explicit SD-first research storage selection; never migrates existing data."""
import os
import shutil
import subprocess
from pathlib import Path

SD_RESERVE = 2 * 1024**3
ROOT_RESERVE = 10 * 1024**3


def _mount(path):
    return subprocess.check_output(
        ["findmnt", "-rn", "-o", "TARGET", "-T", str(path)],
        text=True).strip()


def _private(path):
    s = path.stat()
    if not path.is_dir() or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("private research directory required")


def root_workspace():
    p = Path.home() / ".local/share/sterling-research"
    if p.resolve() != p:
        raise ValueError("root workspace must not be a symlink")
    ancestor = p
    while not ancestor.exists():
        ancestor = ancestor.parent
    if _mount(ancestor) != "/" or ancestor.stat().st_dev != Path("/").stat().st_dev:
        raise ValueError("root workspace must be on root filesystem")
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private(p)
    return p


def validate(path, *, exists=False):
    """Validate location without imposing a write reserve on read-only inputs."""
    p = Path(path)
    if not p.is_absolute() or p.resolve() != p:
        raise ValueError("canonical absolute research path required")
    if exists and not p.exists():
        raise ValueError("required research path missing")
    ancestor = p
    while not ancestor.exists():
        ancestor = ancestor.parent
    raw = os.environ.get("STERLING_CARD")
    if raw and p.is_relative_to(Path(raw)):
        card = Path(raw)
        if (not card.is_mount() or card.resolve() != card
                or _mount(ancestor) != str(card)
                or ancestor.stat().st_dev != card.stat().st_dev):
            raise ValueError("SD mount unavailable or mismatched")
        return p, SD_RESERVE
    root = Path.home() / ".local/share/sterling-research"
    if not p.is_relative_to(root):
        raise ValueError("path outside authorized research storage")
    root = root_workspace()
    if (not p.is_relative_to(root) or _mount(ancestor) != "/"
            or ancestor.stat().st_dev != root.stat().st_dev):
        raise ValueError("path outside authorized research storage")
    return p, ROOT_RESERVE


def guard_write(path, reserve=SD_RESERVE, extra=0):
    if type(reserve) is not int or reserve < SD_RESERVE or type(extra) is not int or extra < 0:
        raise ValueError("invalid storage budget")
    p, floor = validate(path)
    ancestor = p
    while not ancestor.exists():
        ancestor = ancestor.parent
    if not os.access(ancestor, os.W_OK) or shutil.disk_usage(ancestor).free < max(floor, reserve) + extra:
        raise ValueError("research storage reserve insufficient")
    return p


def select_new(relative, *, expected_bytes=0, reserve=SD_RESERVE):
    """Select an unused destination; SD first, root second. No data migration."""
    relative = Path(relative)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("relative research destination required")
    raw = os.environ.get("STERLING_WORK")
    candidates = []
    if raw and os.environ.get("STERLING_CARD"):
        work = Path(raw)
        if work.is_relative_to(Path(os.environ["STERLING_CARD"])):
            candidates.append(work)
    errors = []
    candidates.append(Path.home()/".local/share/sterling-research")
    if any((base / relative).exists() or (base / relative).is_symlink() for base in candidates):
        raise FileExistsError("research destination already exists on a candidate filesystem")
    for base in candidates:
        p = base / relative
        try:
            guard_write(p, reserve, expected_bytes)
            if p.exists():
                raise FileExistsError("destination already exists")
            p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _private(p.parent)
            guard_write(p, reserve, expected_bytes)
            return p
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            errors.append(str(exc))
    raise ValueError("no eligible research destination: " + "; ".join(errors))
