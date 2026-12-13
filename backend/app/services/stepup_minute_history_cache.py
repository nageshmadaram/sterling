"""Private, bounded cache of completed legacy minute-close reconstruction only.

Never used for live signals, actual Unified qualification, or option fills.
A missing/unverified card disables the cache rather than using the root disk.
"""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

from app.core.runtime_identity import running_sha
from app.services import stepup_next_observed_history as storage

SCHEMA = "stepup-legacy-minute-cache-v1"
MAX_BYTES = 2 * 1024 * 1024


def _path(scope, day, *, create=False):
    storage._day(day)
    if not re.fullmatch(r"[0-9a-f]{24}", scope):
        raise ValueError("invalid cache scope")
    marker = Path.home() / ".config/sterling/storage-card.json"
    if not marker.is_file():
        raise ValueError("card configuration required")
    root = storage.state_path("data")
    storage._verify_card_path(root)
    if create:
        root.mkdir(parents=True, exist_ok=True)
    for part in ("stepup-legacy-minute-cache", scope):
        root = root / part
        storage._verify_card_path(root)
        if create:
            root.mkdir(mode=0o700, exist_ok=True)
        st = root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise ValueError("unsafe minute cache directory")
    return root / (day + ".json")


def _valid(doc, scope, day, symbols, revision):
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("scope") != scope or doc.get("day") != day or doc.get("source_commit") != revision:
        raise ValueError("cache identity changed")
    records = doc.get("records")
    if not isinstance(records, dict) or set(records) != set(symbols):
        raise ValueError("incomplete minute cache")
    for rows in records.values():
        if not isinstance(rows, list) or any(
            not isinstance(r, dict) or r.get("evidence_kind") != "MINUTE_CLOSE_PROXY"
            or r.get("status") != "HISTORICAL" or r.get("replayed") is not True
            or r.get("data_eligible") is not False
            or not str(r.get("qualified_at", "")).startswith(day + "T")
            for r in rows
        ):
            raise ValueError("invalid minute records")
    return records


def load(scope, day, symbols):
    revision = running_sha()
    if not revision:
        return None
    try:
        path = _path(scope, day)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077 or st.st_size > MAX_BYTES:
                return None
            data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        return _valid(json.loads(data), scope, day, symbols, revision)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def save(scope, day, symbols, records):
    revision = running_sha()
    if not revision:
        return False
    doc = dict(schema=SCHEMA, scope=scope, day=day, source_commit=revision, records=records)
    temp = None
    try:
        _valid(doc, scope, day, symbols, revision)
        data = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
        if len(data) > MAX_BYTES:
            return False
        path = _path(scope, day, create=True)
        if shutil.disk_usage(path.parent).free < storage.MIN_FREE + len(data):
            return False
        # Prune only this cache's old date-named files; never touch evidence.
        cutoff = date.today() - timedelta(days=90)
        for entry in path.parent.glob("????-??-??.json"):
            try:
                if date.fromisoformat(entry.stem) < cutoff and entry.is_file() and not entry.is_symlink():
                    entry.unlink(missing_ok=True)
            except (ValueError, OSError):
                continue
        fd, temp = tempfile.mkstemp(prefix=".minute-", dir=path.parent)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        storage._verify_card_path(path)
        os.replace(temp, path)
        temp = None
        return True
    except (OSError, ValueError, TypeError, KeyError):
        return False
    finally:
        if temp:
            try:
                os.unlink(temp)
            except OSError:
                pass
