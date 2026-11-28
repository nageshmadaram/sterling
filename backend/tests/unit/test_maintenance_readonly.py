"""Maintenance read-only attachment tests against real disposable SQLite files."""
import sqlite3

import pytest

from app.services import db, snapback_live_positions
from app.services.auth import user_store
from app.services.exchanges.kite import accounts


@pytest.fixture
def existing(tmp_path, monkeypatch):
    path = tmp_path / "maintenance-test.db"
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        for table in ("execution_control", "system_config", "kite_accounts",
                      "users", "kite_order_intents"):
            conn.execute(f"CREATE TABLE {table}(value TEXT)")
        conn.execute("INSERT INTO system_config VALUES ('committed')")
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setattr(db, "_DB_PATH", str(path))
    monkeypatch.setattr(db, "_available", False)
    monkeypatch.setattr(db, "_maintenance_readonly", False)
    return path


def test_readonly_attachment_reads_committed_state_with_active_writer(existing):
    writer = sqlite3.connect(existing)
    try:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE system_config SET value='uncommitted'")
        db.begin_maintenance_inspection()
        assert db.is_available()
        with db._conn() as reader:
            assert reader.execute("SELECT value FROM system_config").fetchone()[0] == "committed"
            with pytest.raises(sqlite3.OperationalError):
                reader.execute("UPDATE system_config SET value='forbidden'")
        with pytest.raises(RuntimeError, match="Schema initialization refused"):
            db.init()
        assert writer.in_transaction
        writer.rollback()
    finally:
        writer.close()


def test_missing_database_is_not_created(existing, monkeypatch):
    missing = existing.parent / "missing-test.db"
    monkeypatch.setattr(db, "_DB_PATH", str(missing))
    with pytest.raises(FileNotFoundError):
        db.begin_maintenance_inspection()
    assert not missing.exists()
    assert not db.is_available()
    assert not db.maintenance_readonly()


def test_missing_required_table_fails_closed(existing):
    with sqlite3.connect(existing) as conn:
        conn.execute("DROP TABLE kite_order_intents")
    with pytest.raises(sqlite3.OperationalError):
        db.begin_maintenance_inspection()
    assert not db.is_available()
    assert not db.maintenance_readonly()


def test_existing_runtime_cannot_enter_one_shot_mode(existing, monkeypatch):
    monkeypatch.setattr(db, "_available", True)
    with pytest.raises(RuntimeError, match="fresh process"):
        db.begin_maintenance_inspection()


def test_bootstrap_readonly_skips_schema_and_admin_seed(existing, monkeypatch):
    db.begin_maintenance_inspection()
    monkeypatch.setattr(accounts, "_loaded", False)
    monkeypatch.setattr(accounts, "_accounts", {})
    monkeypatch.setattr(user_store, "_loaded", False)
    monkeypatch.setattr(user_store, "_users", {})

    def forbidden():
        pytest.fail("maintenance attempted schema initialization or seed")

    monkeypatch.setattr(accounts, "_init_table", forbidden)
    monkeypatch.setattr(user_store, "_init_table", forbidden)
    monkeypatch.setattr(user_store, "_maybe_seed_admin", forbidden)
    monkeypatch.setattr(accounts, "_load_from_db", lambda: [])
    monkeypatch.setattr(user_store, "_load_from_db", lambda: [])
    accounts.bootstrap()
    user_store.bootstrap()
    assert accounts._loaded and user_store._loaded
    assert not user_store.has_active_admin_credential()


def test_snapback_readonly_requires_existing_store(existing, tmp_path):
    db.begin_maintenance_inspection()
    path = tmp_path / "snapback-test.db"
    with pytest.raises(FileNotFoundError):
        snapback_live_positions.LivePositionStore(path)
    assert not path.exists()
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE snapback_live_positions(uid TEXT)")
    store = snapback_live_positions.LivePositionStore(path)
    assert store.known_uids() == []
    conn = store._connect()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO snapback_live_positions VALUES ('forbidden')")
    finally:
        conn.close()
