import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from app.services import sqlite_writer


def test_fair_writer_timeout_cleanup_and_readers(tmp_path):
    path = tmp_path / "contention.db"
    holder = sqlite3.connect(path)
    holder.execute("PRAGMA journal_mode=WAL")
    holder.execute("CREATE TABLE records(n INTEGER)")
    holder.execute("BEGIN IMMEDIATE")

    def write(n, timeout):
        c = sqlite3.connect(path, timeout=timeout)
        try:
            sqlite_writer.begin(c, "test")
            assert c.execute("PRAGMA busy_timeout").fetchone()[0] == int(timeout * 1000)
            c.execute("INSERT INTO records VALUES (?)", (n,))
            c.commit()
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = []
        for i in range(4):
            tasks.append(pool.submit(write, i, 3))
            limit = time.monotonic() + 1
            while len(sqlite_writer._queues.get(str(path), ())) < i+1 and time.monotonic() < limit:
                time.sleep(.005)
            assert len(sqlite_writer._queues.get(str(path), ())) == i+1
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            write(8, .03)
        independent = sqlite3.connect(tmp_path / "other.db", timeout=0)
        sqlite_writer.begin(independent, "other")
        independent.commit()
        independent.close()
        reader = sqlite3.connect(path, timeout=0)
        assert reader.execute("SELECT * FROM records").fetchall() == []
        reader.close()
        holder.commit()
        for task in tasks:
            task.result()
    assert holder.execute("SELECT n FROM records ORDER BY rowid").fetchall() == [(i,) for i in range(4)]
    assert str(path) not in sqlite_writer._queues
    holder.close()
