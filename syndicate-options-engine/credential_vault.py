"""Encrypted credential vault for the standalone, paper-only Syndicate server.

Never stores raw broker tokens in browser storage or a dotenv file. Legacy
plaintext migration is EXPLICIT and non-destructive: runtime refuses to start
while the legacy plaintext file remains, even if an encrypted copy exists.
This module is independent of Sterling's canonical broker credential system.
"""
from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Mapping

from cryptography.fernet import Fernet, InvalidToken

_ALLOWED = frozenset({
    "KITE_API_KEY", "KITE_API_SECRET", "KITE_ACCESS_TOKEN",
    "KITE_USER_ID", "KITE_AUTH_MODE",
})
_MAX_FILE_BYTES = 64 * 1024


def _cipher() -> Fernet:
    raw = os.environ.get("SYNDICATE_CREDENTIAL_KEY", "")
    if not raw:
        raise RuntimeError("SYNDICATE_CREDENTIAL_KEY is required for encrypted broker storage")
    try:
        return Fernet(raw.encode("ascii"))
    except (ValueError, TypeError, UnicodeError):
        raise RuntimeError("SYNDICATE_CREDENTIAL_KEY must be a valid independent Fernet key") from None


def _paths(legacy_path: str) -> tuple[Path, Path]:
    legacy = Path(legacy_path)
    return legacy, Path(str(legacy) + ".enc")


def _check_directory(path: Path) -> None:
    directory = path.parent
    info = directory.stat(follow_symlinks=False)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
        raise RuntimeError("Credential vault directory must be owned by the service user")
    if info.st_mode & 0o022:
        raise RuntimeError("Credential vault directory must not be group/world writable")


def _read_private_file(path: Path) -> bytes:
    if not hasattr(os, "O_NOFOLLOW"):
        raise RuntimeError("No secure no-follow file handling available")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        # Do not expose local paths in caller-visible exceptions; symlinks,
        # unreadable vaults and unsafe file types all fail closed.
        raise RuntimeError("Vault cannot be opened as a trusted private file") from None
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or (info.st_mode & 0o077)
            or info.st_size > _MAX_FILE_BYTES
        ):
            raise RuntimeError("Vault must be a private 0600 regular file with bounded size")
        data = handle.read(_MAX_FILE_BYTES + 1)
        if len(data) > _MAX_FILE_BYTES:
            raise RuntimeError("Vault file exceeds the maximum supported size")
        return data


def _validate_values(values: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(values, dict):
        raise RuntimeError("Invalid broker credential document")
    if set(values).difference(_ALLOWED):
        raise RuntimeError("Unexpected fields in broker credential document")
    checked: dict[str, str] = {}
    for name, value in values.items():
        if not isinstance(value, str) or "\x00" in value or "\r" in value or "\n" in value:
            raise RuntimeError("Malformed broker credential value")
        if len(value) > 8192:
            raise RuntimeError("Broker credential value exceeds size limit")
        checked[name] = value
    return checked


def _encrypt(values: Mapping[str, str]) -> bytes:
    clean = _validate_values(values)
    payload = json.dumps(
        {"schema": 1, "broker": clean}, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return _cipher().encrypt(payload)


def _decrypt(blob: bytes) -> dict[str, str]:
    try:
        payload = json.loads(_cipher().decrypt(blob))
        if not isinstance(payload, dict) or set(payload) != {"schema", "broker"}:
            raise ValueError("Invalid envelope")
        if payload["schema"] != 1:
            raise ValueError("Unexpected envelope schema")
        return _validate_values(payload["broker"])
    except (InvalidToken, ValueError, UnicodeError, TypeError, KeyError, json.JSONDecodeError):
        raise RuntimeError("Cannot decrypt or validate broker credential vault") from None


def _atomic_private_write(destination: Path, payload: bytes, *, replace: bool) -> None:
    _check_directory(destination)
    # Parent directory is exclusively service-owned; reject preexisting links
    # and disallow overwriting a migration target.
    if os.path.lexists(destination):
        info = destination.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or (info.st_mode & 0o077)
        ):
            raise RuntimeError("Unsafe vault destination")
        if not replace:
            raise RuntimeError("Encrypted vault already exists; migration refused")
    name = None
    try:
        fd, name = tempfile.mkstemp(prefix=".syndicate-vault-", dir=destination.parent)
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, destination)
        name = None
        dir_fd = os.open(destination.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if name is not None:
            try:
                os.unlink(name)
            except FileNotFoundError:
                pass


def load_broker_credentials(legacy_path: str) -> dict[str, str]:
    legacy, encrypted = _paths(legacy_path)
    if os.path.lexists(legacy):
        raise RuntimeError(
            "Legacy plaintext broker file still exists; complete verified migration "
            "before starting the standalone service"
        )
    if not os.path.lexists(encrypted):
        return {}
    return _decrypt(_read_private_file(encrypted))


def save_broker_credentials(legacy_path: str, values: dict[str, str]) -> None:
    legacy, encrypted = _paths(legacy_path)
    if os.path.lexists(legacy):
        raise RuntimeError("Refusing to write while legacy plaintext credentials still exist")
    # A wrong or rotated key must NEVER silently overwrite the only copy of a
    # valid encrypted session. Likewise, corrupted data must remain available
    # for forensic recovery instead of being replaced by new ciphertext.
    if os.path.lexists(encrypted):
        _decrypt(_read_private_file(encrypted))
    payload = _encrypt(values)
    _atomic_private_write(encrypted, payload, replace=True)
    if load_broker_credentials(legacy_path) != _validate_values(values):
        raise RuntimeError("Encrypted broker credential read-back verification failed")


def stage_plaintext_migration(legacy_path: str) -> None:
    """Create/verify encrypted copy without deleting or modifying the source.

    This intentionally leaves the runtime NO-GO until the operator backs up
    securely, validates recovery, and removes the plaintext by an approved
    maintenance procedure. Never print decrypted values or the key.
    """
    legacy, encrypted = _paths(legacy_path)
    if not os.path.lexists(legacy):
        raise RuntimeError("No legacy credential file to migrate")
    if os.path.lexists(encrypted):
        raise RuntimeError("Encrypted credential file already exists; refusing overwrite")
    from operator_guard import read_private_broker_env

    _check_directory(legacy)
    values = read_private_broker_env(str(legacy))
    if not values:
        raise RuntimeError("No recognized broker credentials to migrate")
    blob = _encrypt(values)
    _atomic_private_write(encrypted, blob, replace=False)
    if _decrypt(_read_private_file(encrypted)) != _validate_values(values):
        raise RuntimeError("Migration verification failed")
    print(
        "STAGED: Encrypted broker credentials verified. Plaintext source preserved; "
        "standalone service deliberately remains NO-GO until independent recovery "
        "evidence and explicit source retirement."
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Offline, non-destructive legacy vault migration")
    parser.add_argument("command", choices=["stage-migration"])
    parser.add_argument("--legacy-path", required=True)
    args = parser.parse_args()
    stage_plaintext_migration(args.legacy_path)
