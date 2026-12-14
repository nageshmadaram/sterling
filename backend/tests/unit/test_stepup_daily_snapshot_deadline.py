"""SQLite preparation controls only; no market observations or outcomes."""
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts import run_stepup_unified_daily as daily


class SnapshotDeadline(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 9, 14, tzinfo=daily.IST)
        self.deadline = self.now + timedelta(minutes=1)

    def test_expired_deadline_creates_no_destination(self):
        with TemporaryDirectory() as tmp, patch.object(daily, 'datetime') as clock:
            clock.now.return_value = self.deadline
            dest = Path(tmp) / 'copy.sqlite3'
            with self.assertRaises(TimeoutError):
                daily.snapshot(Path(tmp) / 'missing.sqlite3', dest, deadline=self.deadline)
            self.assertFalse(dest.exists())

    def test_busy_backup_checks_deadline_and_does_not_validate_copy(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / 'source.sqlite3'
            source.touch()
            dest = Path(tmp) / 'copy.sqlite3'
            src, out = Mock(), Mock()
            out.__enter__ = Mock(return_value=out)
            out.__exit__ = Mock(return_value=False)
            def backup(target, **kwargs):
                self.assertIs(target, out)
                kwargs['progress'](sqlite3.SQLITE_BUSY, 1, 1)
            src.backup.side_effect = backup
            with patch.object(daily.sqlite3, 'connect', side_effect=[src, out]), \
                 patch.object(daily, 'datetime') as clock:
                clock.now.side_effect = [self.now, self.deadline]
                with self.assertRaises(TimeoutError):
                    daily.snapshot(source, dest, deadline=self.deadline)
            out.execute.assert_not_called()
            src.close.assert_called_once()
            out.close.assert_called_once()

    def test_successful_snapshot_preserves_source_and_private_copy(self):
        with TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / 'source.sqlite3', Path(tmp) / 'copy.sqlite3'
            with sqlite3.connect(source) as db:
                db.execute('CREATE TABLE preparation_check (value TEXT)')
                db.execute('INSERT INTO preparation_check VALUES (?)', ('metadata only',))
            original = source.read_bytes()
            with patch.object(daily, 'datetime') as clock:
                clock.now.return_value = self.now
                daily.snapshot(source, dest, deadline=self.deadline)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            with sqlite3.connect(dest) as db:
                self.assertEqual(db.execute('SELECT value FROM preparation_check').fetchall(), [('metadata only',)])

    def test_wal_writer_does_not_change_pinned_copy(self):
        with TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / 'source.sqlite3', Path(tmp) / 'copy.sqlite3'
            connect = sqlite3.connect
            writer = connect(source)
            self.addCleanup(writer.close)
            writer.execute('PRAGMA journal_mode=WAL')
            writer.execute('CREATE TABLE control (payload BLOB)')
            writer.execute('INSERT INTO control VALUES (zeroblob(2097152))')
            writer.commit()
            copied = []
            class PinnedSource:
                def __init__(self, conn):
                    self.conn = conn
                def __getattr__(self, name):
                    return getattr(self.conn, name)
                def backup(self, target, **kwargs):
                    callback = kwargs['progress']
                    def progress(*args):
                        if not copied:
                            writer.execute('INSERT INTO control VALUES (NULL)')
                            writer.commit()
                            copied.append(True)
                        callback(*args)
                    self.conn.backup(target, **{**kwargs, 'progress': progress})
            def connection(path, **kwargs):
                conn = connect(path, **kwargs)
                return PinnedSource(conn) if kwargs.get('uri') else conn
            with patch.object(daily.sqlite3, 'connect', side_effect=connection):
                daily.snapshot(source, dest)
            self.assertTrue(copied)
            self.assertEqual(writer.execute('SELECT count(*) FROM control').fetchone(), (2,))
            with connect(dest) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM control').fetchone(), (1,))


if __name__ == '__main__':
    unittest.main()

class AttemptReceipt(unittest.TestCase):
    def test_failure_receipt_is_operational_only_and_keeps_existing_evidence(self):
        import json
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            marker=root/'recorded-evidence'
            marker.write_bytes(b'unchanged')
            daily.attempt_status(root,'a'*40,'PREPARING_DATABASE')
            daily.attempt_status(root,'a'*40,'PREPARATION_FAILED','SNAPSHOT_DEADLINE_EXCEEDED')
            result=json.loads((root/'status.json').read_text())
            self.assertEqual(result['state'],'PREPARATION_FAILED')
            self.assertFalse(result['market_evidence'])
            self.assertFalse(result['live_execution'])
            self.assertEqual(marker.read_bytes(),b'unchanged')
            self.assertEqual((root/'status.json').stat().st_mode&0o777,0o600)
