import sqlite3
from app.services import db, ohlcv_store


def test_idle_handle_does_not_pin_a_snapshot_or_block_checkpoint(tmp_path, monkeypatch):
    path = str(tmp_path / "wal.db")
    monkeypatch.setattr(db, "_DB_PATH", path)
    monkeypatch.setattr(db, "_available", True)
    writer = sqlite3.connect(path)
    assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    writer.execute("CREATE TABLE readings (value INTEGER)")
    with db.hold_wal_open():
        writer.execute("INSERT INTO readings VALUES (1)")
        writer.commit()
        writer.close()
        assert (tmp_path / "wal.db-wal").exists()
        writer = sqlite3.connect(path)
        assert writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0,0,0)
        writer.close()
    reader = sqlite3.connect(path)
    assert reader.execute("SELECT value FROM readings").fetchone() == (1,)
    reader.close()


def test_same_candles_do_not_rewrite_but_restatements_persist(tmp_path, monkeypatch):
    path = str(tmp_path / "history.db")
    monkeypatch.setattr(ohlcv_store, "_DB_PATH", path)
    ohlcv_store.init_ohlcv_table()
    row = dict(time=1000,open=10,high=15,low=9,close=11,volume=1)
    save = ohlcv_store.upsert_candles
    assert save("TEST","1m",[row]) == 1
    assert save("TEST","1m",[row]) == 0
    assert save("TEST","1m",[dict(row,close=13)]) == 1
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT close FROM ohlcv").fetchall() == [(13,)]
    conn.close()


def test_identical_import_is_read_only_under_active_writer(tmp_path, monkeypatch):
    from app.services import sqlite_writer
    path = str(tmp_path / "locked.db")
    monkeypatch.setattr(ohlcv_store, "_DB_PATH", path)
    ohlcv_store.init_ohlcv_table()
    row = dict(time=1000,open=10,high=15,low=9,close=11,volume=1)
    save = ohlcv_store.upsert_candles
    assert save("TEST","1m",[row]) == 1
    conn = sqlite3.connect(path)
    conn.execute("BEGIN IMMEDIATE")
    calls = []
    monkeypatch.setattr(sqlite_writer, "begin", lambda *args: calls.append(True))
    try:
        assert save("test","1m",[row]) == 0
        assert calls == []
    finally:
        conn.rollback()
        conn.close()
