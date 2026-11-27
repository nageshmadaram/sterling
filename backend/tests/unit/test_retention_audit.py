from pathlib import Path
import sqlite3

import pytest

from app.core.retention_audit import compare_snapshots


def _db(path, rows):
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE trades(account TEXT, instrument TEXT, ts INTEGER, pnl INTEGER, PRIMARY KEY(account,instrument,ts))")
        conn.executemany("INSERT INTO trades VALUES(?,?,?,?)", rows)
        conn.execute("CREATE TABLE unclassified(value TEXT)")
        conn.execute("INSERT INTO unclassified VALUES('retained')")
    return path


def test_explicit_domain_identity_preserves_conflicts(tmp_path):
    old = _db(tmp_path / "old.db", [
        ("A", "X", 1, 10), ("A", "X", 2, 20), ("B", "X", 1, 30)])
    current = _db(tmp_path / "current.db", [
        ("A", "X", 1, 10), ("A", "X", 2, 25), ("A", "Y", 1, 30)])
    before = old.read_bytes(), current.read_bytes()
    report = compare_snapshots(old, current, {"trades": ["account", "instrument", "ts"]})
    assert report["tables"]["trades"] == {
        "status": "COMPARED", "exact": 1, "historical_only": 1, "conflicting": 1}
    assert report["tables"]["unclassified"]["status"] == "UNRESOLVED_IDENTITY"
    assert report["delete_authorized"] is False
    assert before == (old.read_bytes(), current.read_bytes())


def test_nonunique_identity_is_unresolved(tmp_path):
    old = _db(tmp_path / "old.db", [("A", "X", 1, 10), ("A", "Y", 1, 20)])
    current = _db(tmp_path / "current.db", [("A", "X", 1, 10)])
    result = compare_snapshots(old, current, {"trades": ["account"]})
    assert result["tables"]["trades"]["status"] == "UNRESOLVED_NONUNIQUE_OR_NULL_KEY"


def test_sidecar_refuses_immutable_comparison(tmp_path):
    old = _db(tmp_path / "old.db", [])
    current = _db(tmp_path / "current.db", [])
    Path(str(old) + "-wal").write_bytes(b"not a clean snapshot")
    with pytest.raises(ValueError, match="sidecars"):
        compare_snapshots(old, current, {})
