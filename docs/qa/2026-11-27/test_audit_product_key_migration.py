import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from audit_product_key_migration import inspect


def fixture():
    c=sqlite3.connect(':memory:')
    c.executescript('''
    CREATE TABLE kite_execution_increments(id INTEGER PRIMARY KEY,account_id TEXT,uid TEXT,symbol TEXT,exchange TEXT,order_id TEXT,side TEXT,cumulative_quantity INTEGER,cumulative_value REAL,signed_quantity INTEGER,price REAL,fees REAL,realized_delta REAL,exchange_ts_ms INTEGER,received_ts_ms INTEGER,raw_json TEXT);
    CREATE TABLE kite_order_intents(account_id TEXT,uid TEXT,order_id TEXT,symbol TEXT,exchange TEXT,side TEXT,strategy_id TEXT,state TEXT,reconciliation_required INTEGER,projection_pending INTEGER,payload_json TEXT,observed_quantity INTEGER,observed_value REAL,quantity INTEGER);
    CREATE TABLE kite_inventory(account_id TEXT,uid TEXT,symbol TEXT,exchange TEXT,net_quantity INTEGER,average_cost REAL,realized_pnl REAL,fees REAL,reconciliation_required INTEGER);
    CREATE TABLE kite_execution_conflicts(id INTEGER);
    CREATE TABLE kite_realized_pnl_events(uid TEXT,event_key TEXT);
    ''')
    return c


def fill(c,oid,qty,price,ts,product='NRML',delta=0,fee=0,account='a',uid='u',exchange='NFO',cq=None,cv=None):
    c.execute('INSERT INTO kite_execution_increments (id,account_id,uid,symbol,exchange,order_id,side,cumulative_quantity,cumulative_value,signed_quantity,price,fees,realized_delta,exchange_ts_ms,received_ts_ms,raw_json) VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (account,uid,'OPT',exchange,oid,'BUY' if qty>0 else 'SELL',cq if cq is not None else abs(qty),cv if cv is not None else abs(qty)*price,qty,price,fee,delta,ts,ts,json.dumps({'product':product})))


def intent(c,oid,qty,price,product='NRML',side='BUY',state='FILLED',requested=None,uid='u',account='a'):
    c.execute('INSERT INTO kite_order_intents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (account,uid,oid,'OPT','NFO',side,'sterling-kite',state,0,0,json.dumps({'product':product}),qty,qty*price,requested if requested is not None else qty))


def inv(c,net,avg,pnl=0,fees=0,flag=0,account='a',uid='u',exchange='NFO'):
    c.execute('INSERT INTO kite_inventory (account_id,uid,symbol,exchange,net_quantity,average_cost,realized_pnl,fees,reconciliation_required) VALUES (?,?,?,?,?,?,?,?,?)',(account,uid,'OPT',exchange,net,avg,pnl,fees,flag))


def report(c):
    c.commit()
    return inspect(c)


class MigrationPreflight(unittest.TestCase):
    def test_sequential_products_preserve_realized(self):
        c=fixture()
        fill(c,'o1',10,100,1,delta=-1,fee=1)
        fill(c,'o2',-10,110,2,delta=98,fee=2)
        fill(c,'o3',5,80,3,product='MIS',delta=-1,fee=1)
        inv(c,5,80,96,4)
        result=report(c)
        self.assertEqual(result['status'],'PREFLIGHT_CLEAR',result)
        self.assertEqual(result['candidate_product_keys'],2)
        self.assertEqual(result['active_product_keys'],1)
        self.assertFalse(result['cutover_authorized'])

    def test_simultaneous_products_do_not_net(self):
        c=fixture();fill(c,'o1',10,100,1);fill(c,'o2',-10,110,2,product='MIS',delta=100);inv(c,0,0,100)
        result=report(c)
        self.assertEqual(result['active_product_keys'],2)
        self.assertIn('MULTIPLE_ACTIVE_PRODUCT_KEYS',result['blocking_counts'])
        self.assertIn('REALIZED_DELTA_WOULD_CHANGE',result['blocking_counts'])

    def test_unknown_product(self):
        c=fixture();fill(c,'o1',10,100,1,product=None);inv(c,10,100)
        self.assertIn('UNKNOWN_OR_AMBIGUOUS_PRODUCT_ORDER',report(c)['blocking_counts'])

    def test_canonical_product_resolves_missing_raw(self):
        c=fixture();fill(c,'o1',10,100,1,product=None);intent(c,'o1',10,100);inv(c,10,100)
        self.assertEqual(report(c)['status'],'PREFLIGHT_CLEAR')

    def test_raw_journal_product_conflict(self):
        c=fixture();fill(c,'o1',10,100,1,product='MIS');intent(c,'o1',10,100);inv(c,10,100)
        self.assertIn('ORDER_PRODUCT_OR_IDENTITY_CONFLICT',report(c)['blocking_counts'])

    def test_foreign_order_link(self):
        c=fixture();fill(c,'o1',10,100,1);intent(c,'o1',10,100,uid='other');inv(c,10,100)
        self.assertIn('ORDER_PRODUCT_OR_IDENTITY_CONFLICT',report(c)['blocking_counts'])

    def test_terminal_watermark_must_be_complete(self):
        c=fixture();fill(c,'o1',10,100,1);intent(c,'o1',10,100,requested=20);inv(c,10,100)
        self.assertIn('INVALID_FILL_CHAIN',report(c)['blocking_counts'])

    def test_missing_timestamp(self):
        c=fixture();fill(c,'o1',10,100,0);inv(c,10,100)
        self.assertIn('INVALID_FILL_CHAIN',report(c)['blocking_counts'])

    def test_timestamp_tie(self):
        c=fixture();fill(c,'o1',10,100,1);fill(c,'o2',10,100,1);inv(c,20,100)
        self.assertIn('AMBIGUOUS_EXCHANGE_ORDERING',report(c)['blocking_counts'])

    def test_wrong_cumulative_value(self):
        c=fixture();fill(c,'o1',10,100,1,cv=999);inv(c,10,100)
        self.assertIn('INVALID_FILL_CHAIN',report(c)['blocking_counts'])

    def test_missing_inventory(self):
        c=fixture();fill(c,'o1',10,100,1)
        self.assertIn('MISSING_INVENTORY_PROJECTION',report(c)['blocking_counts'])

    def test_wrong_inventory(self):
        c=fixture();fill(c,'o1',10,100,1);inv(c,10,101)
        self.assertIn('LEGACY_PROJECTION_MISMATCH',report(c)['blocking_counts'])

    def test_unsettled_intent(self):
        c=fixture();intent(c,'o1',10,100,state='PARTIAL')
        result=report(c)['blocking_counts']
        self.assertIn('UNSETTLED_INTENT',result)
        self.assertIn('OBSERVED_ORDER_WITHOUT_SIGNED_FILLS',result)

    def test_flag_and_retained_conflict(self):
        c=fixture();inv(c,0,0,flag=1);c.execute('INSERT INTO kite_execution_conflicts VALUES (1)')
        result=report(c)['blocking_counts']
        self.assertIn('FLAGGED_INVENTORY',result)
        self.assertIn('RETAINED_CONFLICT_ROWS',result)

    def test_additive_overlap_and_duplicate_owner(self):
        c=fixture();fill(c,'o1',10,100,1);inv(c,10,100)
        c.executemany('INSERT INTO kite_realized_pnl_events VALUES (?,?)',[('u','gamma-unwind:a:o1'),('other','gamma-unwind:a:o1'),('u','broker-fees:a:o1:10')])
        result=report(c)['blocking_counts']
        self.assertEqual(result['SIGNED_ADDITIVE_OVERLAP'],2)
        self.assertIn('AMBIGUOUS_ADDITIVE_EVENT_OWNER',result)

    def test_account_isolation_and_exact_order_prefix(self):
        c=fixture();fill(c,'o1',10,100,1);inv(c,10,100)
        c.executemany('INSERT INTO kite_realized_pnl_events VALUES (?,?)',[('u','gamma-unwind:b:o1'),('u','broker-fees:a:o10:10')])
        self.assertEqual(report(c)['status'],'PREFLIGHT_CLEAR')

    def test_explicit_row_limit(self):
        c=fixture();fill(c,'o1',10,100,1);fill(c,'o2',10,100,2);c.commit()
        with self.assertRaisesRegex(ValueError,'row limit'):
            inspect(c,1)

    def test_cli_read_only_and_exit_status(self):
        script=Path(__file__).with_name('audit_product_key_migration.py')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'snapshot.db'
            c=fixture();fill(c,'o1',10,100,1);inv(c,10,100);c.commit()
            dest=sqlite3.connect(path);c.backup(dest);dest.close();c.close()
            before=hashlib.sha256(path.read_bytes()).digest()
            p=subprocess.run([sys.executable,str(script),'--snapshot',str(path)],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(json.loads(p.stdout)['status'],'PREFLIGHT_CLEAR')
            self.assertEqual(before,hashlib.sha256(path.read_bytes()).digest())
            self.assertEqual([p.name for p in Path(d).iterdir()],['snapshot.db'])
            with sqlite3.connect(path) as dest: dest.execute('UPDATE kite_inventory SET reconciliation_required=1')
            p=subprocess.run([sys.executable,str(script),'--snapshot',str(path)],capture_output=True,text=True)
            self.assertEqual(p.returncode,2,p.stderr)
            self.assertEqual(json.loads(p.stdout)['status'],'BLOCKED')
            Path(str(path)+'-wal').touch()
            p=subprocess.run([sys.executable,str(script),'--snapshot',str(path)],capture_output=True,text=True)
            self.assertEqual(p.returncode,2)
            self.assertIn('sidecars',p.stderr)


if __name__=='__main__': unittest.main()
