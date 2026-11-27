import sqlite3
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from build_product_shadow import build, digest
from test_audit_product_key_migration import fixture, fill, intent, inv


class ShadowBuild(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.db"
        self.output = self.root / "shadow.db"
        c = fixture()
        fill(c,"o1",10,100,1,delta=-1,fee=1)
        fill(c,"o2",-10,110,2,delta=98,fee=2)
        fill(c,"o3",5,80,3,product=None,delta=-1,fee=1)
        intent(c,"o3",5,80,product="MIS")
        inv(c,5,80,96,4)
        c.commit()
        with sqlite3.connect(self.source) as dest:
            c.backup(dest)
        c.close()

    def test_exact_key_projection_and_immutable_source(self):
        before = digest(self.source)
        result = build(self.source,self.output)
        self.assertEqual(result["status"],"SHADOW_BUILT")
        self.assertEqual(result["shadow_inventory_rows"],2)
        self.assertEqual(result["shadow_fill_rows"],3)
        self.assertFalse(result["cutover_authorized"])
        self.assertEqual(digest(self.source),before)
        self.assertEqual(self.output.stat().st_mode & 0o777,0o600)
        with sqlite3.connect(self.output) as conn:
            rows=conn.execute("SELECT product,net_quantity,average_cost,realized_pnl,fees,fill_count FROM shadow_inventory ORDER BY product").fetchall()
            self.assertEqual(rows,[("MIS",5,"80.0","-1.0","1.0",1),("NRML",0,"0","97.0","3.0",2)])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM shadow_fill_identity").fetchone()[0],3)
            self.assertEqual(conn.execute("SELECT source_sha256,cutover_authorized FROM shadow_manifest").fetchone(),(before,0))

    def test_no_overwrite(self):
        self.output.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            build(self.source,self.output)
        self.assertEqual(self.output.read_bytes(),b"existing")

    def test_preflight_block_does_not_create_output(self):
        with sqlite3.connect(self.source) as conn:
            conn.execute("UPDATE kite_inventory SET reconciliation_required=1")
        self.assertEqual(build(self.source,self.output)["status"],"BLOCKED")
        self.assertFalse(self.output.exists())

    def test_failure_does_not_publish_partial_shadow(self):
        with patch("build_product_shadow.write_shadow",side_effect=RuntimeError("fault")):
            with self.assertRaises(RuntimeError):
                build(self.source,self.output)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob(".sterling-shadow-*")))

    def test_sidecar_refused(self):
        Path(str(self.source)+"-wal").touch()
        with self.assertRaisesRegex(ValueError,"offline"):
            build(self.source,self.output)
        self.assertFalse(self.output.exists())


if __name__=="__main__":
    unittest.main()
