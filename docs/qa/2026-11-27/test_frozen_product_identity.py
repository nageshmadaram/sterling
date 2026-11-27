"""Offline checks of the exact runtime fence and migration consumers."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from audit_product_key_migration import inspect
from build_product_shadow import build
from test_audit_product_key_migration import fixture,fill,intent,inv

MODULE=Path(__file__).resolve().parents[3]/"backend/app/services/kite_engine/product_fence.py"
spec=importlib.util.spec_from_file_location("runtime_product_fence",MODULE)
fence=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fence)

def freeze(c):
    c.row_factory=sqlite3.Row
    c.execute("""ALTER TABLE kite_execution_increments ADD COLUMN product_identity
        TEXT NOT NULL DEFAULT '' CHECK(product_identity IN ('','MIS','NRML','CNC'))""")

def identity(c,raw=None,**overrides):
    args=dict(account_id="a",uid="u",exchange="NFO",symbol="OPT",
              order_id="o1",side="BUY",raw=raw or {})
    args.update(overrides)
    return fence.resolve_product(c,**args)


class FrozenProduct(unittest.TestCase):
    def setup_fixture(self,product="NRML",journal=None):
        c=fixture()
        self.addCleanup(c.close)
        fill(c,"o1",10,100,1,product=None)
        inv(c,10,100)
        if journal is not None:
            intent(c,"o1",10,100,product=journal)
        freeze(c)
        c.execute("UPDATE kite_execution_increments SET product_identity=?",(product,))
        return c

    def test_legacy_unknown_remains_empty(self):
        c=self.setup_fixture("")
        self.assertIsNone(identity(c))
        self.assertEqual(c.execute("SELECT product_identity FROM kite_execution_increments").fetchone()[0],"")

    def test_frozen_identity_survives_missing_metadata(self):
        c=self.setup_fixture()
        self.assertEqual(identity(c),"NRML")
        self.assertEqual(identity(c,{"product":"NRML"}),"NRML")

    def test_mutated_journal_conflicts(self):
        c=self.setup_fixture(journal="NRML")
        self.assertEqual(identity(c),"NRML")
        c.execute("UPDATE kite_order_intents SET payload_json=?",(json.dumps({"product":"MIS"}),))
        with self.assertRaisesRegex(ValueError,"frozen_order_product_conflict"):
            identity(c)

    def test_raw_product_conflict(self):
        c=self.setup_fixture()
        with self.assertRaisesRegex(ValueError,"frozen_order_product_conflict"):
            identity(c,{"product":"MIS"})

    def test_owner_exchange_symbol_side_conflicts(self):
        c=self.setup_fixture()
        for overrides in ({"uid":"other"},{"exchange":"BFO"},{"symbol":"OTHER"},{"side":"SELL"}):
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(ValueError,"frozen_product_identity_conflict"):
                    identity(c,**overrides)

    def test_other_account_and_order_are_independent(self):
        c=self.setup_fixture()
        self.assertIsNone(identity(c,account_id="b"))
        self.assertIsNone(identity(c,order_id="o10"))

    def test_distinct_frozen_values_refused(self):
        c=self.setup_fixture()
        c.execute("""INSERT INTO kite_execution_increments
            SELECT 2,account_id,uid,symbol,exchange,order_id,side,20,2000,
                   signed_quantity,price,fees,realized_delta,2,2,raw_json,'MIS'
            FROM kite_execution_increments WHERE id=1""")
        with self.assertRaisesRegex(ValueError,"frozen_order_product_conflict"):
            identity(c)

    def test_product_fence_respects_frozen_holding(self):
        c=self.setup_fixture()
        args=dict(account_id="a",uid="u",exchange="NFO",symbol="OPT",
                  order_id="o2",side="BUY",signed_delta=5,
                  exchange_ts_ms=2,received_ts_ms=2)
        self.assertEqual(fence.product_conflict(c,raw={"product":"MIS"},**args),
                         "inventory_product_conflict")
        self.assertEqual(fence.product_conflict(c,raw={"product":"NRML"},**args),"")
        self.assertEqual(fence.product_conflict(c,raw={},**args),
                         "inventory_product_evidence_unresolved")

    def test_preflight_refuses_conflicting_journal(self):
        c=self.setup_fixture(journal="MIS")
        c.commit()
        result=inspect(c)
        self.assertEqual(result["status"],"BLOCKED")
        self.assertIn("ORDER_PRODUCT_OR_IDENTITY_CONFLICT",result["blocking_counts"])

    def test_shadow_uses_frozen_identity(self):
        c=self.setup_fixture()
        c.commit()
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"source.db"
            output=Path(tmp)/"shadow.db"
            dest=sqlite3.connect(source)
            c.backup(dest)
            dest.close()
            result=build(source,output)
            self.assertEqual(result["status"],"SHADOW_BUILT")
            with sqlite3.connect(output) as shadow:
                self.assertEqual(shadow.execute("SELECT product,net_quantity FROM shadow_inventory").fetchall(),
                                 [("NRML",10)])

    def test_invalid_frozen_product_rejected_by_sqlite(self):
        c=self.setup_fixture()
        with self.assertRaises(sqlite3.IntegrityError):
            c.execute("UPDATE kite_execution_increments SET product_identity='UNKNOWN'")


if __name__=="__main__":
    unittest.main()
