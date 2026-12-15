"""Admission checks before large temporary allocations; never deletes data."""
from pathlib import Path
import shutil
import os
import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

DEFAULT_RESERVE = 2 * 1024**3



def capture_reservation(device):
    """Protect an explicitly authorized dated capture budget from other allocations."""
    name = os.environ.get("STERLING_PHP_CAPTURE_PLAN")
    if not name:
        return 0
    plan = json.loads(Path(name).read_text())
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if plan.get("authorized") is not True or plan.get("day") != now.date().isoformat() or now.time() > time(16, 45):
        return 0
    budget = plan.get("budget_bytes", 0)
    if type(budget) is not int or not 0 <= budget <= 2 * 1024**3:
        raise ValueError("invalid capture storage reservation")
    target = Path(plan["output"])
    while not target.exists():
        target = target.parent
    return budget if target.stat().st_dev == device else 0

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
    for device, (path, size) in devices.items():
        free = shutil.disk_usage(path).free
        protected = reserve + capture_reservation(device)
        if free < size + protected:
            raise RuntimeError(f"{label}: {path}: available={free} required={size + protected}; allocation refused")
