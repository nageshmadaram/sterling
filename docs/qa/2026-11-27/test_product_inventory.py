import importlib
from pathlib import Path
import sqlite3
import sys
import unittest
from decimal import Decimal

from test_audit_product_key_migration import fixture,fill,inv

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'backend'))
project=importlib.import_module('app.services.kite_engine.product_inventory').project


class ProductInventory(unittest.TestCase):
    def setUp(self):
        self.c=fixture()
        self.addCleanup(self.c.close)
        self.c.row_factory=sqlite3.Row
        for table,column in [('kite_execution_increments',"product_identity TEXT NOT NULL DEFAULT ''"),('kite_execution_increments','lot_size INTEGER NOT NULL DEFAULT 5'),('kite_execution_increments',"fees_source TEXT NOT NULL DEFAULT 'broker_calculated'"),('kite_inventory','fees_complete INTEGER NOT NULL DEFAULT 1'),('kite_inventory','lot_size INTEGER NOT NULL DEFAULT 5'),('kite_execution_conflicts','account_id TEXT'),('kite_execution_conflicts','uid TEXT'),('kite_execution_conflicts','symbol TEXT')]:
            self.c.execute(f'ALTER TABLE {table} ADD COLUMN {column}')
        self.c.commit()

    def seed(self):
        fill(self.c,'o1',10,100,1,delta=-1,fee=1)
        fill(self.c,'o2',-10,110,2,delta=98,fee=2)
        fill(self.c,'o3',5,80,3,product='MIS',delta=-1,fee=1)
        self.c.execute("UPDATE kite_execution_increments SET product_identity='MIS' WHERE order_id='o3'")
        inv(self.c,5,80,96,4)

    def read(self,**kwargs):
        self.c.commit()
        self.c.execute('PRAGMA query_only=ON')
        self.c.execute('BEGIN')
        return project(self.c,'a','u','OPT',**kwargs)

    def test_sequential_products(self):
        self.seed()
        rows=self.read()
        self.assertEqual([(r['product'],r['net_quantity'],r['realized_pnl'],r['frozen_fill_count']) for r in rows], [('MIS',5,Decimal(-1),1),('NRML',0,Decimal(97),0)])

    def test_snapshot_required(self):
        with self.assertRaisesRegex(ValueError,'read_snapshot_required'):
            project(self.c,'a','u','OPT')

    def test_empty(self):
        self.assertEqual(self.read(),[])

    def test_missing_legacy(self):
        fill(self.c,'o1',10,100,1)
        with self.assertRaisesRegex(ValueError,'legacy_inventory_missing'):
            self.read()

    def test_legacy_mismatch(self):
        self.seed();self.c.execute('UPDATE kite_inventory SET average_cost=81')
        with self.assertRaisesRegex(ValueError,'legacy_inventory_mismatch'):
            self.read()

    def test_unknown_product(self):
        fill(self.c,'o1',10,100,1,product=None);inv(self.c,10,100)
        with self.assertRaisesRegex(ValueError,'identity_unresolved'):
            self.read()

    def test_frozen_conflict(self):
        self.seed();self.c.execute("UPDATE kite_execution_increments SET product_identity='NRML' WHERE order_id='o3'")
        with self.assertRaisesRegex(ValueError,'frozen_order_product_conflict'):
            self.read()

    def test_missing_exchange_time(self):
        self.seed();self.c.execute('UPDATE kite_execution_increments SET exchange_ts_ms=0 WHERE id=1')
        with self.assertRaisesRegex(ValueError,'invalid_product_inventory_fill_chain'):
            self.read()

    def test_timestamp_tie(self):
        self.seed();self.c.execute('UPDATE kite_execution_increments SET exchange_ts_ms=1 WHERE id=2')
        with self.assertRaisesRegex(ValueError,'timestamp_tie'):
            self.read()

    def test_realized_mismatch(self):
        self.seed();self.c.execute('UPDATE kite_execution_increments SET realized_delta=99 WHERE id=2')
        with self.assertRaisesRegex(ValueError,'realized_delta_mismatch'):
            self.read()

    def test_multiple_active_keys(self):
        fill(self.c,'o1',10,100,1);fill(self.c,'o2',-10,110,2,product='MIS');inv(self.c,0,0)
        with self.assertRaisesRegex(ValueError,'multiple_active_product_keys'):
            self.read()

    def test_retained_conflict(self):
        self.seed();self.c.execute("INSERT INTO kite_execution_conflicts VALUES (1,'a','u','OPT')")
        with self.assertRaisesRegex(ValueError,'retained_conflict'):
            self.read()

    def test_incomplete_fees(self):
        self.seed();self.c.execute("UPDATE kite_execution_increments SET fees_source='' WHERE id=3")
        self.c.execute('UPDATE kite_inventory SET fees_complete=0')
        self.assertEqual([r['fees_complete'] for r in self.read()],[False,True])

    def test_other_account_isolation(self):
        self.seed();fill(self.c,'o1',100,99,1,account='b');inv(self.c,100,99,account='b')
        self.assertEqual(len(self.read()),2)

    def test_foreign_order_collision(self):
        self.seed();fill(self.c,'o1',100,99,1,uid='other')
        with self.assertRaisesRegex(ValueError,'order_identity_conflict'):
            self.read()

    def test_additive_overlap(self):
        self.seed();self.c.execute("INSERT INTO kite_realized_pnl_events VALUES ('other','gamma-unwind:a:o1')")
        with self.assertRaisesRegex(ValueError,'accounting_overlap'):
            self.read()

    def test_row_bound(self):
        self.seed()
        with self.assertRaisesRegex(ValueError,'row_limit'):
            self.read(limit=2)

if __name__=='__main__': unittest.main()
