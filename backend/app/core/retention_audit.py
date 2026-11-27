"""Read-only candidate analysis for immutable offline Sterling SQLite snapshots.

Never infer that a current database contains an older snapshot solely from
row counts. Compare explicit table identity and full row content. No writes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _immutable(path: Path) -> sqlite3.Connection:
    path = path.absolute()
    if not path.is_file() or path.resolve(strict=True) != path:
        raise ValueError("Expected a regular immutable snapshot")
    for suffix in ("-wal", "-shm", "-journal"):
        if Path(str(path) + suffix).exists():
            raise ValueError("Snapshot has SQLite sidecars; obtain a consistent offline snapshot first")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


def _tables(conn):
    return {name: sql for name, sql in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )}


def _columns(conn, table):
    return list(conn.execute("PRAGMA table_info(" + _quote(table) + ")"))


def compare_snapshots(old: Path, current: Path, identities: dict) -> dict:
    """Count equal, historical-only and conflicting rows using explicit identities.

    Identities must be domain-reviewed table -> ordered column-name arrays.
    Tables with unknown identity, changed schema, NULL/duplicate keys or
    unsupported column types are explicitly unresolved. No deletions authorized.
    """
    from contextlib import closing

    report = {}
    with closing(_immutable(old)) as left, closing(_immutable(current)) as right:
        for conn in (left, right):
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Snapshot failed SQLite integrity check")
        lt, rt = _tables(left), _tables(right)
        for table, schema in lt.items():
            key = identities.get(table)
            if not isinstance(key, list) or not key or any(not isinstance(c, str) for c in key):
                report[table] = {"status": "UNRESOLVED_IDENTITY"}
                continue
            if rt.get(table) != schema or not schema or schema.upper().startswith("CREATE VIRTUAL TABLE"):
                report[table] = {"status": "UNRESOLVED_SCHEMA"}
                continue
            columns = [r[1] for r in _columns(left, table)]
            if len(set(key)) != len(key) or not set(key) <= set(columns):
                report[table] = {"status": "UNRESOLVED_IDENTITY"}
                continue
            if _columns(left, table) != _columns(right, table):
                report[table] = {"status": "UNRESOLVED_SCHEMA"}
                continue
            table_sql = _quote(table)
            key_sql = ", ".join(_quote(c) for c in key)
            null_predicate = " OR ".join(_quote(c) + " IS NULL" for c in key)
            def ambiguous(conn):
                return (conn.execute(f"SELECT 1 FROM {table_sql} WHERE {null_predicate} LIMIT 1").fetchone()
                        or conn.execute(f"SELECT 1 FROM {table_sql} GROUP BY {key_sql} HAVING count(*) > 1 LIMIT 1").fetchone())
            if ambiguous(left) or ambiguous(right):
                report[table] = {"status": "UNRESOLVED_NONUNIQUE_OR_NULL_KEY"}
                continue
            cols_sql = ", ".join(map(_quote, columns))
            key_pred = " AND ".join(_quote(c) + " IS ?" for c in key)
            positions = [columns.index(c) for c in key]
            counts = {"exact": 0, "historical_only": 0, "conflicting": 0}
            for row in left.execute(f"SELECT {cols_sql} FROM {table_sql}"):
                matches = right.execute(
                    f"SELECT {cols_sql} FROM {table_sql} WHERE {key_pred} LIMIT 2",
                    tuple(row[i] for i in positions),
                ).fetchall()
                if not matches:
                    counts["historical_only"] += 1
                elif (len(matches) == 1 and all(type(a) is type(b) and a == b
                                               for a, b in zip(row, matches[0]))):
                    counts["exact"] += 1
                else:
                    counts["conflicting"] += 1
            report[table] = {"status": "COMPARED", **counts}
    return {"tables": report, "delete_authorized": False,
            "historical_source_retained": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("older", type=Path)
    parser.add_argument("current_snapshot", type=Path)
    parser.add_argument("identity_json", type=Path)
    args = parser.parse_args()
    identities = json.loads(args.identity_json.read_text())
    if not isinstance(identities, dict):
        parser.error("identity_json must be a table -> key columns object")
    print(json.dumps(compare_snapshots(args.older, args.current_snapshot, identities), indent=2))


if __name__ == "__main__":
    main()
