"""Read-only Apex provisioning audit. No worker, broker, or database writes."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path


def binding(env, suffix):
    a = env.get("STERLING_APEX_" + suffix)
    b = env.get("STERLING_POINTGUARD_" + suffix)
    if a is not None and b is not None and a != b:
        raise ValueError("CONFLICT")
    return a if a is not None else b


MAX_DECLARATION_BYTES = 262144


def read_declaration(path):
    """Read a bounded JSON object without executing configuration content."""
    with Path(path).open("rb") as f:
        raw = f.read(MAX_DECLARATION_BYTES + 1)
    if len(raw) > MAX_DECLARATION_BYTES:
        raise ValueError("DECLARATION_TOO_LARGE")
    try:
        data = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("INVALID_DECLARATION") from exc
    if not isinstance(data, dict):
        raise ValueError("INVALID_DECLARATION")
    return data


def same_file(a, b):
    a, b = Path(a), Path(b)
    if a.resolve() == b.resolve():
        return True
    try:
        return a.samefile(b)
    except FileNotFoundError:
        return False


def journal_state(path):
    """Reject existing unrelated SQLite databases rather than initializing them."""
    p = Path(path)
    if p.is_symlink():
        return "SYMLINK_REFUSED"
    if not p.exists():
        parent = p.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        return "NOT_CREATED" if parent.is_dir() and os.access(parent, os.W_OK) else "PARENT_UNWRITABLE"
    if not p.is_file():
        return "NOT_A_FILE"
    try:
        with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"runs", "frames", "events"}.issubset(tables) or tables & {"users", "kite_accounts", "positions", "system_config"}:
                return "WRONG_JOURNAL_SCHEMA"
            expected = {
                "runs": {"id", "owner", "account", "config", "state"},
                "frames": {"run", "seq", "epoch", "receipt", "unix", "tick"},
                "events": {"run", "event_id", "payload"},
            }
            for table, fields in expected.items():
                if not fields.issubset({row[1] for row in db.execute("PRAGMA table_info("+table+")")}):
                    return "WRONG_JOURNAL_SCHEMA"
        return "PRESENT" if os.access(p, os.R_OK | os.W_OK) else "UNWRITABLE"
    except (OSError, sqlite3.Error, ValueError):
        return "UNAVAILABLE"


def audit(env):
    result = {}
    paths = {}
    for suffix in ("CONFIG", "DB", "VALIDATION"):
        key = suffix.lower()
        try:
            value = binding(env, suffix)
            if not value:
                result[key] = "NOT_CONFIGURED"
                continue
            p = Path(value)
            paths[key] = p
            if suffix == "DB":
                result[key] = journal_state(p)
            elif not p.is_file():
                result[key] = "FILE_MISSING"
            else:
                data = read_declaration(p)
                required = {"owner", "account", "settings"} if suffix == "CONFIG" else {"owner", "account", "plan", "runs"}
                result[key] = "PRESENT" if isinstance(data, dict) and required.issubset(data) else "INVALID_DECLARATION"
        except (OSError, ValueError, UnicodeError) as exc:
            result[key] = str(exc) if str(exc) in {"CONFLICT", "DECLARATION_TOO_LARGE", "INVALID_DECLARATION"} else "UNAVAILABLE"
    if "db" in paths:
        for other in ("config", "validation"):
            try:
                if other in paths and same_file(paths["db"], paths[other]):
                    result["db"] = "PATH_COLLISION"
            except (OSError, RuntimeError, ValueError):
                result["db"] = "UNAVAILABLE"
    return result


def main():
    from app.core.runtime_env import load_sterling_env
    load_sterling_env()
    result = audit(os.environ)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["config"] == "PRESENT" and result["db"] in {"PRESENT", "NOT_CREATED"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
