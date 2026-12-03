"""Bounded reuse of already-proved recovery for explicitly reviewed routine maintenance.

Not an entry-authorization or release certification interface. No backup, restore,
order mutation, safety-control write, or automatic fallback to fresh capture.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

# Exact reviewed source profile. Future profiles need explicit scope review;
# a path prefix or an operator-provided arbitrary list is not approval.
BASE = "a193e07ab9613400ffb28b9eb6705c61e1301fe1"
TARGET = "7e9a61c1defd61d8e9ab2373fa7dea3daa5a4b72"
APEX_HISTORY_PATHS = frozenset({
    "backend/app/api/v1/endpoints/apex.py",
    "backend/app/services/apex_signal_history.py",
    "backend/app/services/apex_signals.py",
    "backend/tests/test_apex_live_signals.py",
    "backend/tests/test_apex_naming.py",
    "frontend/src/components/kite/board/ApexBoard.css",
    "frontend/src/components/kite/board/ApexBoard.tsx",
    "frontend/src/components/kite/board/__tests__/ApexBoard.access.test.tsx",
    "scripts/inspect_apex_signal_evidence.py",
    "scripts/verify_apex_history_candidate.sh",
})
FULL_ID = re.compile(r"[0-9a-f]{64}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_scope(base, target, paths):
    require((base, target) == (BASE, TARGET), "No reviewed routine-maintenance profile for this release")
    require(set(paths) == APEX_HISTORY_PATHS, "Reviewed source scope differs")


def private_json(path):
    # Never follow a symlink or accept a shared/multi-linked evidence file.
    path = Path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r", encoding="utf-8") as f:
        info = os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_nlink == 1 and not info.st_mode & 0o077,
                "Recovery evidence is not a private regular file")
        require(info.st_size <= 2 * 1024 * 1024, "Recovery evidence unexpectedly large")
        return json.load(f)


def verify_receipt(receipt, snapshot, base, repository, now, max_age):
    require(bool(FULL_ID.fullmatch(snapshot)), "Full recovery snapshot ID required")
    require(receipt.get("snapshot_id") == snapshot
            and receipt.get("repository") == str(repository)
            and receipt.get("release_sha") == base
            and receipt.get("source_kind") == "temporary_capture"
            and receipt.get("restore_verified") is True,
            "Exact verified capture receipt does not match running release")
    created = datetime.fromisoformat(receipt["created_at"])
    verified = datetime.fromisoformat(receipt["verified_at"])
    require(created.tzinfo is not None and verified.tzinfo is not None
            and created <= verified <= now and now - created <= max_age,
            "Recovery receipt stale or invalid")
    require(isinstance(receipt.get("backup_id"), str)
            and bool(receipt["backup_id"])
            and Path(receipt["backup_id"]).name == receipt["backup_id"],
            "Invalid captured backup identity")
    return created, verified


@dataclass(frozen=True)
class PriorRestoreEvidence:
    """A real earlier proof, never a freshly measured restore or certification."""
    passed: bool
    failures: tuple
    evidence_file: str


def prior_restore(evidence_dir, receipt, base, now, max_age):
    # An earlier maintenance attempt can prove recovery even when broker
    # authentication failed later. Its denied restart is NOT reused.
    for path in sorted(Path(evidence_dir).glob("maintenance-authorization.log*"),
                       key=lambda p: p.name, reverse=True):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "r", encoding="utf-8") as file:
                info = os.fstat(file.fileno())
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                        and info.st_nlink == 1 and not info.st_mode & 0o077
                        and info.st_size <= 2 * 1024 * 1024,
                        "Prior proof log is not private")
                checked = datetime.fromtimestamp(info.st_mtime, timezone.utc)
                require(datetime.fromisoformat(receipt["verified_at"]) <= checked <= now
                        and now - checked <= max_age, "Prior proof log outside validity window")
                log = file.read()
            marker = log.find('{\n  "maintenance_restart_allowed"')
            require(marker >= 0, "Prior full restore verdict missing")
            verdict = json.JSONDecoder().raw_decode(log[marker:])[0]
            require(verdict.get("restore_passed") is True
                    and verdict.get("restore_failures") == []
                    and "restore_proof_mode" not in verdict
                    and "fresh_restore_performed" not in verdict
                    and verdict.get("running_sha") == base
                    and verdict.get("backup_sha") == base
                    and PurePosixPath(verdict.get("backup", "")).name == receipt["backup_id"]
                    and verdict.get("dev_simulation_only_exception") is False
                    and verdict.get("authorizes_new_entries") is False,
                    "Prior exact-release restore did not pass")
            return PriorRestoreEvidence(verdict["restore_passed"],
                                        tuple(verdict["restore_failures"]), path.name)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    raise ValueError("No current completed full restore proof for this exact capture; routine reuse refused")


def inspect_repository(root, snapshot, base, evidence_dir):
    from app.core.backup_manifest import MAX_BACKUP_AGE, BackupManifest
    from app.core.backup_coverage import resolve_artifacts
    from app.core.recovery_store import (
        configured_recovery, _proof_scratch, _restic, capture_lock, _capture_databases,
    )
    from app.core.state_paths import state_root
    now = datetime.now(timezone.utc)
    config = configured_recovery()
    require(config is not None, "Recovery not configured")
    repository, scratch, password = config
    state = state_root().resolve(strict=True)
    proof = _proof_scratch(repository, scratch, state, password)
    receipts = state / "data/manifests/recovery_receipts"
    require(receipts.resolve(strict=True) == receipts, "Receipt directory redirected")
    require(bool(FULL_ID.fullmatch(snapshot)), "Invalid snapshot identity")
    with ExitStack() as locks:
        for path in sorted({scratch, proof}):
            locks.enter_context(capture_lock(path))
        require(not any(scratch.glob("sterling-capture-*")),
                "Incomplete recovery staging exists; no deletion or retry authorized")
        receipt = private_json(receipts / (snapshot + ".json"))
        verify_receipt(receipt, snapshot, base, repository, now, MAX_BACKUP_AGE)
        prior = prior_restore(evidence_dir, receipt, base, now, MAX_BACKUP_AGE)
        snapshots = json.loads(_restic(repository, password, "snapshots", "--json", snapshot))
        require(len(snapshots) == 1 and snapshots[0].get("id") == snapshot
                and "sterling-recovery" in snapshots[0].get("tags", []),
                "Exact verified repository snapshot missing")
        paths = snapshots[0].get("paths", [])
        require(len(paths) == 1, "Ambiguous snapshot source")
        source = PurePosixPath(paths[0])
        require(source.is_absolute() and source.name == receipt["backup_id"]
                and ".." not in source.parts, "Snapshot source identity differs")

        # Authenticate and read only small manifest/coverage metadata from
        # the immutable snapshot. This is NOT a new all-pack integrity scrub.
        def dump(name):
            text = _restic(repository, password, "dump", snapshot, str(source / name))
            require(len(text) <= 16 * 1024 * 1024, "Unexpected recovery metadata size")
            return text

        manifest = BackupManifest.from_dict(json.loads(dump("manifest.json")))
        require(manifest.backup_id == receipt["backup_id"]
                and manifest.created_at == receipt["created_at"]
                and manifest.release_sha == base, "Repository manifest disagrees with receipt")
        coverage_text = dump("coverage.json")
        require(hashlib.sha256(coverage_text.encode("utf-8")).hexdigest()
                == manifest.file_checksums.get("coverage.json"),
                "Repository coverage checksum mismatch")
        release_text = dump("release.json")
        require(hashlib.sha256(release_text.encode("utf-8")).hexdigest()
                == manifest.file_checksums.get("release.json"),
                "Repository release checksum mismatch")
        require(json.loads(release_text).get("build", {}).get("runtime_sha") == base,
                "Repository release identity mismatch")
        coverage_rows = json.loads(coverage_text)
        coverage = {row["name"]: row for row in coverage_rows}
        require(len(coverage) == len(coverage_rows), "Duplicate coverage metadata")
        for artifact, path in resolve_artifacts(state):
            require(path is not None, "Unresolved current recovery artifact: " + artifact.name)
            if path.exists() or path.is_symlink():
                record = coverage.get(artifact.name, {})
                expected = "REFERENCED" if artifact.kind.value == "referenced" else "COPIED"
                require(record.get("coverage") == expected and record.get("path")
                        and Path(record["path"]).resolve(strict=False) == path.resolve(strict=True),
                        "Current recovery coverage differs: " + artifact.name)
        for path in _capture_databases(state):
            require(path.name in manifest.row_counts and path.name in manifest.schema_signatures
                    and path.name in manifest.file_checksums,
                    "Current database missing from verified capture: " + path.name)
    return prior


def authorize(root, base, target, snapshot, evidence):
    root, evidence = Path(root).resolve(strict=True), Path(evidence).resolve(strict=True)
    require(evidence.is_relative_to(root / ".runtime/maintenance-evidence"),
            "Invalid evidence directory")
    require(subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                    text=True, timeout=10).strip() == base, "Checkout changed")
    paths = subprocess.check_output(["git", "-C", str(root), "diff", "--name-only", "--no-renames",
                                     base, target, "--"], text=True, timeout=15).splitlines()
    verify_scope(base, target, paths)
    prior = inspect_repository(root, snapshot, base, evidence)
    # Current broker + durable execution controls are observed NEW, not reused.
    with urlopen("http://127.0.0.1:8000/api/v1/health/live", timeout=10) as response:
        live = json.load(response)
    require(live.get("alive") is True and live.get("backend_sha") == base,
            "Running backend changed")
    from app.services import db
    from app.services.exchanges.kite import accounts
    from app.services.exposure_snapshot import exposure_snapshot
    from app.services.live_runtime import _safe_mode_service
    from app.core.maintenance_release import blockers
    db.begin_maintenance_inspection()
    accounts.bootstrap()
    exposure = exposure_snapshot(include_broker=True)
    control = db.get_execution_control(uid="default", account_id="default")
    safe = _safe_mode_service().read()
    reasons = blockers(exposure=exposure, safe_mode=safe, global_control=control,
                       proof=prior, backup_sha=base, running_sha=live["backend_sha"],
                       broker_free_development=False)
    if exposure.external_positions != 0 and "Exact broker flatness required" not in reasons:
        reasons.append("Exact broker flatness required")
    return {"maintenance_restart_allowed": not reasons, "blockers": reasons,
            "dev_simulation_only_exception": False,
            "running_sha": base, "backup_sha": base, "snapshot_id": snapshot,
            "restore_passed": prior.passed, "restore_failures": list(prior.failures),
            "restore_proof_mode": "REUSED_PREVIOUS_FULL_PROOF",
            "prior_proof_file": prior.evidence_file, "fresh_restore_performed": False,
            "local_positions": exposure.open_positions,
            "unresolved_intents": exposure.unresolved_intents,
            "broker_positions": exposure.external_positions,
            "safe_mode_active": safe.active, "operator_state": control.get("operator_state"),
            "authorizes_new_entries": False, "release_certification": "NOT_RUN"}


def self_test():
    # Fast dependency-free negative/positive contract tests, never live imports.
    import tempfile
    import unittest
    class PolicyTests(unittest.TestCase):
        def setUp(self):
            self.now = datetime.now(timezone.utc)
            self.snap = "a"*64
            self.r = {"snapshot_id": self.snap, "repository": "/repo", "release_sha": BASE,
                      "source_kind": "temporary_capture", "restore_verified": True,
                      "backup_id": "backup-1",
                      "created_at": (self.now-timedelta(hours=1)).isoformat(),
                      "verified_at": (self.now-timedelta(minutes=55)).isoformat()}
        def receipt(self, r):
            return verify_receipt(r,self.snap,BASE,Path("/repo"),self.now,timedelta(days=1))
        def test_receipt_pass(self): self.receipt(self.r)
        def test_receipt_rejects_unverified(self):
            with self.assertRaises(ValueError): self.receipt(dict(self.r,restore_verified=False))
        def test_receipt_rejects_wrong_release(self):
            with self.assertRaises(ValueError): self.receipt(dict(self.r,release_sha=TARGET))
        def test_receipt_rejects_old_capture(self):
            with self.assertRaises(ValueError):
                self.receipt(dict(self.r,created_at=(self.now-timedelta(days=2)).isoformat()))
        def test_receipt_rejects_future(self):
            with self.assertRaises(ValueError):
                self.receipt(dict(self.r,verified_at=(self.now+timedelta(seconds=1)).isoformat()))
        def test_scope_accepts_exact(self): verify_scope(BASE,TARGET,APEX_HISTORY_PATHS)
        def test_scope_rejects_new_paths(self):
            with self.assertRaises(ValueError): verify_scope(BASE,TARGET,APEX_HISTORY_PATHS|{"backend/app/services/db.py"})
        def test_prior_denied_restart_is_not_reused(self):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/"maintenance-authorization.log.previous-1"
                verdict={"maintenance_restart_allowed":False,"restore_passed":True,"restore_failures":[],
                         "running_sha":BASE,"backup_sha":BASE,"backup":"/tmp/backup-1",
                         "dev_simulation_only_exception":False,"authorizes_new_entries":False}
                p.write_text(json.dumps(verdict,indent=2))
                p.chmod(0o600)
                result=prior_restore(d,self.r,BASE,datetime.now(timezone.utc),timedelta(days=1))
                self.assertTrue(result.passed)
        def test_missing_prior_refuses(self):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError):
                    prior_restore(d,self.r,BASE,self.now,timedelta(days=1))
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PolicyTests)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


def configure_runtime(root):
    from app.core.runtime_env import load_sterling_env
    load_sterling_env()
    root=Path(root).resolve(strict=True)
    declared=bool(os.environ.get("STERLING_STATE_ROOT"))
    state=Path(os.environ.setdefault("STERLING_STATE_ROOT",str(root)))
    dbdir=state/"data" if declared else root/"backend"
    os.environ.setdefault("STERLING_DB_PATH",str(dbdir/"sterling_paper.db"))
    os.environ.setdefault("STERLING_OBSERVATIONS_DB_PATH",str(dbdir/"snapback_observations.db"))
    os.environ.setdefault("STERLING_EVIDENCE_DB",os.environ["STERLING_OBSERVATIONS_DB_PATH"])
    os.environ.setdefault("STERLING_BACKUP_ROOT",str(state/"data/backups/snapback" if declared else root/"backups/snapback"))
    os.environ.setdefault("STERLING_SHADOW_DIR",str(state/"data/shadow"))
    os.environ.setdefault("STERLING_POST_MARKET_STATE_PATH",str(state/"data/snapback/post_market_ops_state.json"))
    os.environ.setdefault("STERLING_FORWARD_REPORT_ROOT",str(state/"data/artifacts/snapback_forward"))
    os.environ.setdefault("STERLING_SNAPBACK_BACKUP_ROOT",os.environ["STERLING_BACKUP_ROOT"])
    os.environ.setdefault("STERLING_BACKUP_DIR",os.environ["STERLING_BACKUP_ROOT"])
    os.environ.setdefault("STERLING_SAFE_MODE_FILE",str(state/"data/safe_mode.json"))
    os.environ.setdefault("STERLING_INTENT_DB",str(state/"data/intents.db"))
    os.environ.setdefault("STERLING_NEW_TRADES_HALT_PATH",str(state/"data/snapback/new_trades_halt.json"))
    os.chdir(root/"backend")
    return root


def freeze_maintenance(root, target, tag):
    """Write only the normal release identity, not a certification verdict."""
    require(target == TARGET, "No reviewed maintenance freeze profile")
    require(tag == "sterling-maintenance-20261203-7e9a61c1defd", "Unexpected maintenance tag")
    configure_runtime(root)
    from app.core.release_manifest import (
        runtime_sha, working_tree_clean, release_tag_points_at,
        build_release_manifest, write_manifest, render_manifest,
    )
    require(runtime_sha() == target and working_tree_clean() is True
            and release_tag_points_at(tag, target) is True, "Release identity or clean-tree gate failed")
    with urlopen("http://127.0.0.1:8000/api/v1/health/live", timeout=10) as response:
        live = json.load(response)
    require(live.get("alive") is True and live.get("backend_sha") == target, "Running target identity not proven")
    from app.services import db
    from app.services.exchanges.kite import accounts
    from app.services.exposure_snapshot import exposure_snapshot
    from app.services.live_runtime import _safe_mode_service
    db.begin_maintenance_inspection()
    accounts.bootstrap()
    exposure=exposure_snapshot(include_broker=True)
    control=db.get_execution_control(uid="default",account_id="default")
    require(exposure.total == 0 and exposure.external is not None
            and exposure.external.readable is True and bool(exposure.external.accounts)
            and not exposure.external.automation and not exposure.external.owned_automation
            and control.get("initialized") == 1 and control.get("operator_state") == "HALTED"
            and _safe_mode_service().read().active is True, "Fresh maintenance freeze safety check failed")
    manifest=build_release_manifest(sha=target,tag=tag)
    path=write_manifest(manifest=manifest)
    print(render_manifest(manifest))
    print("MAINTENANCE IDENTITY WRITTEN:",path)
    print("RELEASE CERTIFICATION NOT_RUN; no new-release backup or restore performed")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--self-test"]:
        raise SystemExit(0 if self_test() else 1)
    try:
        if len(sys.argv) == 5 and sys.argv[1] == "--freeze":
            freeze_maintenance(*sys.argv[2:])
            raise SystemExit(0)
        if len(sys.argv) != 6:
            raise SystemExit("usage: maintenance_reuse.py ROOT BASE TARGET SNAPSHOT EVIDENCE")
        configure_runtime(sys.argv[1])
        result=authorize(*sys.argv[1:])
    except Exception as exc:
        print("ROUTINE MAINTENANCE BLOCKED:",type(exc).__name__,str(exc),file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["maintenance_restart_allowed"] else 1)
