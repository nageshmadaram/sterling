#!/usr/bin/env python3
"""Read-only, secret-free observations for a Sterling OAuth maintenance restart.

This is NOT a maintenance gate. Never interpret its output as approval for
backend restart, trading, broker logout, or merging/publishing an OAuth build.
It does not import backend modules, open SQLite, contact the broker or
GitHub provider, modify files directly, or run Sterling mutation commands.
It asks the existing local Sterling status CLI for release identity.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
KEYS = frozenset({"STERLING_STATE_ROOT", "STERLING_BACKUP_ROOT", "STERLING_SAFE_MODE_FILE"})
GIB = 1024 ** 3


def _read_path_settings(path: Path) -> dict[str, str]:
    """Parse ONLY the three filesystem path keys. Never read or print credentials."""
    if not path.is_file() or path.is_symlink():
        return {}
    parsed: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() not in KEYS:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        # Never evaluate substitutions, variables, shell, or relative paths.
        if value.startswith("/") and all(c not in value for c in (chr(36), chr(96), chr(92), chr(10))):
            parsed[key.strip()] = value
    return parsed


def _locations(root: Path, home: Path) -> tuple[Path, Path]:
    config = _read_path_settings(root / "backend" / ".env")
    config.update(_read_path_settings(home / ".config" / "sterling" / "sterling.env"))
    # A developer shell may override a service variable. If a path variable
    # conflicts, do not infer actual service configuration from that shell.
    state_value = config.get("STERLING_STATE_ROOT")
    state_root = Path(state_value) if state_value else root
    backup_root = Path(config["STERLING_BACKUP_ROOT"]) if config.get("STERLING_BACKUP_ROOT") else (
        state_root / "data" / "backups" / "snapback" if state_value else root / "backups" / "snapback"
    )
    safe_mode = Path(config["STERLING_SAFE_MODE_FILE"]) if config.get("STERLING_SAFE_MODE_FILE") else state_root / "data" / "safe_mode.json"
    return backup_root, safe_mode


def _latest_backup(backup_root: Path) -> tuple[Path | None, dict]:
    if not backup_root.is_dir() or backup_root.is_symlink():
        return None, {}
    options = []
    for child in backup_root.iterdir():
        if not child.is_dir() or child.is_symlink() or not any(
            f.is_file() and not f.is_symlink() for f in child.glob("*.db")
        ):
            continue
        manifest = {}
        when = child.stat().st_mtime
        p = child / "manifest.json"
        if p.is_file() and not p.is_symlink():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    manifest = data
                    date = datetime.fromisoformat(str(data["created_at"]))
                    when = (date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date).timestamp()
            except (OSError, ValueError, TypeError, KeyError):
                pass
        options.append((when, child, manifest))
    if not options:
        return None, {}
    _, child, manifest = max(options, key=lambda v: v[0])
    return child, manifest


def _backup_bytes(path: Path) -> int | None:
    """Count source bytes without following symlinks or modifying files."""
    total = 0
    try:
        for parent, dirs, files in os.walk(path, followlinks=False):
            dirs[:] = [d for d in dirs if not (Path(parent) / d).is_symlink()]
            for name in files:
                p = Path(parent) / name
                if not p.is_symlink():
                    total += p.stat().st_size
    except OSError:
        return None
    return total


def _safe_state(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        return {"available": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"available": False}
        triggers = data.get("triggers") or []
        if not isinstance(triggers, (list, tuple)):
            triggers = []
        reason = str(data.get("reason") or "").lower()
        return {
            "available": True,
            "engaged": data.get("state") == "SAFE_MODE",
            "storage_trigger_recorded": "STORAGE_UNAVAILABLE" in triggers,
            "io_reason_recorded": "disk i/o error" in reason,
        }
    except (OSError, ValueError, TypeError):
        return {"available": False}


def _storage_journal() -> dict:
    """Bounded sampling of user-service logs; never return or echo raw lines."""
    try:
        result = subprocess.run(
            ["journalctl", "--user", "--unit", "sterling-backend.service",
             "--since", "-24 hours", "--lines", "2000", "--no-pager",
             "--output", "cat", "--quiet"],
            capture_output=True, text=True, timeout=15, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return {"available": False}
    lines = result.stdout.splitlines()
    return {
        "available": True,
        "sampled_lines": len(lines),
        "storage_fault_messages": sum(
            "storage fault" in s.lower() or "disk i/o error" in s.lower() for s in lines
        ),
        "database_reopened_messages": sum(
            "trading database reopened" in s.lower() for s in lines
        ),
    }


def _runtime(root: Path) -> dict:
    try:
        raw = subprocess.check_output(
            [str(root / "sterling.sh"), "status"], cwd=root, text=True,
            stderr=subprocess.DEVNULL, timeout=8,
        )
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError()
        return {
            "available": True,
            "backend_sha": result.get("backend_runtime_sha") if
                isinstance(result.get("backend_runtime_sha"), str) and
                SHA_RE.fullmatch(result["backend_runtime_sha"]) else None,
            "backend_ready": result.get("backend_ready") is True,
            "frontend_sha": result.get("release_commit") if
                isinstance(result.get("release_commit"), str) and
                SHA_RE.fullmatch(result["release_commit"]) else None,
        }
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"available": False, "backend_sha": None}


def inspect(root: Path, home: Path) -> dict:
    backup_root, safe_mode = _locations(root, home)
    latest, manifest = _latest_backup(backup_root)
    runtime = _runtime(root)
    safe = _safe_state(safe_mode)
    journal = _storage_journal()
    backup_bytes = _backup_bytes(latest) if latest else None
    try:
        free = os.statvfs(root)
        free_bytes = free.f_bavail * free.f_frsize
    except OSError:
        free_bytes = None
    sha = manifest.get("release_sha")
    sha_valid = isinstance(sha, str) and bool(SHA_RE.fullmatch(sha))
    restore = str(manifest.get("restore_test_status") or "UNKNOWN").upper()
    if restore not in ("PASSED", "FAILED", "UNTESTED"):
        restore = "UNKNOWN"
    return {
        "runtime": runtime,
        "safe_mode": safe,
        "backend_storage_journal_last_24h_bounded": journal,
        "backup": {
            "found": latest is not None,
            "manifest_readable": bool(manifest),
            "restore_status": restore,
            "release_matches_running_backend": (
                sha == runtime.get("backend_sha") if sha_valid and runtime.get("backend_sha") else None
            ),
            "total_bytes": backup_bytes,
            "estimated_free_after_one_restore_bytes": (
                free_bytes - backup_bytes if free_bytes is not None and backup_bytes is not None else None
            ),
        },
        "disk": {
            "free_bytes": free_bytes,
            "meets_2gib_reserve_now": free_bytes >= 2 * GIB if free_bytes is not None else None,
        },
    }


def main() -> int:
    try:
        root = Path.cwd().resolve(strict=True)
        if not (root / "sterling.sh").is_file() or not (root / "backend").is_dir():
            raise ValueError("Run from the existing Sterling repository root")
        result = inspect(root, Path.home())
    except (OSError, ValueError) as exc:
        print("READ_ONLY_EVIDENCE_UNKNOWN:", type(exc).__name__)
        return 2
    print("STERLING_OAUTH_MAINTENANCE_EVIDENCE (read-only observations)")
    print(json.dumps(result, indent=2, sort_keys=True))
    print("NO broker calls; NO SQLite connections; NO file modification; NO secrets printed.")
    print("UNKNOWN: broker inventory for every live account, storage integrity, restore proof")
    print("  unless externally recorded PASSED, and safe controlled-restart authorization.")
    print("READ_ONLY_EVIDENCE_COMPLETE — NOT DEPLOYMENT APPROVAL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
