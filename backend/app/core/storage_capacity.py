"""Admission checks before large temporary allocations; never deletes data."""
from pathlib import Path
import shutil

DEFAULT_RESERVE = 2 * 1024**3


def require_capacity(requirements, *, reserve=DEFAULT_RESERVE, label="STORAGE_CAPACITY"):
    if type(reserve) is not int or reserve < 0:
        raise ValueError("Invalid capacity reserve")
    devices = {}
    for path, size in requirements:
        if type(size) is not int or size < 0:
            raise ValueError("Unknown or invalid allocation size")
        path = Path(path).absolute()
        while not path.exists():
            path = path.parent
        device = path.stat().st_dev
        previous = devices.get(device, (path, 0))
        devices[device] = (path, previous[1] + size)
    for path, size in devices.values():
        free = shutil.disk_usage(path).free
        if free < size + reserve:
            raise RuntimeError(f"{label}: {path}: available={free} required={size + reserve}; allocation refused")
