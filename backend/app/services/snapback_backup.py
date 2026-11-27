"""Automatic backup, verification and restore of the Snapback prospective evidence database.

The prospective SQLite database is the authoritative record of frozen-runtime paper
evidence. It is backed up with SQLite's own online backup API rather than a byte copy,
so a snapshot taken while the runner holds an open WAL connection is still consistent.

Every backup directory carries:
    snapback_observations.db          consistent snapshot
    snapback_observations.db.sha256   checksum of those exact bytes
    freeze_record.txt                 frozen runtime identity at backup time
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional

log = logging.getLogger(__name__)

DB_FILENAME = "snapback_observations.db"
CHECKSUM_FILENAME = DB_FILENAME + ".sha256"
FREEZE_RECORD_FILENAME = "freeze_record.txt"

DEFAULT_KEEP_DAILY = 14
DEFAULT_KEEP_WEEKLY = 8


class BackupIntegrityError(Exception):
    """Raised when backup bytes do not match their recorded checksum."""


@dataclass(frozen=True)
class BackupArtifact:
    directory: Path
    db_path: Path
    checksum_path: Path
    freeze_record_path: Optional[Path]
    checksum: str
    created_at: datetime


@dataclass
class PruneResult:
    removed_count: int = 0
    removed: List[str] = field(default_factory=list)
    kept: List[str] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _open_source_readonly(source_db: Path) -> sqlite3.Connection:
    """Open the live database for reading without writing to it where possible."""
    uri = f"file:{source_db}?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True)
    except sqlite3.OperationalError:
        # A WAL database may refuse a read-only open when shared-memory cannot be
        # attached. Fall back to a normal connection; the backup path never writes.
        return sqlite3.connect(str(source_db))


def create_backup(
    *,
    source_db: Path,
    backup_root: Path,
    freeze_record: Optional[Path] = None,
    now: Optional[datetime] = None,
) -> BackupArtifact:
    """Take a consistent snapshot of the prospective database into backup_root/<date>/."""
    source_db = Path(source_db)
    backup_root = Path(backup_root)
    now = now or datetime.now(timezone.utc)

    if not source_db.exists():
        raise FileNotFoundError(f"Snapback prospective database not found: {source_db}")

    directory = backup_root / now.date().isoformat()
    directory.mkdir(parents=True, exist_ok=True)

    db_path = directory / DB_FILENAME
    tmp_path = directory / (DB_FILENAME + ".partial")
    if tmp_path.exists():
        tmp_path.unlink()

    src = _open_source_readonly(source_db)
    try:
        dst = sqlite3.connect(str(tmp_path))
        try:
            src.backup(dst)
            integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            dst.close()
    finally:
        src.close()

    if integrity != "ok":
        tmp_path.unlink(missing_ok=True)
        raise BackupIntegrityError(
            f"Snapshot of {source_db} failed integrity_check: {integrity}"
        )

    os.replace(tmp_path, db_path)

    checksum = sha256_file(db_path)
    checksum_path = directory / CHECKSUM_FILENAME
    checksum_path.write_text(checksum + "\n", encoding="utf-8")

    freeze_record_path: Optional[Path] = None
    if freeze_record is not None and Path(freeze_record).exists():
        freeze_record_path = directory / FREEZE_RECORD_FILENAME
        shutil.copyfile(Path(freeze_record), freeze_record_path)

    log.info("Snapback evidence backup written to %s (sha256=%s)", db_path, checksum[:16])

    return BackupArtifact(
        directory=directory,
        db_path=db_path,
        checksum_path=checksum_path,
        freeze_record_path=freeze_record_path,
        checksum=checksum,
        created_at=now,
    )


def _expected_checksum(checksum_path: Path) -> str | None:
    """Return a valid recorded SHA-256, or no usable evidence."""
    try:
        fields = Path(checksum_path).read_text(encoding="utf-8").split()
    except (OSError, UnicodeError):
        return None
    if not fields:
        return None
    expected = fields[0].lower()
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        return None
    return expected


def verify_backup(backup_db: Path, checksum_path: Path) -> bool:
    """Return True only when readable backup bytes match a valid recorded checksum."""
    expected = _expected_checksum(checksum_path)
    if expected is None:
        return False
    try:
        return sha256_file(Path(backup_db)) == expected
    except OSError:
        return False


def _restore_file_identity(path: Path) -> tuple[int, ...] | None:
    """Observe a standalone regular file; refuse sidecars and symbolic links."""
    if path.is_symlink():
        raise BackupIntegrityError(f"Restore path is a symbolic link: {path}")
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise BackupIntegrityError(f"SQLite sidecar present: {sidecar}; stop writers and obtain a standalone file")
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    import stat
    if not stat.S_ISREG(info.st_mode):
        raise BackupIntegrityError(f"Restore path is not a regular file: {path}")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def restore_backup(
    *,
    backup_db: Path,
    checksum_path: Path,
    destination_db: Path,
) -> Path:
    """Restore a verified backup over destination_db.

    This is an offline operation: callers must stop all destination writers.
    The checksum, standalone file identity and destination stability are checked
    before replacement. Sidecar checks do not prove that every writer is stopped.
    """
    backup_db = Path(backup_db)
    destination_db = Path(destination_db)
    source_identity = _restore_file_identity(backup_db)
    destination_identity = _restore_file_identity(destination_db)
    if source_identity is None:
        raise BackupIntegrityError("Backup missing; destination left untouched")
    if (backup_db.resolve() == destination_db.resolve()
            or (destination_identity is not None
                and source_identity[:2] == destination_identity[:2])):
        raise BackupIntegrityError("Backup and destination identify the same file")
    if checksum_path.resolve() == destination_db.resolve():
        raise BackupIntegrityError("Checksum and destination identify the same path")

    expected = _expected_checksum(checksum_path)
    if expected is None:
        raise BackupIntegrityError("Missing or malformed backup checksum; destination left untouched")
    try:
        original_matches = sha256_file(backup_db) == expected
    except OSError as exc:
        raise BackupIntegrityError("Backup unreadable; destination left untouched") from exc
    if not original_matches:
        raise BackupIntegrityError(
            f"Backup {backup_db} failed checksum verification; destination left untouched"
        )

    destination_db.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=destination_db.name + ".restore.", dir=str(destination_db.parent)
    )
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        shutil.copyfile(backup_db, tmp_path)
        # The source can change between its initial verification and copy.
        # Certify the bytes to be installed against the captured checksum.
        if sha256_file(tmp_path) != expected:
            raise BackupIntegrityError("Staged backup checksum mismatch; destination left untouched")
        conn = sqlite3.connect(tmp_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            conn.close()
        if integrity != "ok":
            raise BackupIntegrityError(
                f"Restored copy of {backup_db} failed integrity_check: {integrity}"
            )
        with tmp_path.open("rb") as handle:
            os.fsync(handle.fileno())
        if _restore_file_identity(backup_db) != source_identity:
            raise BackupIntegrityError("Backup changed during restore; destination left untouched")
        if _restore_file_identity(destination_db) != destination_identity:
            raise BackupIntegrityError("Destination changed during restore; destination left untouched")
        os.replace(tmp_path, destination_db)
        # The file and its directory entry both need persistence. A failure
        # here means installation durability is unknown, not a verified restore.
        dir_fd = os.open(destination_db.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    log.info("Restored Snapback evidence database from %s to %s", backup_db, destination_db)
    return destination_db


def _parse_backup_date(name: str) -> Optional[date]:
    try:
        return date.fromisoformat(name)
    except ValueError:
        return None


def prune_backups(
    *,
    backup_root: Path,
    keep_daily: int = DEFAULT_KEEP_DAILY,
    keep_weekly: int = DEFAULT_KEEP_WEEKLY,
    now: Optional[datetime] = None,
) -> PruneResult:
    """Keep the latest `keep_daily` daily backups plus `keep_weekly` weekly backups."""
    backup_root = Path(backup_root)
    result = PruneResult()
    if not backup_root.exists():
        return result

    dated = []
    for entry in backup_root.iterdir():
        if not entry.is_dir():
            continue
        d = _parse_backup_date(entry.name)
        if d is not None:
            dated.append((d, entry))

    dated.sort(key=lambda item: item[0], reverse=True)

    keep: set = {entry for _, entry in dated[: max(0, keep_daily)]}

    # Weekly retention over the older history: newest backup of each ISO week.
    seen_weeks: set = set()
    for d, entry in dated[max(0, keep_daily) :]:
        if len(seen_weeks) >= max(0, keep_weekly):
            break
        iso_week = d.isocalendar()[:2]
        if iso_week in seen_weeks:
            continue
        seen_weeks.add(iso_week)
        keep.add(entry)

    for _, entry in dated:
        if entry in keep:
            result.kept.append(entry.name)
            continue
        shutil.rmtree(entry)
        result.removed.append(entry.name)

    result.removed_count = len(result.removed)
    return result
