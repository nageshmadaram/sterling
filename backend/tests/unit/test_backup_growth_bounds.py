import sqlite3
from pathlib import Path
import pytest
from app.core import backup_manifest as m

def test_live_wal_writes_do_not_restart_the_snapshot(tmp_path,monkeypatch):
    source=tmp_path/'live.db';dest=tmp_path/'backup.db'
    with sqlite3.connect(source) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('CREATE TABLE observations(id INTEGER PRIMARY KEY, value BLOB)')
        c.executemany('INSERT INTO observations(value) VALUES(?)',[(b'x'*8192,)]*300)
    writes=[]
    def capacity(*args,**kwargs):
        # First call is admission. Write AFTER backup starts on its first progress call.
        writes.append(1)
        if len(writes)==2:
            with sqlite3.connect(source) as writer:
                writer.execute('UPDATE observations SET value=? WHERE id=1',(b'changed',))
    monkeypatch.setattr(m,'require_capacity',capacity)
    m.snapshot_database(source,dest)
    with sqlite3.connect(dest) as c:assert c.execute('SELECT value FROM observations WHERE id=1').fetchone()[0]==b'x'*8192
    with sqlite3.connect(source) as c:assert c.execute('SELECT value FROM observations WHERE id=1').fetchone()[0]==b'changed'

def test_snapshot_deadline_preserves_existing_destination(tmp_path,monkeypatch):
    source=tmp_path/'live.db';dest=tmp_path/'backup.db'
    with sqlite3.connect(source) as c:c.execute('CREATE TABLE data(value)');c.execute('INSERT INTO data VALUES(1)')
    dest.write_bytes(b'existing destination')
    ticks=iter([0,601]);monkeypatch.setattr(m.time,'monotonic',lambda:next(ticks))
    with pytest.raises(TimeoutError,match='deadline'):m.snapshot_database(source,dest)
    assert dest.read_bytes()==b'existing destination'
    assert not list(tmp_path.glob('.*.partial*'))

def test_other_allocations_cannot_spend_the_active_capture_budget(tmp_path,monkeypatch):
    from app.core import storage_capacity as s
    from datetime import datetime
    from types import SimpleNamespace
    import json
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls.fromisoformat('2026-12-16T09:00:00+05:30')
    monkeypatch.setattr(s,'datetime',Clock)
    p=tmp_path/'plan.json';p.write_text(json.dumps({'authorized':True,'day':'2026-12-16','budget_bytes':1024**3,'output':str(tmp_path/'capture')}))
    monkeypatch.setenv('STERLING_PHP_CAPTURE_PLAN',str(p))
    monkeypatch.setattr(s.shutil,'disk_usage',lambda _:SimpleNamespace(free=3*1024**3))
    with pytest.raises(RuntimeError,match='allocation refused'):s.require_capacity([(tmp_path,1024)])
    monkeypatch.delenv('STERLING_PHP_CAPTURE_PLAN')
    s.require_capacity([(tmp_path,1024)])

def test_capture_reservation_expires_after_the_report_window(tmp_path,monkeypatch):
    from app.core import storage_capacity as s
    from datetime import datetime
    import json
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls.fromisoformat('2026-12-16T16:46:00+05:30')
    monkeypatch.setattr(s,'datetime',Clock)
    p=tmp_path/'plan';p.write_text(json.dumps({'authorized':True,'day':'2026-12-16','budget_bytes':1024**3,'output':str(tmp_path/'capture')}))
    monkeypatch.setenv('STERLING_PHP_CAPTURE_PLAN',str(p))
    assert s.capture_reservation(tmp_path.stat().st_dev)==0
