"""Independent drawdown record witness, explicitly enrolled by an operator.

Only configured installations use this extra authority. Keep its directory
outside the database restore scope, on independently retained storage. Never
re-enroll or restore it from the same snapshot to conceal a mismatch.
"""
from __future__ import annotations

import hashlib
import os
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path

ENV_KEY = "STERLING_DRAWDOWN_WITNESS_DIR"


def configured_root() -> Path | None:
    configured = os.environ.get(ENV_KEY)
    if not configured:
        return None
    root = Path(configured)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("drawdown witness directory unavailable")
    return root


def _path(root: Path, key: str) -> Path:
    return root / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".sha256")


def _digest(raw: str | None) -> str:
    if raw is None:
        return "absent"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@contextmanager
def _open_directory(root: Path):
    if not root.is_absolute():
        raise ValueError("drawdown witness directory unavailable")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _require_directory(root, fd)
        yield fd
        _require_directory(root, fd)
    finally:
        os.close(fd)


def _require_directory(root: Path, fd: int) -> None:
    opened = os.fstat(fd)
    current = root.lstat()
    if not stat.S_ISDIR(current.st_mode) or (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
        raise ValueError("drawdown witness directory changed")


def _read_witness(path: Path, directory_fd: int) -> bytes:
    """Read only a bounded, regular, non-symlinked digest record."""
    fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 65:
            raise ValueError("invalid drawdown witness file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            value = handle.read(66)
        after = os.fstat(fd)
        current = os.stat(path.name, dir_fd=directory_fd, follow_symlinks=False)
        def identity(item):
            return (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        if identity(info) != identity(after) or identity(after) != identity(current):
            raise ValueError("drawdown witness changed during read")
        if len(value) > 65:
            raise ValueError("invalid drawdown witness file")
        return value
    finally:
        os.close(fd)


def _witness_snapshot(root: Path, directory_fd: int | None = None) -> dict[Path, bytes]:
    if directory_fd is None:
        with _open_directory(root) as fd:
            return _witness_snapshot(root, fd)
    files = {}
    _require_directory(root, directory_fd)
    with os.scandir(directory_fd) as entries:
        for entry in entries:
            if not entry.name.endswith(".sha256"):
                continue
            path = root / entry.name
            if len(path.stem) != 64 or any(c not in "0123456789abcdef" for c in path.stem):
                raise ValueError("invalid drawdown witness filename")
            files[path] = _read_witness(path, directory_fd)
    _require_directory(root, directory_fd)
    return files

def _verify(path: Path, raw: str | None, directory_fd: int) -> None:
    if _read_witness(path, directory_fd) != (_digest(raw) + "\n").encode("ascii"):
        raise ValueError("drawdown witness mismatch; controlled recovery required")


def verify(root: Path, key: str, raw: str | None) -> None:
    with _open_directory(root) as fd:
        _verify(_path(root, key), raw, fd)


def _write_new(name: str, raw: str | None, directory_fd: int) -> None:
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
    with os.fdopen(fd, "w", encoding="ascii") as fh:
        fh.write(_digest(raw) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def enroll(root: Path, key: str, raw: str | None) -> None:
    """Create an initial witness once; callers must verify the offline baseline."""
    path = _path(root, key)
    with _open_directory(root) as fd:
        _write_new(path.name, raw, fd)
        os.fsync(fd)
        _verify(path, raw, fd)


def advance(root: Path, key: str, expected: str | None, payload: str) -> None:
    """Advance before DB commit, while its writer transaction is held.

    A crash or rollback between stores leaves a mismatch that blocks admission.
    Never auto-repair a mismatch, even if the database is otherwise healthy.
    """
    path = _path(root, key)
    with _open_directory(root) as fd:
        _verify(path, expected, fd)
        staging = path.name + "." + uuid.uuid4().hex
        # Exclusive creation must succeed before cleanup owns the staging name.
        stage_fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(stage_fd, "w", encoding="ascii") as fh:
                fh.write(_digest(payload) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            _require_directory(root, fd)
            _verify(path, expected, fd)
            os.replace(staging, path.name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
            _verify(path, payload, fd)
        finally:
            try:
                os.unlink(staging, dir_fd=fd)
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


def _require_no_sidecars(database: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            Path(str(database) + suffix).lstat()
        except FileNotFoundError:
            continue
        raise ValueError("restore candidate has SQLite sidecars; use an offline standalone backup")


def _candidate_identity(database: Path) -> tuple[tuple[int, ...], str]:
    """Certify the standalone file, never a view incorporating live sidecars."""
    if not database.is_absolute() or database.is_symlink() or not database.is_file():
        raise ValueError("restore candidate must be an existing absolute regular file")
    _require_no_sidecars(database)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    fd = os.open(database, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("restore candidate must be a regular file")
        digest = hashlib.sha256()
        with os.fdopen(fd, "rb", closefd=False) as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        after = os.fstat(fd)
        current = database.lstat()
        if identity(before) != identity(after) or identity(after) != identity(current):
            raise ValueError("restore candidate changed during fingerprinting")
        _require_no_sidecars(database)
        return identity(after), digest.hexdigest()
    finally:
        os.close(fd)


def enroll_candidate(database: Path, root: Path, uid: str) -> str:
    """Create a witness only from a stable, independently reconciled baseline."""
    import sqlite3

    if not uid or uid != uid.strip():
        raise ValueError("provide an exact nonempty uid")
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ValueError("drawdown witness directory unavailable")
    with _open_directory(root) as fd:
        baseline = _candidate_identity(database)
        key = "kite_engine_drawdown_" + uid
        marker_key = "kite_engine_breaker_initialized_" + uid
        conn = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            conn.execute("BEGIN")
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("database integrity check failed")
            row = conn.execute("SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
            marker = conn.execute("SELECT value FROM system_config WHERE key=?", (marker_key,)).fetchone()
            if marker is not None and (marker[0] not in ("1", "external-v1") or row is None):
                raise ValueError("invalid or missing initialized drawdown record")
            if marker is not None and marker[0] == "external-v1":
                raise ValueError("record already requires independent witness; preserve and recover the original witness")
            raw = None if row is None else row[0]
            if row is not None and (not isinstance(raw, str) or not raw):
                raise ValueError("invalid drawdown record")
        finally:
            conn.close()
        if _candidate_identity(database) != baseline:
            raise ValueError("enrollment candidate changed before witness creation")
        _require_directory(root, fd)
        path = _path(root, key)
        _write_new(path.name, raw, fd)
        os.fsync(fd)
        # Never erase a newly created witness on an ambiguous cross-store result.
        # Retain it for investigation, but do not report successful enrollment.
        if _candidate_identity(database) != baseline:
            raise ValueError("enrollment candidate changed after witness creation; preserve evidence")
        _verify(path, raw, fd)
        return baseline[1]


def verify_restore_candidate(database: Path, root: Path) -> dict[str, int | str]:
    """Read-only preflight against all independently retained witness records.

    A witness for a previously persisted record missing from the candidate is
    a mismatch even when the candidate has also lost its initialization marker.
    This is drawdown coverage, not whole-database freshness certification.
    """
    import sqlite3

    with _open_directory(root) as fd:
        identity, digest = _candidate_identity(database)
        conn = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            # Keep the integrity check and row scan in one read transaction.
            conn.execute("BEGIN")
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("restore candidate integrity check failed")
            rows = dict(conn.execute(
                "SELECT key,value FROM system_config WHERE key LIKE ? OR key LIKE ?",
                ("kite_engine_drawdown_%", "kite_engine_breaker_initialized_%"),
            ))
        finally:
            conn.close()

        prefix = "kite_engine_drawdown_"
        marker_prefix = "kite_engine_breaker_initialized_"
        records = {k: v for k, v in rows.items() if k.startswith(prefix)}
        for key, value in rows.items():
            if key.startswith(marker_prefix):
                record_key = prefix + key[len(marker_prefix):]
                if value not in ("1", "external-v1") or record_key not in records:
                    raise ValueError("restore candidate contains invalid initialized drawdown record")

        files = _witness_snapshot(root, fd)
        if not files:
            raise ValueError("no independent witnesses; restore freshness unverified")
        matched = set()
        for key, raw in records.items():
            if not isinstance(raw, str) or not raw:
                raise ValueError("restore candidate contains invalid drawdown record")
            path = _path(root, key)
            if path not in files:
                raise FileNotFoundError("restore candidate record has no independent witness")
            if files[path] != (_digest(raw) + "\n").encode("ascii"):
                raise ValueError("drawdown witness mismatch; controlled recovery required")
            matched.add(path)
        absent = 0
        for path in files.keys() - matched:
            # An explicitly enrolled absent baseline has never held a drawdown
            # record. Every other unmatched witness proves missing candidate data.
            if files[path] != b"absent\n":
                raise ValueError("restore candidate omits an independently witnessed drawdown record")
            absent += 1
        if _candidate_identity(database) != (identity, digest):
            raise ValueError("restore candidate changed during verification")
        if _witness_snapshot(root, fd) != files:
            raise ValueError("independent witnesses changed during verification")
        return {"matched_records": len(matched), "enrolled_absent": absent,
                "candidate_sha256": digest}


def main() -> int:
    """Offline, create-only enrollment. Never rewrites an existing witness."""
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--witness-dir", required=True, type=Path)
    parser.add_argument("--verify-restore", action="store_true",
                        help="read-only preflight; do not enroll or restore")
    parser.add_argument("--uid")
    parser.add_argument("--confirm",
                        help="STOPPED_AND_RECONCILED_BASELINE")
    args = parser.parse_args()
    if args.verify_restore:
        if args.uid is not None or args.confirm is not None:
            parser.error("--verify-restore cannot be combined with enrollment arguments")
        import json

        print(json.dumps(verify_restore_candidate(args.database, args.witness_dir), sort_keys=True))
        return 0
    if args.uid is None:
        parser.error("--uid is required for enrollment")
    if args.confirm != "STOPPED_AND_RECONCILED_BASELINE":
        parser.error("explicit confirmation of stopped services and reconciled baseline required")
    if not args.uid.strip() or args.uid != args.uid.strip():
        parser.error("provide an exact nonempty uid")
    digest = enroll_candidate(args.database, args.witness_dir, args.uid)
    print("Independent witness enrolled; all other safety restrictions remain in force.")
    print("candidate_sha256=" + digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
