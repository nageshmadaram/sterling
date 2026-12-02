"""Restic-backed import of immutable Sterling recovery directories.

Consistent SQLite capture, immutable import, and isolated restore.
No live database deletion, pruning, or changes to execution controls.
"""
from __future__ import annotations

import errno
import hashlib
import fcntl
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import threading
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone

from app.core.backup_manifest import prove_restore, render_restore_proof

_ID = re.compile(r"[0-9a-f]{64}")
_LOG = logging.getLogger(__name__)
_JOB_OWNER = threading.local()


@contextmanager
def recovery_job_lock():
    """Serialize managed recovery operations for this Linux user.

    Abstract Unix sockets are released by the kernel on process exit and
    require no writes to a congested recovery filesystem. The lock is scoped
    to the current network namespace and UID. Nested synchronous calls in
    the owning thread share the lock; other threads/processes fail closed.
    """
    pid = os.getpid()
    if getattr(_JOB_OWNER, "pid", None) == pid:
        yield
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as guard:
        try:
            guard.bind(f"\x00sterling-recovery-job-v1-{os.getuid()}")
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                raise RuntimeError("Another managed recovery job is running") from exc
            raise
        _JOB_OWNER.pid = pid
        try:
            yield
        finally:
            del _JOB_OWNER.pid


def _phase(progress, name: str, started: float) -> None:
    message = f"Recovery phase: {name} | elapsed={time.monotonic() - started:.1f}s"
    if progress is None:
        _LOG.info(message)
    else:
        progress(message)


def _directory(path: Path) -> Path:
    path = Path(path).absolute()
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Expected an existing absolute directory without symlinks")
    return path


def _disjoint(a: Path, b: Path) -> None:
    if a == b or a in b.parents or b in a.parents:
        raise ValueError("Source, repository and scratch must not overlap")


def _inventory(root: Path) -> dict[str, tuple[str, int, str]]:
    """Hash all regular files, retain empty directory names, reject special files."""
    root = _directory(root)
    device = root.stat().st_dev
    result = {}
    def walk(directory):
        for p in sorted(directory.iterdir()):
            yield p
            if stat.S_ISDIR(p.lstat().st_mode):
                yield from walk(p)

    for p in walk(root):
        before = p.lstat()
        name = p.relative_to(root).as_posix()
        if before.st_dev != device:
            raise ValueError(f"Nested filesystem: {name}")
        if stat.S_ISDIR(before.st_mode):
            result[name] = ("directory", 0, "")
            continue
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f"Non-regular backup member: {name}")
        digest = hashlib.sha256()
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as source:
            opened = os.fstat(source.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                raise ValueError(f"Backup member replaced: {name}")
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
            after = os.fstat(source.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise ValueError(f"Backup member changed: {name}")
        result[name] = ("file", before.st_size, digest.hexdigest())
    return result


def _restic(repository: Path, password_file: Path, *args: str) -> str:
    env = os.environ.copy()
    # Explicit arguments prevent inherited repository/password selection.
    for key in ("RESTIC_REPOSITORY", "RESTIC_REPOSITORY_FILE",
                "RESTIC_PASSWORD", "RESTIC_PASSWORD_COMMAND", "RESTIC_PASSWORD_FILE"):
        env.pop(key, None)
    result = subprocess.run(
        ["restic", "--repo", str(repository), "--password-file",
         str(password_file), *args],
        env=env, text=True, capture_output=True, check=False,
        timeout=3600 if args[0] in ("backup", "restore", "copy") else 30,
    )
    if result.returncode:
        raise RuntimeError(f"Restic {args[0]} failed (exit {result.returncode})")
    return result.stdout


def _proof(source: Path, scratch: Path):
    with tempfile.TemporaryDirectory(prefix="proof-", dir=scratch) as temp:
        proof = prove_restore(source, destination=Path(temp))
        if not proof.passed or proof.failures:
            raise RuntimeError(render_restore_proof(proof))
        return proof


def _credentials(password_file: Path, *trees: Path) -> Path:
    password_file = Path(password_file).absolute()
    if (password_file.resolve(strict=True) != password_file
            or not password_file.is_file()
            or password_file.stat().st_uid != os.getuid()
            or password_file.stat().st_mode & 0o077):
        raise ValueError("Password file must be owned by the operator and private")
    for path in trees:
        if password_file == path or path in password_file.parents:
            raise ValueError("Password file must be outside backup and scratch trees")
    return password_file


def _private(path: Path) -> None:
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise ValueError("Scratch directory must be private")


def _encrypted_scratch(path: Path) -> None:
    """Fail closed when the private scratch directory is not on a dm-crypt mount."""
    _private(path)
    source = subprocess.run(
        ["findmnt", "-n", "-T", str(path), "-o", "SOURCE"],
        text=True, capture_output=True, check=True, timeout=10,
    ).stdout.strip()
    kind = subprocess.run(
        ["lsblk", "-dn", "-o", "TYPE", source],
        text=True, capture_output=True, check=True, timeout=10,
    ).stdout.strip()
    if kind != "crypt":
        raise ValueError("Recovery scratch must be on an encrypted mapped filesystem")


@recovery_job_lock()
def import_snapshot(source: Path, repository: Path, scratch: Path,
                    password_file: Path, *, progress=None) -> dict:
    """Import an offline historical backup; never remove or skip its proof."""
    return _import_snapshot(source, repository, scratch, password_file,
                            fresh_capture=False, progress=progress)


def _import_snapshot(source: Path, repository: Path, scratch: Path,
                     password_file: Path, *, fresh_capture: bool, progress=None) -> dict:
    """Only the internal fresh-capture path may defer proof until after import.

    Fresh captures already ran SQLite integrity checks and generated manifests.
    Both paths must restore exact bytes and pass the full restored SQLite and
    release/coverage proof before any receipt or source cleanup is authorized.
    A failed fresh import can leave an unverified Restic object; it is never
    promoted to a verified receipt and the original staging remains.
    """
    started = time.monotonic()
    source, repository, scratch = map(_directory, (source, repository, scratch))
    for a, b in ((source, repository), (source, scratch), (repository, scratch)):
        _disjoint(a, b)
    password_file = _credentials(password_file, source, repository, scratch)
    _encrypted_scratch(scratch)
    if not (source / "manifest.json").is_file():
        raise ValueError("Sterling manifest missing")

    config = json.loads(_restic(repository, password_file, "cat", "config"))
    if config.get("version") != 2:
        raise ValueError("Restic format v2 required for compression")
    _phase(progress, "source inventory", started)
    before = _inventory(source)
    logical = sum(size for _, size, _ in before.values())
    # This private work directory shares its underlying filesystem with any
    # sibling capture or repository directory. Recheck after actual Restic growth.
    _require_capacity(((scratch, 2*logical), (repository, logical)), reserve=512*1024**2)
    if not fresh_capture:
        _phase(progress, "historical source restore proof", started)
        _proof(source, scratch)

    _phase(progress, "Restic deduplicated storage", started)
    output = _restic(repository, password_file, "backup", "--json", "--force",
                     "--tag", "sterling-recovery", "--", str(source))
    summaries = [item for item in map(json.loads, output.splitlines())
                 if item.get("message_type") == "summary"]
    if len(summaries) != 1:
        raise RuntimeError("Restic did not return a unique snapshot summary")
    short_id = summaries[0].get("snapshot_id", "")
    if not re.fullmatch(r"[0-9a-f]{8,64}", short_id):
        raise RuntimeError("Restic snapshot identity unavailable")
    snapshots = json.loads(_restic(repository, password_file,
                                   "snapshots", "--json", short_id))
    if len(snapshots) != 1 or not _ID.fullmatch(snapshots[0].get("id", "")):
        raise RuntimeError("Restic snapshot identity ambiguous")
    snapshot_id = snapshots[0]["id"]
    if snapshots[0].get("paths") != [str(source)]:
        raise RuntimeError("Unexpected Restic source path")
    _require_capacity(((scratch, 2*logical),), reserve=512*1024**2)
    _phase(progress, "Restic isolated materialization", started)
    with tempfile.TemporaryDirectory(prefix="restore-", dir=scratch) as temp:
        _restic(repository, password_file, "restore", snapshot_id, "--target", temp)
        restored = Path(temp) / source.relative_to("/")
        _phase(progress, "restored byte inventory comparison", started)
        if _inventory(restored) != before:
            raise RuntimeError("Restored content differs from source")
        _phase(progress, "restored database and release integrity proof", started)
        _proof(restored, scratch)
    _phase(progress, "original snapshot immutability recheck", started)
    if _inventory(source) != before:
        raise RuntimeError("Original snapshot changed during import")
    return {
        "snapshot_id": snapshot_id,
        "backup_id": source.name,
        "logical_bytes": sum(size for _, size, _ in before.values()),
        "restore_verified": True,
        "source_retained": True,
        "physical_bytes_added": summaries[0].get("data_added_packed"),
    }


def _capture_databases(state: Path) -> tuple[Path, ...]:
    """Select every present declared/registered database before doing any I/O.

    An explicit backup list remains strict. Only absent registry-defined
    optional databases may be omitted from the default declaration. Registered
    databases that exist must be captured even when an explicit list is used.
    Missing required databases, dangling links, resolver failures and basename
    collisions are errors, not permission to shrink a recovery point.
    """
    from app.core.backup_manifest import declared_databases, DEFAULT_DATABASE_ENV
    from app.core.backup_coverage import ArtifactKind, resolve_artifacts

    explicit = bool(os.environ.get(DEFAULT_DATABASE_ENV, "").strip())
    registered = {}
    for artifact, path in resolve_artifacts(state):
        if artifact.kind is not ArtifactKind.DATABASE:
            continue
        if path is None:
            raise ValueError(f"Cannot resolve database artifact: {artifact.name}")
        path = Path(path).expanduser()
        key = path.resolve(strict=False)
        previous = registered.get(key)
        registered[key] = (
            path,
            bool(artifact.required_before_live or (previous and previous[1])
                 or (artifact.name == "snapback_live_positions"
                     and (os.environ.get("STERLING_SNAPBACK_LIVE_DB") or "").strip())),
        )

    selected = {}
    names = {}

    def select(path: Path, *, required: bool) -> None:
        path = Path(path).expanduser()
        key = path.resolve(strict=False)
        try:
            info = path.stat()
        except FileNotFoundError:
            if required or path.is_symlink():
                raise FileNotFoundError(f"Required recovery database missing: {path}")
            return
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Recovery database is not a regular file: {path}")
        previous = names.get(path.name)
        if previous is not None and previous != key:
            raise ValueError(f"Recovery database basename collision: {path.name}")
        names[path.name] = key
        selected.setdefault(key, path)

    for path in declared_databases(state):
        key = Path(path).expanduser().resolve(strict=False)
        optional = key in registered and not registered[key][1]
        select(path, required=explicit or not optional)

    for path, required in registered.values():
        select(path, required=required)

    if not selected:
        raise ValueError("No production databases available for recovery")
    return tuple(selected.values())


# Reserve accounts for SQLite transient journals, manifests and filesystem overhead.
# Estimates are deliberately conservative, not guarantees against concurrent growth.
_SPACE_RESERVE = 1024**3


def _proof_scratch(repository, scratch, state, password_file):
    """Use an explicitly configured private encrypted verification directory."""
    value = os.environ.get("STERLING_RECOVERY_PROOF_SCRATCH", "").strip()
    proof = _directory(Path(value)) if value else scratch
    _encrypted_scratch(proof)
    _disjoint(repository, proof)
    _disjoint(state, proof)
    _credentials(password_file, state, repository, scratch, proof)
    if proof != scratch:
        _disjoint(scratch, proof)
    return proof


def _logical_estimate(state, databases):
    from app.core.backup_coverage import ArtifactKind, resolve_artifacts
    size = 0
    for path in databases:
        size += path.stat().st_size
        for suffix in ("-wal", "-journal"):
            sidecar = Path(str(path)+suffix)
            if sidecar.exists():
                size += sidecar.stat().st_size
    for artifact, path in resolve_artifacts(state):
        if path is None or not path.exists() or artifact.kind in (ArtifactKind.DATABASE, ArtifactKind.REFERENCED):
            continue
        if path.is_symlink():
            raise ValueError("Symlinked recovery artifact")
        if path.is_dir():
            for member in path.rglob("*"):
                if member.is_symlink():
                    raise ValueError("Symlinked recovery artifact member")
                if member.is_file():
                    size += member.stat().st_size
        else:
            size += path.stat().st_size
    return size


def _require_capacity(requirements, *, reserve=_SPACE_RESERVE):
    """Combine competing temporary allocations on the same filesystem."""
    devices = {}
    for path, size in requirements:
        device = path.stat().st_dev
        prior = devices.get(device, (path, 0))
        devices[device] = (path, prior[1] + size)
    for path, size in devices.values():
        free = shutil.disk_usage(path).free
        required = size + reserve
        if free < required:
            raise RuntimeError(
                f"RECOVERY_CAPACITY: {path}: available={free} required={required}; "
                "no new capture authorized")


@recovery_job_lock()
def capture_snapshot(repository: Path, scratch: Path, password_file: Path, *,
                     report_callback=None, required_db_name: str | None = None,
                     progress=None) -> dict:
    """Use the established SQLite online snapshot machinery, then import it.

    Temporary full materialization is necessary for consistent SQLite reads.
    It is removed only after the deduplicated recovery point passes restore.
    A failed capture is retained for inspection; it is not a verified snapshot.
    """
    started = time.monotonic()
    _phase(progress, "capture preflight", started)
    from app.core.backup_manifest import create_full_backup
    from app.core.state_paths import state_root

    repository, scratch = map(_directory, (repository, scratch))
    _disjoint(repository, scratch)
    state = state_root().resolve(strict=True)
    _disjoint(state, scratch)
    _disjoint(state, repository)
    _encrypted_scratch(scratch)
    from app.core.backup_coverage import resolve_artifacts
    for member in [*_capture_databases(state), *(p for _, p in resolve_artifacts(state) if p is not None)]:
        resolved = member.resolve(strict=False)
        _disjoint(resolved, scratch)
        _disjoint(resolved, repository)
    password_file = _credentials(password_file, repository, scratch, state)
    proof = _proof_scratch(repository, scratch, state, password_file)
    for member in [*_capture_databases(state), *(p for _, p in resolve_artifacts(state) if p is not None)]:
        _disjoint(member.resolve(strict=False), proof)
    with ExitStack() as locks:
        # Canonical path ordering prevents cross-configuration lock inversion.
        for path in sorted({scratch, proof}):
            locks.enter_context(capture_lock(path))
        # One failed capture blocks subsequent captures instead of filling storage.
        if any(scratch.glob("sterling-capture-*")):
            raise RuntimeError("Unresolved recovery staging exists; inspect it before retry")
        databases = _capture_databases(state)
        for member in databases:
            _disjoint(member.resolve(strict=True), scratch)
            _disjoint(member.resolve(strict=True), repository)
        # Budget one capture, two isolated verification copies, and one
        # conservative full repository increment (dedup savings not assumed).
        estimate = _logical_estimate(state, databases)
        _require_capacity(((scratch, estimate),))
        _require_capacity(((scratch, estimate), (proof, 2*estimate), (repository, estimate)),
                          reserve=512*1024**2)
        _phase(progress, "capacity preflight passed", started)
        staging = Path(tempfile.mkdtemp(prefix="sterling-capture-", dir=scratch))
        try:
            _phase(progress, "SQLite online capture and manifest", started)
            backup = create_full_backup(backup_root=staging, root=state, databases=databases)
            if backup.missing or backup.gaps:
                raise RuntimeError("Incomplete backup coverage")
            if _capture_databases(state) != databases:
                raise RuntimeError("Database inventory changed during capture")
            if required_db_name is not None:
                if Path(required_db_name).name != required_db_name:
                    raise ValueError("Expected database basename")
                if required_db_name not in backup.manifest.row_counts:
                    raise RuntimeError("Report source missing from verified snapshot")
            with tempfile.TemporaryDirectory(prefix="sterling-verify-", dir=proof) as work:
                result = _import_snapshot(backup.directory, repository, Path(work),
                                          password_file, fresh_capture=True,
                                          progress=progress)
            if report_callback is not None:
                if required_db_name is None:
                    raise ValueError("Report callback requires explicit database identity")
                _phase(progress, "daily report generation", started)
                report_callback(backup.directory / required_db_name)
            _phase(progress, "verified receipt and temporary cleanup", started)
            # Receipt is informational; never substitutes for fresh restore.
            write_receipt(repository, {**result, "source_kind": "temporary_capture"},
                          backup.manifest)
            shutil.rmtree(staging)
            result["source_retained"] = False
            result["temporary_capture_removed"] = True
            result["elapsed_seconds"] = round(time.monotonic() - started, 3)
            return result
        except Exception as exc:
            raise RuntimeError(f"Recovery capture failed; staging retained at {staging}: {exc}") from exc



@recovery_job_lock()
def materialize_snapshot(snapshot_id: str, repository: Path, scratch: Path,
                         password_file: Path, *, stamp_proof: bool = False) -> dict:
    """Restore exact immutable snapshot to a new private directory; never live."""
    if not _ID.fullmatch(snapshot_id):
        raise ValueError("A full snapshot ID is required")
    repository, scratch = map(_directory, (repository, scratch))
    _disjoint(repository, scratch)
    _encrypted_scratch(scratch)
    from app.core.state_paths import state_root
    _disjoint(state_root().resolve(strict=True), scratch)
    password_file = _credentials(password_file, repository, scratch)
    snapshots = json.loads(_restic(repository, password_file,
                                   "snapshots", "--json", snapshot_id))
    if (len(snapshots) != 1 or snapshots[0].get("id") != snapshot_id
            or "sterling-recovery" not in snapshots[0].get("tags", [])):
        raise ValueError("Unknown Sterling recovery snapshot")
    paths = snapshots[0].get("paths", [])
    if len(paths) != 1:
        raise ValueError("Unexpected recovery snapshot source list")
    original = Path(paths[0])
    if not original.is_absolute() or ".." in original.parts or original == Path("/"):
        raise ValueError("Unsafe recovery snapshot source path")
    # The mirror and manual callers reach this path without the capture
    # preflight. Use the exact snapshot's logical restore size, not the
    # compressed repository size. Materialization and application proof
    # coexist on scratch; retain the existing recovery-space reserve.
    stats = json.loads(_restic(repository, password_file, "stats",
                               "--mode", "restore-size", "--json", snapshot_id))
    logical = stats.get("total_size") if isinstance(stats, dict) else None
    if type(logical) is not int or logical <= 0:
        raise RuntimeError("RECOVERY_CAPACITY: snapshot restore size unavailable")
    _require_capacity(((scratch, 2 * logical),))
    target = Path(tempfile.mkdtemp(prefix="sterling-materialized-", dir=scratch))
    try:
        _restic(repository, password_file, "restore", snapshot_id, "--target", str(target))
        restored = target / original.relative_to("/")
        _inventory(restored)
        proof = _proof(restored, scratch)
        if stamp_proof:
            # Stamp only this disposable verified materialization, never the
            # immutable Restic object or original historical manifest.
            from app.core.backup_manifest import read_backup_manifest, record_restore_proof
            manifest_path = restored / "manifest.json"
            manifest = record_restore_proof(read_backup_manifest(manifest_path), proof)
            manifest_path.write_text(json.dumps(manifest.as_dict(), indent=2, sort_keys=True) + "\n")
        return {"snapshot_id": snapshot_id, "backup": str(restored),
                "restore_verified": True}
    except Exception as exc:
        raise RuntimeError(f"Materialization failed; inspect {target}: {exc}") from exc


def configured_recovery() -> tuple[Path, Path, Path] | None:
    """Explicit opt-in. Partial configuration must not fall back to full copies."""
    keys = ("STERLING_RECOVERY_REPOSITORY", "STERLING_RECOVERY_SCRATCH",
            "STERLING_RECOVERY_PASSWORD_FILE")
    values = [os.environ.get(key, "").strip() for key in keys]
    required = os.environ.get("STERLING_RECOVERY_REQUIRED", "").strip().lower()
    if required not in ("", "0", "false", "1", "true"):
        raise ValueError("Invalid STERLING_RECOVERY_REQUIRED value")
    if not any(values) and required not in ("1", "true"):
        return None
    if not all(values):
        raise ValueError("Incomplete deduplicated recovery configuration")
    repository, scratch = map(_directory, map(Path, values[:2]))
    _disjoint(repository, scratch)
    _encrypted_scratch(scratch)
    return repository, scratch, _credentials(Path(values[2]), repository, scratch)


@contextmanager
def capture_lock(scratch: Path):
    fd = os.open(scratch / ".sterling-capture.lock",
                 os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Invalid recovery lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another recovery capture is running") from exc
        yield
    finally:
        os.close(fd)


def write_receipt(repository: Path, result: dict, manifest) -> None:
    """Persist small informational receipt outside Restic's internal files."""
    from app.core.state_paths import state_root
    directory = state_root() / "data" / "manifests" / "recovery_receipts"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.resolve(strict=True) != directory.absolute():
        raise ValueError("Recovery receipt directory is symlinked")
    if not _ID.fullmatch(result["snapshot_id"]):
        raise ValueError("Invalid snapshot receipt ID")
    payload = {
        **result,
        "repository": str(repository),
        "release_sha": manifest.release_sha,
        "created_at": manifest.created_at,
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }
    fd, name = tempfile.mkstemp(prefix=".receipt-", dir=directory)
    try:
        with os.fdopen(fd, "w") as file:
            json.dump(payload, file, sort_keys=True)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, directory / (result["snapshot_id"] + ".json"))
        dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        Path(name).unlink(missing_ok=True)


def latest_receipt(repository: Path) -> dict:
    """Latest locally recorded capture, not a fresh restore or entry authority."""
    from app.core.state_paths import state_root
    directory = state_root() / "data" / "manifests" / "recovery_receipts"
    if not directory.is_dir() or directory.resolve(strict=True) != directory.absolute():
        raise RuntimeError("No trusted recovery receipt directory")
    candidates = []
    for path in directory.glob("*.json"):
        if path.is_symlink() or not _ID.fullmatch(path.stem):
            continue
        try:
            payload = json.loads(path.read_text())
            if (payload.get("snapshot_id") != path.stem
                    or payload.get("repository") != str(repository)
                    or payload.get("restore_verified") is not True):
                continue
            created = datetime.fromisoformat(payload["created_at"])
            verified = datetime.fromisoformat(payload["verified_at"])
            if created.tzinfo is None or verified.tzinfo is None:
                continue
            if not created <= verified <= datetime.now(timezone.utc):
                continue
            candidates.append((created, verified, path.stem, payload))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    if not candidates:
        raise RuntimeError("No verified recovery receipt for configured repository")
    return max(candidates, key=lambda row: row[:3])[3]


def recovery_age() -> tuple[bool | None, str] | None:
    """Informational age of a verified capture; availability is checked live."""
    from app.core.backup_manifest import MAX_BACKUP_AGE
    try:
        configured = configured_recovery()
        if configured is None:
            return None
        repository, _, password = configured
        receipt = latest_receipt(repository)
        snapshots = json.loads(_restic(repository, password, "snapshots", "--json",
                                       receipt["snapshot_id"]))
        if (len(snapshots) != 1 or snapshots[0].get("id") != receipt["snapshot_id"]
                or "sterling-recovery" not in snapshots[0].get("tags", [])):
            return False, "Recorded recovery snapshot is missing"
        age = datetime.now(timezone.utc) - datetime.fromisoformat(receipt["created_at"])
        return age <= MAX_BACKUP_AGE, (
            f"Deduplicated recovery {receipt['snapshot_id'][:12]}, "
            f"{int(age.total_seconds() // 3600)}h old; historical restore proof"
        )
    except Exception as exc:
        return None, f"Deduplicated recovery unavailable: {exc}"


@contextmanager
def latest_materialized_recovery():
    """Reconstruct the recorded exact snapshot in bounded encrypted scratch."""
    configured = configured_recovery()
    if configured is None:
        yield None
        return
    repository, scratch, password = configured
    from app.core.state_paths import state_root
    proof = _proof_scratch(repository, scratch, state_root().resolve(strict=True), password)
    with recovery_job_lock(), ExitStack() as locks:
        for path in sorted({scratch, proof}):
            locks.enter_context(capture_lock(path))
        receipt = latest_receipt(repository)
        logical = receipt.get("logical_bytes")
        if type(logical) is int and logical > 0:
            _require_capacity(((proof, 2*logical),))
        # Materialization remains bounded and is automatically cleaned after
        # checks; legacy originals and repository chunks are never removed.
        with tempfile.TemporaryDirectory(prefix="sterling-check-", dir=proof) as work:
            result = materialize_snapshot(receipt["snapshot_id"], repository,
                                          Path(work), password, stamp_proof=True)
            path = Path(result["backup"])
            from app.core.backup_manifest import read_backup_manifest
            manifest = read_backup_manifest(path / "manifest.json")
            if (manifest.release_sha != receipt["release_sha"]
                    or manifest.created_at != receipt["created_at"]
                    or manifest.backup_id != receipt["backup_id"]):
                raise RuntimeError("Recovery receipt identity mismatch")
            yield path
