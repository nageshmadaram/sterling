"""Atomicity and host-filesystem benchmark; all ledgers are disposable."""
from contextlib import closing
from datetime import date
from pathlib import Path
import json
import sqlite3
from time import perf_counter

import pytest

from app.services import apex_signal_history as history
from app.services.apex_atomic_batch import (
    AtomicSignalBatchWriter, Operation, MAX_OPERATIONS,
)

DAY = date(2026, 12, 7)


def emission(i=1, scope="baseline"):
    row = {"timestamp_ms": 1000+i, "outcome_state": "OBSERVING",
           "last_quote_ms": 1000+i, "target_reached": 0, "token": i}
    return Operation(scope, DAY, "emission", row)


def progress(em, *, state="STOP_OBSERVED", advance=1, scope=None):
    sid, _ = history._emission_identity(em.payload)
    return Operation(scope or em.scope, DAY, "progress",
                     {"outcome_state": state, "target_reached": 0,
                      "last_quote_ms": em.payload["last_quote_ms"] + advance},
                     sid)


def ledger(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        return tuple(db.execute("SELECT * FROM "+table+" ORDER BY scope,signal_id").fetchall()
                     for table in ("apex_signals", "apex_signal_progress"))


def test_ordered_emission_and_terminal_progress(tmp_path):
    path = tmp_path/"batch.sqlite"
    e = emission()
    with closing(AtomicSignalBatchWriter(path)) as writer:
        assert writer.db.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert writer.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        ids = writer.commit([e, progress(e)])
    assert ids[0] == ids[1]
    signals, updates = ledger(path)
    assert len(signals) == len(updates) == 1
    assert json.loads(updates[0][2])["outcome_state"] == "STOP_OBSERVED"


def test_unknown_progress_rolls_back_entire_batch(tmp_path):
    path = tmp_path/"batch.sqlite"
    e = emission()
    with closing(AtomicSignalBatchWriter(path)) as writer:
        with pytest.raises(ValueError, match="Unknown scoped signal"):
            writer.commit([e, progress(e, scope="wrong_scope")])
        assert ledger(path) == ([], [])
        writer.commit([e, progress(e)])
    assert len(ledger(path)[0]) == 1


def test_terminal_regression_rolls_back_other_emissions(tmp_path):
    path = tmp_path/"batch.sqlite"
    e = emission()
    with closing(AtomicSignalBatchWriter(path)) as writer:
        writer.commit([e, progress(e)])
        before = ledger(path)
        with pytest.raises(ValueError, match="Cannot overwrite terminal"):
            writer.commit([emission(2), progress(e, state="OBSERVING", advance=2)])
        assert ledger(path) == before
        # Exact retry is idempotent.
        writer.commit([e, progress(e)])
        assert ledger(path) == before


def test_scope_isolation_and_size_bound(tmp_path):
    path = tmp_path/"batch.sqlite"
    with closing(AtomicSignalBatchWriter(path)) as writer:
        with pytest.raises(ValueError, match="bounded batch size"):
            writer.commit([emission()]*(MAX_OPERATIONS+1))
        assert ledger(path) == ([], [])
        a, b = emission(scope="baseline"), emission(scope="preview")
        writer.commit([a,b,progress(a),progress(b)])
    assert len(ledger(path)[0]) == 2
    assert len(ledger(path)[1]) == 2


def test_no_ack_on_sqlite_failure(tmp_path):
    path = tmp_path/"batch.sqlite"
    with closing(AtomicSignalBatchWriter(path)) as writer:
        with writer.db:
            writer.db.execute("""CREATE TRIGGER fail_progress
                BEFORE INSERT ON apex_signal_progress
                BEGIN SELECT RAISE(ABORT, 'injected failure'); END""")
        e = emission()
        with pytest.raises(sqlite3.IntegrityError, match="injected failure"):
            writer.commit([e,progress(e)])
        assert ledger(path) == ([], [])


def test_host_persistence_benchmark(tmp_path, monkeypatch):
    """Same synthetic ledger, same FULL/WAL, no required speedup assertion."""
    work = []
    for i in range(1,33):
        e = emission(i)
        work.extend([e,progress(e,state="OBSERVING"),
                     progress(e,advance=2)])
    baseline = tmp_path/"baseline.sqlite"
    monkeypatch.setattr(history, "_path", lambda: baseline)
    with closing(history.DurableSignalWriter("baseline",DAY)) as writer:
        start = perf_counter()
        for op in work:
            if op.kind == "emission":
                writer.record(op.payload)
            else:
                writer.record_progress(op.signal_id,op.payload)
        baseline_seconds = perf_counter()-start
    expected = ledger(baseline)
    for width in (8,16,32):
        path = tmp_path/f"batch-{width}.sqlite"
        with closing(AtomicSignalBatchWriter(path)) as writer:
            start = perf_counter()
            for i in range(0,len(work),width):
                writer.commit(work[i:i+width])
            seconds = perf_counter()-start
        assert ledger(path) == expected
        print("APEX_BATCH_BENCHMARK",json.dumps({
            "operations":len(work),"batch_width":width,
            "baseline_commits":len(work),
            "batch_commits":(len(work)+width-1)//width,
            "baseline_seconds":round(baseline_seconds,6),
            "batch_seconds":round(seconds,6),
            "speedup":round(baseline_seconds/seconds,3),
            "ledger_parity":True,"synthetic_workload":True,
            "scanner_integration_tested":False
        }))
