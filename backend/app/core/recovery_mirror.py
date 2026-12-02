"""Retryable independent mirror of already verified canonical recovery points.

Never capture live databases, remove snapshots or grant trading authority.
An operator must provision and identify a physically independent destination.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile

from app.core import recovery_store as store


def _mount_source(path: Path) -> str:
    return subprocess.run(
        ["findmnt", "-n", "-T", str(path), "-o", "SOURCE"],
        check=True, capture_output=True, text=True, timeout=10,
    ).stdout.strip()


def _loop_backing_device(identity: str) -> str:
    """Resolve the mounted filesystem hosting an active loop backing file."""
    try:
        raw = (Path("/sys/dev/block") / identity / "loop/backing_file").read_text().rstrip("\n")
        backing = Path(raw)
        if not backing.is_absolute() or raw.endswith(" (deleted)") or not backing.is_file():
            raise ValueError("Unverified recovery loop backing file")
        device = _mount_source(backing)
        if not device.startswith("/dev/"):
            raise ValueError("Unverified recovery loop backing device")
        return device
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Unverified recovery loop backing file") from exc


def _physical_disks(device: str) -> frozenset[str]:
    """Resolve physical ancestry, including loop-backed encrypted images."""
    disks = set()

    def identity_of(node):
        identity = node.get("maj:min")
        if not isinstance(identity, str) or not re.fullmatch(r"[0-9]+:[0-9]+", identity):
            raise ValueError("Unverified recovery physical disk identity")
        return identity

    def resolve(source, ancestors):
        if not source.startswith("/dev/") or len(ancestors) >= 32:
            raise ValueError("Unverified recovery block device or excessive ancestry")
        result = subprocess.run(
            ["lsblk", "--inverse", "--json", "--paths", "--output",
             "NAME,TYPE,MAJ:MIN", "--", source],
            check=True, capture_output=True, text=True, timeout=10,
        )
        rows = json.loads(result.stdout).get("blockdevices")
        if not isinstance(rows, list) or len(rows) != 1:
            raise ValueError("Unverified recovery block ancestry")
        walk(rows[0], ancestors)

    def walk(node, ancestors):
        if not isinstance(node, dict):
            raise ValueError("Unverified recovery block ancestry")
        identity = identity_of(node)
        if identity in ancestors or len(ancestors) >= 32:
            raise ValueError("Unverified recovery cyclic or excessive block ancestry")
        lineage = ancestors | {identity}
        children = node.get("children", [])
        if not isinstance(children, list):
            raise ValueError("Unverified recovery block ancestry")
        if children:
            for child in children:
                walk(child, lineage)
        elif node.get("type") == "disk":
            disks.add(identity)
        elif node.get("type") == "loop":
            resolve(_loop_backing_device(identity), lineage)
        else:
            raise ValueError("Unverified recovery physical disk ancestry")

    resolve(device, set())
    if not disks:
        raise ValueError("Unverified recovery physical disk ancestry")
    return frozenset(disks)


def _verify_mounts(primary: Path, independent: Path,
                   primary_device: str, independent_device: str,
                   scratch: Path | None = None, state: Path | None = None) -> None:
    if (not primary_device or not independent_device or primary_device == independent_device
            or _mount_source(primary) != primary_device
            or _mount_source(independent) != independent_device
            or primary.stat().st_dev == independent.stat().st_dev):
        raise ValueError("Expected separate repository mounts not verified")
    primary_disks = _physical_disks(primary_device)
    independent_disks = _physical_disks(independent_device)
    if primary_disks & independent_disks:
        raise ValueError("Recovery repositories share a physical disk")
    busy_disks = primary_disks
    if state is not None:
        state_disks = _physical_disks(_mount_source(state))
        if state_disks & independent_disks:
            raise ValueError("Independent repository shares a production physical disk")
        busy_disks = busy_disks | state_disks
    if scratch is not None and busy_disks & _physical_disks(_mount_source(scratch)):
        raise ValueError("Mirror proof scratch shares a primary or production physical disk")


def _snapshot(repo: Path, password: Path, snapshot_id: str) -> dict:
    if not store._ID.fullmatch(snapshot_id):
        raise ValueError("Full snapshot identity required")
    rows = json.loads(store._restic(repo, password, "snapshots", "--json", snapshot_id))
    if (len(rows) != 1 or rows[0].get("id") != snapshot_id
            or "sterling-recovery" not in rows[0].get("tags", [])):
        raise ValueError("Unknown canonical recovery point")
    return rows[0]


def _matching(source: dict, rows: list[dict]) -> dict | None:
    keys = ("tree", "paths", "time", "tags")
    if not all(source.get(key) for key in keys):
        raise ValueError("Incomplete source snapshot identity")
    matches = [row for row in rows if all(row.get(key) == source[key] for key in keys)]
    if len(matches) > 1:
        raise ValueError("Ambiguous independent recovery identity")
    if matches and not store._ID.fullmatch(matches[0].get("id", "")):
        raise ValueError("Invalid independent snapshot identity")
    return matches[0] if matches else None


def _utc(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Timestamp must have timezone")
    return result


def _pending(directory: Path, primary: Path) -> list[dict]:
    if not directory.is_dir() or directory.resolve(strict=True) != directory.absolute():
        raise ValueError("No trusted recovery receipt directory")
    result = []
    for path in sorted(directory.glob("*.json")):
        if path.is_symlink() or not path.is_file() or not store._ID.fullmatch(path.stem):
            raise ValueError("Unexpected recovery receipt member")
        row = json.loads(path.read_text())
        if row.get("repository") != str(primary):
            continue
        if (row.get("snapshot_id") != path.stem or row.get("restore_verified") is not True
                or not isinstance(row.get("backup_id"), str)
                or not row.get("backup_id") or not row.get("release_sha")
                or not _utc(row["created_at"]) <= _utc(row["verified_at"]) <= datetime.now(timezone.utc)):
            raise ValueError("Invalid canonical recovery receipt")
        result.append(row)
    return sorted(result, key=lambda row: (_utc(row["created_at"]), row["snapshot_id"]))


def _write_receipt(path: Path, payload: dict) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".mirror-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(payload, handle, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        Path(temporary).unlink(missing_ok=True)


def mirror_pending(primary: Path, independent: Path, scratch: Path, password: Path,
                   *, primary_id: str, independent_id: str,
                   primary_device: str, independent_device: str,
                   baseline: tuple[str, str] | None = None) -> list[dict]:
    """Mirror each verified receipt, retrying the copy/proof rather than capturing.

    The optional baseline identifies a single previously operator-verified pair.
    Its exact tree is checked, but no new independent restore proof is claimed.
    All other pairs require a new independent restore before recording success.
    """
    from app.core.state_paths import state_root
    from app.core.backup_manifest import read_backup_manifest

    primary, independent, scratch = map(store._directory, (primary, independent, scratch))
    state = state_root().resolve(strict=True)
    for a, b in ((primary, independent), (primary, scratch), (independent, scratch),
                 (state, primary), (state, independent), (state, scratch)):
        store._disjoint(a, b)
    store._encrypted_scratch(scratch)
    password = store._credentials(password, primary, independent, scratch, state)
    _verify_mounts(primary, independent, primary_device, independent_device, scratch, state)
    if primary_id == independent_id or not all(store._ID.fullmatch(i) for i in (primary_id, independent_id)):
        raise ValueError("Distinct full repository IDs required")

    with store.recovery_job_lock(), store.capture_lock(scratch):
        for repository, expected in ((primary, primary_id), (independent, independent_id)):
            config = json.loads(store._restic(repository, password, "cat", "config"))
            if config.get("id") != expected or config.get("version") != 2:
                raise ValueError("Repository identity or format mismatch")
        manifests = state / "data" / "manifests"
        receipts = _pending(manifests / "recovery_receipts", primary)
        ledger = manifests / "recovery_mirror_receipts"
        ledger.mkdir(mode=0o700, exist_ok=True)
        store._directory(ledger)
        store._private(ledger)
        if baseline and baseline[0] not in {row["snapshot_id"] for row in receipts}:
            raise ValueError("Previously verified baseline receipt unavailable")

        results = []
        for row in receipts:
            sid = row["snapshot_id"]
            source = _snapshot(primary, password, sid)
            existing = _matching(source, json.loads(store._restic(
                independent, password, "snapshots", "--json")))
            path = ledger / (sid + ".json")
            identity = {
                "source_snapshot_id": sid, "source_repository_id": primary_id,
                "independent_repository_id": independent_id,
                "release_sha": row["release_sha"], "backup_id": row["backup_id"],
                "tree": source["tree"],
            }
            if path.exists() or path.is_symlink():
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Unsafe mirror receipt")
                recorded = json.loads(path.read_text())
                if (existing is None or recorded.get("independent_snapshot_id") != existing["id"]
                        or not all(recorded.get(k) == v for k, v in identity.items())
                        or recorded.get("restore_verified") is not True):
                    raise ValueError("Recorded independent recovery identity differs")
                results.append({**recorded, "status": "ALREADY_VERIFIED"})
                continue
            if baseline and sid == baseline[0]:
                if existing is None or existing["id"] != baseline[1]:
                    raise ValueError("Previously verified baseline tree differs")
                results.append({**identity, "independent_snapshot_id": existing["id"],
                                "status": "OPERATOR_VERIFIED_BASELINE"})
                continue
            if existing is None:
                store._restic(independent, password, "copy", "--from-repo", str(primary),
                              "--from-password-file", str(password), sid)
                existing = _matching(source, json.loads(store._restic(
                    independent, password, "snapshots", "--json")))
            if existing is None:
                raise RuntimeError("Independent copy unavailable after transfer")
            mirror_id = existing["id"]
            # Only disposable reconstruction is cleaned, even on failure.
            # The immutable source/destination objects and original capture
            # receipts are never altered; a retry uses the same mirror ID.
            with tempfile.TemporaryDirectory(prefix="sterling-mirror-", dir=scratch) as work:
                proof = store.materialize_snapshot(mirror_id, independent, Path(work), password)
                if proof.get("restore_verified") is not True or proof.get("snapshot_id") != mirror_id:
                    raise RuntimeError("Independent restoration unverified")
                backup = Path(proof["backup"]).resolve(strict=True)
                if Path(work).resolve(strict=True) not in backup.parents:
                    raise RuntimeError("Independent proof escaped isolated scratch")
                manifest = read_backup_manifest(backup / "manifest.json")
                if (manifest.release_sha != row["release_sha"]
                        or manifest.backup_id != row["backup_id"]
                        or manifest.created_at != row["created_at"]):
                    raise RuntimeError("Independent restored manifest identity differs")
            recorded = {**identity, "independent_snapshot_id": mirror_id,
                        "restore_verified": True,
                        "verified_at": datetime.now(timezone.utc).isoformat()}
            _write_receipt(path, recorded)
            results.append({**recorded, "status": "MIRRORED"})
        return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("primary", "independent", "scratch", "password"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("primary-id", "independent-id", "primary-device", "independent-device"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--baseline", nargs=2, metavar=("PRIMARY_SNAPSHOT", "INDEPENDENT_SNAPSHOT"))
    args = parser.parse_args()
    print(json.dumps(mirror_pending(
        args.primary, args.independent, args.scratch, args.password,
        primary_id=args.primary_id, independent_id=args.independent_id,
        primary_device=args.primary_device, independent_device=args.independent_device,
        baseline=tuple(args.baseline) if args.baseline else None,
    ), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
