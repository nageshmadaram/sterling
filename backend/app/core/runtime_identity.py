"""Startup-frozen source provenance. A mutable checkout is never loaded-code proof."""
from __future__ import annotations
import functools
import hashlib
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_CONTRACT = "sterling-api-v1"
_BOOT = None


@functools.lru_cache(maxsize=1)
def source_fingerprint():
    digest = hashlib.sha256()
    for path in sorted([ROOT / "main.py", *(ROOT / "app").rglob("*.py")]):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def checkout_sha():
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True, timeout=3, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        from app.core.build_artifact_identity import artifact_identity
        artifact = artifact_identity()
        return artifact.build_sha if artifact.valid else "UNKNOWN"


def source_dirty():
    try:
        result = subprocess.run(["git", "status", "--porcelain", "--", "app", "main.py"],
                                cwd=ROOT, capture_output=True, text=True, timeout=3, check=True,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        return bool(result.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        from app.core.build_artifact_identity import artifact_identity
        artifact = artifact_identity()
        return not artifact.valid if artifact.present else None


def capture_startup():
    global _BOOT
    if _BOOT is None:
        _BOOT = {"captured_at": datetime.now(timezone.utc).isoformat(),
                 "checkout_sha_at_start": checkout_sha(),
                 "source_sha256_at_start": source_fingerprint(),
                 "declared_runtime_sha": os.getenv("STERLING_RUNTIME_SHA") or None,
                 "api_contract": API_CONTRACT, "source_dirty_at_start": source_dirty()}
    return dict(_BOOT)


def diagnostics(frontend_sha: str = "", frontend_contract: str = ""):
    boot = dict(_BOOT or {})
    current = checkout_sha()
    reasons = []
    if not boot:
        reasons.append("startup_identity_not_captured")
    if boot.get("source_sha256_at_start") != source_fingerprint():
        reasons.append("backend_source_changed_since_start")
    if boot.get("source_dirty_at_start") is not False:
        reasons.append("backend_startup_source_not_clean_release")
    if boot and current != boot.get("checkout_sha_at_start"):
        reasons.append("backend_checkout_changed_since_start")
    declared = boot.get("declared_runtime_sha")
    if declared and declared != boot.get("checkout_sha_at_start"):
        reasons.append("declared_backend_release_mismatch")
    if not frontend_sha or frontend_sha == "UNKNOWN":
        reasons.append("frontend_build_unknown")
    elif frontend_sha != boot.get("checkout_sha_at_start"):
        reasons.append("frontend_backend_release_mismatch")
    if frontend_contract != API_CONTRACT:
        reasons.append("frontend_backend_contract_mismatch")
    return {**boot, "current_checkout_sha": current, "frontend_build_sha": frontend_sha or None,
            "compatible": not reasons, "blockers": reasons,
            "provenance_scope": "startup source snapshot; immutable release artifacts still required"}


_SHA_RE = re.compile(r"[a-f0-9]{40,64}")
_COMPAT_CACHE: dict = {}
_COMPAT_CACHE_MAX = 64


def running_sha():
    """Commit whose code this process loaded at startup (no I/O after boot)."""
    boot = _BOOT or {}
    for value in (boot.get("checkout_sha_at_start"), boot.get("declared_runtime_sha")):
        if isinstance(value, str) and _SHA_RE.fullmatch(value):
            return value
    return None


def ui_compatibility(frontend_sha: str):
    """Is the UI's commit contained in the backend's commit?

    The backend must demonstrably contain the published UI commit. An
    unrelated history or missing Git object is not proof that either side is
    older; the publishing gate must treat unknown compatibility as unsafe.
    """
    frontend = (frontend_sha or "").strip().lower()
    backend = running_sha()
    result = {"backend_sha": backend, "frontend_sha": frontend or None, "status": "unknown"}
    if not backend or not _SHA_RE.fullmatch(frontend):
        return result
    key = (frontend, backend)
    if key not in _COMPAT_CACHE:
        # Evict oldest entries when cache grows too large to prevent memory leak
        # in long-running backend sessions with many frontend version checks.
        if len(_COMPAT_CACHE) >= _COMPAT_CACHE_MAX:
            _COMPAT_CACHE.clear()
        if frontend == backend:
            _COMPAT_CACHE[key] = "ok"
        else:
            def is_ancestor(older: str, newer: str) -> bool | None:
                try:
                    rc = subprocess.run(
                        ["git", "merge-base", "--is-ancestor", older, newer],
                        cwd=ROOT, capture_output=True, timeout=3, check=False,
                    ).returncode
                except (OSError, subprocess.SubprocessError):
                    return None
                return {0: True, 1: False}.get(rc)

            # A return code of 1 means "not an ancestor", not "backend older".
            # Repositories on divergent branches can yield 1 in both directions.
            if is_ancestor(frontend, backend) is True:
                _COMPAT_CACHE[key] = "ok"
            elif is_ancestor(backend, frontend) is True:
                _COMPAT_CACHE[key] = "backend_older"
            else:
                return result
    return {**result, "status": _COMPAT_CACHE[key]}
