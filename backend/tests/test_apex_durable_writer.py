from datetime import date
import sqlite3

import pytest

from app.services import apex_signal_history as store

DAY = date(2026,12,4)


def test_durable_writer_acknowledgement_and_terminal_invariants(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    writer = store.DurableSignalWriter("scope-a",DAY)
    try:
        assert writer.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert writer.db.execute("PRAGMA synchronous").fetchone()[0] == 2
        row = {"timestamp_ms":1000,"last_quote_ms":1000,
               "target_reached":0,"outcome_state":"OBSERVING"}
        sid = writer.record(row)
        assert store.record("scope-a",DAY,row) == sid
        assert store.read("scope-a",DAY)[1] == 1
        p = {"last_quote_ms":2000,"target_reached":1,"outcome_state":"OBSERVING"}
        writer.record_progress(sid,p)
        assert store.read("scope-a",DAY)[0][0]["last_quote_ms"] == 2000
        with pytest.raises(ValueError,match="regress"):
            writer.record_progress(sid,{**p,"last_quote_ms":1999})
        terminal = {**p,"last_quote_ms":3000,"outcome_state":"STOP_OBSERVED"}
        writer.record_progress(sid,terminal)
        writer.record_progress(sid,terminal)
        with pytest.raises(ValueError,match="terminal"):
            writer.record_progress(sid,{**p,"last_quote_ms":4000})
        assert store.read("scope-a",DAY)[0][0]["outcome_state"] == "STOP_OBSERVED"
        assert store.read("scope-b",DAY)[1] == 0
        # Another scoped writer cannot update this emission.
        other = store.DurableSignalWriter("scope-b",DAY)
        try:
            with pytest.raises(ValueError,match="Unknown scoped"):
                other.record_progress(sid,p)
        finally:
            other.close()
        # Backup via SQLite includes committed WAL contents without closing writer.
        from contextlib import closing
        with closing(sqlite3.connect(tmp_path/"snapshot.sqlite3")) as copy:
            writer.db.backup(copy)
            saved = copy.execute("SELECT payload FROM apex_signal_progress").fetchone()
            assert saved is not None and "STOP_OBSERVED" in saved[0]
    finally:
        writer.close()


def test_commit_failure_never_acknowledges_emission(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    writer = store.DurableSignalWriter("scope-a",DAY)
    try:
        writer.db.execute("CREATE TRIGGER reject_insert BEFORE INSERT ON apex_signals "
                          "BEGIN SELECT RAISE(ABORT, 'fixture failure'); END")
        with pytest.raises(sqlite3.IntegrityError):
            writer.record({"timestamp_ms":1000})
        assert store.read("scope-a",DAY)[1] == 0
        assert not writer.db.in_transaction
    finally:
        writer.close()
