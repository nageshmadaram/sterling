"""Verified retention of unreferenced, byte-identical Restic snapshot aliases.

Never expire unique trees by age, remove captured data, or prune repository
chunks. All receipt-referenced snapshots and the newest three are protected.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import uuid

from app.core import recovery_mirror as mirror, recovery_store as store


def _rows(repository: Path, password: Path) -> dict[str, dict]:
    rows = json.loads(store._restic(repository, password, "snapshots", "--json"))
    if not isinstance(rows, list):
        raise ValueError("Snapshot inventory unavailable")
    result = {}
    for row in rows:
        sid = row.get("id") if isinstance(row, dict) else None
        if not isinstance(sid, str) or not store._ID.fullmatch(sid) or sid in result:
            raise ValueError("Ambiguous snapshot inventory")
        result[sid] = row
    return result


def _identity(row: dict) -> str | None:
    # Additional tags may express a pin; never treat them as redundant.
    if row.get("tags") != ["sterling-recovery"]:
        return None
    tree, paths = row.get("tree"), row.get("paths")
    if (not isinstance(tree, str) or not store._ID.fullmatch(tree)
            or not isinstance(paths, list) or len(paths) != 1
            or not isinstance(paths[0], str) or not Path(paths[0]).is_absolute()
            or ".." in Path(paths[0]).parts or paths[0] == "/"):
        raise ValueError("Incomplete recovery tree identity")
    mirror._utc(row["time"])
    return json.dumps({key: row.get(key) for key in
                      ("tree", "paths", "tags", "hostname", "username")}, sort_keys=True)


def duplicate_plan(rows: dict[str, dict], receipts: list[dict]) -> list[dict]:
    """Only unreceipted aliases of a receipted exact tree are candidates."""
    protected = {r["snapshot_id"] for r in receipts}
    if not protected <= rows.keys():
        raise ValueError("Receipt references a missing primary snapshot")
    protected.update(sorted(rows, key=lambda sid: mirror._utc(rows[sid]["time"]),
                            reverse=True)[:3])
    groups = {}
    for sid, row in rows.items():
        key = _identity(row)
        if key is not None:
            groups.setdefault(key, []).append(sid)
    result = []
    for receipt in sorted(receipts, key=lambda r: mirror._utc(r["created_at"]), reverse=True):
        sid = receipt["snapshot_id"]
        key = _identity(rows[sid])
        members = groups.pop(key, []) if key is not None else []
        candidates = sorted(set(members) - protected)
        if candidates:
            result.append({"retained_snapshot_id": sid, "candidate_ids": candidates,
                           "identity": key, "receipt": receipt})
    return result


def _restore_identity(repository, sid, scratch, password, receipt):
    from app.core.backup_manifest import read_backup_manifest
    stats = json.loads(store._restic(repository, password, "stats", "--json",
                                    "--mode", "restore-size", sid))
    logical = stats.get("total_size")
    if type(logical) is not int or logical <= 0:
        raise ValueError("Restore size unavailable")
    store._require_capacity(((scratch, 2 * logical),))
    with tempfile.TemporaryDirectory(prefix="sterling-retention-", dir=scratch) as work:
        proof = store.materialize_snapshot(sid, repository, Path(work), password)
        if proof.get("restore_verified") is not True or proof.get("snapshot_id") != sid:
            raise RuntimeError("Retention restore proof failed")
        backup = Path(proof["backup"]).resolve(strict=True)
        if Path(work).resolve(strict=True) not in backup.parents:
            raise RuntimeError("Retention restore escaped scratch")
        manifest = read_backup_manifest(backup / "manifest.json")
        for field in ("release_sha", "backup_id", "created_at"):
            if getattr(manifest, field) != receipt[field]:
                raise RuntimeError("Retention manifest identity differs")
        return store._inventory(backup)


def retain_duplicates(primary: Path, independent: Path, scratch: Path, password: Path,
                      *, primary_id: str, independent_id: str,
                      primary_device: str, independent_device: str,
                      apply: bool = False) -> list[dict]:
    from app.core.state_paths import state_root
    primary, independent, scratch = map(store._directory, (primary, independent, scratch))
    state = state_root().resolve(strict=True)
    for a, b in ((primary, independent), (primary, scratch), (independent, scratch),
                 (state, primary), (state, independent), (state, scratch)):
        store._disjoint(a, b)
    store._encrypted_scratch(scratch)
    password = store._credentials(password, primary, independent, scratch, state)
    mirror._verify_mounts(primary, independent, primary_device, independent_device)
    if (primary_id == independent_id or not all(isinstance(i, str) and store._ID.fullmatch(i)
                                               for i in (primary_id, independent_id))):
        raise ValueError("Distinct full repository IDs required")
    with store.capture_lock(scratch):
        for repo, expected in ((primary, primary_id), (independent, independent_id)):
            config = json.loads(store._restic(repo, password, "cat", "config"))
            if config.get("id") != expected or config.get("version") != 2:
                raise ValueError("Repository identity or format mismatch")
        receipts_dir = state / "data/manifests/recovery_receipts"
        rows = _rows(primary, password)
        plan = duplicate_plan(rows, mirror._pending(receipts_dir, primary))
        results = []
        for item in plan:
            sid = item["retained_snapshot_id"]
            source = rows[sid]
            result = {"retained_snapshot_id": sid, "candidate_ids": item["candidate_ids"],
                      "tree": source["tree"], "primary_repository_id": primary_id,
                      "independent_repository_id": independent_id,
                      "status": "CANDIDATE_NOT_VERIFIED", "prune_performed": False}
            if not apply:
                results.append(result)
                continue
            other = mirror._matching(source, list(_rows(independent, password).values()))
            if other is None:
                raise RuntimeError("No exact independent recovery snapshot")
            left = _restore_identity(primary, sid, scratch, password, item["receipt"])
            right = _restore_identity(independent, other["id"], scratch, password, item["receipt"])
            if left != right:
                raise RuntimeError("Independent restored bytes differ")
            # Revalidate all identities and protections after expensive proofs.
            mirror._verify_mounts(primary, independent, primary_device, independent_device)
            fresh = _rows(primary, password)
            current_plan = duplicate_plan(fresh, mirror._pending(receipts_dir, primary))
            if item not in current_plan or fresh.get(sid) != source:
                raise RuntimeError("Retention plan changed during verification")
            if mirror._matching(source, list(_rows(independent, password).values())) != other:
                raise RuntimeError("Independent identity changed during verification")
            for candidate in item["candidate_ids"]:
                if fresh.get(candidate) != rows[candidate]:
                    raise RuntimeError("Candidate identity changed during verification")
            ledger = state / "data/manifests/recovery_retention_receipts"
            ledger.mkdir(mode=0o700, exist_ok=True)
            store._directory(ledger)
            store._private(ledger)
            path = ledger / (uuid.uuid4().hex + ".json")
            result.update(status="VERIFIED_PENDING_FORGET", restore_verified=True,
                          independent_snapshot_id=other["id"],
                          verified_at=datetime.now(timezone.utc).isoformat())
            mirror._write_receipt(path, result)
            try:
                # No --prune: unique chunks and every retained recovery point
                # stay untouched. Only proven duplicate metadata aliases go.
                store._restic(primary, password, "forget", "--json", *item["candidate_ids"])
                remaining = _rows(primary, password)
                if sid not in remaining or any(c in remaining for c in item["candidate_ids"]):
                    raise RuntimeError("Retention outcome unverified")
                result["status"] = "REMOVED_DUPLICATE_REFERENCES"
            except Exception:
                result["status"] = "FAILED_OR_PARTIAL_REQUIRES_RECONCILIATION"
                mirror._write_receipt(path, result)
                raise
            mirror._write_receipt(path, result)
            results.append(result)
        return results
